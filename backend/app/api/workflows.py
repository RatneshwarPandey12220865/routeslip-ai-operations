from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app import audit
from app.deps import Db, require
from app.models import User, Workflow
from app.schemas import RunOut, StartIn, WorkflowIn, WorkflowOut
from app.services import start_run

router = APIRouter(prefix="/api/workflows", tags=["workflows"])


def _find(db, workflow_id: str) -> Workflow:
    workflow = db.get(Workflow, workflow_id)
    if workflow is None:
        raise HTTPException(404, "No such workflow")
    return workflow


@router.get("", dependencies=[Depends(require("workflows:read"))])
def list_workflows(db: Db) -> list[WorkflowOut]:
    return db.scalars(select(Workflow).order_by(Workflow.name)).all()


@router.get("/{workflow_id}", dependencies=[Depends(require("workflows:read"))])
def get_workflow(workflow_id: str, db: Db) -> WorkflowOut:
    return _find(db, workflow_id)


@router.put("/{workflow_id}")
def save_workflow(
    workflow_id: str,
    body: WorkflowIn,
    db: Db,
    user: Annotated[User, Depends(require("workflows:write"))],
) -> WorkflowOut:
    workflow = _find(db, workflow_id)
    definition = body.definition.model_dump(mode="json")
    if definition != workflow.definition:
        workflow.definition = definition
        workflow.version += 1
    workflow.name, workflow.description = body.name, body.description
    workflow.enabled = body.enabled
    detail = {"version": workflow.version, "enabled": workflow.enabled}
    audit.record(
        db, user.tenant_id, user.email, "workflow.saved", f"workflow:{workflow.key}", detail
    )
    db.commit()
    return workflow


@router.get("/{workflow_id}/webhook")
def webhook_details(
    workflow_id: str, db: Db, _: Annotated[User, Depends(require("workflows:write"))]
) -> dict:
    workflow = _find(db, workflow_id)
    return {"path": f"/api/hooks/{workflow.id}", "secret": workflow.webhook_secret}


@router.post("/{workflow_id}/runs", status_code=201)
def start(
    workflow_id: str, body: StartIn, db: Db, user: Annotated[User, Depends(require("runs:start"))]
) -> RunOut:
    return start_run(
        db,
        _find(db, workflow_id),
        body.input,
        actor=user.email,
        started_by=user.id,
        idempotency_key=body.idempotency_key,
    )
