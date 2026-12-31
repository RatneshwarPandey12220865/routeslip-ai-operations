import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api import auth
from app.db import tenant_session
from app.main import app
from app.models import OutboundEmail, Record, Workflow
from app.security import sign_webhook
from app.seed import PASSWORD, seed

LEAVE = {"employee_id": "E-233", "start": "2026-05-04", "days": 2}


@pytest.fixture
def seeded(monkeypatch):
    monkeypatch.setattr("app.seed.HISTORY", [])
    auth._failures.clear()
    seed()


@pytest.fixture
def sign_in(seeded):
    def client_for(name, tenant="northline"):
        client = TestClient(app)
        answer = client.post(
            "/api/auth/login",
            json={"email": f"{name}@{tenant}.example", "password": PASSWORD},
        )
        assert answer.status_code == 200, answer.text
        return client

    return client_for


def workflow_id(client, key="leave_request"):
    return next(w["id"] for w in client.get("/api/workflows").json() if w["key"] == key)


def start(client, given=LEAVE, key="leave_request", **extra):
    path = f"/api/workflows/{workflow_id(client, key)}/runs"
    return client.post(path, json={"input": given, **extra})


def test_requests_without_a_session_are_refused(seeded):
    client = TestClient(app)
    for path in ("/api/runs", "/api/approvals", "/api/audit", "/api/users", "/api/auth/me"):
        assert client.get(path).status_code == 401


def test_repeated_wrong_passwords_are_blocked(seeded):
    client = TestClient(app)
    body = {"email": "asha@northline.example", "password": "wrong"}
    codes = [client.post("/api/auth/login", json=body).status_code for _ in range(9)]
    assert codes == [401] * 8 + [429]


def test_full_path_from_start_to_email(sign_in):
    operator, approver = sign_in("neha"), sign_in("vikram")
    run = start(operator).json()
    assert run["status"] == "waiting"

    item = approver.get("/api/approvals").json()[0]
    draft = {**item["draft"], "body": "Have a good break."}
    answer = approver.post(
        f"/api/approvals/{item['id']}/decision", json={"approve": True, "draft": draft}
    )
    assert answer.json()["status"] == "succeeded"

    detail = operator.get(f"/api/runs/{run['id']}").json()
    assert detail["emails"][0]["body"] == "Have a good break."
    with tenant_session("northline") as db:
        assert db.scalar(select(Record).where(Record.key == "E-233")).data["leave_balance"] == 7
    log = approver.get("/api/audit").json()
    assert log["broken_at"] is None
    approved = next(e for e in log["items"] if e["action"] == "approval.approved")
    assert approved["detail"]["edited"] == {"body": "Have a good break."}


def test_roles(sign_in):
    viewer, operator, approver = sign_in("tomas"), sign_in("neha"), sign_in("vikram")
    assert start(viewer).status_code == 403
    start(operator)
    path = f"/api/approvals/{approver.get('/api/approvals').json()[0]['id']}/decision"
    assert operator.post(path, json={"approve": True}).status_code == 403
    assert approver.get("/api/users").status_code == 403
    assert sign_in("asha").get("/api/users").status_code == 200


def test_nobody_approves_their_own_run(sign_in):
    approver = sign_in("vikram")
    start(approver)
    item = approver.get("/api/approvals").json()[0]
    assert item["started_by_me"]
    path = f"/api/approvals/{item['id']}/decision"
    assert approver.post(path, json={"approve": True}).status_code == 403


def test_decisions_are_final_and_rejections_need_a_reason(sign_in):
    start(sign_in("neha"))
    approver = sign_in("vikram")
    path = f"/api/approvals/{approver.get('/api/approvals').json()[0]['id']}/decision"
    assert approver.post(path, json={"approve": False}).status_code == 422
    unknown = {"approve": True, "draft": {"to": "someone@else.example"}}
    assert approver.post(path, json=unknown).status_code == 422
    rejected = approver.post(path, json={"approve": False, "note": "No cover that week"})
    assert rejected.json()["status"] == "rejected"
    assert approver.post(path, json={"approve": True}).status_code == 409


