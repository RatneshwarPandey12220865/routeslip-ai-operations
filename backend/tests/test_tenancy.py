import pytest
from sqlalchemy import delete, func, select, update

from app.db import TenantIsolationError, _factory, system_session, tenant_session
from app.models import Record


@pytest.fixture(autouse=True)
def records(two_tenants):
    for tenant in ("a", "b"):
        with tenant_session(tenant) as db:
            db.add(Record(collection="vendors", key="v1", data={"owner": tenant}))
            db.commit()


def test_select_returns_only_own_rows():
    with tenant_session("a") as db:
        assert [r.data["owner"] for r in db.scalars(select(Record))] == ["a"]
        assert db.scalar(select(func.count(Record.id))) == 1


def test_get_by_primary_key_cannot_cross_tenants():
    with tenant_session("b") as db:
        other_id = db.scalar(select(Record.id))
    with tenant_session("a") as db:
        assert db.get(Record, other_id) is None


def test_bulk_update_and_delete_are_scoped():
    with tenant_session("a") as db:
        db.execute(update(Record).values(data={"owner": "changed"}))
        db.execute(delete(Record).where(Record.key == "v1"))
        db.commit()
    with system_session() as db:
        assert [r.data["owner"] for r in db.scalars(select(Record))] == ["b"]


def test_writing_another_tenants_row_is_refused():
    with tenant_session("a") as db:
        db.add(Record(tenant_id="b", collection="vendors", key="v2", data={}))
        with pytest.raises(TenantIsolationError):
            db.commit()


def test_session_without_tenant_cannot_query():
    with _factory()() as db, pytest.raises(TenantIsolationError):
        db.scalars(select(Record))
