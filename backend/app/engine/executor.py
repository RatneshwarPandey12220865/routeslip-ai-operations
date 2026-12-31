"""Runs one step: attempts, retries, cost accounting and the guarantee that a step which
already succeeded is never carried out twice."""

import time
from datetime import UTC, datetime

from sqlalchemy import func, select, update

from app import audit
from app.agents import HANDLERS, USES_MODEL, StepContext
from app.db import system_session, tenant_session
from app.engine.definition import AnyStep, SideEffect
from app.engine.errors import RunCancelled, StepError, TransientError
from app.llm.base import ModelDeclined, ModelUnavailable
from app.models import Run, StepAttempt, Tenant, now


def spent_this_month(db) -> float:
    start = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    query = select(func.coalesce(func.sum(StepAttempt.cost_usd), 0.0))
    return db.scalar(query.where(StepAttempt.started_at >= start))


def _check_budget(tenant_id: str) -> None:
    with system_session() as db:
        budget = db.get(Tenant, tenant_id).monthly_budget_usd
    with tenant_session(tenant_id) as db:
        if spent_this_month(db) >= budget:
            raise StepError(f"The monthly model budget of ${budget:.2f} is used up")


def _previous(db, run_id: str, step_key: str) -> tuple[StepAttempt | None, int]:
    attempts = db.scalars(
        select(StepAttempt)
        .where(StepAttempt.run_id == run_id, StepAttempt.step_key == step_key)
        .order_by(StepAttempt.attempt)
    ).all()
    done = next((item for item in attempts if item.status == "succeeded"), None)
    return done, len(attempts)


def run_step(tenant_id: str, run_id: str, step: AnyStep, values: dict) -> dict:
    for remaining in reversed(range(step.retry.max_attempts)):
        with tenant_session(tenant_id) as db:
            if db.scalar(select(Run.status).where(Run.id == run_id)) == "cancelled":
                raise RunCancelled
            # The process may have died after the step committed but before LangGraph saved its
            # checkpoint. The saved output is used instead of repeating the work.
            done, count = _previous(db, run_id, step.key)
            if done:
                return done.output
            attempt = StepAttempt(
                run_id=run_id, step_key=step.key, agent=step.agent, attempt=count + 1
            )
            db.add(attempt)
            db.execute(update(Run).where(Run.id == run_id).values(leased_at=now()))
            db.commit()
            attempt_id, number = attempt.id, attempt.attempt

        started = time.perf_counter()
        try:
            return _attempt(tenant_id, run_id, step, values, attempt_id, started)
        except (StepError, ModelUnavailable, ModelDeclined) as error:
            retryable = isinstance(error, TransientError | ModelUnavailable) and remaining > 0
            _record_failure(tenant_id, attempt_id, str(error), started)
            if retryable:
                time.sleep(step.retry.backoff_seconds * 2 ** (number - 1))
                continue
            if step.on_failure == "continue":
                return {"failed": True, "error": str(error)}
            raise StepError(str(error)) from error
        except Exception as error:
            _record_failure(tenant_id, attempt_id, f"Unexpected error: {error}", started)
            raise
    raise AssertionError("unreachable")


def _attempt(tenant_id, run_id, step, values, attempt_id, started) -> dict:
    if step.type in USES_MODEL:
        _check_budget(tenant_id)
    with tenant_session(tenant_id) as db:
        output, usage = HANDLERS[step.type](step, StepContext(db, run_id, values))
        # The step's own writes, its output and its audit entry commit together.
        attempt = db.get(StepAttempt, attempt_id)
        attempt.status, attempt.output = "succeeded", output
        attempt.duration_ms = int((time.perf_counter() - started) * 1000)
        if usage:
            attempt.model, attempt.estimated = usage.model, usage.estimated
            attempt.input_tokens, attempt.output_tokens = usage.input_tokens, usage.output_tokens
            attempt.cost_usd = usage.cost_usd
        if isinstance(step, SideEffect):
            audit.record(
                db,
                tenant_id,
                f"{step.agent.capitalize()} agent",
                f"step.{step.type}",
                f"run:{run_id}",
                output,
            )
        db.commit()
        return output


def _record_failure(tenant_id: str, attempt_id: str, message: str, started: float) -> None:
    with tenant_session(tenant_id) as db:
        attempt = db.get(StepAttempt, attempt_id)
        attempt.status, attempt.error = "failed", message
        attempt.duration_ms = int((time.perf_counter() - started) * 1000)
        db.commit()
