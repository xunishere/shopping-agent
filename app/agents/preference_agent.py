"""Preference discovery stage driven by knowledge retrieval plus LLM."""

from __future__ import annotations

from typing import Optional

from app.agents.requirement_collector import RequirementCollector
from app.schemas import (
    AgentDecision,
    AgentQuestionOption,
    PreferenceGuidanceResponse,
    SessionState,
)
from app.services.knowledge_retrieval_service import KnowledgeRetrievalService
from app.services.llm_service import LLMService


class PreferenceAgent:
    """Guide the user to clarify preferences before product recommendation."""

    def __init__(
        self,
        llm_service: Optional[LLMService] = None,
        retrieval_service: Optional[KnowledgeRetrievalService] = None,
        requirement_collector: Optional[RequirementCollector] = None,
    ) -> None:
        self.llm_service = llm_service or LLMService()
        self.retrieval_service = retrieval_service or KnowledgeRetrievalService()
        self.requirement_collector = requirement_collector or RequirementCollector()

    async def build_guidance(
        self,
        *,
        session: SessionState,
        user_message: str,
        decision: AgentDecision,
    ) -> PreferenceGuidanceResponse:
        """Build preference guidance from knowledge evidence and LLM."""

        try:
            search_plan = await self.llm_service.generate_search_queries(
                user_message=user_message,
                session=session,
                product_type=decision.requirements.product_type,
                missing_dimensions=decision.missing_dimensions,
            )
        except Exception:
            search_plan = None

        evidence = []
        queries = search_plan.queries[:3] if search_plan and search_plan.queries else []
        if not queries and decision.requirements.product_type:
            queries = [
                f"{decision.requirements.product_type} 选购要点",
                f"{decision.requirements.product_type} 推荐怎么选",
            ]

        for query in queries:
            try:
                evidence.extend(
                    await self.retrieval_service.retrieve(
                        query,
                        local_limit=2,
                        web_limit=2,
                    )
                )
            except Exception:
                continue

        try:
            return await self.llm_service.generate_preference_guidance(
                user_message=user_message,
                session=session,
                decision=decision,
                evidence=evidence,
            )
        except Exception:
            try:
                fallback = await self.llm_service.generate_clarification(
                    user_message=user_message,
                    session=session,
                    decision=decision,
                )
            except Exception:
                fallback = self._build_rule_based_fallback(decision)
            return PreferenceGuidanceResponse(
                intro_text=fallback.intro_text,
                knowledge_summary=self._build_knowledge_summary(
                    product_type=decision.requirements.product_type or "该类商品",
                    evidence=evidence,
                ),
                questions=fallback.questions,
            )

    def _build_knowledge_summary(self, *, product_type: str, evidence: list) -> str:
        """Build a stable summary when LLM grounding does not succeed."""

        return (
            f"在选择{product_type}时，通常需要先确认预算、使用场景、便携性、"
            "性能侧重点以及品牌偏好，我先帮你把这些关键点问清楚。"
        )

    def _build_rule_based_fallback(self, decision: AgentDecision):
        """Create a structured fallback when both LLM steps fail."""

        fallback_questions = self.requirement_collector.generate_follow_up_questions(
            decision.requirements,
            max_questions=3,
        )
        return PreferenceGuidanceResponse(
            intro_text=f"为了帮您推荐合适的{decision.requirements.product_type or '商品'}，请回答几个问题。",
            knowledge_summary=self._build_knowledge_summary(
                product_type=decision.requirements.product_type or "该类商品",
                evidence=[],
            ),
            questions=[
                {
                    "dimension": question.dimension,
                    "question": question.question,
                    "required": question.priority == "high",
                    "options": [
                        AgentQuestionOption(label="继续", value="继续确认")
                    ],
                }
                for question in fallback_questions
            ],
        )
