import { describe, expect, it } from "vitest";
import { shortcutHandler, type Shortcut } from "./shortcuts";

function press(handler: (e: KeyboardEvent) => void, key: string, target?: HTMLElement) {
  const event = new KeyboardEvent("keydown", { key, cancelable: true });
  Object.defineProperty(event, "target", { value: target ?? document.body });
  handler(event);
  return event;
}

describe("keyboard shortcuts", () => {
  it("opens the jobs list with g then j", () => {
    const ran: Shortcut[] = [];
    const handler = shortcutHandler((s) => ran.push(s));
    press(handler, "g");
    expect(press(handler, "j").defaultPrevented).toBe(true);
    expect(ran.map((s) => s.to)).toEqual(["/jobs"]);
  });

  it("starts a new job with n", () => {
    const ran: Shortcut[] = [];
    press(shortcutHandler((s) => ran.push(s)), "n");
    expect(ran.map((s) => s.to)).toEqual(["/submit"]);
  });

  it("never fires while the researcher types in a field", () => {
    const ran: Shortcut[] = [];
    const handler = shortcutHandler((s) => ran.push(s));
    const input = document.createElement("input");
    press(handler, "n", input);
    press(handler, "?", input);
    expect(ran).toEqual([]);
  });

  it("forgets a started sequence after another key", () => {
    const ran: Shortcut[] = [];
    const handler = shortcutHandler((s) => ran.push(s));
    press(handler, "g");
    press(handler, "x");
    press(handler, "j");
    expect(ran).toEqual([]);
  });
});
