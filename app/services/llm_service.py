"""LLM service wrapper for the shopping-agent backend.

The first iteration targets DeepSeek through an OpenAI-compatible API.
This service centralizes model construction and common invocation
patterns so that Agent modules do not talk to provider SDKs directly.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Type, TypeVar
import json

from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from app.core import Settings, get_settings
from app.rag import RetrievedKnowledge
from app.schemas import (
    AgentDecision,
    ClarificationResponse,
    FinalAnswerResponse,
    KnowledgeEvidence,
    PreferenceGuidanceResponse,
    ProductSearchResult,
    SearchQueryPlan,
    SessionState,
)


SchemaModelT = TypeVar("SchemaModelT", bound=BaseModel)


class LLMService:
    """Unified LLM access layer for text and structured generation.

    Args:
        settings: Runtime application settings. When omitted, the shared
            application settings instance is used.

    Returns:
        A reusable service capable of invoking the configured chat model.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.client: Optional[ChatOpenAI] = None

    def _ensure_configured(self) -> None:
        """Fail fast when the current process has no usable API key."""

        if not self.settings.llm_api_key:
            raise RuntimeError(
                "LLM_API_KEY is not configured. Please add it to the project .env file."
            )

    def _get_client(self) -> ChatOpenAI:
        """Build the provider client lazily so app startup does not require a key."""

        self._ensure_configured()
        if self.client is None:
            self.client = ChatOpenAI(
                openai_api_key=self.settings.llm_api_key,
                base_url=self.settings.llm_base_url,
                model=self.settings.llm_model,
                temperature=self.settings.llm_temperature,
                max_tokens=self.settings.llm_max_tokens,
            )
        return self.client

    async def generate_text(self, system_prompt: str, user_prompt: str) -> str:
        """Generate a plain text completion from the configured model.

        Args:
            system_prompt: System-level behavior instruction.
            user_prompt: End-user or task-specific prompt content.

        Returns:
            The generated text content. Empty string is returned when the
            provider response contains no textual content.

        Exceptions:
            Provider or network exceptions are allowed to propagate so API
            handlers can convert them into structured error events.
        """

        response = await self._get_client().ainvoke(
            [
                ("system", system_prompt),
                ("user", user_prompt),
            ]
        )
        return response.content if isinstance(response.content, str) else ""

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema_model: type[BaseModel],
    ) -> Dict[str, Any]:
        """Generate structured JSON and validate it with a Pydantic schema.

        Args:
            system_prompt: System-level behavior instruction.
            user_prompt: End-user or task-specific prompt content.
            schema_model: Pydantic model used to validate the JSON payload.

        Returns:
            A validated dictionary converted from the target schema.

        Exceptions:
            Raises provider errors, JSON decoding errors, and schema
            validation errors so callers can decide whether to retry or
            fall back to plain text behavior.
        """

        format_instruction = (
            "Return a JSON object only. Do not include markdown fences or "
            "additional explanation."
        )
        raw_content = await self.generate_text(
            system_prompt=system_prompt,
            user_prompt=f"{user_prompt}\n\n{format_instruction}",
        )

        normalized_content = self._normalize_json_text(raw_content)
        parsed = json.loads(normalized_content)
        validated = schema_model.model_validate(parsed)
        return validated.model_dump()

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema_model: Type[SchemaModelT],
    ) -> SchemaModelT:
        """Generate and validate structured output as a Pydantic model."""

        payload = await self.generate_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema_model=schema_model,
        )
        return schema_model.model_validate(payload)

    async def understand_message(
        self,
        *,
        user_message: str,
        session: SessionState,
    ) -> AgentDecision:
        """Use the configured model to understand intent and next action."""

        system_prompt = (
            "You are the orchestration brain for a shopping assistant. "
            "Read the conversation state and output only valid JSON. "
            "Decide the user's current intent, merge any new shopping "
            "requirements, list missing dimensions, and choose exactly one "
            "next_action from clarify, knowledge_search, or product_search. "
            "Use knowledge_search for explanation/comparison/policy questions. "
            "Use product_search only when there is enough information to begin "
            "recommendations. Use clarify if key purchase constraints are still missing."
        )
        user_prompt = json.dumps(
            {
                "latest_user_message": user_message,
                "existing_requirements": session.requirements.model_dump(mode="json"),
                "unresolved_dimensions": session.unresolved_dimensions,
                "recent_history": self._serialize_history(session.conversation_history),
                "last_intent": session.last_intent,
                "last_agent_action": session.last_agent_action,
                "last_tool_result_summary": session.last_tool_result_summary,
            },
            ensure_ascii=False,
            indent=2,
        )
        return await self.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema_model=AgentDecision,
        )

    async def generate_clarification(
        self,
        *,
        user_message: str,
        session: SessionState,
        decision: AgentDecision,
    ) -> ClarificationResponse:
        """Generate natural clarification text and questions."""

        system_prompt = (
            "You are a helpful shopping guide. Output only valid JSON that "
            "matches the required schema exactly. "
            "The top-level object must contain exactly two keys: "
            "\"intro_text\" and \"questions\". "
            "\"intro_text\" must be a short string. "
            "\"questions\" must be an array of 1 to 3 objects. "
            "Each question object must contain exactly these keys: "
            "\"dimension\", \"question\", \"required\", and \"options\". "
            "\"dimension\" must be a string. "
            "\"question\" must be a concise Chinese follow-up question. "
            "\"required\" must be a boolean. "
            "\"options\" must be an array of objects, and each option object "
            "must contain exactly \"label\" and \"value\" string fields. "
            "Do not use any alternative field names such as \"intro\". "
            "Do not return questions as plain strings. "
            "Do not add markdown, comments, explanations, or extra keys. "
            "Prioritize missing_dimensions. Questions should be specific, "
            "non-redundant, and easy to answer."
        )
        user_prompt = json.dumps(
            {
                "latest_user_message": user_message,
                "requirements": decision.requirements.model_dump(mode="json"),
                "missing_dimensions": decision.missing_dimensions,
                "recent_history": self._serialize_history(session.conversation_history),
            },
            ensure_ascii=False,
            indent=2,
        )
        return await self.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema_model=ClarificationResponse,
        )

    async def generate_final_answer(
        self,
        *,
        user_message: str,
        session: SessionState,
        decision: AgentDecision,
        knowledge_results: Optional[List[RetrievedKnowledge]] = None,
        product_result: Optional[ProductSearchResult] = None,
    ) -> FinalAnswerResponse:
        """Generate the final response from retrieved knowledge or products."""

        system_prompt = (
            "You are a practical shopping assistant. Output only valid JSON. "
            "Ground your answer in the provided retrieval or product results. "
            "Do not invent products, specs, or policies that are not present "
            "in the context."
        )
        payload: Dict[str, Any] = {
            "latest_user_message": user_message,
            "requirements": decision.requirements.model_dump(mode="json"),
            "intent": decision.intent,
            "recent_history": self._serialize_history(session.conversation_history),
        }
        if knowledge_results is not None:
            payload["knowledge_results"] = [
                {
                    "title": item.title,
                    "source": item.source,
                    "snippet": item.snippet,
                    "score": item.score,
                }
                for item in knowledge_results
            ]
        if product_result is not None:
            payload["product_result"] = product_result.model_dump(mode="json")

        return await self.generate_structured(
            system_prompt=system_prompt,
            user_prompt=json.dumps(payload, ensure_ascii=False, indent=2),
            schema_model=FinalAnswerResponse,
        )

    async def generate_search_queries(
        self,
        *,
        user_message: str,
        session: SessionState,
        product_type: Optional[str],
        missing_dimensions: List[str],
    ) -> SearchQueryPlan:
        """Generate web and knowledge retrieval queries for preference discovery."""

        system_prompt = (
            "You generate search queries for shopping knowledge retrieval. "
            "Output only valid JSON. "
            "Return keys: product_type, queries, search_goal. "
            "\"queries\" must contain 2 to 4 Chinese search queries focused on "
            "helping clarify user preferences before product recommendation."
        )
        user_prompt = json.dumps(
            {
                "latest_user_message": user_message,
                "product_type": product_type,
                "missing_dimensions": missing_dimensions,
                "recent_history": self._serialize_history(session.conversation_history),
            },
            ensure_ascii=False,
            indent=2,
        )
        return await self.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema_model=SearchQueryPlan,
        )

    async def generate_preference_guidance(
        self,
        *,
        user_message: str,
        session: SessionState,
        decision: AgentDecision,
        evidence: List[KnowledgeEvidence],
    ) -> PreferenceGuidanceResponse:
        """Generate preference guidance grounded in retrieved category knowledge."""

        system_prompt = (
            "You are a shopping preference discovery assistant. "
            "Output only valid JSON. "
            "Return exactly these keys: intro_text, knowledge_summary, questions. "
            "\"knowledge_summary\" should briefly explain what matters for this "
            "product category based on the evidence. "
            "The summary must be objective, neutral, and rewritten in your own words. "
            "Do not copy author voice from source material. "
            "Do not use first-person narration such as 我、我觉得、我用过、我的体验. "
            "Do not mention source authors, personal stories, or blog-style anecdotes. "
            "Focus only on practical shopping guidance and user preference dimensions. "
            "\"questions\" must contain 1 to 3 structured question objects with "
            "dimension, question, required, options."
        )
        user_prompt = json.dumps(
            {
                "latest_user_message": user_message,
                "requirements": decision.requirements.model_dump(mode="json"),
                "missing_dimensions": decision.missing_dimensions,
                "evidence": [item.model_dump(mode="json") for item in evidence[:6]],
                "recent_history": self._serialize_history(session.conversation_history),
            },
            ensure_ascii=False,
            indent=2,
        )
        return await self.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema_model=PreferenceGuidanceResponse,
        )

    def _serialize_history(self, history: List[Any], limit: int = 8) -> List[Dict[str, str]]:
        """Serialize recent dialogue turns into a compact prompt-friendly form."""

        serialized: List[Dict[str, str]] = []
        for turn in history[-limit:]:
            role = getattr(turn, "role", None)
            content = getattr(turn, "content", None)
            if role and content:
                serialized.append({"role": role, "content": content})
        return serialized

    def _normalize_json_text(self, raw_content: str) -> str:
        """Strip common markdown wrappers before JSON decoding."""

        normalized = raw_content.strip()
        if normalized.startswith("```"):
            lines = normalized.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            normalized = "\n".join(lines).strip()
        return normalized
