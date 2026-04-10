"""Main shopping agent orchestration module.

This module coordinates the current minimal shopping workflow:
1. Read session state
2. Append the latest user message
3. Extract or update shopping requirements
4. Decide whether more clarification is needed
5. If requirements are sufficient, search products
6. Return structured event payloads for the API streaming layer
"""

from __future__ import annotations

from typing import List, Optional
import uuid

from app.agents.intent_router import IntentRouter, IntentType
from app.agents.preference_agent import PreferenceAgent
from app.agents.requirement_collector import RequirementCollector
from app.core.event_protocol import (
    CompleteEventPayload,
    ProductCard,
    ProductListEventPayload,
    QuestionEventPayload,
    QuestionOption,
    StartEventPayload,
    StructuredEventPayload,
    TextEventPayload,
    ToolStatusEventPayload,
)
from app.schemas import (
    AgentDecision,
    ClarificationResponse,
    FinalAnswerResponse,
    PreferenceGuidanceResponse,
    SessionState,
)
from app.services import LLMService, SessionService
from app.tools import KnowledgeSearchTool, ProductSearchTool


class ShoppingAgent:
    """Orchestrate one round of the shopping guide workflow.

    Args:
        session_service: Service responsible for multi-turn session state.
        requirement_collector: Requirement extraction and follow-up helper.
        product_search_tool: Tool used to retrieve product candidates.

    Returns:
        A reusable shopping agent instance.
    """

    def __init__(
        self,
        session_service: Optional[SessionService] = None,
        llm_service: Optional[LLMService] = None,
        preference_agent: Optional[PreferenceAgent] = None,
        intent_router: Optional[IntentRouter] = None,
        requirement_collector: Optional[RequirementCollector] = None,
        product_search_tool: Optional[ProductSearchTool] = None,
        knowledge_search_tool: Optional[KnowledgeSearchTool] = None,
    ) -> None:
        self.session_service = session_service or SessionService()
        self.llm_service = llm_service or LLMService()
        self.preference_agent = preference_agent or PreferenceAgent()
        self.intent_router = intent_router or IntentRouter()
        self.requirement_collector = requirement_collector or RequirementCollector()
        self.product_search_tool = product_search_tool or ProductSearchTool()
        self.knowledge_search_tool = knowledge_search_tool or KnowledgeSearchTool()

    async def handle_message(
        self,
        session_id: str,
        user_message: str,
    ) -> List[StructuredEventPayload]:
        """Process one user message and return structured event payloads.

        Args:
            session_id: Conversation session identifier.
            user_message: Latest user message content.

        Returns:
            Ordered structured event payloads for the SSE API layer.
        """

        session = await self.session_service.get_session(session_id)
        previous_product_type = session.requirements.product_type
        await self.session_service.append_turn(session_id, "user", user_message)
        session = await self.session_service.get_session(session_id)

        extracted_from_message = self.requirement_collector.update_requirements(
            session=SessionState(session_id=session_id),
            user_message=user_message,
        )
        category_switched = bool(
            previous_product_type
            and extracted_from_message.product_type
            and extracted_from_message.product_type != previous_product_type
        )
        if category_switched:
            session = await self.session_service.reset_for_new_product_type(
                session_id,
                product_type=extracted_from_message.product_type or previous_product_type,
            )

        llm_error: Optional[str] = None
        try:
            decision = await self.llm_service.understand_message(
                user_message=user_message,
                session=session,
            )
            llm_used = True
        except Exception as exc:  # noqa: BLE001
            decision = self._build_fallback_decision(
                session=session,
                user_message=user_message,
            )
            llm_used = False
            llm_error = str(exc)

        decision = self._augment_decision_with_rules(
            decision=decision,
            session=session,
            user_message=user_message,
        )
        if category_switched:
            decision = AgentDecision(
                intent=decision.intent,
                next_action="clarify",
                reason=(
                    f"Detected product type switch from {previous_product_type} "
                    f"to {decision.requirements.product_type}; reset prior preferences."
                ),
                requirements=decision.requirements,
                missing_dimensions=self.requirement_collector.get_unresolved_dimensions(
                    decision.requirements
                ),
                response_plan=decision.response_plan,
            )

        session = await self.session_service.update_requirements(
            session_id=session_id,
            requirements=decision.requirements,
        )
        session = await self.session_service.set_unresolved_dimensions(
            session_id=session_id,
            dimensions=decision.missing_dimensions,
        )
        session = await self.session_service.update_agent_state(
            session_id=session_id,
            last_intent=decision.intent,
            last_decision_reason=decision.reason,
        )

        events: List[StructuredEventPayload] = [
            StartEventPayload(
                session_id=session_id,
                message_id=str(uuid.uuid4()),
                metadata={
                    "intent": decision.intent,
                    "next_action": decision.next_action,
                    "decision_reason": decision.reason,
                    "llm_used": llm_used,
                    **({"llm_error": llm_error} if llm_error else {}),
                },
            )
        ]

        if decision.next_action == "knowledge_search":
            session = await self.session_service.update_agent_state(
                session_id=session_id,
                last_agent_action="knowledge_search",
            )
            events.append(
                ToolStatusEventPayload(
                    tool_name="knowledge_search",
                    status="running",
                    message="正在检索本地知识库内容。",
                )
            )
            knowledge_results = await self.knowledge_search_tool.run(user_message, limit=3)
            session = await self.session_service.update_agent_state(
                session_id=session_id,
                last_tool_result_summary=f"knowledge_results:{len(knowledge_results)}",
                last_retrieved_knowledge=[
                    f"{item.title}: {item.snippet}" for item in knowledge_results
                ],
            )
            if knowledge_results:
                try:
                    final_answer = await self.llm_service.generate_final_answer(
                        user_message=user_message,
                        session=session,
                        decision=decision,
                        knowledge_results=knowledge_results,
                    )
                    assistant_text = self._compose_final_text(final_answer)
                except Exception:
                    answer_lines = [
                        "我找到了几条可能相关的知识说明：",
                    ]
                    for index, item in enumerate(knowledge_results, start=1):
                        answer_lines.append(
                            f"{index}. {item.title}：{item.snippet}"
                        )
                    assistant_text = "\n".join(answer_lines)
                events.append(
                    TextEventPayload(
                        content=assistant_text,
                    )
                )
                await self.session_service.append_turn(session_id, "assistant", assistant_text)
            else:
                fallback_text = (
                    "我暂时没有在本地知识文档中检索到足够相关的内容，"
                    "后续可以补充更多 Markdown 知识材料。"
                )
                events.append(
                    TextEventPayload(
                        content=fallback_text,
                    )
                )
                await self.session_service.append_turn(session_id, "assistant", fallback_text)
            events.append(
                ToolStatusEventPayload(
                    tool_name="knowledge_search",
                    status="success",
                    message="知识检索已完成。",
                )
            )
            events.append(CompleteEventPayload())
            return events

        if decision.next_action == "clarify":
            session = await self.session_service.update_agent_state(
                session_id=session_id,
                last_agent_action="clarify_requirements",
            )

            clarification = await self._generate_clarification_payload(
                session=session,
                user_message=user_message,
                decision=decision,
            )
            if clarification.intro_text:
                events.append(
                    TextEventPayload(
                        content=clarification.intro_text,
                    )
                )
            if isinstance(clarification, PreferenceGuidanceResponse):
                events.append(
                    TextEventPayload(
                        content=clarification.knowledge_summary,
                    )
                )
            for question in clarification.questions[:3]:
                options = [
                    QuestionOption(label=option.label, value=option.value)
                    for option in question.options
                ] or self._build_question_options(question.dimension)
                events.append(
                    QuestionEventPayload(
                        question=question.question,
                        dimension=question.dimension,
                        required=question.required,
                        options=options,
                    )
                )

            assistant_lines = [clarification.intro_text] if clarification.intro_text else []
            if isinstance(clarification, PreferenceGuidanceResponse):
                assistant_lines.append(clarification.knowledge_summary)
            assistant_lines.extend(question.question for question in clarification.questions[:3])
            if assistant_lines:
                await self.session_service.append_turn(
                    session_id,
                    "assistant",
                    "\n".join(assistant_lines),
                )
            events.append(CompleteEventPayload())
            return events

        session = await self.session_service.update_agent_state(
            session_id=session_id,
            last_agent_action="search_products",
        )

        product_type = decision.requirements.product_type or "商品"
        events.append(
            ToolStatusEventPayload(
                tool_name="product_search",
                status="running",
                message=f"正在根据已确认需求检索{product_type}候选商品。",
            )
        )

        search_result = await self.product_search_tool.run(
            query=product_type,
            requirements=decision.requirements.model_dump(mode="json"),
            limit=5,
        )
        session = await self.session_service.update_agent_state(
            session_id=session_id,
            last_tool_result_summary=search_result.summary,
            last_recommended_product_ids=[
                item.product_id for item in search_result.products
            ],
        )

        final_answer: Optional[FinalAnswerResponse] = None
        if search_result.products:
            try:
                final_answer = await self.llm_service.generate_final_answer(
                    user_message=user_message,
                    session=session,
                    decision=decision,
                    product_result=search_result,
                )
            except Exception:
                final_answer = None

        reason_by_product_id = {
            item.product_id: item
            for item in (final_answer.product_reasons if final_answer else [])
            if item.product_id
        }
        reason_by_title = {
            item.title: item
            for item in (final_answer.product_reasons if final_answer else [])
        }

        product_cards = [
            ProductCard(
                title=item.title,
                platform=item.platform,
                price=item.price,
                product_url=str(item.product_url),
                image_url=str(item.image_url) if item.image_url else None,
                reason=(
                    reason_by_product_id.get(item.product_id)
                    or reason_by_title.get(item.title)
                ).reason
                if (
                    reason_by_product_id.get(item.product_id)
                    or reason_by_title.get(item.title)
                )
                else item.reason or "该商品与当前需求有较高匹配度。",
                matched_requirements=[
                    f"{match.dimension}:{match.value}"
                    for match in item.matched_requirements
                ],
            )
            for item in search_result.products
        ]

        if product_cards:
            assistant_text = (
                self._compose_final_text(final_answer)
                if final_answer
                else "我已经根据你当前的高优先级和低优先级需求筛选出一批候选商品。"
            )
            events.append(
                TextEventPayload(
                    content=assistant_text,
                )
            )
            events.append(
                ProductListEventPayload(
                    summary=final_answer.summary if final_answer else search_result.summary,
                    products=product_cards,
                )
            )
            await self.session_service.append_turn(session_id, "assistant", assistant_text)
        else:
            no_result_text = (
                self._compose_final_text(final_answer)
                if final_answer
                else "当前候选结果较少，我建议你补充预算、使用场景或品牌偏好后我再重新筛选。"
            )
            events.append(
                TextEventPayload(
                    content=no_result_text,
                )
            )
            await self.session_service.append_turn(session_id, "assistant", no_result_text)

        events.append(
            ToolStatusEventPayload(
                tool_name="product_search",
                status="success",
                message="商品检索已完成。",
            )
        )
        events.append(CompleteEventPayload())
        return events

    def _build_fallback_decision(
        self,
        session: SessionState,
        user_message: str,
    ) -> AgentDecision:
        """Fallback to deterministic logic when the LLM is unavailable."""

        intent_decision = self.intent_router.route(user_message)
        updated_requirements = self.requirement_collector.update_requirements(
            session=session,
            user_message=user_message,
        )
        unresolved_dimensions = self.requirement_collector.get_unresolved_dimensions(
            updated_requirements
        )

        if intent_decision.intent == IntentType.KNOWLEDGE:
            next_action = "knowledge_search"
        elif not updated_requirements.product_type or not updated_requirements.usage_scenario:
            next_action = "clarify"
        elif updated_requirements.budget is None:
            next_action = "clarify"
        else:
            next_action = "product_search"

        return AgentDecision(
            intent=intent_decision.intent.value,
            next_action=next_action,
            reason=f"fallback:{intent_decision.reason}",
            requirements=updated_requirements,
            missing_dimensions=unresolved_dimensions,
            response_plan="Fallback rule-based decision.",
        )

    def _augment_decision_with_rules(
        self,
        *,
        decision: AgentDecision,
        session: SessionState,
        user_message: str,
    ) -> AgentDecision:
        """Use deterministic extraction to fill missing hard fields after LLM understanding."""

        extracted = self.requirement_collector.update_requirements(
            session=session,
            user_message=user_message,
        )
        merged = decision.requirements.model_copy(deep=True)

        if not merged.product_type and extracted.product_type:
            merged.product_type = extracted.product_type
        if merged.budget is None and extracted.budget is not None:
            merged.budget = extracted.budget
        if not merged.usage_scenario and extracted.usage_scenario:
            merged.usage_scenario = extracted.usage_scenario
        if not merged.brand_preference and extracted.brand_preference:
            merged.brand_preference = extracted.brand_preference
        if not merged.performance_need and extracted.performance_need:
            merged.performance_need = extracted.performance_need
        if not merged.appearance_size and extracted.appearance_size:
            merged.appearance_size = extracted.appearance_size

        for item in extracted.must_have:
            if item not in merged.must_have:
                merged.must_have.append(item)
        for item in extracted.nice_to_have:
            if item not in merged.nice_to_have:
                merged.nice_to_have.append(item)

        merged.requirement_priority = {
            **extracted.requirement_priority,
            **merged.requirement_priority,
        }

        missing_dimensions = self.requirement_collector.get_unresolved_dimensions(merged)
        next_action = decision.next_action
        if decision.intent == "knowledge":
            next_action = "knowledge_search"
        elif merged.product_type and merged.usage_scenario and merged.budget:
            next_action = "product_search"
        elif merged.product_type:
            next_action = "clarify"

        reason = decision.reason
        if reason == "No reason provided.":
            reason = "LLM decision augmented with deterministic requirement extraction."

        return AgentDecision(
            intent=decision.intent,
            next_action=next_action,
            reason=reason,
            requirements=merged,
            missing_dimensions=missing_dimensions,
            response_plan=decision.response_plan,
        )

    async def _generate_clarification_payload(
        self,
        *,
        session: SessionState,
        user_message: str,
        decision: AgentDecision,
    ) -> ClarificationResponse | PreferenceGuidanceResponse:
        """Generate clarification questions, using rule-based fallback when needed."""

        if decision.requirements.product_type:
            try:
                return await self.preference_agent.build_guidance(
                    session=session,
                    user_message=user_message,
                    decision=decision,
                )
            except Exception:
                pass

        try:
            return await self.llm_service.generate_clarification(
                user_message=user_message,
                session=session,
                decision=decision,
            )
        except Exception:
            fallback_questions = self.requirement_collector.generate_follow_up_questions(
                decision.requirements,
                max_questions=3,
            )
            return ClarificationResponse(
                intro_text="我先根据你刚才的描述整理一下需求，再补问几个最关键的问题。",
                questions=[
                    {
                        "dimension": question.dimension,
                        "question": question.question,
                        "required": question.priority == "high",
                        "options": [
                            {
                                "label": option.label,
                                "value": option.value,
                            }
                            for option in self._build_question_options(question.dimension)
                        ],
                    }
                    for question in fallback_questions
                ],
            )

    def _compose_final_text(self, final_answer: FinalAnswerResponse) -> str:
        """Merge structured answer sections into one frontend-friendly text block."""

        lines = [final_answer.answer_text or final_answer.summary]
        if final_answer.follow_up_suggestion:
            lines.append(final_answer.follow_up_suggestion)
        return "\n".join(line for line in lines if line)

    def _build_question_options(self, dimension: str) -> list[QuestionOption]:
        """Provide suggested quick-reply options for common dimensions.

        Args:
            dimension: Requirement dimension name.

        Returns:
            A list of suggested options. An empty list means free-form text
            is preferred for the current question.
        """

        if dimension == "usage_scenario":
            return [
                QuestionOption(label="办公学习", value="办公学习"),
                QuestionOption(label="游戏娱乐", value="游戏娱乐"),
                QuestionOption(label="出差便携", value="出差便携"),
            ]
        if dimension == "budget":
            return [
                QuestionOption(label="3000 以内", value="3000以内"),
                QuestionOption(label="3000-5000", value="3000-5000"),
                QuestionOption(label="5000 以上", value="5000以上"),
            ]
        if dimension == "performance_need":
            return [
                QuestionOption(label="高性能", value="高性能"),
                QuestionOption(label="续航优先", value="续航优先"),
                QuestionOption(label="性价比", value="性价比"),
            ]
        return []
