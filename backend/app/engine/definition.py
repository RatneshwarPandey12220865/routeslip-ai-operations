"""The workflow definition format, and the checks a definition must pass before it is saved."""

from typing import Annotated, Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.engine.template import Guard, references
from app.llm.base import FieldSpec, LabelSpec


class Retry(BaseModel):
    max_attempts: int = Field(default=3, ge=1, le=6)
    backoff_seconds: float = Field(default=1.0, ge=0, le=60)


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent: ClassVar[str]

    key: str = Field(pattern=r"^[a-z][a-z0-9_]*$", max_length=60)
    title: str
    when: Guard | None = None
    retry: Retry = Retry()
    on_failure: Literal["stop", "continue"] = "stop"

    def used_paths(self) -> set[str]:
        fields = self.model_dump(exclude={"when", "rules"})
        return references(fields) | (self.when.paths() if self.when else set())


class SideEffect(Step):
    # A step that changes the outside world needs an approval earlier in the workflow, or this
    # flag as a visible statement that it runs without one.
    unattended: bool = False


class ExtractStep(Step):
    agent = "document"
    type: Literal["extract"]
    document: str
    fields: list[FieldSpec] = Field(min_length=1)
    min_confidence: float = 0.7


class ClassifyStep(Step):
    agent = "document"
    type: Literal["classify"]
    text: str
    labels: list[LabelSpec] = Field(min_length=2)


class DraftEmailStep(Step):
    agent = "email"
    type: Literal["draft_email"]
    brief: str
    facts: dict[str, Any] = {}
    subject: str
    body: str


class SendEmailStep(SideEffect):
    agent = "email"
    type: Literal["send_email"]
    to: str
    subject: str
    body: str


class LookupStep(Step):
    agent = "database"
    type: Literal["lookup"]
    collection: str
    record: str
    required: bool = True


class WriteStep(SideEffect):
    agent = "database"
    type: Literal["write"]
    collection: str
    record: str
    values: dict[str, Any] = {}
    subtract: dict[str, Any] = {}


class Rule(BaseModel):
    fails_when: Guard
    message: str


class CheckStep(Step):
    agent = "rules"
    type: Literal["check"]
    rules: list[Rule] = Field(min_length=1)

    def used_paths(self) -> set[str]:
        return super().used_paths().union(*(rule.fails_when.paths() for rule in self.rules))


class ApprovalStep(Step):
    agent = "person"
    type: Literal["approval"]
    reason: str
    facts: dict[str, Any] = {}
    draft: dict[str, Any] = {}
    allow_self_approval: bool = False


AnyStep = Annotated[
    ExtractStep
    | ClassifyStep
    | DraftEmailStep
    | SendEmailStep
    | LookupStep
    | WriteStep
    | CheckStep
    | ApprovalStep,
    Field(discriminator="type"),
]


class InputSpec(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    label: str
    kind: Literal["text", "long_text", "number", "date", "email"] = "text"
    required: bool = True
    sample: str = ""


class Definition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str = Field(description="Names a run in lists, for example 'Invoice {{input.number}}'")
    inputs: list[InputSpec] = Field(min_length=1)
    steps: list[AnyStep] = Field(min_length=1)

    @model_validator(mode="after")
    def _consistent(self) -> "Definition":
        known_inputs = {item.name for item in self.inputs}
        earlier: set[str] = set()
        approved = False
        for step in self.steps:
            if step.key in earlier:
                raise ValueError(f"Two steps share the key '{step.key}'")
            for path in step.used_paths():
                root, _, rest = path.partition(".")
                name = rest.split(".")[0]
                available = (
                    (root == "input" and name in known_inputs)
                    or (root == "steps" and name in earlier)
                    or (root == "run" and name in {"id", "today"})
                )
                if not available:
                    raise ValueError(f"Step '{step.key}' uses '{path}', which is not available yet")
            if isinstance(step, SideEffect) and not approved and not step.unattended:
                raise ValueError(
                    f"Step '{step.key}' has an outside effect but no approval before it. "
                    "Add one, or set unattended to true"
                )
            approved = approved or isinstance(step, ApprovalStep)
            earlier.add(step.key)
        return self

    def step(self, key: str) -> AnyStep:
        return next(step for step in self.steps if step.key == key)
