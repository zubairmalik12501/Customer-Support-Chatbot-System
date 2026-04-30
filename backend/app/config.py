from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "AI Returns Support Platform"
    app_env: str = "development"
    api_prefix: str = "/api"
    debug: bool = True
    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1-mini"
    database_url: str = Field(
        default=f"sqlite:///{(BASE_DIR / 'backend' / 'data' / 'support.db').as_posix()}"
    )
    graph_checkpointer_path: str = str(BASE_DIR / "backend" / "data" / "langgraph_checkpoints.db")
    default_currency: str = "USD"
    allowed_return_window_days: int = 30
    conditional_return_window_days: int = 14
    pickup_time_windows: list[str] = ["09:00-12:00", "12:00-15:00", "15:00-18:00"]
    cors_origins: list[str] = ["*"]

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
