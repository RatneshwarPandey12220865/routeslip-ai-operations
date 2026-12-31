"""Actions on runs and approvals, shared by the API, webhooks and the seed script."""

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.engine.definition import Definition
from app.engine.errors import StepError
from app.engine.template import render
from app.models import Approval, Run, User, Workflow, now
from app.worker import dispatch


def clean_input(definition: Definition, given: dict) -> dict:
    cleaned, problems = {}, []
    for spec in definition.inputs:
        value = given.get(spec.name)
        if isinstance(value, str):
            value = value.strip()
        if value in (None, ""):
            if spec.required:
                problems.append(f"{spec.label} is required")
            cleaned[spec.name] = None
            continue
        if spec.kind == "number":
            try:
                value = float(value)
            except (TypeError, ValueError):
                problems.append(f"{spec.label} must be a number")
        elif not isinstance(value, str) or len(value) > 50_000:
            problems.append(f"{spec.label} must be text of up to 50,000 characters")
        cleaned[spec.name] = value
    if problems:
        raise HTTPException(422, ". ".join(problems))
    return cleaned


def start_run(
    db: Session,
    workflow: Workflow,
    given: dict,
    *,
    actor: str,
    trigger: str = "manual",
    started_by: str | None = None,
    idempotency_key: str | None = None,
) -> Run:
    if idempotency_key:
        existing = db.scalar(select(Run).where(Run.idempotency_key == idempotency_key))
        if existing:
            return existing
    if not workflow.enabled:
        raise HTTPException(409, "This workflow is turned off")
    definition = Definition.model_validate(workflow.definition)
    values = clean_input(definition, given)
    try:
        subject = str(render(definition.subject, {"input": values}))[:200]
    except StepError:
        subject = workflow.name
    run = Run(
        workflow_id=workflow.id,
        workflow_name=workflow.name,
        workflow_version=workflow.version,
        definition=workflow.definition,
        subject=subject,
        trigger=trigger,
        input=values,
        idempotency_key=idempotency_key,
        started_by=started_by,
    )
    db.add(run)
    try:
        db.flush()
    except IntegrityError:  # the same key arrived twice at once and the other request won
        db.rollback()
        return db.scalar(select(Run).where(Run.idempotency_key == idempotency_key))
    detail = {"workflow": workflow.name, "version": workflow.version, "trigger": trigger}
    audit.record(db, workflow.tenant_id, actor, "run.started", f"run:{run.id}", detail)
    db.commit()
    dispatch(run.id)
    db.refresh(run)
    return run


def decide(
    db: Session, approval: Approval, user: User, *, approve: bool, note: str, draft: dict | None
) -> Run:
    run = db.get(Run, approval.run_id)
    step = Definition.model_validate(run.definition).step(approval.step_key)
    if run.started_by == user.id and not step.allow_self_approval:
        raise HTTPException(403, "You started this run, so someone else has to decide")
    if not approve and not note.strip():
        raise HTTPException(422, "Say why you are rejecting this")
    changes = {}
    if draft and approve:
        unknown = set(draft) - set(approval.draft)
        if unknown:
            raise HTTPException(422, f"These fields cannot be edited: {', '.join(sorted(unknown))}")
        changes = {k: v for k, v in draft.items() if v != approval.draft[k]}

    # Both updates are conditional, so two people deciding at once cannot both succeed.
    decided = db.execute(
        update(Approval)
        .where(Approval.id == approval.id, Approval.status == "pending")
        .values(
            status="approved" if approve else "rejected",
            note=note.strip(),
            draft={**approval.draft, **changes},
            decided_by=user.id,
            decided_at=now(),
        )
    ).rowcount
    resumed = db.execute(
        update(Run).where(Run.id == run.id, Run.status == "waiting").values(status="queued")
    ).rowcount
    if not decided or not resumed:
        db.rollback()
        raise HTTPException(409, "This was already decided, or the run is no longer waiting")
    action = "approval.approved" if approve else "approval.rejected"
    detail = {"step": approval.step_key, "note": note.strip(), "edited": changes}
    audit.record(db, run.tenant_id, user.email, action, f"run:{run.id}", detail)
    db.commit()
    dispatch(run.id)
    db.refresh(run)
    return run


def cancel_run(db: Session, run: Run, actor: str) -> Run:
    changed = db.execute(
        update(Run)
        .where(Run.id == run.id, Run.status.in_(["queued", "running", "waiting"]))
        .values(status="cancelled", finished_at=now())
    ).rowcount
    if not changed:
        raise HTTPException(409, f"This run has already {run.status}")
    db.execute(
        update(Approval)
        .where(Approval.run_id == run.id, Approval.status == "pending")
        .values(status="withdrawn", decided_at=now())
    )
    audit.record(db, run.tenant_id, actor, "run.cancelled", f"run:{run.id}")
    db.commit()
    db.refresh(run)
    return run


def retry_run(db: Session, run: Run, actor: str) -> Run:
    changed = db.execute(
        update(Run)
        .where(Run.id == run.id, Run.status == "failed")
        .values(status="queued", error=None, finished_at=None)
    ).rowcount
    if not changed:
        raise HTTPException(409, "Only a failed run can be retried")
    audit.record(db, run.tenant_id, actor, "run.retried", f"run:{run.id}")
    db.commit()
    dispatch(run.id)
    db.refresh(run)
    return run
