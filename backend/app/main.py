import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from sqlalchemy import text

from app.api import auth, hooks, insights, runs, users, workflows
from app.config import get_settings
from app.db import get_engine
from app.engine.checkpoints import prepare_checkpoints
from app.engine.runner import stalled_runs
from app.llm import get_llm
from app.worker import dispatch

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if get_settings().queue == "inline":
        # Without a worker there is no beat schedule, so pick up interrupted runs here.
        prepare_checkpoints()
        for run_id in stalled_runs():
            dispatch(run_id)
    yield


app = FastAPI(title="Routeslip", version="0.1.0", lifespan=lifespan)
for module in (auth, workflows, runs, insights, users, hooks):
    app.include_router(module.router)


@app.get("/api/health", tags=["health"])
def health() -> dict:
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as error:
        raise HTTPException(503, "The database is not reachable") from error
    # The sign-in page offers the demo accounts only where they can exist.
    demo = get_settings().environment != "production"
    return {"status": "ok", "model": get_llm().name, "demo": demo}
