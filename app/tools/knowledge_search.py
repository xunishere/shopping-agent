"""Knowledge search tool backed by the Markdown retriever."""

from __future__ import annotations

from typing import Optional

from app.rag import MarkdownRetriever, RetrievedKnowledge


class KnowledgeSearchTool:
    """Tool wrapper for local Markdown knowledge retrieval.

    Args:
        retriever: Retriever instance used to search Markdown knowledge.

    Returns:
        A reusable knowledge search tool.
    """

    name = "knowledge_search"
    description = "Search local Markdown knowledge for explanations, comparisons, and shopping guidance."

    def __init__(self, retriever: Optional[MarkdownRetriever] = None) -> None:
        self.retriever = retriever or MarkdownRetriever()

    async def run(self, query: str, limit: int = 3) -> list[RetrievedKnowledge]:
        """Run knowledge retrieval for a natural-language query.

        Args:
            query: User knowledge query.
            limit: Maximum number of results to return.

        Returns:
            A ranked list of retrieved knowledge snippets.
        """

        return self.retriever.retrieve(query=query, limit=limit)
