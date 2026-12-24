from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=False, extra="ignore")

    app_env: str = "development"
    database_url: str = "sqlite:///./live_audio.db"
    jwt_secret: str = "local-development-secret-change-before-deploy-32"
    jwt_ttl_minutes: int = 720
    livekit_url: str = "ws://127.0.0.1:7880"
    livekit_api_url: str = ""
    livekit_api_key: str = ""
    livekit_api_secret: str = ""
    bootstrap_admin_email: str = ""
    bootstrap_admin_password: str = ""
    bootstrap_admin_name: str = "Administrator"
    default_organization: str = "Live Audio"

    @model_validator(mode="after")
    def require_production_secrets(self):
        if not self.livekit_api_url:
            self.livekit_api_url = self.livekit_url.replace("wss://", "https://", 1).replace("ws://", "http://", 1)
        if self.app_env == "production":
            if self.jwt_secret.startswith("local-development-") or len(self.jwt_secret) < 32:
                raise ValueError("JWT_SECRET must be a unique value of at least 32 characters in production")
            if not self.livekit_api_key or not self.livekit_api_secret:
                raise ValueError("LiveKit API credentials are required in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
