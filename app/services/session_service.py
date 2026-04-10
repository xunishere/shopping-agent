"""Session state service for multi-turn shopping conversations.

The first iteration stores normalized session state in Redis when
available and falls back to an in-memory dictionary for local
development. This keeps the agent workflow usable even before the full
infrastructure is configured.
"""

from __future__ import annotations

from typing import Dict, Optional

from app.core import RedisCache, Settings, get_cache, get_settings
from app.schemas import DialogueTurn, SessionState, ShoppingRequirements


class SessionService:
    """Service for reading and updating multi-turn shopping session state.

    Args:
        cache: Redis cache service used for persistence.
        settings: Runtime application settings.

    Returns:
        A reusable session state service.
    """

    def __init__(
        self,
        cache: Optional[RedisCache] = None,
        settings: Optional[Settings] = None,
    ) -> None:
        self.cache = cache or get_cache()
        self.settings = settings or get_settings()
        self._memory_store: Dict[str, SessionState] = {}

    def _build_cache_key(self, session_id: str) -> str:
        """Build the cache key used for one session.

        Args:
            session_id: Unique session identifier.

        Returns:
            A stable Redis key for the session state.
        """

        return f"shopping-session:{session_id}"

    async def get_session(self, session_id: str) -> SessionState:
        """Fetch an existing session state or create a new default one.

        Args:
            session_id: Unique session identifier.

        Returns:
            A session state object ready for downstream mutation.
        """

        if session_id in self._memory_store:
            return self._memory_store[session_id]

        payload = await self.cache.get_json(self._build_cache_key(session_id))
        if payload:
            session = SessionState.model_validate(payload)
            self._memory_store[session_id] = session
            return session

        session = SessionState(session_id=session_id)
        self._memory_store[session_id] = session
        return session

    async def save_session(self, session: SessionState) -> SessionState:
        """Persist the latest session state.

        Args:
            session: Session state to persist.

        Returns:
            The saved session state.
        """

        self._memory_store[session.session_id] = session
        await self.cache.set_json(
            key=self._build_cache_key(session.session_id),
            value=session.model_dump(mode="json"),
            ttl_seconds=self.settings.session_ttl_seconds,
        )
        return session

    async def append_turn(self, session_id: str, role: str, content: str) -> SessionState:
        """Append one dialogue turn to the session history.

        Args:
            session_id: Unique session identifier.
            role: Speaker role, such as user or assistant.
            content: Turn content.

        Returns:
            The updated session state.
        """

        session = await self.get_session(session_id)
        session.conversation_history.append(DialogueTurn(role=role, content=content))
        return await self.save_session(session)

    async def update_requirements(
        self,
        session_id: str,
        requirements: ShoppingRequirements,
    ) -> SessionState:
        """Replace the normalized shopping requirements for a session.

        Args:
            session_id: Unique session identifier.
            requirements: Latest normalized shopping requirements.

        Returns:
            The updated session state.
        """

        session = await self.get_session(session_id)
        session.requirements = requirements
        return await self.save_session(session)

    async def set_unresolved_dimensions(
        self,
        session_id: str,
        dimensions: list[str],
    ) -> SessionState:
        """Update the requirement dimensions that still need follow-up.

        Args:
            session_id: Unique session identifier.
            dimensions: Ordered list of unresolved requirement dimensions.

        Returns:
            The updated session state.
        """

        session = await self.get_session(session_id)
        session.unresolved_dimensions = dimensions
        return await self.save_session(session)

    async def set_last_agent_action(
        self,
        session_id: str,
        action: str,
    ) -> SessionState:
        """Record the last high-level agent action for the session.

        Args:
            session_id: Unique session identifier.
            action: A short action label for traceability.

        Returns:
            The updated session state.
        """

        session = await self.get_session(session_id)
        session.last_agent_action = action
        return await self.save_session(session)

    async def update_agent_state(
        self,
        session_id: str,
        *,
        last_intent: Optional[str] = None,
        last_decision_reason: Optional[str] = None,
        last_agent_action: Optional[str] = None,
        last_tool_result_summary: Optional[str] = None,
        last_retrieved_knowledge: Optional[list[str]] = None,
        last_recommended_product_ids: Optional[list[str]] = None,
    ) -> SessionState:
        """Update the latest agent-side metadata for one session.

        Args:
            session_id: Unique session identifier.
            last_intent: Last interpreted user intent.
            last_decision_reason: Explanation for the latest routing decision.
            last_agent_action: Last high-level action taken by the agent.
            last_tool_result_summary: Summary of the most recent tool output.
            last_retrieved_knowledge: Retrieved knowledge snippets or titles.
            last_recommended_product_ids: Recommended product identifiers.

        Returns:
            The updated session state.
        """

        session = await self.get_session(session_id)

        if last_intent is not None:
            session.last_intent = last_intent
        if last_decision_reason is not None:
            session.last_decision_reason = last_decision_reason
        if last_agent_action is not None:
            session.last_agent_action = last_agent_action
        if last_tool_result_summary is not None:
            session.last_tool_result_summary = last_tool_result_summary
        if last_retrieved_knowledge is not None:
            session.last_retrieved_knowledge = last_retrieved_knowledge
        if last_recommended_product_ids is not None:
            session.last_recommended_product_ids = last_recommended_product_ids

        return await self.save_session(session)

    async def reset_for_new_product_type(
        self,
        session_id: str,
        *,
        product_type: str,
    ) -> SessionState:
        """Reset requirement and tool state when the user switches product category."""

        session = await self.get_session(session_id)
        session.requirements = ShoppingRequirements(product_type=product_type)
        session.unresolved_dimensions = []
        session.last_intent = None
        session.last_decision_reason = None
        session.last_agent_action = None
        session.last_tool_result_summary = None
        session.last_retrieved_knowledge = []
        session.last_recommended_product_ids = []
        return await self.save_session(session)
