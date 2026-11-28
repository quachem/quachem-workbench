import { afterEach, describe, expect, it } from "vitest";
import { isInsideCanvas } from "./canvas";

function page(html: string): HTMLElement {
  document.body.innerHTML = html;
  return document.body;
}

afterEach(() => { document.body.innerHTML = ""; });

describe("the target check of the middle-button pan", () => {
  it("accepts an element inside the drawing canvas", () => {
    const body = page('<div data-testid="ketcher-canvas"><div><svg><text id="atom">O</text></svg></div></div>');
    expect(isInsideCanvas(body.querySelector("#atom"))).toBe(true);
  });

  it("rejects a toolbar button", () => {
    const body = page('<div data-testid="ketcher-canvas"></div><button id="tool"><svg id="icon"></svg></button>');
    expect([isInsideCanvas(body.querySelector("#tool")), isInsideCanvas(body.querySelector("#icon"))]).toEqual([false, false]);
  });

  it("rejects a text field", () => {
    const body = page('<div data-testid="ketcher-canvas"></div><textarea id="box"></textarea>');
    expect(isInsideCanvas(body.querySelector("#box"))).toBe(false);
  });

  it("rejects a target that is not an element", () => {
    expect([isInsideCanvas(null), isInsideCanvas(window)]).toEqual([false, false]);
  });
});
