"""Central configuration for the Pharos backend.

Loaded from app/.env (gitignored). Provider-agnostic: swapping DeepSeek for Claude is a
config change (LLM_PROVIDER=anthropic), not a code change.
"""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# config.py -> app -> backend -> app/ (project root for this product)
_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # model provider: deepseek | anthropic
    llm_provider: str = "deepseek"

    # deepseek (OpenAI-compatible)
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"
    deepseek_reasoner_model: str = "deepseek-reasoner"

    # anthropic (Claude) - one-line swap for a higher-quality demo pass
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-6"

    # pharmacy identity (synthetic demo store)
    pharmacy_name: str = "High Street Pharmacy"
    pharmacy_phone: str = "01234 567890"

    # public-demo safety / anti-spam.
    # Keyed by SESSION (per browser), NOT by IP - so users sharing a network/NAT are not throttled
    # together. A high global ceiling protects the box; the daily cost cap bounds LLM spend.
    daily_max_spend_usd: float = 5.0
    max_message_chars: int = 1000
    session_limit_max: int = 90       # all turns per session per minute (very generous)
    session_limit_window: int = 60
    rate_burst_max: int = 40          # LLM-backed turns per session per minute
    rate_burst_window: int = 60
    global_limit_max: int = 800       # all turns across everyone per minute (box protection)
    global_limit_window: int = 60

    # admin dashboard + conversation store
    admin_token: str = ""
    conversations_db: str = str(_ROOT / "data" / "conversations.db")
    # LangGraph conversation memory (persistent so deploys/restarts don't wipe live chats)
    checkpoints_db: str = str(_ROOT / "data" / "checkpoints.db")

    # auth (AWS Cognito) + free-message gate (client id is public; not a secret)
    cognito_region: str = "ap-south-1"
    cognito_user_pool_id: str = "ap-south-1_EGexaDpqx"
    cognito_client_id: str = "5dql4dectt0opge2i22g7bt59g"
    free_message_limit: int = 100

    # observability (optional; no-ops unless enabled and libs installed)
    otel_enabled: bool = False

    # CORS - "*" for the demo, or a specific origin in prod
    cors_origins: str = "*"


settings = Settings()
