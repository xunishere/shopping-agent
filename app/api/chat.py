"""Streaming chat API for the shopping-agent backend."""

from __future__ import annotations

from typing import AsyncGenerator, Optional
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.agents import ShoppingAgent
from app.core.dependencies import get_shopping_agent
from app.core.event_protocol import (
    ErrorEventPayload,
    StructuredEventPayload,
    to_sse_frame,
)


router = APIRouter(prefix="/chat", tags=["chat"])


class ChatStreamRequest(BaseModel):
    """Request body for one streaming shopping-agent turn.

    Args:
        session_id: Optional conversation session identifier. When absent,
            the API will create a new one.
        message: Latest user message content.

    Returns:
        A validated chat streaming request object.
    """

    session_id: Optional[str] = Field(default=None, description="Conversation session ID.")
    message: str = Field(..., min_length=1, description="User input message.")


async def _event_generator(
    agent: ShoppingAgent,
    session_id: str,
    message: str,
) -> AsyncGenerator[str, None]:
    """Convert shopping-agent payloads into an SSE response stream.

    Args:
        agent: Shopping agent instance.
        session_id: Conversation session identifier.
        message: Latest user message.

    Yields:
        SSE frame strings serialized from structured event payloads.
    """

    try:
        event_id = 0
        events = await agent.handle_message(session_id=session_id, user_message=message)
        for payload in events:
            yield to_sse_frame(payload, event_id=str(event_id))
            event_id += 1
    except Exception as exc:  # noqa: BLE001
        error_payload = ErrorEventPayload(
            error_code="chat_stream_failed",
            error_message=str(exc),
            retryable=False,
        )
        yield to_sse_frame(error_payload, event_id="error")


@router.post("/stream")
async def stream_chat(
    request: ChatStreamRequest,
    agent: ShoppingAgent = Depends(get_shopping_agent),
) -> StreamingResponse:
    """Handle one user message and stream structured shopping events.

    Args:
        request: Validated streaming chat request body.
        agent: Injected shopping agent instance.

    Returns:
        A streaming SSE response.
    """

    session_id = request.session_id or str(uuid.uuid4())
    return StreamingResponse(
        _event_generator(
            agent=agent,
            session_id=session_id,
            message=request.message,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
