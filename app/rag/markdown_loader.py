"""Markdown knowledge loader for the shopping-agent RAG layer.

The first iteration keeps the knowledge source deliberately simple:
local Markdown files stored under the configured knowledge directory.
This loader converts them into lightweight in-memory documents that can
later be searched by a basic retriever.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from app.core import Settings, get_settings


@dataclass
class MarkdownDocument:
    """In-memory representation of one Markdown knowledge document.

    Args:
        title: Human-readable document title.
        source: Relative or absolute source path.
        content: Full Markdown content.
    """

    title: str
    source: str
    content: str


class MarkdownLoader:
    """Load Markdown files from the configured knowledge directory.

    Args:
        settings: Runtime settings. When omitted, shared settings are used.

    Returns:
        A reusable loader capable of scanning and reading Markdown files.
    """

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    def load_documents(self) -> List[MarkdownDocument]:
        """Load all Markdown documents from the knowledge directory.

        Returns:
            A list of in-memory Markdown documents.
        """

        knowledge_dir = Path(self.settings.knowledge_dir)
        if not knowledge_dir.exists():
            return []

        documents: List[MarkdownDocument] = []
        for file_path in sorted(knowledge_dir.glob("*.md")):
            content = file_path.read_text(encoding="utf-8")
            documents.append(
                MarkdownDocument(
                    title=file_path.stem,
                    source=str(file_path),
                    content=content,
                )
            )

        return documents
