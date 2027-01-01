from functools import lru_cache

from app.config import get_settings
from app.llm.base import LanguageModel


@lru_cache
def get_llm() -> LanguageModel:
    settings = get_settings()
    if settings.provider == "deepseek":
        from app.llm.deepseek import DeepSeekModel

        key = settings.deepseek_api_key.get_secret_value()
        return DeepSeekModel(key, settings.deepseek_model, settings.deepseek_effort)
    if settings.provider == "claude":
        from app.llm.claude import ClaudeModel

        return ClaudeModel(settings.claude_model, settings.claude_effort)
    from app.llm.offline import OfflineModel

    return OfflineModel()
