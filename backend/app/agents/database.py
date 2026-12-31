from sqlalchemy import select

from app.engine.definition import LookupStep, WriteStep
from app.engine.errors import StepError
from app.engine.template import render
from app.models import Record


def _get(ctx, collection: str, key: str, lock: bool = False) -> Record | None:
    query = select(Record).where(Record.collection == collection, Record.key == key)
    return ctx.db.scalar(query.with_for_update() if lock else query)


def _key(step, ctx) -> str:
    key = render(step.record, ctx.values)
    if key is None or not str(key).strip():
        raise StepError(f"No record key to use in '{step.collection}'")
    return str(key).strip()


def lookup(step: LookupStep, ctx):
    key = _key(step, ctx)
    row = _get(ctx, step.collection, key)
    if row is None and step.required:
        raise StepError(f"'{key}' is not in {step.collection}")
    return {"found": row is not None, "record": key, "data": row.data if row else {}}, None


def write(step: WriteStep, ctx):
    key = _key(step, ctx)
    row = _get(ctx, step.collection, key, lock=True)
    before = dict(row.data) if row else {}
    after = {**before, **render(step.values, ctx.values)}
    for field, amount in render(step.subtract, ctx.values).items():
        try:
            after[field] = float(before[field]) - float(amount)
        except (KeyError, TypeError, ValueError) as error:
            raise StepError(f"Cannot subtract from '{field}' of {key}") from error
    if row:
        row.data = after
    else:
        ctx.db.add(Record(collection=step.collection, key=key, data=after))
    changed = {name: value for name, value in after.items() if before.get(name) != value}
    return {"record": key, "created": row is None, "changed": changed}, None
