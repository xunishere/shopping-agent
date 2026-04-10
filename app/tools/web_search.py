"""Web search tool backed by a configurable search provider."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import asyncio
import json
import ssl

from app.core import Settings, get_settings
from app.schemas import WebSearchResult


class WebSearchTool:
    """Search the web using a configured provider such as Tavily."""

    name = "web_search"
    description = "Search public web results for shopping knowledge and comparisons."

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def run(self, query: str, limit: int = 5) -> list[WebSearchResult]:
        """Execute a web search and return normalized results."""

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._search_sync, query, limit)

    def _search_sync(self, query: str, limit: int) -> list[WebSearchResult]:
        provider = self.settings.web_search_provider.lower().strip()
        if provider == "tavily":
            return self._search_tavily(query=query, limit=limit)
        raise RuntimeError(f"Unsupported WEB_SEARCH_PROVIDER: {self.settings.web_search_provider}")

    def _search_tavily(self, *, query: str, limit: int) -> list[WebSearchResult]:
        """Call Tavily's structured search API."""

        if not self.settings.web_search_api_key:
            raise RuntimeError(
                "WEB_SEARCH_API_KEY is not configured. Please add it to the project .env file."
            )

        payload = {
            "api_key": self.settings.web_search_api_key,
            "query": query,
            "search_depth": self.settings.web_search_depth,
            "max_results": min(limit, self.settings.web_search_max_results),
            "include_answer": False,
            "include_images": False,
            "include_raw_content": False,
        }
        request = Request(
            "https://api.tavily.com/search",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )

        ssl_context = ssl._create_unverified_context()
        with urlopen(request, timeout=20, context=ssl_context) as response:  # noqa: S310
            raw_body = response.read().decode("utf-8", errors="ignore")

        response_payload = json.loads(raw_body)
        if "results" not in response_payload:
            raise RuntimeError(f"Tavily response missing results: {response_payload}")

        results: list[WebSearchResult] = []
        for item in response_payload.get("results", [])[:limit]:
            raw_url = str(item.get("url", "")).strip()
            if not raw_url.startswith("http"):
                continue

            title = self._normalize_text(item.get("title"))
            snippet = self._normalize_text(item.get("content"))
            domain = urlparse(raw_url).netloc
            results.append(
                WebSearchResult(
                    title=title,
                    url=raw_url,
                    snippet=snippet,
                    domain=domain,
                )
            )

        return results

    def _normalize_text(self, value: Any) -> str:
        """Normalize provider text fields into a compact one-line string."""

        if value is None:
            return ""
        return " ".join(str(value).split()).strip()
