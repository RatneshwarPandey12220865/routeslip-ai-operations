from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.engine.definition import Definition

Role = Literal["viewer", "operator", "approver", "admin"]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class MeOut(BaseModel):
    id: str
    name: str
    email: str
    role: Role
    tenant: str
    permissions: list[str]


class WorkflowOut(Out):
    id: str
    key: str
    name: str
    description: str
    definition: dict
    version: int
    enabled: bool
    updated_at: datetime


class WorkflowIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    definition: Definition
    enabled: bool = True


class StartIn(BaseModel):
    input: dict[str, Any]
    idempotency_key: str | None = Field(default=None, max_length=120)


class RunOut(Out):
    id: str
    workflow_id: str
    workflow_name: str
    workflow_version: int
    subject: str
    status: str
    trigger: str
    error: str | None
    started_by: str | None
    created_at: datetime
    finished_at: datetime | None


class AttemptOut(Out):
    step_key: str
    agent: str
    attempt: int
    status: str
    output: dict
    error: str | None
    model: str | None
    input_tokens: int
    output_tokens: int
    cost_usd: float
    estimated: bool
    duration_ms: int
    started_at: datetime


class ApprovalOut(Out):
    id: str
    run_id: str
    step_key: str
    title: str
    reason: str
    facts: dict
    draft: dict
    status: str
    note: str
    decided_by: str | None
    created_at: datetime
    decided_at: datetime | None


class InboxItem(ApprovalOut):
    workflow_name: str
    subject: str
    started_by_me: bool


class EmailOut(Out):
    step_key: str
    recipient: str
    subject: str
    body: str
    status: str
    created_at: datetime


class RunDetail(RunOut):
    definition: dict
    input: dict
    attempts: list[AttemptOut]
    approvals: list[ApprovalOut]
    emails: list[EmailOut]
    people: dict[str, str]


class DecisionIn(BaseModel):
    approve: bool
    note: str = Field(default="", max_length=2000)
    draft: dict[str, Any] | None = None


class AuditOut(Out):
    seq: int
    at: datetime
    actor: str
    action: str
    target: str
    detail: dict
    hash: str


class UserOut(Out):
    id: str
    email: str
    name: str
    role: Role
    active: bool


class UserIn(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=120)
    role: Role
    password: str = Field(min_length=10)


class UserPatch(BaseModel):
    role: Role | None = None
    active: bool | None = None


class EvalOut(Out):
    id: str
    model: str
    scores: dict
    cases: list
    created_at: datetime
