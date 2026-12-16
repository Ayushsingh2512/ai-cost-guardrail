from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AI Cost Guardrail"
    environment: Literal["development", "test", "production"] = "production"
    gemini_api_key: str = ""
    redis_url: str = "redis://localhost:6379"
    jwt_secret: str
    database_url: str = "postgresql+psycopg://localhost/ai_guardrail"
    generation_model: str = "gemini-3-flash-preview"
    generation_temperature: float = 0
    origin: str = "http://localhost"
    encryption_key: str = ""
    github_id: str = ""
    github_secret: str = ""
    stripe_secret: str = ""
    stripe_webhook: str = ""
    stripe_pro: str = ""
    stripe_team: str = ""
    smtp_host: str = ""
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = ""
    sentry_dsn: str = ""
    stub_provider: bool = False
    provider_timeout_seconds: int = Field(default=120, ge=1, le=600)
    reservation_timeout_seconds: int = Field(default=900, ge=61)
    reservation_sweep_enabled: bool = True
    reservation_sweep_batch_size: int = Field(default=100, ge=1, le=1000)
    content_secret_mode: Literal["off", "log_only", "redact", "block"] = "redact"
    pii_mode: Literal["off", "flag", "redact", "block"] = "off"
    pii_tenant_modes: dict[int, Literal["off", "flag", "redact", "block"]] = Field(
        default_factory=dict
    )
    pii_locale: Literal["US", "international"] = "US"
    rag_injection_mode: Literal["off", "log_only", "block"] = "log_only"
    rag_passage_max_chars: int = Field(default=4000, ge=100, le=16000)
    metrics_token: str = ""
    otlp_traces_endpoint: str = ""
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def check_reservation_timeout(self):
        if self.reservation_timeout_seconds < self.provider_timeout_seconds + 60:
            raise ValueError(
                "Reservation timeout must exceed provider timeout by at least 60 seconds"
            )
        return self

    def check(self):
        if self.environment == "production":
            required = [
                "database_url",
                "redis_url",
                "encryption_key",
                "github_id",
                "github_secret",
                "stripe_secret",
                "stripe_webhook",
                "stripe_pro",
                "stripe_team",
                "smtp_host",
                "smtp_user",
                "smtp_password",
                "mail_from",
                "origin",
            ]
            missing = [
                k
                for k in required
                if k not in self.model_fields_set or not getattr(self, k)
            ]
            if missing:
                raise RuntimeError(
                    "Missing production configuration: " + ", ".join(missing)
                )
            if (
                self.stub_provider
                or not self.origin.startswith("https://")
                or len(self.jwt_secret) < 32
                or self.stripe_pro == self.stripe_team
            ):
                raise RuntimeError("Unsafe production settings")
        if (
            self.environment != "production"
            and self.stripe_secret
            and not self.stripe_secret.startswith("sk_test_")
        ):
            raise RuntimeError("Use Stripe test keys outside production")


settings = Settings()  # type: ignore[call-arg]
