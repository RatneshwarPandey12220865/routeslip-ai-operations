"""A rule-based stand-in for the language model.

It lets the product run, be tested and be demonstrated without an API key. It only handles
labelled documents and keyword matches. Token usage is estimated from text length and marked
as an estimate wherever it is shown.
"""

import re
from datetime import datetime

from app.llm.base import (
    Classification,
    Draft,
    ExtractedField,
    Extraction,
    FieldSpec,
    LabelSpec,
    Usage,
    price,
)

_PRICED_AS = "claude-opus-5-6"
_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d %B %Y", "%d %b %Y", "%B %d, %Y")


def _usage(read: str, written: str) -> Usage:
    tokens_in, tokens_out = 350 + len(read) // 4, max(1, len(written) // 4)
    return Usage(
        "offline-rules", tokens_in, tokens_out, price(_PRICED_AS, tokens_in, tokens_out), True
    )


def _normalise(raw: str, kind: str) -> str | None:
    raw = raw.strip()
    if kind == "number":
        match = re.search(r"-?\d[\d,]*(?:\.\d+)?", raw)
        return match.group().replace(",", "") if match else None
    if kind == "email":
        match = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", raw)
        return match.group() if match else None
    if kind == "date":
        for pattern in _DATE_FORMATS:
            try:
                return datetime.strptime(raw, pattern).date().isoformat()
            except ValueError:
                continue
        return None
    return raw or None


class OfflineModel:
    name = "offline-rules"

    def extract(self, document: str, fields: list[FieldSpec]) -> tuple[Extraction, Usage]:
        found = [self._find(document, field) for field in fields]
        result = Extraction(fields=found)
        return result, _usage(document, result.model_dump_json())

    @staticmethod
    def _find(document: str, field: FieldSpec) -> ExtractedField:
        for position, label in enumerate([field.label, *field.aliases]):
            match = re.search(
                rf"^[ \t]*{re.escape(label)}[ \t]*[:#][ \t]*(.+)$", document, re.I | re.M
            )
            value = _normalise(match.group(1), field.kind) if match else None
            if match and value:
                confidence = 0.97 if position == 0 else 0.86
                return ExtractedField(
                    name=field.name,
                    value=value,
                    confidence=confidence,
                    evidence=match.group().strip(),
                )
        return ExtractedField(name=field.name, value=None, confidence=0.0, evidence=None)

    def classify(self, text: str, labels: list[LabelSpec]) -> tuple[Classification, Usage]:
        lowered = text.lower()
        hits = {
            item.name: [
                word for word in item.keywords if re.search(rf"\b{re.escape(word)}", lowered)
            ]
            for item in labels
        }
        best = max(labels, key=lambda item: len(hits[item.name])).name
        total = sum(len(words) for words in hits.values())
        if total:
            confidence = round(0.5 + 0.45 * len(hits[best]) / total, 2)
            reason = f"Mentions {', '.join(hits[best])}."
        else:
            best, confidence, reason = labels[-1].name, 0.3, "No known keywords found."
        result = Classification(label=best, confidence=confidence, reason=reason)
        return result, _usage(text, result.model_dump_json())

    def draft(self, brief: str, facts: dict, example: Draft) -> tuple[Draft, Usage]:
        return example, _usage(brief + str(facts) + example.body, example.body)
