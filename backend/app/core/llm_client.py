"""Provider-agnostic chat model factory.

Nodes ask for a role ("chat" for routine work, "reasoner" for harder reasoning) and get a
LangChain chat model back. Provider is selected by config, so DeepSeek <-> Claude is a config
swap, not a code change.
"""
from langchain_core.language_models.chat_models import BaseChatModel

from app.config import settings


def get_chat_model(role: str = "chat", temperature: float = 0.2) -> BaseChatModel:
    provider = settings.llm_provider.lower()

    if provider == "deepseek":
        from langchain_openai import ChatOpenAI

        model = (
            settings.deepseek_reasoner_model
            if role == "reasoner"
            else settings.deepseek_model
        )
        return ChatOpenAI(
            model=model,
            base_url=settings.deepseek_base_url,
            api_key=settings.deepseek_api_key,
            temperature=temperature,
            timeout=60,
            max_retries=2,
        )

    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=settings.anthropic_model,
            api_key=settings.anthropic_api_key,
            temperature=temperature,
            timeout=60,
            max_retries=2,
        )

    raise ValueError(f"unknown LLM_PROVIDER: {settings.llm_provider}")
