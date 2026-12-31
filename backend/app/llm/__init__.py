import os
from functools import lru_cache

from app.config import get_settings
from app.llm.base import LanguageModel


@lru_cache
def get_llm() -> LanguageModel:
    from app.llm.claude import ClaudeModel
    from app.llm.offline import OfflineModel

    settings = get_settings()
    has_credential = os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")
    if settings.llm_provider == "claude" or (settings.llm_provider == "auto" and has_credential):
        return ClaudeModel(settings.claude_model, settings.claude_effort)
    return OfflineModel()
