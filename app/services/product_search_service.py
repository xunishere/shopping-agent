"""Product search service backed by local mock product data.

This service is the first implementation of the product retrieval layer.
It reads a local JSON file and applies lightweight filtering/ranking so
the agent workflow can be developed without depending on real platform
APIs. The service contract is intentionally shaped to be replaceable by
future real integrations.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
import json
import re

from app.core import Settings, get_settings
from app.schemas import ProductItem, ProductRequirementMatch, ProductSearchResult
from app.tools.web_search import WebSearchTool


class ProductSearchService:
    """Search and rank products from a local mock data source.

    Args:
        settings: Runtime settings. When omitted, shared application
            settings are used.

    Returns:
        A reusable service for mock product retrieval.
    """

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self._products_cache: Optional[List[Dict[str, Any]]] = None
        self.web_search_tool = WebSearchTool()

    def _load_products(self) -> List[Dict[str, Any]]:
        """Load mock products from the configured JSON file.

        Returns:
            A list of raw product dictionaries.

        Exceptions:
            Raises `FileNotFoundError` when the mock data file is missing.
            Raises `json.JSONDecodeError` when the file content is invalid.
        """

        if self._products_cache is not None:
            return self._products_cache

        file_path = Path(self.settings.mock_products_file)
        with file_path.open("r", encoding="utf-8") as file:
            raw_data = json.load(file)

        if isinstance(raw_data, dict):
            products = raw_data.get("products", [])
        else:
            products = raw_data

        self._products_cache = products
        return products

    def _score_product(
        self,
        product: Dict[str, Any],
        query: str,
        requirements: Dict[str, Any],
    ) -> tuple[int, List[ProductRequirementMatch]]:
        """Compute a lightweight relevance score for one product.

        Args:
            product: Raw product dictionary.
            query: Product type or search keyword from the user.
            requirements: Normalized requirement dictionary.

        Returns:
            A tuple of `(score, matched_requirements)`.
        """

        score = 0
        matches: List[ProductRequirementMatch] = []

        normalized_query = query.lower().strip()
        title = str(product.get("title", "")).lower()
        category = str(product.get("category", "")).lower()
        brand = str(product.get("brand", "")).lower()
        tags = [str(tag).lower() for tag in product.get("tags", [])]
        product_type = str(requirements.get("product_type", "")).lower()

        product_type_matched = False

        if normalized_query and (
            normalized_query in title
            or normalized_query in category
            or normalized_query in " ".join(tags)
        ):
            score += 5
            product_type_matched = True
            matches.append(
                ProductRequirementMatch(
                    dimension="product_type",
                    value=query,
                    priority="high",
                )
            )

        if product_type and (
            product_type in title
            or product_type in category
            or product_type in " ".join(tags)
        ):
            if not product_type_matched:
                score += 5
                product_type_matched = True
                matches.append(
                    ProductRequirementMatch(
                        dimension="product_type",
                        value=requirements.get("product_type", query),
                        priority="high",
                    )
                )

        # 首期强约束：若已明确商品类型，则非同类商品直接降为不返回。
        if product_type and not product_type_matched:
            return 0, []

        budget = requirements.get("budget")
        if budget:
            product_price = float(product.get("price_value", 0))
            max_budget = float(budget.get("max", product_price or 0))
            if product_price and product_price <= max_budget:
                score += 3
                matches.append(
                    ProductRequirementMatch(
                        dimension="budget",
                        value=f"<= {max_budget}",
                        priority=budget.get("priority", "high"),
                    )
                )

        preferred_brand = requirements.get("brand_preference")
        if preferred_brand and str(preferred_brand).lower() in brand:
            score += 2
            matches.append(
                ProductRequirementMatch(
                    dimension="brand_preference",
                    value=str(preferred_brand),
                    priority="medium",
                )
            )

        usage_scenario = requirements.get("usage_scenario")
        if usage_scenario:
            scenario_text = str(usage_scenario).lower()
            searchable_text = " ".join(
                [
                    title,
                    category,
                    brand,
                    " ".join(tags),
                    str(product.get("description", "")).lower(),
                ]
            )
            if scenario_text in searchable_text:
                score += 3
                matches.append(
                    ProductRequirementMatch(
                        dimension="usage_scenario",
                        value=str(usage_scenario),
                        priority="high",
                    )
                )

        appearance_size = requirements.get("appearance_size")
        if appearance_size:
            appearance_text = str(appearance_size).lower()
            if appearance_text in " ".join(tags) or appearance_text in str(
                product.get("description", "")
            ).lower():
                score += 1
                matches.append(
                    ProductRequirementMatch(
                        dimension="appearance_size",
                        value=str(appearance_size),
                        priority="low",
                    )
                )

        return score, matches

    async def search_products(
        self,
        query: str,
        requirements: Optional[Dict[str, Any]] = None,
        limit: int = 5,
    ) -> ProductSearchResult:
        """Search the mock product dataset and return ranked results.

        Args:
            query: User-facing product type or core search keyword.
            requirements: Optional normalized requirement dictionary.
            limit: Maximum number of products to return.

        Returns:
            A ranked `ProductSearchResult`.
        """

        requirements = requirements or {}
        products = self._load_products()

        ranked_items: List[tuple[int, Dict[str, Any], List[ProductRequirementMatch]]] = []
        for product in products:
            score, matches = self._score_product(product, query, requirements)
            if score > 0:
                ranked_items.append((score, product, matches))

        ranked_items.sort(key=lambda item: item[0], reverse=True)

        local_items: List[ProductItem] = []
        for score, product, matches in ranked_items[:limit]:
            local_items.append(
                ProductItem(
                    product_id=str(product["product_id"]),
                    title=str(product["title"]),
                    platform=str(product["platform"]),
                    price=str(product["price"]),
                    product_url=str(product["product_url"]),
                    image_url=product.get("image_url"),
                    description=product.get("description"),
                    reason=product.get(
                        "reason",
                        f"该商品与当前需求匹配度较高，综合得分 {score}。",
                    ),
                    matched_requirements=matches,
                    tags=product.get("tags", []),
                )
            )

        web_items = await self._search_web_products(
            query=query,
            requirements=requirements,
            limit=limit,
        )

        if web_items:
            result_items = web_items[:limit]
        else:
            result_items = local_items[:limit]

        if result_items:
            web_count = sum(1 for item in result_items if item.product_id.startswith("web-"))
            local_count = len(result_items) - web_count
            summary = (
                f"根据商品类型与已确认需求，筛选出 {len(result_items)} 个候选商品。"
                f"其中本地候选 {local_count} 个，网页候选 {web_count} 个。"
            )
        else:
            summary = "当前本地和网页检索中都没有找到足够匹配的商品。"

        return ProductSearchResult(summary=summary, products=result_items)

    async def _search_web_products(
        self,
        *,
        query: str,
        requirements: Dict[str, Any],
        limit: int,
    ) -> List[ProductItem]:
        """Search web results and normalize them as lightweight product candidates."""

        search_queries = self._build_web_queries(query=query, requirements=requirements)
        items: List[ProductItem] = []
        seen_urls: set[str] = set()
        for search_query in search_queries:
            try:
                web_results = await self.web_search_tool.run(search_query, limit=limit)
            except Exception:  # noqa: BLE001
                continue

            for result in web_results:
                if str(result.url) in seen_urls:
                    continue
                if not self._looks_like_product_candidate(result.title, result.snippet, query):
                    continue

                seen_urls.add(str(result.url))
                price = self._extract_price(result.title, result.snippet)
                matches = self._build_web_matches(
                    query=query,
                    requirements=requirements,
                    price=price,
                )
                items.append(
                    ProductItem(
                        product_id=f"web-{len(items) + 1}-{abs(hash(str(result.url)))}",
                        title=result.title,
                        platform=result.domain or "WebSearch",
                        price=price or "价格待确认",
                        product_url=result.url,
                        description=result.snippet or None,
                        reason="网页搜索结果显示它与当前需求可能相关，建议进一步查看详情页确认。",
                        matched_requirements=matches,
                        tags=["网页搜索候选"],
                    )
                )
                if len(items) >= limit:
                    return items

        return items

    def _build_web_queries(self, query: str, requirements: Dict[str, Any]) -> List[str]:
        """Construct multiple web queries from normalized requirements."""

        parts = [query]
        usage = requirements.get("usage_scenario")
        if usage:
            parts.append(str(usage))
        performance = requirements.get("performance_need")
        if performance:
            parts.append(str(performance))
        budget = requirements.get("budget") or {}
        budget_text = ""
        if isinstance(budget, dict):
            if budget.get("min") is not None and budget.get("max") is not None:
                budget_text = f"{int(float(budget['min']))}-{int(float(budget['max']))}元"
            elif budget.get("max") is not None:
                budget_text = f"{int(float(budget['max']))}元以内"
            elif budget.get("min") is not None:
                budget_text = f"{int(float(budget['min']))}元以上"
        if budget_text:
            parts.append(budget_text)

        appearance = requirements.get("appearance_size")
        if appearance:
            parts.append(str(appearance))

        base = " ".join(parts).strip()
        queries = [
            f"{base} 推荐 评测",
            f"{base} 导购",
            f"{query} {budget_text} 推荐" if budget_text else f"{query} 推荐",
            f"{query} {usage} 怎么选" if usage else f"{query} 怎么选",
        ]
        deduped: List[str] = []
        for item in queries:
            normalized = " ".join(item.split())
            if normalized and normalized not in deduped:
                deduped.append(normalized)
        return deduped

    def _looks_like_product_candidate(self, title: str, snippet: str, query: str) -> bool:
        """Filter web results to likely product or review pages."""

        searchable = f"{title} {snippet}".lower()
        query_tokens = [token for token in query.lower().split() if token]
        review_hints = ["评测", "推荐", "参数", "报价", "购买", "体验", "导购", "排行榜"]
        if any(hint in searchable for hint in review_hints):
            return True
        return any(token in searchable for token in query_tokens) if query_tokens else True

    def _extract_price(self, title: str, snippet: str) -> Optional[str]:
        """Extract a display-friendly price from web search text."""

        text = f"{title} {snippet}"
        match = re.search(r"(\d{3,5})(?:\s*[-~到]\s*(\d{3,5}))?\s*元", text)
        if not match:
            match = re.search(r"[¥￥]\s*(\d{3,5})", text)
        if not match:
            return None
        if match.lastindex and match.lastindex >= 2 and match.group(2):
            return f"{match.group(1)}-{match.group(2)}元"
        return f"{match.group(1)}元"

    def _build_web_matches(
        self,
        *,
        query: str,
        requirements: Dict[str, Any],
        price: Optional[str],
    ) -> List[ProductRequirementMatch]:
        """Create lightweight matched requirement hints for a web candidate."""

        matches = [
            ProductRequirementMatch(
                dimension="product_type",
                value=query,
                priority="high",
            )
        ]
        if requirements.get("usage_scenario"):
            matches.append(
                ProductRequirementMatch(
                    dimension="usage_scenario",
                    value=str(requirements["usage_scenario"]),
                    priority="high",
                )
            )
        if requirements.get("performance_need"):
            matches.append(
                ProductRequirementMatch(
                    dimension="performance_need",
                    value=str(requirements["performance_need"]),
                    priority="medium",
                )
            )
        if price:
            matches.append(
                ProductRequirementMatch(
                    dimension="price_signal",
                    value=price,
                    priority="medium",
                )
            )
        return matches
