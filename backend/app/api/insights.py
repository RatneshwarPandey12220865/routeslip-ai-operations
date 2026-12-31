from collections import defaultdict
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app import audit
from app.db import system_session
from app.deps import CurrentUser, Db, require
from app.engine.executor import spent_this_month
from app.evals.run import evaluate
from app.models import AuditEvent, EvalRun, Run, StepAttempt, Tenant, User, now
from app.schemas import AuditOut, EvalOut

router = APIRouter(prefix="/api", tags=["insights"])


@router.get("/overview", dependencies=[Depends(require("runs:read"))])
def overview(db: Db) -> dict:
    since = now() - timedelta(days=30)
    counts = dict(
        db.execute(
            select(Run.status, func.count(Run.id))
            .where(Run.created_at >= since)
            .group_by(Run.status)
        ).all()
    )
    by_workflow: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    rows = db.execute(
        select(Run.workflow_name, Run.status, func.count(Run.id))
        .where(Run.created_at >= since)
        .group_by(Run.workflow_name, Run.status)
    )
    for name, status, count in rows:
        by_workflow[name][status] = count
    return {"counts": counts, "by_workflow": by_workflow}


@router.get("/usage", dependencies=[Depends(require("usage:read"))])
def usage(db: Db, user: CurrentUser, days: int = Query(default=30, ge=1, le=90)) -> dict:
    since = now() - timedelta(days=days)
    rows = db.execute(
        select(StepAttempt, Run.workflow_name)
        .join(Run, Run.id == StepAttempt.run_id)
        .where(StepAttempt.started_at >= since, StepAttempt.model.is_not(None))
    ).all()
    daily: dict[str, float] = defaultdict(float)
    workflows: dict[str, dict] = {}
    for attempt, name in rows:
        daily[attempt.started_at.date().isoformat()] += attempt.cost_usd
        entry = workflows.setdefault(
            name, {"cost_usd": 0.0, "input_tokens": 0, "output_tokens": 0, "runs": set()}
        )
        entry["cost_usd"] += attempt.cost_usd
        entry["input_tokens"] += attempt.input_tokens
        entry["output_tokens"] += attempt.output_tokens
        entry["runs"].add(attempt.run_id)
    with system_session() as system:
        budget = system.get(Tenant, user.tenant_id).monthly_budget_usd
    start = since.date()
    dates = [(start + timedelta(days=n)).isoformat() for n in range(days + 1)]
    return {
        "budget_usd": budget,
        "month_usd": spent_this_month(db),
        "estimated": any(attempt.estimated for attempt, _ in rows),
        "daily": [{"date": date, "cost_usd": daily.get(date, 0.0)} for date in dates],
        "workflows": [
            {"name": name, **entry, "runs": len(entry["runs"])}
            for name, entry in sorted(workflows.items(), key=lambda kv: -kv[1]["cost_usd"])
        ],
    }


@router.get("/audit", dependencies=[Depends(require("audit:read"))])
def audit_log(
    db: Db, before: int | None = None, limit: int = Query(default=100, ge=1, le=500)
) -> dict:
    query = select(AuditEvent).order_by(AuditEvent.seq.desc()).limit(limit)
    if before:
        query = query.where(AuditEvent.seq < before)
    items = [AuditOut.model_validate(row) for row in db.scalars(query)]
    return {"items": items, "broken_at": audit.first_broken_link(db)}


@router.get("/evals", dependencies=[Depends(require("evals:read"))])
def list_evals(db: Db) -> list[EvalOut]:
    return db.scalars(select(EvalRun).order_by(EvalRun.created_at.desc()).limit(20)).all()


@router.post("/evals", status_code=201)
def run_evals(db: Db, user: Annotated[User, Depends(require("evals:run"))]) -> EvalOut:
    result = EvalRun(**evaluate())
    db.add(result)
    db.flush()
    audit.record(db, user.tenant_id, user.email, "evals.run", f"eval:{result.id}", result.scores)
    db.commit()
    return result
