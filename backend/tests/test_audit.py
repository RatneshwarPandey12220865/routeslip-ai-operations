from sqlalchemy import delete, update

from app import audit
from app.db import tenant_session
from app.models import AuditEvent


def write_three(tenant):
    with tenant_session(tenant) as db:
        for n in range(3):
            audit.record(db, tenant, "kim@example.com", "run.started", f"run:{n}", {"n": n})
        db.commit()


def test_chain_is_intact_and_numbered_per_tenant(two_tenants):
    write_three("a")
    write_three("b")
    for tenant in ("a", "b"):
        with tenant_session(tenant) as db:
            assert audit.first_broken_link(db) is None


def test_edited_event_is_detected(two_tenants):
    write_three("a")
    with tenant_session("a") as db:
        db.execute(update(AuditEvent).where(AuditEvent.seq == 2).values(actor="someone else"))
        db.commit()
        db.expire_all()
        assert audit.first_broken_link(db) == 2


def test_removed_event_is_detected(two_tenants):
    write_three("a")
    with tenant_session("a") as db:
        db.execute(delete(AuditEvent).where(AuditEvent.seq == 2))
        db.commit()
        assert audit.first_broken_link(db) == 2