def test_cancelling_withdraws_the_approval(sign_in):
    operator = sign_in("neha")
    run = start(operator).json()
    assert operator.post(f"/api/runs/{run['id']}/cancel").json()["status"] == "cancelled"
    assert operator.get("/api/approvals").json() == []
    assert operator.post(f"/api/runs/{run['id']}/cancel").status_code == 409


def test_tenants_cannot_see_each_other(sign_in):
    run = start(sign_in("neha")).json()
    other = sign_in("imran", "harbour")
    assert other.get("/api/runs").json()["total"] == 0
    assert other.get(f"/api/runs/{run['id']}").status_code == 404
    assert len(other.get("/api/users").json()) == 1


def test_input_is_validated(sign_in):
    answer = start(sign_in("neha"), {"employee_id": "E-233", "days": "many"})
    assert answer.status_code == 422
    assert "First day is required" in answer.json()["detail"]
    assert "Working days must be a number" in answer.json()["detail"]


def test_same_idempotency_key_starts_one_run(sign_in):
    client = sign_in("neha")
    first = start(client, idempotency_key="abc").json()
    second = start(client, idempotency_key="abc").json()
    assert first["id"] == second["id"]


def test_webhook_needs_a_valid_signature(sign_in):
    with tenant_session("northline") as db:
        workflow = db.scalar(select(Workflow).where(Workflow.key == "leave_request"))
    client, body = TestClient(app), json.dumps(LEAVE).encode()
    path = f"/api/hooks/{workflow.id}"
    assert client.post(path, content=body).status_code == 401
    assert client.post("/api/hooks/none", content=body).status_code == 401
    headers = {
        "x-routeslip-signature": sign_webhook(workflow.webhook_secret, body),
        "idempotency-key": "hook-1",
    }
    assert client.post(path, content=body + b" ", headers=headers).status_code == 401
    first = client.post(path, content=body, headers=headers)
    assert first.status_code == 202
    assert (
        client.post(path, content=body, headers=headers).json()["run_id"] == first.json()["run_id"]
    )


def test_editing_a_workflow_versions_it_and_rejects_unsafe_steps(sign_in):
    admin = sign_in("asha")
    path = f"/api/workflows/{workflow_id(admin)}"
    current = admin.get(path).json()
    body = {k: current[k] for k in ("name", "description", "definition")}

    assert all("required" in item for item in current["definition"]["inputs"])
    assert admin.put(path, json=body).json()["version"] == 1  # nothing changed

    steps = [s for s in current["definition"]["steps"] if s["key"] != "review"]
    unsafe = {**body, "definition": {**current["definition"], "steps": steps}}
    assert admin.put(path, json=unsafe).status_code == 422

    body["definition"]["subject"] = "Time off for {{input.employee_id}}"
    assert admin.put(path, json=body).json()["version"] == 2
    assert start(admin).json()["subject"] == "Time off for E-233"


@pytest.mark.parametrize(
    ("key", "status", "emails"),
    [
        ("customer_support", "succeeded", 1),
        ("document_verification", "succeeded", 0),
        ("employee_onboarding", "succeeded", 1),
        ("follow_up", "succeeded", 1),
        ("invoice_processing", "succeeded", 1),
        ("leave_request", "succeeded", 1),
    ],
)
def test_every_starter_workflow_completes_with_its_sample_input(sign_in, key, status, emails):
    operator, approver = sign_in("neha"), sign_in("vikram")
    workflow = operator.get(f"/api/workflows/{workflow_id(operator, key)}").json()
    sample = {item["name"]: item["sample"] for item in workflow["definition"]["inputs"]}
    run = start(operator, sample, key).json()
    for item in approver.get("/api/approvals").json():
        approver.post(f"/api/approvals/{item['id']}/decision", json={"approve": True})
    detail = operator.get(f"/api/runs/{run['id']}").json()
    assert (detail["status"], detail["error"]) == (status, None)
    with tenant_session("northline") as db:
        assert len(db.scalars(select(OutboundEmail)).all()) == emails
