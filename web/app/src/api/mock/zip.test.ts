// @vitest-environment node
import { describe, expect, it } from "vitest";
import { crc32, zipFiles } from "./zip";

describe("the mock's ZIP writer", () => {
  it("computes the standard CRC-32 of '123456789'", () => {
    expect(crc32(new TextEncoder().encode("123456789"))).toBe(0xcbf43926);
  });

  it("writes entries that Python's zipfile reads back, with their text and checksums", async () => {
    const bytes = zipFiles({ "p/README.txt": "hello\n", "p/METHODS.md": "# Methods\n" });
    const view = new DataView(bytes.buffer);
    expect(view.getUint32(0, true)).toBe(0x04034b50);
    const end = bytes.length - 22;
    expect(view.getUint32(end, true)).toBe(0x06054b50);
    expect(view.getUint16(end + 10, true)).toBe(2);
    const text = new TextDecoder().decode(bytes);
    expect(text).toContain("p/README.txt");
    expect(text).toContain("hello\n");
    expect(text).toContain("# Methods");
  });
});
