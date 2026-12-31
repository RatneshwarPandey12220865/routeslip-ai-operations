import pytest
from pydantic import ValidationError

from app.engine.definition import Definition
from app.engine.errors import StepError
from app.engine.template import Condition, Guard, render

INPUTS = [{"name": "note", "label": "Note"}]
APPROVAL = {"key": "ok", "type": "approval", "title": "OK?", "reason": "r"}
WRITE = {"key": "save", "type": "write", "title": "Save", "collection": "c", "record": "k"}


def define(*steps):
    return Definition.model_validate({"subject": "s", "inputs": INPUTS, "steps": list(steps)})


def test_side_effects_need_an_approval_before_them():
    with pytest.raises(ValidationError, match="no approval before it"):
        define(WRITE)
    with pytest.raises(ValidationError, match="no approval before it"):
        define(WRITE, APPROVAL)
    define(APPROVAL, WRITE)
    define({**WRITE, "unattended": True})


def test_references_must_point_backwards():
    late = {**APPROVAL, "reason": "{{steps.save.record}}"}
    with pytest.raises(ValidationError, match="not available yet"):
        define(late, WRITE)
    with pytest.raises(ValidationError, match="not available yet"):
        define({**APPROVAL, "reason": "{{input.unknown}}"})


def test_guards_are_checked_too():
    guarded = {**APPROVAL, "when": {"all": [{"path": "steps.nope.x", "op": "exists"}]}}
    with pytest.raises(ValidationError, match="not available yet"):
        define(guarded)


def test_render_keeps_types_and_never_evaluates():
    context = {"input": {"n": 3.0, "text": "{{input.n}} __import__('os')"}}
    assert render("{{input.n}}", context) == 3.0
    assert render("{{ input.n }} days", context) == "3 days"
    assert render("{{input.text}}", context) == "{{input.n}} __import__('os')"
    with pytest.raises(StepError, match=r"input\.gone"):
        render("{{input.gone}}", context)


@pytest.mark.parametrize(
    ("op", "value", "expected"),
    [
        ("gt", 5, True),
        ("lt", 5, False),
        ("eq", 9, True),
        ("in", [1, 9], True),
        ("missing", None, False),
    ],
)
def test_conditions(op, value, expected):
    assert Condition(path="input.n", op=op, value=value).holds({"input": {"n": 9}}) is expected


def test_comparison_with_a_missing_value_does_not_hold():
    guard = Guard(all=[Condition(path="input.gone", op="lt", value=5)])
    assert not guard.holds({"input": {}})
