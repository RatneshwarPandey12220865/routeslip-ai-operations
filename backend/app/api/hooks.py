"""Start a run from another system. The caller signs the raw body with the workflow's secret."""

import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from app.db import system_session, tenant_session
from app.models import Workflow
from app.security import verify_webhook
from app.services import start_run

router = APIRouter(prefix="/api/hooks", tags=["webhooks"])
MAX_BODY = 256 * 1024


@router.post("/{workflow_id}", status_code=202)
async def receive(workflow_id: str, request: Request) -> dict:
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(413, "The body is too large")
    headers = request.headers
    return await run_in_threadpool(
        _start,
        workflow_id,
        body,
        headers.get("x-routeslip-signature"),
        headers.get("idempotency-key"),
    )


def _start(workflow_id: str, body: bytes, signature: str | None, key: str | None) -> dict:
    with system_session() as db:
        workflow = db.get(Workflow, workflow_id)
    # The same answer for an unknown workflow and a bad signature.
    if not verify_webhook(workflow.webhook_secret if workflow else "", body, signature) or (
        workflow is None
    ):
        raise HTTPException(401, "The signature is missing or wrong")
    try:
        given = json.loads(body)
    except ValueError as error:
        raise HTTPException(400, "The body is not valid JSON") from error
    if not isinstance(given, dict):
        raise HTTPException(400, "The body must be a JSON object")
    with tenant_session(workflow.tenant_id) as db:
        run = start_run(
            db, workflow, given, actor="Webhook", trigger="webhook", idempotency_key=key
        )
        return {"run_id": run.id, "status": run.status}
