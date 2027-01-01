import anthropic
from pydantic import BaseModel, ValidationError

from app.llm.base import ModelDeclined, ModelUnavailable, Usage, price
from app.llm.prompted import SYSTEM, PromptedModel


class ClaudeModel(PromptedModel):
    def __init__(self, model: str, effort: str) -> None:
        self.name = model
        self._effort = effort
        self._client = anthropic.Anthropic(timeout=90.0)

    def _ask[T: BaseModel](self, prompt: str, output: type[T]) -> tuple[T, Usage]:
        try:
            response = self._client.beta.messages.parse(
                model=self.name,
                max_tokens=16_000,
                system=SYSTEM,
                messages=[{"role": "user", "content": prompt}],
                output_config={"effort": self._effort},
                output_format=output,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except (
            anthropic.RateLimitError,
            anthropic.InternalServerError,
            anthropic.APIConnectionError,
            ValidationError,  # truncated or malformed JSON; a fresh sample usually parses
        ) as error:
            raise ModelUnavailable(str(error)) from error
        except anthropic.APIStatusError as error:
            raise ModelDeclined(f"{error.status_code}: {error.message}") from error

        if response.stop_reason == "schema_enforcement_failed":
            raise ModelUnavailable("The answer did not match the schema")
        if response.stop_reason != "end_turn" or response.parsed_output is None:
            raise ModelDeclined(f"No usable answer ({response.stop_reason})")

        used = response.usage
        return response.parsed_output, Usage(
            model=response.model,
            input_tokens=used.input_tokens,
            output_tokens=used.output_tokens,
            cost_usd=price(response.model, used.input_tokens, used.output_tokens),
        )
