from typing import Literal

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
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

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
