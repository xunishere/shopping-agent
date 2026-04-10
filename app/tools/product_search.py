"""Product search tool for the shopping-agent workflow.

This tool wraps the underlying product search service behind a simple
Tool-like interface so the Agent layer can call it without depending on
service implementation details.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from app.schemas import ProductSearchResult
from app.services.product_search_service import ProductSearchService


class ProductSearchTool:
    """Tool wrapper for product search.

    Args:
        service: Product search service instance. When omitted, a default
            `ProductSearchService` is created.

    Returns:
        A reusable tool object exposing a single async `run` method.
    """

    name = "product_search"
    description = "Search products based on product type and normalized shopping requirements."

    def __init__(self, service: Optional[ProductSearchService] = None) -> None:
        self.service = service or ProductSearchService()

    async def run(
        self,
        query: str,
        requirements: Optional[Dict[str, Any]] = None,
        limit: int = 5,
    ) -> ProductSearchResult:
        """Execute product search with normalized user requirements.

        Args:
            query: Product type or core search query.
            requirements: Optional normalized requirement dictionary.
            limit: Maximum number of returned candidates.

        Returns:
            A ranked `ProductSearchResult`.
        """

        return await self.service.search_products(
            query=query,
            requirements=requirements,
            limit=limit,
        )
