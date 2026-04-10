/**
 * Chat streaming API client for the shopping-agent frontend.
 *
 * This module wraps the backend SSE endpoint behind a small fetch-based
 * client so Vue components can focus on rendering instead of low-level
 * stream parsing logic.
 */

function parseEventBlock(block) {
  const lines = block.split("\n").filter(Boolean);
  let event = "message";
  let id = null;
  let data = "";

  for (const line of lines) {
    if (line.startsWith("event:")) {
      event = line.slice(6).trim();
    } else if (line.startsWith("id:")) {
      id = line.slice(3).trim();
    } else if (line.startsWith("data:")) {
      const chunk = line.slice(5).trim();
      data = data ? `${data}\n${chunk}` : chunk;
    }
  }

  return {
    id,
    event,
    data: data ? JSON.parse(data) : null,
  };
}

export async function streamChat({
  message,
  sessionId = null,
  onEvent,
  signal,
}) {
  const response = await fetch("/api/chat/stream", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      session_id: sessionId,
      message,
    }),
    signal,
  });

  if (!response.ok) {
    throw new Error(`Chat stream failed: ${response.status}`);
  }

  if (!response.body) {
    throw new Error("ReadableStream is not available in the current environment.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";

    for (const part of parts) {
      const trimmed = part.trim();
      if (!trimmed) continue;
      const parsed = parseEventBlock(trimmed);
      onEvent?.(parsed);
    }
  }

  if (buffer.trim()) {
    const parsed = parseEventBlock(buffer.trim());
    onEvent?.(parsed);
  }
}
