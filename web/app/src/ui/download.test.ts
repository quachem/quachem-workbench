import { afterEach, describe, expect, it, vi } from "vitest";
import { downloadBlob, downloadText, downloadUrl } from "./download";

afterEach(() => vi.useRealTimers());

describe("downloads", () => {
  it("revokes the object URL a second later, not at once, so that Safari and older Firefox finish the download", () => {
    vi.useFakeTimers();
    const create = vi.fn(() => "blob:fake");
    const revoke = vi.fn();
    vi.stubGlobal("URL", { createObjectURL: create, revokeObjectURL: revoke });
    const clicked: string[] = [];
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      clicked.push(`${this.download} ${this.href}`);
    });
    downloadBlob("project.zip", new Blob(["x"], { type: "application/zip" }));
    expect(clicked).toEqual(["project.zip blob:fake"]);
    expect(revoke).not.toHaveBeenCalled();
    vi.advanceTimersByTime(999);
    expect(revoke).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1);
    expect(revoke).toHaveBeenCalledWith("blob:fake");
    downloadText("a.txt", "hello");
    vi.advanceTimersByTime(1000);
    expect(revoke).toHaveBeenCalledTimes(2);
    click.mockRestore();
    vi.unstubAllGlobals();
  });

  it("follows a link without making an object URL, so a large file is never held in memory here", () => {
    const create = vi.fn();
    vi.stubGlobal("URL", { createObjectURL: create, revokeObjectURL: vi.fn() });
    const clicked: string[] = [];
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      clicked.push(`${this.download} ${this.getAttribute("href")} ${this.rel}`);
    });
    downloadUrl("project.zip", "http://127.0.0.1:8765/api/v1/downloads/archive?token=abc");
    expect(clicked).toEqual(["project.zip http://127.0.0.1:8765/api/v1/downloads/archive?token=abc noopener"]);
    expect(create).not.toHaveBeenCalled();
    click.mockRestore();
    vi.unstubAllGlobals();
  });
});
