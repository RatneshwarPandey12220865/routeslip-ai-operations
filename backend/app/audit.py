"""Append-only audit log. Each event stores the hash of the one before it, so editing or
removing a row breaks the chain from that point on."""

import hashlib
import json

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import AuditEvent, Tenant, now

GENESIS = "0" * 64


def _digest(event: AuditEvent) -> str:
    content = [
        event.seq,
        event.at.isoformat(),
        event.actor,
        event.action,
        event.target,
        event.detail,
        event.previous_hash,
    ]
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def record(
    db: Session, tenant_id: str, actor: str, action: str, target: str, detail: dict | None = None
) -> AuditEvent:
    """Add an event to the caller's transaction, so it commits or rolls back with the change."""
    # A no-op write takes the tenant row lock, which serialises sequence numbers.
    db.execute(update(Tenant).where(Tenant.id == tenant_id).values(slug=Tenant.slug))
    last = db.scalar(
        select(AuditEvent)
        .where(AuditEvent.tenant_id == tenant_id)
        .order_by(AuditEvent.seq.desc())
        .limit(1)
    )
    event = AuditEvent(
        tenant_id=tenant_id,
        seq=last.seq + 1 if last else 1,
        at=now(),
        actor=actor,
        action=action,
        target=target,
        detail=detail or {},
        previous_hash=last.hash if last else GENESIS,
    )
    event.hash = _digest(event)
    db.add(event)
    db.flush()
    return event


def first_broken_link(db: Session) -> int | None:
    """Return the sequence number where the chain stops being valid, or None if it is intact."""
    previous, expected = GENESIS, 1
    for event in db.scalars(select(AuditEvent).order_by(AuditEvent.seq)):
        intact = (
            event.seq == expected
            and event.previous_hash == previous
            and event.hash == _digest(event)
        )
        if not intact:
            return expected
        previous, expected = event.hash, expected + 1
    return None
