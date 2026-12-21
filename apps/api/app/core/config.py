from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    app_name: str = "GovConnect"
    app_version: str = "2.0.0"
    log_level: str = "INFO"

    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = 120
    api_key_rate_limit_per_minute: int = 600

    webhook_signing_secret: str = "govconnect-dev-webhook-secret"
    webhook_allow_private_ips: bool = False
    webhook_timeout_seconds: float = 10.0

    database_url: str = "postgresql+asyncpg://govconnect:govconnect_dev_pass@localhost:5432/govconnect"
    database_url_sync: str = "postgresql+psycopg2://govconnect:govconnect_dev_pass@localhost:5432/govconnect"
    redis_url: str = "redis://localhost:6379/0"

    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin123"
    s3_bucket_raw_docs: str = "govconnect-raw-docs"

    data_gov_api_key: str = Field(default="")
    data_gov_in_api_key: str = Field(default="")

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def effective_data_gov_api_key(self) -> str:
        return (self.data_gov_api_key or self.data_gov_in_api_key).strip()

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


settings = Settings()
