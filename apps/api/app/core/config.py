from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    app_name: str = "GovConnect"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://govconnect:govconnect_dev_pass@localhost:5432/govconnect"
    database_url_sync: str = "postgresql+psycopg2://govconnect:govconnect_dev_pass@localhost:5432/govconnect"
    redis_url: str = "redis://localhost:6379/0"

    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin123"
    s3_bucket_raw_docs: str = "govconnect-raw-docs"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
