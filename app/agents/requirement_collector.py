"""Requirement collection logic for multi-turn shopping conversations.

This module extracts lightweight shopping requirements from user input
and decides which dimensions still need clarification. The first
iteration intentionally uses deterministic heuristics so the workflow
can run before a full LLM-driven parser is introduced.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

from app.schemas import BudgetRequirement, SessionState, ShoppingRequirements


@dataclass
class RequirementQuestion:
    """Represents one follow-up question the agent can ask next.

    Args:
        dimension: Requirement dimension to clarify.
        question: User-facing follow-up question text.
        priority: Relative importance of asking this question now.
    """

    dimension: str
    question: str
    priority: str = "high"


class RequirementCollector:
    """Collect and normalize shopping requirements from dialogue turns.

    The collector currently relies on simple rules:
    - detect rough budget ranges from text
    - detect some common product types
    - detect basic brand mentions
    - infer missing dimensions for follow-up questions
    """

    PRODUCT_TYPE_KEYWORDS = {
        "笔记本": "笔记本电脑",
        "电脑": "笔记本电脑",
        "游戏本": "笔记本电脑",
        "手机": "手机",
        "平板": "平板电脑",
        "耳机": "耳机",
    }

    BRAND_KEYWORDS = [
        "联想",
        "华硕",
        "华为",
        "苹果",
        "小米",
        "荣耀",
        "iQOO",
        "索尼",
    ]

    def update_requirements(
        self,
        session: SessionState,
        user_message: str,
    ) -> ShoppingRequirements:
        """Update normalized shopping requirements from one user message.

        Args:
            session: Current session state before this turn.
            user_message: Raw user input text.

        Returns:
            Updated normalized shopping requirements object.
        """

        text = user_message.strip()
        requirements = session.requirements.model_copy(deep=True)

        product_type = self._extract_product_type(text)
        if product_type and not requirements.product_type:
            requirements.product_type = product_type

        budget = self._extract_budget(text)
        if budget:
            requirements.budget = budget
            requirements.requirement_priority.setdefault("budget", "high")

        brand = self._extract_brand(text)
        if brand:
            requirements.brand_preference = brand
            requirements.requirement_priority.setdefault(
                "brand_preference",
                "medium",
            )

        usage_scenario = self._extract_usage_scenario(text)
        if usage_scenario:
            requirements.usage_scenario = usage_scenario
            requirements.requirement_priority.setdefault("usage_scenario", "high")

        appearance_size = self._extract_appearance_size(text)
        if appearance_size:
            requirements.appearance_size = appearance_size
            requirements.requirement_priority.setdefault("appearance_size", "low")

        performance_need = self._extract_performance_need(text)
        if performance_need:
            requirements.performance_need = performance_need
            requirements.requirement_priority.setdefault("performance_need", "medium")

        must_have = self._extract_must_have(text)
        for item in must_have:
            if item not in requirements.must_have:
                requirements.must_have.append(item)

        return requirements

    def get_unresolved_dimensions(self, requirements: ShoppingRequirements) -> list[str]:
        """Return unresolved requirement dimensions in asking priority order.

        Args:
            requirements: Current normalized shopping requirements.

        Returns:
            Ordered list of dimensions that still need clarification.
        """

        unresolved: list[str] = []

        if not requirements.product_type:
            unresolved.append("product_type")
        if not requirements.usage_scenario:
            unresolved.append("usage_scenario")
        if not requirements.budget:
            unresolved.append("budget")
        if not requirements.performance_need:
            unresolved.append("performance_need")
        if not requirements.brand_preference:
            unresolved.append("brand_preference")
        if not requirements.appearance_size:
            unresolved.append("appearance_size")

        return unresolved

    def generate_follow_up_questions(
        self,
        requirements: ShoppingRequirements,
        max_questions: int = 3,
    ) -> list[RequirementQuestion]:
        """Generate the next most important follow-up questions.

        Args:
            requirements: Current normalized shopping requirements.
            max_questions: Maximum number of questions returned this round.

        Returns:
            A list of requirement questions ordered by importance.
        """

        questions: list[RequirementQuestion] = []
        unresolved = self.get_unresolved_dimensions(requirements)

        for dimension in unresolved:
            if dimension == "usage_scenario":
                questions.append(
                    RequirementQuestion(
                        dimension=dimension,
                        question="你主要打算在什么场景下使用它，比如办公、学习、游戏、拍照还是出差便携？",
                        priority="high",
                    )
                )
            elif dimension == "budget":
                questions.append(
                    RequirementQuestion(
                        dimension=dimension,
                        question="你的预算大概在什么范围内？如果没有特别明确，也可以告诉我大致上限。",
                        priority="high",
                    )
                )
            elif dimension == "performance_need":
                questions.append(
                    RequirementQuestion(
                        dimension=dimension,
                        question="你更看重性能、续航、拍照、轻薄便携还是性价比？如果不确定，我也可以帮你一步步判断。",
                        priority="high",
                    )
                )
            elif dimension == "brand_preference":
                questions.append(
                    RequirementQuestion(
                        dimension=dimension,
                        question="你有偏好的品牌吗？如果没有，也可以告诉我是否介意国产、国际品牌或二手保值率这些因素。",
                        priority="medium",
                    )
                )
            elif dimension == "appearance_size":
                questions.append(
                    RequirementQuestion(
                        dimension=dimension,
                        question="你对外观、尺寸或重量有要求吗？比如想要轻薄、小屏、大屏或者更适合携带。",
                        priority="low",
                    )
                )
            elif dimension == "product_type":
                questions.append(
                    RequirementQuestion(
                        dimension=dimension,
                        question="你目前想重点了解哪类商品？比如手机、笔记本、平板或耳机。",
                        priority="high",
                    )
                )

            if len(questions) >= max_questions:
                break

        return questions

    def _extract_product_type(self, text: str) -> str | None:
        for keyword, normalized_type in self.PRODUCT_TYPE_KEYWORDS.items():
            if keyword in text:
                return normalized_type
        return None

    def _extract_brand(self, text: str) -> str | None:
        for brand in self.BRAND_KEYWORDS:
            if brand.lower() in text.lower():
                return brand
        return None

    def _extract_budget(self, text: str) -> BudgetRequirement | None:
        matches = re.findall(r"(\d{3,5})", text)
        if not matches:
            return None

        numbers = [float(value) for value in matches]
        if not numbers:
            return None

        if any(keyword in text for keyword in ["以内", "以下", "不超过", "上限"]):
            return BudgetRequirement(max=max(numbers))

        if any(keyword in text for keyword in ["以上", "起步", "至少"]):
            return BudgetRequirement(min=min(numbers))

        if len(numbers) >= 2:
            return BudgetRequirement(min=min(numbers), max=max(numbers))

        return BudgetRequirement(max=numbers[0])

    def _extract_usage_scenario(self, text: str) -> str | None:
        scenario_keywords = [
            "办公",
            "学习",
            "游戏",
            "拍照",
            "剪辑",
            "出差",
            "通勤",
            "追剧",
        ]
        matches = [keyword for keyword in scenario_keywords if keyword in text]
        if matches:
            return "、".join(matches)
        return None

    def _extract_appearance_size(self, text: str) -> str | None:
        appearance_keywords = [
            "轻薄",
            "小屏",
            "大屏",
            "便携",
            "颜值",
            "重量轻",
            "14英寸",
            "15.6英寸",
        ]
        matches = [keyword for keyword in appearance_keywords if keyword in text]
        if matches:
            return "、".join(matches)
        return None

    def _extract_performance_need(self, text: str) -> str | None:
        performance_keywords = [
            "高性能",
            "流畅",
            "游戏",
            "续航",
            "拍照",
            "性价比",
            "剪辑",
            "办公稳定",
        ]
        matches = [keyword for keyword in performance_keywords if keyword in text]
        if matches:
            return "、".join(matches)
        return None

    def _extract_must_have(self, text: str) -> list[str]:
        must_have_keywords = [
            "必须",
            "一定要",
            "不能没有",
            "至少要",
        ]
        if not any(keyword in text for keyword in must_have_keywords):
            return []

        # 首期只保留原句，后续再细化成更强的结构化抽取。
        return [text]
