"""Agents carry out steps. Each handler takes the step and the run's context and returns
(output, model usage or None)."""

from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.agents import database, document, email, rules


@dataclass
class StepContext:
    db: Session
    run_id: str
    values: dict


HANDLERS: dict[str, Callable] = {
    "extract": document.extract,
    "classify": document.classify,
    "draft_email": email.draft,
    "send_email": email.send,
    "lookup": database.lookup,
    "write": database.write,
    "check": rules.check,
}

USES_MODEL = {"extract", "classify", "draft_email"}
