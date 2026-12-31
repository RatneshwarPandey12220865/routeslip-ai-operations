"""Value references and conditions for workflow definitions.

Definitions are data that tenants can edit, so nothing here evaluates code: a reference is a
dotted path into the run's context and a condition is a comparison from a fixed list.
"""

import re
from typing import Any, Literal

from pydantic import BaseModel, model_validator

from app.engine.errors import StepError

_REFERENCE = re.compile(r"\{\{\s*([\w.]+)\s*\}\}")
_MISSING = object()


def lookup(context: dict, path: str) -> Any:
    value: Any = context
    for part in path.split("."):
        if isinstance(value, dict) and part in value:
            value = value[part]
        elif isinstance(value, list) and part.isdigit() and int(part) < len(value):
            value = value[int(part)]
        else:
            return _MISSING
    return value


def references(template: Any) -> set[str]:
    if isinstance(template, str):
        return set(_REFERENCE.findall(template))
    if isinstance(template, dict):
        return set().union(*(references(v) for v in template.values()))
    if isinstance(template, list):
        return set().union(*(references(v) for v in template))
    return set()


def render(template: Any, context: dict) -> Any:
    """Fill in references. A string that is only a reference keeps the value's own type."""
    if isinstance(template, dict):
        return {key: render(value, context) for key, value in template.items()}
    if isinstance(template, list):
        return [render(value, context) for value in template]
    if not isinstance(template, str):
        return template

    def resolve(path: str) -> Any:
        value = lookup(context, path)
        if value is _MISSING:
            raise StepError(f"Nothing in this run provides '{path}'")
        return value

    whole = _REFERENCE.fullmatch(template.strip())
    if whole:
        return resolve(whole.group(1))
    return _REFERENCE.sub(lambda m: _as_text(resolve(m.group(1))), template)


def _as_text(value: Any) -> str:
    if value is None:
        return "not given"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


class Condition(BaseModel):
    path: str
    op: Literal["eq", "ne", "gt", "gte", "lt", "lte", "in", "exists", "missing"]
    value: Any = None

    def holds(self, context: dict) -> bool:
        actual = lookup(context, self.path)
        present = actual is not _MISSING and actual is not None
        if self.op == "exists":
            return present
        if self.op == "missing":
            return not present
        expected = render(self.value, context)
        if self.op == "eq":
            return present and actual == expected
        if self.op == "ne":
            return not present or actual != expected
        if not present or expected is None:
            return False
        if self.op == "in":
            return actual in expected
        return self._compare(actual, expected)

    def _compare(self, actual: Any, expected: Any) -> bool:
        try:
            left, right = float(actual), float(expected)
        except (TypeError, ValueError):
            left, right = str(actual), str(expected)  # ISO dates compare correctly as text
        return {
            "gt": left > right,
            "gte": left >= right,
            "lt": left < right,
            "lte": left <= right,
        }[self.op]


class Guard(BaseModel):
    """Holds when every condition in `all` holds and, if `any` is given, at least one of those."""

    all: list[Condition] = []
    any: list[Condition] = []

    @model_validator(mode="after")
    def _not_empty(self) -> "Guard":
        if not self.all and not self.any:
            raise ValueError("A guard needs at least one condition")
        return self

    def holds(self, context: dict) -> bool:
        return all(c.holds(context) for c in self.all) and (
            not self.any or any(c.holds(context) for c in self.any)
        )

    def paths(self) -> set[str]:
        conditions = [*self.all, *self.any]
        return {c.path for c in conditions}.union(*(references(c.value) for c in conditions))
