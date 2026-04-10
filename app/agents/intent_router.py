"""Intent routing logic for incoming shopping-agent messages.

This module provides a lightweight first-pass classifier that decides
which major workflow branch should handle the current user message.
The first implementation is rule-based so it can be inspected and
adjusted easily during the learning phase.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class IntentType(str, Enum):
    """Supported high-level intent categories."""

    SHOPPING = "shopping"
    KNOWLEDGE = "knowledge"
    FOLLOW_UP = "follow_up"
    UNKNOWN = "unknown"


@dataclass
class IntentDecision:
    """Routing decision for one user message.

    Args:
        intent: High-level route selected for the message.
        confidence: Lightweight confidence score in the current decision.
        reason: Human-readable explanation for debugging and observability.
    """

    intent: IntentType
    confidence: float
    reason: str


class IntentRouter:
    """Rule-based router for shopping and knowledge-related messages.

    The current strategy is intentionally simple:
    - recognize product purchase intent via common shopping keywords
    - recognize knowledge intent via explanation / policy / comparison words
    - recognize follow-up intent for short preference-only messages
    - otherwise mark as unknown
    """

    SHOPPING_KEYWORDS = [
        "买",
        "推荐",
        "挑选",
        "选购",
        "想要",
        "适合",
        "笔记本",
        "手机",
        "平板",
        "耳机",
    ]

    KNOWLEDGE_KEYWORDS = [
        "是什么",
        "区别",
        "怎么选",
        "什么意思",
        "介绍",
        "科普",
        "参数",
        "售后",
        "退货",
        "保修",
    ]

    FOLLOW_UP_HINTS = [
        "预算",
        "办公",
        "学习",
        "游戏",
        "拍照",
        "续航",
        "性价比",
        "轻薄",
        "品牌",
        "便携",
    ]

    def route(self, message: str) -> IntentDecision:
        """Route one user message to a high-level workflow branch.

        Args:
            message: Raw user message content.

        Returns:
            An `IntentDecision` containing intent, confidence, and reason.
        """

        normalized = message.strip().lower()

        if not normalized:
            return IntentDecision(
                intent=IntentType.UNKNOWN,
                confidence=0.0,
                reason="empty message",
            )

        if any(keyword in normalized for keyword in self.SHOPPING_KEYWORDS):
            return IntentDecision(
                intent=IntentType.SHOPPING,
                confidence=0.85,
                reason="matched shopping keywords",
            )

        if any(keyword in normalized for keyword in self.KNOWLEDGE_KEYWORDS):
            return IntentDecision(
                intent=IntentType.KNOWLEDGE,
                confidence=0.8,
                reason="matched knowledge keywords",
            )

        if any(keyword in normalized for keyword in self.FOLLOW_UP_HINTS):
            return IntentDecision(
                intent=IntentType.FOLLOW_UP,
                confidence=0.7,
                reason="looks like a requirement follow-up answer",
            )

        return IntentDecision(
            intent=IntentType.UNKNOWN,
            confidence=0.4,
            reason="no strong rule matched",
        )
