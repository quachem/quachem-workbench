// A reader for the service's Server-Sent Events stream (the EventMessage schema of
// docs/api/openapi.json). The browser's EventSource cannot send the X-QCW-Session-Key header a
// browser session needs, so the interface reads the stream with fetch and parses it here.

export interface SseMessage {
  id: string | null;
  event: string;
  data: string;
}

/** Split a stream's text into messages; returns the complete messages and the unfinished rest. */
export function parseSse(buffer: string): { messages: SseMessage[]; rest: string } {
  const messages: SseMessage[] = [];
  const text = buffer.replace(/\r\n?/g, "\n");
  const blocks = text.split("\n\n");
  const rest = blocks.pop() ?? "";
  for (const block of blocks) {
    let id: string | null = null;
    let event = "message";
    const data: string[] = [];
    for (const line of block.split("\n")) {
      if (line === "" || line.startsWith(":")) continue; // ": keep-alive" comments
      const colon = line.indexOf(":");
      const field = colon < 0 ? line : line.slice(0, colon);
      const value = colon < 0 ? "" : line.slice(colon + 1).replace(/^ /, "");
      if (field === "id") id = value;
      else if (field === "event") event = value;
      else if (field === "data") data.push(value);
    }
    if (data.length > 0 || event !== "message") messages.push({ id, event, data: data.join("\n") });
  }
  return { messages, rest };
}

/** Read a response body to its end, passing each message to `onMessage`. */
export async function readSse(body: ReadableStream<Uint8Array>, onMessage: (m: SseMessage) => void,
                              signal: AbortSignal, onBytes: () => void = () => {}): Promise<void> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (!signal.aborted) {
      const { done, value } = await reader.read();
      if (done) return;
      onBytes(); // any bytes, including ": keep-alive" comments, show the service is there
      buffer += decoder.decode(value, { stream: true });
      const { messages, rest } = parseSse(buffer);
      buffer = rest;
      messages.forEach(onMessage);
    }
  } finally {
    reader.releaseLock();
  }
}
