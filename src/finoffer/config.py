from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Application
    app_name: str = "finoffer"
    app_env: str = "development"
    app_version: str = "0.1.0"
    log_level: str = "INFO"

    # API
    api_host: str = "0.0.0.0"  # nosec B104 — intentional default for containerized deployment
    api_port: int = 8000

    # Database
    database_url: str = "postgresql+asyncpg://finoffer:finoffer@localhost:5432/finoffer"
    database_url_sync: str = "postgresql+psycopg2://finoffer:finoffer@localhost:5432/finoffer"
    database_pool_size: int = 10
    database_max_overflow: int = 20

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # AWS
    aws_region: str = "us-east-1"
    aws_endpoint_url: str | None = None  # LocalStack override

    # SQS
    sqs_proposal_queue_url: str = ""
    sqs_dlq_url: str = ""

    # Outbox Publisher
    outbox_poll_interval_seconds: int = Field(default=5, ge=1)
    outbox_batch_size: int = Field(default=10, ge=1)

    # LLM (RFC-002)
    anthropic_api_key: SecretStr = SecretStr("")
    llm_model: str = "claude-haiku-5-5"
    llm_max_tokens: int = 2048

    # OpenTelemetry
    otel_service_name: str = "finoffer"
    otel_exporter_otlp_endpoint: str = "http://localhost:4317"
    otel_enabled: bool = False

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
