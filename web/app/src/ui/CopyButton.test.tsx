import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { COPIED_MS, CopyButton } from "./CopyButton";
import { CopyBlock } from "./CopyBlock";

afterEach(() => vi.useRealTimers());

// userEvent.setup() installs its own clipboard, so each test sets the clipboard it wants after it.
const setClipboard = (clipboard: unknown) => Object.defineProperty(navigator, "clipboard", { value: clipboard, configurable: true });

describe("a copy button", () => {
  it("copies the text and reads Copied for two seconds", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const write = vi.fn().mockResolvedValue(undefined);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    setClipboard({ writeText: write });
    render(<CopyButton text="Calculations used r2SCAN-3c." label="methods paragraph" />);
    await user.click(screen.getByRole("button", { name: "Copy the methods paragraph" }));
    expect(write).toHaveBeenCalledWith("Calculations used r2SCAN-3c.");
    expect(screen.getByRole("button").textContent).toContain("Copied");
    expect(screen.getByRole("status").textContent).toBe("Copied");
    act(() => { vi.advanceTimersByTime(COPIED_MS); });
    expect(screen.getByRole("button").textContent).not.toContain("Copied");
  });

  it("says how to copy by hand when the browser refuses", async () => {
    const user = userEvent.setup();
    setClipboard({ writeText: vi.fn().mockRejectedValue(new DOMException("denied", "NotAllowedError")) });
    render(<CopyButton text="x" label="summary" />);
    await user.click(screen.getByRole("button", { name: "Copy the summary" }));
    expect(await screen.findByText("The browser did not allow copying. Select the text and press Ctrl+C.")).toBeTruthy();
  });

  it("says the same when the browser offers no clipboard at all", async () => {
    const user = userEvent.setup();
    setClipboard(undefined);
    render(<CopyButton text="x" label="summary" />);
    await user.click(screen.getByRole("button", { name: "Copy the summary" }));
    expect((await screen.findByRole("status")).textContent).toBe("The browser did not allow copying. Select the text and press Ctrl+C.");
  });
});

describe("a copy block", () => {
  it("shows its corner button on hover and on keyboard focus, and always on touch screens", () => {
    render(<CopyBlock label="summary" text="t">Text</CopyBlock>);
    const corner = screen.getByRole("button", { name: "Copy the summary" }).parentElement!;
    const classes = corner.className.split(" ");
    expect(["opacity-0", "group-hover:opacity-100", "group-focus-within:opacity-100", "[@media(hover:none)]:opacity-100"]
      .map((c) => classes.includes(c))).toEqual([true, true, true, true]);
  });

  it("keeps the text clear of the corner button", () => {
    render(<CopyBlock label="summary" text="t" testId="block">Text</CopyBlock>);
    expect(screen.getByTestId("block").className).toContain("pr-11");
  });
});
