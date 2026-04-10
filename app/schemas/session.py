"""Session and requirement state schema models.

These models represent the normalized multi-turn shopping state tracked
across one conversation. They will be shared by the session service,
requirement collector, and agent orchestration layer.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class BudgetRequirement(BaseModel):
    """Normalized budget requirement.

    Args:
        min: Optional lower bound of budget.
        max: Optional upper bound of budget.
        priority: Requirement priority level.

    Returns:
        A validated budget requirement object.
    """

    min: Optional[float] = Field(default=None, description="Minimum budget.")
    max: Optional[float] = Field(default=None, description="Maximum budget.")
    priority: str = Field(default="high", description="Priority level.")


class ShoppingRequirements(BaseModel):
    """Normalized shopping requirements extracted from dialogue.

    Args:
        product_type: Product category the user is interested in.
        budget: Normalized budget range.
        usage_scenario: Primary usage scenario.
        brand_preference: Preferred brand or brand constraint.
        performance_need: Performance-oriented requirement description.
        appearance_size: Appearance or size preference.
        must_have: Non-negotiable requirement list.
        nice_to_have: Optional preferred requirement list.
        requirement_priority: Priority map for requirement dimensions.

    Returns:
        A validated shopping requirement aggregate.
    """

    product_type: Optional[str] = None
    budget: Optional[BudgetRequirement] = None
    usage_scenario: Optional[str] = None
    brand_preference: Optional[str] = None
    performance_need: Optional[str] = None
    appearance_size: Optional[str] = None
    must_have: List[str] = Field(default_factory=list)
    nice_to_have: List[str] = Field(default_factory=list)
    requirement_priority: Dict[str, str] = Field(default_factory=dict)


class DialogueTurn(BaseModel):
    """One simplified conversation turn stored in the session state.

    Args:
        role: Speaker role, usually user or assistant.
        content: Message content.

    Returns:
        A validated dialogue turn.
    """

    role: str
    content: str


class SessionState(BaseModel):
    """Persistent state for one shopping conversation session.

    Args:
        session_id: Unique session identifier.
        requirements: Current normalized shopping requirements.
        unresolved_dimensions: Requirement dimensions that still need follow-up.
        conversation_history: Simplified turn history used for context.
        last_agent_action: Last high-level agent action for traceability.

    Returns:
        A validated session state object.
    """

    session_id: str
    requirements: ShoppingRequirements = Field(default_factory=ShoppingRequirements)
    unresolved_dimensions: List[str] = Field(default_factory=list)
    conversation_history: List[DialogueTurn] = Field(default_factory=list)
    last_intent: Optional[str] = None
    last_decision_reason: Optional[str] = None
    last_agent_action: Optional[str] = None
    last_tool_result_summary: Optional[str] = None
    last_retrieved_knowledge: List[str] = Field(default_factory=list)
    last_recommended_product_ids: List[str] = Field(default_factory=list)
