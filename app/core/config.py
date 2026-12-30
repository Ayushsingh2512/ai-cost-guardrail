from typing import Literal

from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class RateLimits(BaseModel):
    tenant: int = Field(ge=1)
    key: int = Field(ge=1)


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
    deployment_mode: Literal["hosted", "portfolio"] = "hosted"
    signup_enabled: bool | None = None
    otp_secret: str = ""
    otp_minutes: int = Field(10, ge=1, le=30)
    otp_cooldown: int = Field(60, ge=1, le=3600)
    otp_daily_email: int = Field(10, ge=1)
    otp_daily_ip: int = Field(80, ge=1)
    otp_daily_global: int = Field(1000, ge=1)
    unverified_days: int = Field(7, ge=1, le=90)
    blocked_email_domains: str = ""
    mail_backend: Literal["auto", "console", "smtp", "resend"] = "auto"
    smtp_port: int = Field(587, ge=1, le=65535)
    resend_api_key: str = ""
    turnstile_enabled: bool = False
    turnstile_secret: str = ""
    turnstile_site_key: str = ""
    google_id: str = ""
    google_secret: str = ""
    google_redirect_uri: str = ""
    github_redirect_uri: str = ""
    github_id: str = ""
    github_secret: str = ""
    billing_enabled: bool = True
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
    rag_vector_search: Literal["exact", "hnsw"] = "exact"
    rag_hnsw_ef_search: int = Field(default=300, ge=20, le=1000)
    metrics_token: str = ""
    otlp_traces_endpoint: str = ""
    circuit_breaker_backend: Literal["redis", "memory"] = "redis"
    redis_socket_timeout_seconds: float = Field(default=2, gt=0, le=30)
    rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    plan_rate_limits: dict[str, RateLimits] = Field(
        default_factory=lambda: {
            "Free": RateLimits(tenant=30, key=15),
            "Pro": RateLimits(tenant=120, key=60),
            "Team": RateLimits(tenant=300, key=150),
        }
    )
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def check_reservation_timeout(self):
        if set(self.plan_rate_limits) != {"Free", "Pro", "Team"}:
            raise ValueError("Rate limits must specify the Free, Pro and Team plans")
        if self.reservation_timeout_seconds < self.provider_timeout_seconds + 60:
            raise ValueError(
                "Reservation timeout must exceed provider timeout by at least 60 seconds"
            )
        return self

    @property
    def signup_allowed(self) -> bool:
        if self.signup_enabled is None:
            return self.deployment_mode != "portfolio"
        return self.signup_enabled

    def callback(self, provider: str) -> str:
        return (
            getattr(self, provider + "_redirect_uri")
            or self.origin + "/api/auth/" + provider + "/callback"
        )

    def check(self):
        from urllib.parse import urlsplit

        if self.mail_backend == "console" and self.environment != "development":
            raise RuntimeError("Console mail requires development")
        if self.turnstile_enabled and not (
            self.turnstile_site_key and self.turnstile_secret
        ):
            raise RuntimeError("Missing Turnstile configuration")
        for provider in ("google", "github"):
            uri = urlsplit(self.callback(provider))
            if (
                uri.scheme + "://" + uri.netloc != self.origin
                or uri.query
                or uri.fragment
                or uri.path != "/api/auth/" + provider + "/callback"
            ):
                raise RuntimeError(
                    "OAuth callback must match the configured public origin and route"
                )
        if self.environment == "production" and (
            len(self.otp_secret) < 32 or self.otp_secret == self.jwt_secret
        ):
            raise RuntimeError("Set a separate strong OTP secret")
        if self.environment == "production":
            required = [
                "database_url",
                "redis_url",
                "encryption_key",
                "google_id",
                "google_secret",
                "github_id",
                "github_secret",
                *(
                    ["stripe_secret", "stripe_webhook", "stripe_pro", "stripe_team"]
                    if self.billing_enabled
                    else []
                ),
                *(
                    ["resend_api_key"]
                    if self.mail_backend == "resend"
                    else ["smtp_host", "smtp_user", "smtp_password"]
                ),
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
                or (self.billing_enabled and self.stripe_pro == self.stripe_team)
            ):
                raise RuntimeError("Unsafe production settings")
        if (
            self.environment != "production"
            and self.stripe_secret
            and not self.stripe_secret.startswith("sk_test_")
        ):
            raise RuntimeError("Use Stripe test keys outside production")


settings = Settings()  # type: ignore[call-arg]
