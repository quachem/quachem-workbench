import { cleanup, configure } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(() => cleanup());

// The findBy queries wait for the screen to settle. Testing Library's default of 1 second is too
// short when the whole suite runs in parallel: the jobs-page search waits out the 300 ms typing
// pause and renders 200 rows, which takes about 1.7 s on its own. A query that finds its element
// returns at once, so the longer limit only matters for slow runs and for real failures.
configure({ asyncUtilTimeout: 5000 });

// Radix's tooltip measures its content with ResizeObserver, which jsdom does not provide.
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

// jsdom has no <dialog> methods (the node-environment tests have no HTMLDialogElement at all); these mirror the browser's open/close/close event.
if (typeof HTMLDialogElement !== "undefined" && !HTMLDialogElement.prototype.showModal) {
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () {
    if (!this.open) return;
    this.open = false;
    this.dispatchEvent(new Event("close"));
  };
}

// jsdom has no object URLs; the depiction shows the service's SVG from one.
if (typeof URL !== "undefined" && !URL.createObjectURL) {
  URL.createObjectURL = () => "blob:test";
  URL.revokeObjectURL = () => {};
}

// Radix's Select captures the pointer and scrolls its list to the chosen item; jsdom has neither.
if (typeof Element !== "undefined") {
  Element.prototype.hasPointerCapture ??= () => false;
  Element.prototype.setPointerCapture ??= () => {};
  Element.prototype.releasePointerCapture ??= () => {};
  Element.prototype.scrollIntoView ??= () => {};
}
