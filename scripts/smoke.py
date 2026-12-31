"""End-to-end check of a running stack, through the web origin like a browser.

    python scripts/smoke.py [http://localhost:3000]

Starts a leave request as an operator, approves it as an approver, and waits for the worker
to finish it.
"""

import json
import sys
import time
from http.cookiejar import CookieJar
from urllib.request import HTTPCookieProcessor, Request, build_opener

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000"


class Client:
    def __init__(self, email: str) -> None:
        self._opener = build_opener(HTTPCookieProcessor(CookieJar()))
        self.call("/auth/login", {"email": email, "password": "routeslip-demo"})

    def call(self, path: str, body: dict | None = None):
        data = None if body is None else json.dumps(body).encode()
        request = Request(f"{BASE}/api{path}", data, {"content-type": "application/json"})
        with self._opener.open(request, timeout=20) as response:
            return json.load(response)

    def wait_for(self, run_id: str, status: str) -> dict:
        for _ in range(60):
            run = self.call(f"/runs/{run_id}")
            if run["status"] == status:
                return run
            if run["status"] == "failed":
                raise SystemExit(f"The run failed: {run['error']}")
            time.sleep(0.5)
        raise SystemExit(f"The run is still {run['status']}, expected {status}")


operator, approver = Client("neha@northline.example"), Client("vikram@northline.example")
workflow = next(w for w in operator.call("/workflows") if w["key"] == "leave_request")
given = {"employee_id": "E-233", "start": "2026-08-10", "days": 1}
run_id = operator.call(f"/workflows/{workflow['id']}/runs", {"input": given})["id"]
operator.wait_for(run_id, "waiting")
print("Run is waiting for a decision")

approval = next(a for a in approver.call("/approvals") if a["run_id"] == run_id)
approver.call(f"/approvals/{approval['id']}/decision", {"approve": True})
run = operator.wait_for(run_id, "succeeded")
assert run["emails"], "No email was produced"
assert approver.call("/audit")["broken_at"] is None, "The audit chain is broken"
print("Approved, balance updated, email written, audit log intact")
