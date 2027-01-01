from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, Field

# USD per million tokens: input, input read from the cache, output. For DeepSeek these are the peak
# prices. At other hours it charges half, so the real bill is never higher than what we count.
PRICES = {
    "claude-opus-5-6": (4.0, 0.20, 20.0),
    "deepseek-flash": (0.30, 0.006, 1.20),
    "deepseek-v4-pro": (1.32, 0.044, 3.96),
}


class FieldSpec(BaseModel):
    name: str
    label: str
    kind: Literal["text", "number", "date", "email"] = "text"
    aliases: list[str] = []


class LabelSpec(BaseModel):
    name: str
    description: str
    keywords: list[str] = []


class ExtractedField(BaseModel):
    name: str
    value: str | None = Field(description="Value as written, or null if the document lacks it")
    confidence: float = Field(description="0 to 1")
    evidence: str | None = Field(description="The exact line the value came from")


class Extraction(BaseModel):
    fields: list[ExtractedField]


class Classification(BaseModel):
    label: str
    confidence: float = Field(description="0 to 1")
    reason: str = Field(description="One short sentence")


class Draft(BaseModel):
    subject: str
    body: str


@dataclass(frozen=True)
class Usage:
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    estimated: bool = False


def price(model: str, input_tokens: int, output_tokens: int, cached: int = 0) -> float:
    """`cached` is the part of the input tokens that came from the cache."""
    fresh, hit, written = PRICES.get(model, PRICES["claude-opus-5-6"])
    read = (input_tokens - cached) * fresh + cached * hit
    return (read + output_tokens * written) / 1_000_000


class ModelUnavailable(RuntimeError):
    """The provider failed in a way that a later attempt may fix."""


class ModelDeclined(RuntimeError):
    """The model returned nothing usable and repeating the request will not help."""


class LanguageModel(Protocol):
    name: str

    def extract(self, document: str, fields: list[FieldSpec]) -> tuple[Extraction, Usage]: ...

    def classify(self, text: str, labels: list[LabelSpec]) -> tuple[Classification, Usage]: ...

    def draft(self, brief: str, facts: dict, example: Draft) -> tuple[Draft, Usage]: ...
