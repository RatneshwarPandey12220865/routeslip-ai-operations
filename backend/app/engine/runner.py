"""Moves a run forward: starts it, resumes it after a decision, or retries it after a failure."""

import logging
from datetime import timedelta

from langgraph.types import Command
from sqlalchemy import and_, or_, select, update

from app import audit
from app.db import system_session, tenant_session
from app.engine.checkpoints import get_checkpointer
from app.engine.compiler import compile_graph
from app.engine.definition import Definition
from app.engine.errors import RunCancelled, StepError
from app.models import Run, now

log = logging.getLogger(__name__)


# Longer than any single step can take, model timeouts and retries included.
LEASE = timedelta(minutes=10)


def _stalled():
    return and_(Run.status == "running", Run.leased_at < now() - LEASE)


def stalled_runs() -> list[str]:
    with system_session() as db:
        return list(db.scalars(select(Run.id).where(_stalled())))


def _claim(run_id: str) -> Run | None:
    """Take the run. Only one worker can win this update, so a job that is delivered twice is
    harmless."""
    with system_session() as db:
        claimed = db.execute(
            update(Run)
            .where(Run.id == run_id, or_(Run.status == "queued", _stalled()))
            .values(status="running", leased_at=now())
        ).rowcount
        db.commit()
        return db.get(Run, run_id) if claimed else None


def _finish(run: Run, status: str, output: dict | None = None, error: str | None = None) -> None:
    with tenant_session(run.tenant_id) as db:
        changes = {"status": status, "error": error}
        if status != "waiting":
            changes["finished_at"] = now()
        if output is not None:
            changes["output"] = output
        # A cancellation that arrived while the last step was running wins.
        changed = db.execute(
            update(Run).where(Run.id == run.id, Run.status == "running").values(**changes)
        ).rowcount
        if changed and status != "waiting":
            detail = {"error": error} if error else {}
            audit.record(
                db, run.tenant_id, "workflow engine", f"run.{status}", f"run:{run.id}", detail
            )
        db.commit()


def advance(run_id: str) -> None:
    run = _claim(run_id)
    if run is None:
        return
    graph = compile_graph(
        Definition.model_validate(run.definition), run.tenant_id, run.id, get_checkpointer()
    )
    config = {"configurable": {"thread_id": run.id}, "recursion_limit": 200}
    try:
        saved = graph.get_state(config)
        if not saved.next:
            context = {"id": run.id, "today": run.created_at.date().isoformat()}
            move = {"values": {"input": run.input, "steps": {}, "run": context}}
        elif saved.interrupts:
            move = Command(resume=True)
        else:
            move = None  # continue from the step that failed
        graph.invoke(move, config)
        state = graph.get_state(config)
        if state.next:
            _finish(run, "waiting")
        else:
            status = "rejected" if state.values.get("rejected") else "succeeded"
            _finish(run, status, output=state.values["values"]["steps"])
    except RunCancelled:
        log.info("Run %s was cancelled", run.id)
    except StepError as error:
        _finish(run, "failed", error=str(error))
    except Exception:
        log.exception("Run %s stopped unexpectedly", run.id)
        _finish(run, "failed", error="Unexpected error. The server log has the details")
