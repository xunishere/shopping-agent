"""Lightweight Markdown retriever for knowledge lookup.

The first implementation uses simple keyword overlap scoring rather than
vector retrieval. This keeps the knowledge path easy to inspect while
preserving a retriever interface that can later be upgraded.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional
import re

from app.core import Settings, get_settings
from app.rag.markdown_loader import MarkdownDocument, MarkdownLoader


@dataclass
class RetrievedKnowledge:
    """Retrieved knowledge result item.

    Args:
        title: Document title.
        source: Source file path.
        snippet: Short matched snippet.
        score: Lightweight keyword match score.
    """

    title: str
    source: str
    snippet: str
    score: int


class MarkdownRetriever:
    """Retrieve relevant Markdown content using keyword overlap.

    Args:
        loader: Markdown loader instance. When omitted, a default loader is used.
        settings: Runtime settings. Reserved for future retriever tuning.

    Returns:
        A reusable retriever instance.
    """

    def __init__(
        self,
        loader: Optional[MarkdownLoader] = None,
        settings: Optional[Settings] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.loader = loader or MarkdownLoader(settings=self.settings)

    def retrieve(self, query: str, limit: int = 3) -> List[RetrievedKnowledge]:
        """Retrieve the most relevant Markdown snippets for a query.

        Args:
            query: User-facing knowledge query text.
            limit: Maximum number of results to return.

        Returns:
            A ranked list of retrieved knowledge snippets.
        """

        query_terms = self._tokenize(query)
        if not query_terms:
            return []

        ranked_results: List[RetrievedKnowledge] = []
        documents = self.loader.load_documents()

        for document in documents:
            snippet, score = self._score_document(document, query_terms)
            if score > 0:
                ranked_results.append(
                    RetrievedKnowledge(
                        title=document.title,
                        source=document.source,
                        snippet=snippet,
                        score=score,
                    )
                )

        ranked_results.sort(key=lambda item: item.score, reverse=True)
        return ranked_results[:limit]

    def _score_document(
        self,
        document: MarkdownDocument,
        query_terms: List[str],
    ) -> tuple[str, int]:
        """Calculate a keyword-overlap score for one document.

        Args:
            document: Loaded Markdown document.
            query_terms: Normalized query terms.

        Returns:
            A tuple of `(snippet, score)`.
        """

        lower_content = document.content.lower()
        matched_terms = [term for term in query_terms if term in lower_content]
        score = len(matched_terms)

        if score == 0:
            return "", 0

        first_term = matched_terms[0]
        start_index = lower_content.find(first_term)
        snippet_start = max(0, start_index - 50)
        snippet_end = min(len(document.content), start_index + 120)
        snippet = document.content[snippet_start:snippet_end].replace("\n", " ").strip()

        return snippet, score

    def _tokenize(self, text: str) -> List[str]:
        """Normalize a query string into a list of searchable tokens.

        Args:
            text: Raw query string.

        Returns:
            A list of normalized tokens.
        """

        tokens = re.split(r"[\s,，。！？、:：;；()（）]+", text.lower())
        return [token for token in tokens if token and len(token) >= 2]
