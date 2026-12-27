"""Backend settings, read from environment variables (the backend's .env in Docker).

Validated once at startup: a missing or weak value stops the app before it serves a
single request, instead of failing later in the middle of one.
"""

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PLACEHOLDER = "change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    database_url: str  # must be claimpilot_app's DSN (checked against the DB at startup)
    jwt_secret: SecretStr  # SecretStr keeps it out of repr() and logs
    jwt_expire_minutes: int = Field(default=30, ge=1, le=1440)
    cors_origins: str = "http://localhost:5173"  # comma-separated list
    log_level: str = "INFO"
    # Local models (ADR-005). The API starts without them; only /chat then answers 503.
    ollama_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen3:4b-instruct-2507-q4_K_M"
    embed_model: str = "nomic-embed-text"  # must be the model that embedded the clauses
    # One run of the triage agent. After it, the run ends as TIMED_OUT (ADR-006).
    agent_time_limit_seconds: int = Field(default=180, ge=30, le=900)

    @field_validator("jwt_secret")
    @classmethod
    def _strong_secret(cls, value: SecretStr) -> SecretStr:
        secret = value.get_secret_value()
        if secret == PLACEHOLDER or len(secret) < 32:
            raise ValueError(
                "JWT_SECRET must be at least 32 random characters and not the placeholder; "
                'generate one with: python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
