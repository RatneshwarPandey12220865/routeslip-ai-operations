from app.engine.definition import ClassifyStep, ExtractStep
from app.engine.errors import StepError
from app.engine.template import render
from app.llm import get_llm


def _number(value: str | None) -> float | None:
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


def extract(step: ExtractStep, ctx):
    document = str(render(step.document, ctx.values)).strip()
    if not document:
        raise StepError("The document is empty")
    result, usage = get_llm().extract(document, step.fields)
    found = {field.name: field for field in result.fields}

    fields, confidence, evidence, unsure = {}, {}, {}, []
    for spec in step.fields:
        item = found.get(spec.name)
        value = item.value if item else None
        fields[spec.name] = _number(value) if spec.kind == "number" else value
        confidence[spec.name] = round(item.confidence, 2) if item else 0.0
        evidence[spec.name] = item.evidence if item else None
        if fields[spec.name] is None or confidence[spec.name] < step.min_confidence:
            unsure.append(spec.label)
    output = {
        "fields": fields,
        "confidence": confidence,
        "evidence": evidence,
        "unsure": unsure,
        "complete": not unsure,
    }
    return output, usage


def classify(step: ClassifyStep, ctx):
    text = str(render(step.text, ctx.values)).strip()
    if not text:
        raise StepError("There is no text to classify")
    result, usage = get_llm().classify(text, step.labels)
    return result.model_dump(), usage
