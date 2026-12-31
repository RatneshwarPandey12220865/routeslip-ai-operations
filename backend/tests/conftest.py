import os

# Settings are read once, so the environment has to be ready before the app is imported.
os.environ.setdefault("ROUTESLIP_DATABASE_URL", "sqlite:///./test.db")
os.environ.update(
    ROUTESLIP_ENVIRONMENT="test",
    ROUTESLIP_QUEUE="sync",
    ROUTESLIP_LLM_PROVIDER="offline",
)

import pytest

from app import models
from app.db import Base, get_engine, system_session
from app.engine.checkpoints import prepare_checkpoints


@pytest.fixture(autouse=True)
def database():
    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    prepare_checkpoints()
    yield
    engine.dispose()


@pytest.fixture
def two_tenants():
    with system_session() as db:
        db.add_all(
            [models.Tenant(id="a", name="A", slug="a"), models.Tenant(id="b", name="B", slug="b")]
        )
        db.commit()
