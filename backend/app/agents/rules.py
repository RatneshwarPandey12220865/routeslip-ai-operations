from app.engine.definition import CheckStep
from app.engine.template import render


def check(step: CheckStep, ctx):
    """Plain comparisons, no model: the same facts always give the same answer."""
    problems = [
        render(rule.message, ctx.values) for rule in step.rules if rule.fails_when.holds(ctx.values)
    ]
    summary = "; ".join(problems) if problems else "All checks passed"
    return {"passed": not problems, "problems": problems, "summary": summary}, None
