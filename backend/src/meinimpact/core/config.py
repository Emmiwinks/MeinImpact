"""Application settings."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables."""

    app_name: str = "MeinImpact API"
    api_version: str = "v1"
    environment: str = "local"
    allowed_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://localhost:5173",
            "http://localhost:8000",
        ]
    )
    database_url: str = (
        "postgresql+asyncpg://meinimpact:meinimpact@localhost:5432/meinimpact"
    )
    jwt_secret: str = "replace-this-local-development-secret"
    jwt_issuer: str = "meinimpact-api"
    jwt_audience: str = "meinimpact-app"
    access_token_minutes: int = 15
    mistral_api_key: str | None = None
    # Letter drafts (#23/#24): mistral-small let the stance chip outvote the
    # user's words and invented personal details; medium follows the
    # prompt (samples, 2026-12-09).
    mistral_letter_model: str = "mistral-medium-latest"
    # Listing enrichment needs reliable multi-constraint structured output,
    # which mistral-small did not deliver in calibration.
    mistral_extraction_model: str = "mistral-medium-latest"
    mistral_base_url: str = "https://api.mistral.ai/v1"
    # Mein Impact news search (infrastructure/impact/news_ladder.py)
    tavily_api_key: str | None = None
    max_request_body_bytes: int = 65_536
    admin_api_key: str | None = None
    # Password for the /admin page. Unset means the page rejects every login.
    admin_password: str | None = None
    admin_session_hours: int = 12
    # Off by default so local dev never spends Mistral credit on its own;
    # production turns it on in fly.toml. The interval is set on /admin.
    ingestion_scheduler_enabled: bool = False
    ingestion_check_minutes: int = 15
    # What one ingestion run may spend on Mistral (enrichment and bundling).
    # Provisional: a full re-enrichment after a version bump then spreads
    # over a few runs instead of costing everything at once.
    ingestion_max_cost_eur: float = 2.0
    # Alerts (failed or drifting sources, budget reached, crashes) also go to
    # Sentry, which mails them. Unset: logs and /admin only.
    sentry_dsn: str | None = None
    # Mein Impact news for tracked opportunities (services/impact_news.py).
    # Off by default like ingestion; fly.toml turns it on.
    impact_news_enabled: bool = False
    impact_news_check_minutes: int = 60
    impact_news_daily_budget_eur: float = 1.0
    # Search an opportunity again at most this often
    impact_news_recheck_days: int = 7
    # Read a tracked council decision's outcome from OParl at most this
    # often (services/impact_status.py), in the same loop as the news
    impact_status_recheck_hours: int = 20
    # New places (services/new_places.py): a Kreis someone asked for without
    # local coverage is handed to the cloud task "Neuer Ort", which runs the
    # add-city skill and opens a PR. URL and token come from the task's API
    # trigger on claude.ai; unset, places are only counted.
    new_place_trigger_url: str | None = None
    new_place_trigger_token: str | None = None
    # How many places the task may start per Berlin day (each run costs
    # Claude usage and about 0.20 EUR of Mistral for the dry run)
    new_places_per_day: int = 2
    new_place_check_minutes: int = 60
    # Prices looked up 2026-11-11 in USD, counted 1:1 as EUR (overstates a
    # little, the safe side for a budget). Tavily pay-as-you-go, basic
    # search = 1 credit; Mistral Medium 3.5 per million tokens.
    # Beta feedback (card reasons, messages) is deleted after this many days.
    # The cleanup runs with the ingestion scheduler.
    feedback_retention_days: int = 180
    tavily_eur_per_credit: float = 0.008
    mistral_extraction_eur_per_m_input: float = 1.5
    mistral_extraction_eur_per_m_output: float = 7.5

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="MEINIMPACT_",
        extra="ignore",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Returns cached application settings."""
    return Settings()
