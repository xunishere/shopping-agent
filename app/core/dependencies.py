"""Dependency injection helpers for FastAPI routes.

This module provides a stable place to assemble shared services used by
API handlers. In the current phase it only exposes configuration and
cache dependencies, and it will be expanded incrementally as more
modules are added.
"""

from __future__ import annotations

from functools import lru_cache

from app.core import RedisCache, Settings, get_cache, get_settings
from app.agents.intent_router import IntentRouter
from app.agents.preference_agent import PreferenceAgent
from app.agents.requirement_collector import RequirementCollector
from app.agents.shopping_agent import ShoppingAgent
from app.rag import MarkdownLoader, MarkdownRetriever
from app.services.knowledge_retrieval_service import KnowledgeRetrievalService
from app.services.llm_service import LLMService
from app.services.product_search_service import ProductSearchService
from app.services.session_service import SessionService
from app.tools.knowledge_search import KnowledgeSearchTool
from app.tools.product_search import ProductSearchTool
from app.tools.web_search import WebSearchTool


@lru_cache(maxsize=1)
def get_app_settings() -> Settings:
    """Return the process-wide application settings instance.

    Returns:
        The cached `Settings` object loaded from environment variables.
    """

    return get_settings()


@lru_cache(maxsize=1)
def get_redis_cache() -> RedisCache:
    """Return the shared Redis cache service instance.

    Returns:
        A process-wide `RedisCache` instance.
    """

    return get_cache()


@lru_cache(maxsize=1)
def get_session_service() -> SessionService:
    """Return the shared session service assembly.

    Returns:
        A session service backed by cache and in-memory fallback storage.
    """

    return SessionService(cache=get_redis_cache(), settings=get_app_settings())


@lru_cache(maxsize=1)
def get_product_search_service() -> ProductSearchService:
    """Return the product search service instance.

    Returns:
        A product search service configured from application settings.
    """

    return ProductSearchService(settings=get_app_settings())


@lru_cache(maxsize=1)
def get_product_search_tool() -> ProductSearchTool:
    """Return the product search tool instance.

    Returns:
        A tool object wrapping the product search service.
    """

    return ProductSearchTool(service=get_product_search_service())


@lru_cache(maxsize=1)
def get_markdown_loader() -> MarkdownLoader:
    """Return the Markdown knowledge loader.

    Returns:
        A Markdown loader configured with application settings.
    """

    return MarkdownLoader(settings=get_app_settings())


@lru_cache(maxsize=1)
def get_markdown_retriever() -> MarkdownRetriever:
    """Return the Markdown retriever instance.

    Returns:
        A retriever backed by the local Markdown loader.
    """

    return MarkdownRetriever(
        loader=get_markdown_loader(),
        settings=get_app_settings(),
    )


@lru_cache(maxsize=1)
def get_knowledge_search_tool() -> KnowledgeSearchTool:
    """Return the knowledge search tool.

    Returns:
        A tool object wrapping the local Markdown retriever.
    """

    return KnowledgeSearchTool(retriever=get_markdown_retriever())


@lru_cache(maxsize=1)
def get_web_search_tool() -> WebSearchTool:
    """Return the web search tool."""

    return WebSearchTool()


@lru_cache(maxsize=1)
def get_knowledge_retrieval_service() -> KnowledgeRetrievalService:
    """Return the hybrid knowledge retrieval service."""

    return KnowledgeRetrievalService(
        local_tool=get_knowledge_search_tool(),
        web_tool=get_web_search_tool(),
    )


@lru_cache(maxsize=1)
def get_requirement_collector() -> RequirementCollector:
    """Return the requirement collector instance.

    Returns:
        A reusable requirement collector.
    """

    return RequirementCollector()


@lru_cache(maxsize=1)
def get_llm_service() -> LLMService:
    """Return the shared LLM service."""

    return LLMService(settings=get_app_settings())


@lru_cache(maxsize=1)
def get_preference_agent() -> PreferenceAgent:
    """Return the preference discovery agent."""

    return PreferenceAgent(
        llm_service=get_llm_service(),
        retrieval_service=get_knowledge_retrieval_service(),
        requirement_collector=get_requirement_collector(),
    )


@lru_cache(maxsize=1)
def get_intent_router() -> IntentRouter:
    """Return the intent router instance.

    Returns:
        A reusable rule-based intent router.
    """

    return IntentRouter()


@lru_cache(maxsize=1)
def get_shopping_agent() -> ShoppingAgent:
    """Assemble and return the shopping agent.

    Returns:
        A shopping agent wired with the current session service, product
        search tool, and requirement collector.
    """

    return ShoppingAgent(
        session_service=get_session_service(),
        llm_service=get_llm_service(),
        preference_agent=get_preference_agent(),
        intent_router=get_intent_router(),
        requirement_collector=get_requirement_collector(),
        product_search_tool=get_product_search_tool(),
        knowledge_search_tool=get_knowledge_search_tool(),
    )
