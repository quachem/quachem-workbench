import { describe, expect, it } from "vitest";
import { parseSse, readSse, type SseMessage } from "./sse";

describe("the event stream reader", () => {
  it("reads job and resync messages and skips keep-alive comments", () => {
    expect(parseSse('id: e1:1\nevent: job\ndata: {"job_id":"a"}\n\n: keep-alive\n\nevent: resync\ndata: {}\n\nid: e1:2'))
      .toEqual({ messages: [{ id: "e1:1", event: "job", data: '{"job_id":"a"}' },
        { id: null, event: "resync", data: "{}" }], rest: "id: e1:2" });
  });

  it("joins a message that arrives split across chunks", async () => {
    const chunks = ['id: e1:4\nev', 'ent: job\ndata: {"n"', ':1}\n\n'];
    const body = new ReadableStream<Uint8Array>({ start(c) {
      for (const s of chunks) c.enqueue(new TextEncoder().encode(s));
      c.close();
    } });
    const seen: SseMessage[] = [];
    await readSse(body, (m) => seen.push(m), new AbortController().signal);
    expect(seen).toEqual([{ id: "e1:4", event: "job", data: '{"n":1}' }]);
  });
});
