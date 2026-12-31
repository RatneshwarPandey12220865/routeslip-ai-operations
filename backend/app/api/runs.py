from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select

from app.deps import Db, require
from app.models import Approval, OutboundEmail, Run, StepAttempt, User
from app.schemas import (
    ApprovalOut,
    AttemptOut,
    DecisionIn,
    EmailOut,
    InboxItem,
    RunDetail,
    RunOut,
)
from app.services import cancel_run, decide, retry_run

router = APIRouter(prefix="/api", tags=["runs"])


def _find(db, run_id: str) -> Run:
    run = db.get(Run, run_id)
    if run is None:
        raise HTTPException(404, "No such run")
    return run


@router.get("/runs", dependencies=[Depends(require("runs:read"))])
def list_runs(
    db: Db,
    status: str | None = None,
    workflow_id: str | None = None,
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, le=200, ge=1),
    offset: int = Query(default=0, ge=0),
) -> dict:
    query = select(Run)
    if status:
        query = query.where(Run.status == status)
    if workflow_id:
        query = query.where(Run.workflow_id == workflow_id)
    if q:
        query = query.where(
            or_(Run.subject.icontains(q, autoescape=True), Run.id.startswith(q, autoescape=True))
        )
    total = db.scalar(select(func.count()).select_from(query.with_only_columns(Run.id).subquery()))
    rows = db.scalars(query.order_by(Run.created_at.desc()).limit(limit).offset(offset)).all()
    return {"total": total, "items": [RunOut.model_validate(row) for row in rows]}


@router.get("/runs/{run_id}", dependencies=[Depends(require("runs:read"))])
def get_run(run_id: str, db: Db) -> RunDetail:
    run = _find(db, run_id)

    def related(model, order):
        return db.scalars(select(model).where(model.run_id == run.id).order_by(order)).all()

    return RunDetail(
        **RunOut.model_validate(run).model_dump(),
        definition=run.definition,
        input=run.input,
        attempts=[
            AttemptOut.model_validate(x) for x in related(StepAttempt, StepAttempt.started_at)
        ],
        approvals=[ApprovalOut.model_validate(x) for x in related(Approval, Approval.created_at)],
        emails=[EmailOut.model_validate(x) for x in related(OutboundEmail, OutboundEmail.id)],
        people={user.id: user.name for user in db.scalars(select(User))},
    )


@router.post("/runs/{run_id}/cancel")
def cancel(run_id: str, db: Db, user: Annotated[User, Depends(require("runs:control"))]) -> RunOut:
    return cancel_run(db, _find(db, run_id), user.email)


@router.post("/runs/{run_id}/retry")
def retry(run_id: str, db: Db, user: Annotated[User, Depends(require("runs:control"))]) -> RunOut:
    return retry_run(db, _find(db, run_id), user.email)


@router.get("/approvals")
def inbox(
    db: Db, user: Annotated[User, Depends(require("approvals:read"))], status: str = "pending"
) -> list[InboxItem]:
    rows = db.execute(
        select(Approval, Run)
        .join(Run, Run.id == Approval.run_id)
        .where(Approval.status == status)
        .order_by(Approval.created_at)
        .limit(200)
    ).all()
    return [
        InboxItem(
            **ApprovalOut.model_validate(approval).model_dump(),
            workflow_name=run.workflow_name,
            subject=run.subject,
            started_by_me=run.started_by == user.id,
        )
        for approval, run in rows
    ]


@router.post("/approvals/{approval_id}/decision")
def decision(
    approval_id: str,
    body: DecisionIn,
    db: Db,
    user: Annotated[User, Depends(require("approvals:decide"))],
) -> RunOut:
    approval = db.get(Approval, approval_id)
    if approval is None:
        raise HTTPException(404, "No such approval")
    return decide(db, approval, user, approve=body.approve, note=body.note, draft=body.draft)
