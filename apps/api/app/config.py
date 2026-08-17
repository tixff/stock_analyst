from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Prefer Postgres in docker-compose; SQLite works offline for M1 fixture demos.
    database_url: str = "sqlite+aiosqlite:///./data/stock_analyst.db"
    database_url_sync: str = "sqlite:///./data/stock_analyst.db"
    redis_url: str = "redis://localhost:6379/0"
    engine_version: str = "0.11.0"
    use_fixture_data: bool = False
    allow_fixture_fallback: bool = False
    inline_analysis_fallback: bool = True
    # U2: when true, missing/insufficient market context blocks advisor_ready
    require_market_context_for_advisor: bool = False
    # U3: when true, unevaluated policy state on sensitive industries blocks advisor_ready
    require_policy_state_for_advisor: bool = False
    # Comma-separated provider ids; unknown names skipped. tushare skipped if no token.
    financial_provider_chain: str = "akshare_sina,akshare_em,tushare"
    market_provider_chain: str = "akshare_em,akshare_hist,tushare"
    tushare_token: str = ""
    sec_user_agent: str = "StockAnalyst/0.11 (local; research@example.com)"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    # Browser origins allowed to call the API. Comma-separated.
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    object_store: str = "local"  # local | minio
    object_store_local_root: str = "./data/objects"
    s3_endpoint: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_bucket: str = "stock-analyst"
    s3_region: str = "us-east-1"


@lru_cache
def get_settings() -> Settings:
    return Settings()
