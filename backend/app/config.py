"""Application settings, loaded from environment / .env."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # AI
    ai_provider: str = "mock"
    anthropic_api_key: str = ""
    ai_model: str = "claude-opus-5"

    # OpenRouter (AI_PROVIDER=openrouter). ox-alpha is a stealth model: free, takes
    # images, 1M context -- but stealth listings can be withdrawn or renamed without
    # notice, so the model id is configurable.
    openrouter_api_key: str = ""
    openrouter_model: str = "stealth/ox-alpha"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_referer: str = "https://askmycity.app"
    openrouter_title: str = "AskMyCity"

    # Database
    database_url: str = "sqlite+pysqlite:///./askmycity.db"

    # Supabase Storage
    supabase_url: str = ""
    supabase_service_key: str = ""
    supabase_bucket: str = "civic-photos"
    # Dashboard -> Project Settings -> API -> JWT Secret. Unset = auth disabled.
    supabase_jwt_secret: str = ""

    # Geocoding
    nominatim_user_agent: str = "AskMyCity/0.1 (contact@example.com)"

    # GHMC grievance portal automation
    ghmc_portal_url: str = "https://igs.ghmc.gov.in/operator/send_otp_mobile"
    # True = simulate the portal entirely; no browser, no real filing.
    ghmc_mock_mode: bool = False

    # App
    cors_origins: str = "http://localhost:5173"
    rate_limit_enabled: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def storage_enabled(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
