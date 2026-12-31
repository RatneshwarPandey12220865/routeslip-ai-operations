from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from app import agents
from app.db import tenant_session
from app.engine import executor, runner
from app.engine.errors import TransientError
from app.models import Approval, OutboundEmail, Record, Run, StepAttempt, Tenant, now

NO_WAIT = {"max_attempts": 3, "backoff_seconds": 0}
DEFINITION = {
    "subject": "Leave",
    "inputs": [{"name": "days", "label": "Days", "kind": "number"}],
    "steps": [
        {
            "key": "balance",
            "type": "lookup",
            "title": "Find balance",
            "collection": "leave",
            "record": "e1",
            "retry": NO_WAIT,
        },
        {
            "key": "review",
            "type": "approval",
            "title": "Approve leave",
            "reason": "{{input.days}} days",
            "draft": {"to": "sam@example.com", "body": "Approved"},
            "when": {"all": [{"path": "input.days", "op": "gt", "value": 1}]},
        },
        {
            "key": "deduct",
            "type": "write",
            "title": "Deduct",
            "collection": "leave",
            "record": "e1",
            "subtract": {"days": "{{input.days}}"},
            "retry": NO_WAIT,
        },
        {
            "key": "tell",
            "type": "send_email",
            "title": "Tell",
            "to": "{{steps.review.draft.to}}",
            "subject": "Leave",
            "body": "{{steps.review.draft.body}}",
            "when": {"all": [{"path": "steps.review.approved", "op": "eq", "value": True}]},
        },
    ],
}


@pytest.fixture(autouse=True)
def balance(two_tenants):
    with tenant_session("a") as db:
        db.add(Record(collection="leave", key="e1", data={"days": 10}))
        db.commit()


def start(days=3, tenant="a"):
    with tenant_session(tenant) as db:
        from app.models import Workflow

        workflow = Workflow(key=f"w{now().timestamp()}", name="Leave", definition=DEFINITION)
        db.add(workflow)
        db.flush()
        run = Run(
            workflow_id=workflow.id,
            workflow_name="Leave",
            workflow_version=1,
            definition=DEFINITION,
            input={"days": days},
        )
        db.add(run)
        db.commit()
        run_id = run.id
    runner.advance(run_id)
    return run_id


def decide(run_id, status, **draft):
    with tenant_session("a") as db:
        approval = db.scalar(select(Approval).where(Approval.run_id == run_id))
        approval.status, approval.draft = status, {**approval.draft, **draft}
        db.execute(update(Run).where(Run.id == run_id).values(status="queued"))
        db.commit()
    runner.advance(run_id)


def requeue(run_id, **values):
    with tenant_session("a") as db:
        db.execute(update(Run).where(Run.id == run_id).values(**{"status": "queued", **values}))
        db.commit()
    runner.advance(run_id)


def look(run_id):
    with tenant_session("a") as db:
        run = db.get(Run, run_id)
        days = db.scalar(select(Record)).data["days"]
        emails = db.scalars(select(OutboundEmail)).all()
        return run, days, emails


def test_waits_for_approval_then_applies_edits():
    run_id = start()
    run, days, emails = look(run_id)
    assert (run.status, days, emails) == ("waiting", 10, [])

    decide(run_id, "approved", body="Enjoy the break")
    run, days, emails = look(run_id)
    assert (run.status, days) == ("succeeded", 7)
    assert [mail.body for mail in emails] == ["Enjoy the break"]


def test_rejection_stops_before_any_side_effect():
    run_id = start()
    decide(run_id, "rejected")
    run, days, emails = look(run_id)
    assert (run.status, days, emails) == ("rejected", 10, [])


def test_guard_skips_approval_for_short_leave():
    run, days, emails = look(start(days=1))
    assert (run.status, days, emails) == ("succeeded", 9, [])


def test_resuming_without_a_decision_keeps_waiting():
    run_id = start()
    requeue(run_id)
    assert look(run_id)[0].status == "waiting"
    with tenant_session("a") as db:
        assert db.scalar(select(func.count(Approval.id))) == 1


def test_transient_failures_are_retried_and_recorded(monkeypatch):
    real, calls = agents.HANDLERS["lookup"], []

    def flaky(step, ctx):
        calls.append(1)
        if len(calls) < 3:
            raise TransientError("connection reset")
        return real(step, ctx)

    monkeypatch.setitem(agents.HANDLERS, "lookup", flaky)
    run_id = start(days=1)
    assert look(run_id)[0].status == "succeeded"
    with tenant_session("a") as db:
        query = select(StepAttempt.status).where(StepAttempt.step_key == "balance")
        assert list(db.scalars(query.order_by(StepAttempt.attempt))) == ["failed"] * 2 + [
            "succeeded"
        ]


def test_failed_run_continues_from_the_failed_step(monkeypatch):
    real = agents.HANDLERS["write"]

    def broken(step, ctx):
        raise TransientError("database is down")

    monkeypatch.setitem(agents.HANDLERS, "write", broken)
    run_id = start(days=1)
    run, days, _ = look(run_id)
    assert (run.status, run.error, days) == ("failed", "database is down", 10)

    monkeypatch.setitem(agents.HANDLERS, "write", real)
    requeue(run_id)
    run, days, _ = look(run_id)
    assert (run.status, run.error, days) == ("succeeded", None, 9)
    with tenant_session("a") as db:
        query = select(func.count(StepAttempt.id)).where(StepAttempt.step_key == "balance")
        assert db.scalar(query) == 1


def test_crash_between_commit_and_checkpoint_does_not_repeat_the_write(monkeypatch):
    """The write commits, then the process dies before LangGraph saves its progress."""
    real = executor._attempt

    def die_after_write(tenant_id, run_id, step, *rest):
        output = real(tenant_id, run_id, step, *rest)
        if step.key == "deduct":
            raise KeyboardInterrupt
        return output

    monkeypatch.setattr(executor, "_attempt", die_after_write)
    with pytest.raises(KeyboardInterrupt):
        start(days=1)
    monkeypatch.undo()

    with tenant_session("a") as db:
        run_id = db.scalar(select(Run.id))
    assert look(run_id)[0].status == "running"
    assert runner.stalled_runs() == []

    runner.advance(run_id)  # the lease is still fresh, so nobody may take the run
    assert look(run_id)[0].status == "running"

    requeue(run_id, status="running", leased_at=now() - timedelta(hours=1))
    run, days, _ = look(run_id)
    assert (run.status, days) == ("succeeded", 9)


def test_duplicate_delivery_is_ignored():
    run_id = start(days=1)
    runner.advance(run_id)
    assert look(run_id)[1] == 9


def test_other_tenants_records_are_out_of_reach():
    run_id = start(tenant="b")
    with tenant_session("b") as db:
        run = db.get(Run, run_id)
        assert (run.status, run.error) == ("failed", "'e1' is not in leave")


def test_used_up_budget_blocks_model_steps(monkeypatch):
    monkeypatch.setattr(executor, "USES_MODEL", {"lookup"})
    with tenant_session("a") as db:
        db.execute(update(Tenant).where(Tenant.id == "a").values(monthly_budget_usd=0))
        db.commit()
    run = look(start())[0]
    assert run.status == "failed"
    assert "budget" in run.error
