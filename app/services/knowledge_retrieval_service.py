"""Hybrid knowledge retrieval service for preference discovery."""

from __future__ import annotations

from typing import Optional
from urllib.parse import urlparse

from app.rag import RetrievedKnowledge
from app.schemas import KnowledgeEvidence
from app.tools.knowledge_search import KnowledgeSearchTool
from app.tools.web_search import WebSearchTool


class KnowledgeRetrievalService:
    """Aggregate local Markdown retrieval and web search into one evidence list."""

    def __init__(
        self,
        local_tool: Optional[KnowledgeSearchTool] = None,
        web_tool: Optional[WebSearchTool] = None,
    ) -> None:
        self.local_tool = local_tool or KnowledgeSearchTool()
        self.web_tool = web_tool or WebSearchTool()

    async def retrieve(
        self,
        query: str,
        *,
        local_limit: int = 3,
        web_limit: int = 3,
    ) -> list[KnowledgeEvidence]:
        """Retrieve and merge local and web evidence for one query."""

        evidences: list[KnowledgeEvidence] = []

        try:
            local_results = await self.local_tool.run(query, limit=local_limit)
        except Exception:  # noqa: BLE001
            local_results = []

        evidences.extend(
            self._local_to_evidence(item)
            for item in local_results
        )

        try:
            web_results = await self.web_tool.run(query, limit=web_limit)
        except Exception:  # noqa: BLE001
            web_results = []

        evidences.extend(
            KnowledgeEvidence(
                source_type="web_search",
                title=item.title,
                source=item.domain or str(item.url),
                snippet=self._sanitize_web_snippet(item.snippet),
                url=item.url,
                score=self._score_web_result(item.domain or str(item.url), item.title, item.snippet),
                retrieval_reason=f"web query: {query}",
            )
            for item in web_results
            if self._is_usable_web_result(item.domain or str(item.url), item.title, item.snippet)
        )

        deduped: list[KnowledgeEvidence] = []
        seen_keys: set[str] = set()
        for evidence in evidences:
            key = f"{evidence.source_type}:{evidence.title}:{evidence.source}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            deduped.append(evidence)

        return deduped

    def _local_to_evidence(self, item: RetrievedKnowledge) -> KnowledgeEvidence:
        return KnowledgeEvidence(
            source_type="local_markdown",
            title=item.title,
            source=item.source,
            snippet=item.snippet,
            score=float(item.score),
            retrieval_reason="local markdown match",
        )

    def _is_usable_web_result(self, source: str, title: str, snippet: str) -> bool:
        """Filter out low-quality or strongly personal web sources for knowledge summaries."""

        text = f"{title} {snippet}".lower()
        host = urlparse(source if source.startswith("http") else f"https://{source}").netloc
        blocked_domains = [
            "bilibili.com",
            "csdn.net",
            "zhidao.baidu.com",
            "xiaohongshu.com",
        ]
        if any(domain in host for domain in blocked_domains):
            return False

        first_person_hints = [
            "我做",
            "我用",
            "我一直",
            "我主要",
            "我的体验",
            "个人体验",
            "亲测",
            "我认为",
        ]
        if any(hint in text for hint in first_person_hints):
            return False

        return True

    def _sanitize_web_snippet(self, snippet: str) -> str:
        """Trim web snippets and remove strong first-person fragments."""

        cleaned = " ".join(snippet.split()).strip()
        first_person_markers = [
            "我做",
            "我用",
            "我一直",
            "我主要",
            "我的体验",
            "个人体验",
            "亲测",
            "我认为",
        ]
        for marker in first_person_markers:
            index = cleaned.find(marker)
            if index != -1:
                cleaned = cleaned[:index].strip("，。； ")
                break
        return cleaned[:220]

    def _score_web_result(self, source: str, title: str, snippet: str) -> float:
        """Assign a simple trust-oriented score to web results."""

        host = urlparse(source if source.startswith("http") else f"https://{source}").netloc
        score = 1.0
        preferred_domains = [
            "jd.com",
            "smzdm.com",
            "microsoftstore.com",
            "apple.com",
            "dell.com",
            "lenovo.com",
            "asus.com",
            "huawei.com",
            "xiaomi.com",
            "sohu.com",
            "zhihu.com",
        ]
        if any(domain in host for domain in preferred_domains):
            score += 0.5
        if "评测" in title or "选购" in title or "推荐" in title:
            score += 0.2
        if "个人" in snippet or "体验" in snippet:
            score -= 0.3
        return score
