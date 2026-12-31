"""Run once before the API and workers start: migrate, then create LangGraph's tables."""

from alembic import command
from alembic.config import Config

from app.engine.checkpoints import prepare_checkpoints


def main() -> None:
    command.upgrade(Config("alembic.ini"), "head")
    prepare_checkpoints()


if __name__ == "__main__":
    main()
