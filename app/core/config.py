"""Application configuration module.

This module centralizes all runtime configuration required by the
shopping-agent backend. Downstream modules should depend on `Settings`
instead of reading environment variables directly, which keeps the code
testable and makes deployment configuration explicit.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings loaded from environment variables.

    Args:
        app_name: Human-readable application name.
        app_env: Current runtime environment such as development or prod.
        app_host: Host address used by the API server.
        app_port: Port exposed by the API server.
        api_prefix: Common prefix for public API routes.
        llm_provider: Current LLM provider identifier.
        llm_api_key: Provider API key.
        llm_base_url: Base URL for OpenAI-compatible provider endpoint.
        llm_model: Default chat model name.
        llm_temperature: Sampling temperature for generation.
        llm_max_tokens: Max tokens returned per completion.
        database_url: SQLAlchemy-compatible database URL.
        redis_url: Redis connection URL.
        knowledge_dir: Directory containing Markdown knowledge files.
        mock_products_file: JSON file containing mock product data.
        session_ttl_seconds: Session cache TTL in Redis.
        search_cache_ttl_seconds: Search result cache TTL in Redis.

    Returns:
        A validated settings object.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="shopping-agent")
    app_env: str = Field(default="development")
    app_host: str = Field(default="127.0.0.1")
    app_port: int = Field(default=8000)
    api_prefix: str = Field(default="/api")

    llm_provider: str = Field(default="deepseek")
    llm_api_key: str = Field(default="")
    llm_base_url: str = Field(default="https://api.deepseek.com")
    llm_model: str = Field(default="deepseek-chat")
    llm_temperature: float = Field(default=0.3)
    llm_max_tokens: int = Field(default=1500)

    database_url: str = Field(default="sqlite:///./data/app.db")
    redis_url: str = Field(default="redis://localhost:6379/0")

    knowledge_dir: Path = Field(default=Path("./app/data/knowledge"))
    mock_products_file: Path = Field(
        default=Path("./app/data/mock_products/products.json")
    )

    session_ttl_seconds: int = Field(default=1800)
    search_cache_ttl_seconds: int = Field(default=600)

    web_search_provider: str = Field(default="tavily")
    web_search_api_key: str = Field(default="")
    web_search_max_results: int = Field(default=5)
    web_search_depth: str = Field(default="advanced")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached settings instance for the current process.

    Returns:
        A singleton-like `Settings` instance reused across imports.

    Exceptions:
        Validation errors from Pydantic will propagate if environment
        variables contain incompatible values.
    """

    return Settings()
