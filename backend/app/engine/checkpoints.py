import sqlite3
from functools import lru_cache

from langgraph.checkpoint.base import BaseCheckpointSaver

from app.config import get_settings


@lru_cache
def get_checkpointer() -> BaseCheckpointSaver:
    settings = get_settings()
    url = settings.checkpoint_url or settings.database_url
    if url.startswith("sqlite"):
        from langgraph.checkpoint.sqlite import SqliteSaver

        path = url.removeprefix("sqlite:///")
        if not settings.checkpoint_url:
            path = path.replace(".db", "-checkpoints.db")
        return SqliteSaver(sqlite3.connect(path, check_same_thread=False, timeout=30))

    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    pool = ConnectionPool(
        url.replace("postgresql+psycopg://", "postgresql://"),
        max_size=10,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        open=True,
    )
    return PostgresSaver(pool)


def prepare_checkpoints() -> None:
    get_checkpointer().setup()
