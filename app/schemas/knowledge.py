"""Knowledge retrieval and preference guidance schema models."""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field, HttpUrl

from app.schemas.agent_decision import AgentQuestion


class KnowledgeEvidence(BaseModel):
    """Normalized evidence item from local knowledge or web search."""

    source_type: Literal["local_markdown", "web_search"]
    title: str
    source: str
    snippet: str
    url: Optional[HttpUrl] = None
    score: float = 0.0
    retrieval_reason: Optional[str] = None


class WebSearchResult(BaseModel):
    """Structured web search result used before evidence normalization."""

    title: str
    url: HttpUrl
    snippet: str = ""
    domain: str = ""


class SearchQueryPlan(BaseModel):
    """Structured search query plan generated for one category or need."""

    product_type: Optional[str] = None
    queries: List[str] = Field(default_factory=list)
    search_goal: Optional[str] = None


class PreferenceGuidanceResponse(BaseModel):
    """Structured result for the preference discovery stage."""

    intro_text: str
    knowledge_summary: str
    questions: List[AgentQuestion] = Field(default_factory=list)
