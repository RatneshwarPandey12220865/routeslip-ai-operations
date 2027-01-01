"""DeepSeek, through the OpenAI client that its documentation recommends.

It has a JSON mode but does not hold the answer to a schema. So the schema goes into the prompt, the
answer is validated here, and one that does not fit is asked for a second time.
"""

import json

import openai
from pydantic import BaseModel, ValidationError

from app.llm.base import ModelDeclined, ModelUnavailable, Usage, price
from app.llm.prompted import SYSTEM, PromptedModel

TRIES = 2
PROBLEMS = {
    401: "DeepSeek does not accept the API key",
    402: "The DeepSeek account has no credit left",
}


class DeepSeekModel(PromptedModel):
    def __init__(self, key: str, model: str, effort: str) -> None:
        if not key:  # the client would look for an OpenAI key instead and send that
            raise RuntimeError("Set DEEPSEEK_API_KEY to use DeepSeek")
        self.name = model
        self._effort = effort
        self._client = openai.OpenAI(
            api_key=key, base_url="https://api.deepseek.com", timeout=120.0
        )

    def _ask[T: BaseModel](self, prompt: str, output: type[T]) -> tuple[T, Usage]:
        schema = json.dumps(output.model_json_schema())
        system = f"{SYSTEM}\n\nAnswer with one JSON object that fits this JSON schema:\n{schema}"
        read = written = 0
        spent = 0.0
        for _ in range(TRIES):
            response = self._send(system, prompt)
            used = response.usage
            read += used.prompt_tokens
            written += used.completion_tokens
            cached = getattr(used, "prompt_cache_hit_tokens", None) or 0
            spent += price(self.name, used.prompt_tokens, used.completion_tokens, cached)
            [choice] = response.choices
            if choice.finish_reason == "insufficient_system_resource":
                raise ModelUnavailable("DeepSeek is overloaded")
            if choice.finish_reason != "stop":
                raise ModelDeclined(f"No usable answer ({choice.finish_reason})")
            try:
                # JSON mode sometimes returns only spaces, which fails here like any other misfit.
                answer = output.model_validate_json(choice.message.content or "")
            except ValidationError:
                continue
            return answer, Usage(self.name, read, written, spent)
        raise ModelUnavailable("The answer did not match the schema")

    def _send(self, system: str, prompt: str):
        try:
            return self._client.chat.completions.create(
                model=self.name,
                max_tokens=32_000,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
                reasoning_effort=self._effort,
            )
        except (
            openai.RateLimitError,
            openai.InternalServerError,
            openai.APIConnectionError,
        ) as error:
            raise ModelUnavailable(str(error)) from error
        except openai.APIStatusError as error:
            reason = PROBLEMS.get(error.status_code, f"{error.status_code}: {error.message}")
            raise ModelDeclined(reason) from error
