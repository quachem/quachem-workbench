import { describe, expect, it } from "vitest";
import { fireEvent, render } from "@testing-library/react";
import { dragRange, niceTicks, niceTop, pannedRange, tickLabel, wheelZoom, zoomedOut, ZoomSurface, type Range } from "./chart";

describe("chart axes and zoom", () => {
  it("places round ticks across a range", () => {
    expect(niceTicks(400, 4000, 7)).toEqual([1000, 2000, 3000, 4000]);
    expect(niceTicks(400, 4000, 10)).toEqual([500, 1000, 1500, 2000, 2500, 3000, 3500, 4000]);
    expect(niceTicks(0, 0.37, 4)).toEqual([0, 0.1, 0.2, 0.3]);
  });

  it("rounds the top of an intensity axis up to a tick", () => {
    expect(niceTop(437, 4)).toBe(600);
    expect(niceTop(0, 4)).toBe(1);
  });

  it("labels large ticks as whole numbers and small ones with three significant digits", () => {
    expect(tickLabel(2500)).toBe("2500");
    expect(tickLabel(0.25)).toBe("0.25");
    expect(tickLabel(0)).toBe("0");
  });

  it("zooms a reversed IR axis to the wavenumbers under the drag", () => {
    // 4000 on the left, 400 on the right: the middle fifth of the plot is 2560 to 1840 cm-1.
    expect(dragRange({ from: 400, to: 4000 }, 0.4, 0.6, true)).toEqual({ from: 1840, to: 2560 });
  });

  it("zooms a left-to-right axis to the values under the drag, whichever way the drag runs", () => {
    expect(dragRange({ from: 200, to: 700 }, 0.5, 0.1, false)).toEqual({ from: 250, to: 450 });
  });

  it("ignores a drag too short to mean a zoom", () => {
    expect(dragRange({ from: 400, to: 4000 }, 0.5, 0.505, true)).toBeNull();
  });

  it("zooms out to twice the width about the centre", () => {
    expect(zoomedOut({ from: 1500, to: 2000 }, { from: 400, to: 4000 })).toEqual({ from: 1250, to: 2250 });
  });

  it("keeps a zoom-out inside the full range", () => {
    expect(zoomedOut({ from: 400, to: 1000 }, { from: 400, to: 4000 })).toEqual({ from: 400, to: 1600 });
    expect(zoomedOut({ from: 1000, to: 3000 }, { from: 400, to: 4000 })).toEqual({ from: 400, to: 4000 });
  });
});

const FULL: Range = { from: 400, to: 4000 };

describe("moving the view by dragging", () => {
  it("moves a left-to-right view left when the content is dragged right", () => {
    expect(pannedRange({ from: 200, to: 300 }, { from: 0, to: 1000 }, 0.5, false)).toEqual({ from: 150, to: 250 });
  });

  it("moves a left-to-right view right when the content is dragged left", () => {
    expect(pannedRange({ from: 200, to: 300 }, { from: 0, to: 1000 }, -0.5, false)).toEqual({ from: 250, to: 350 });
  });

  it("moves a reversed view to higher values when the content is dragged right", () => {
    expect(pannedRange({ from: 1000, to: 2000 }, FULL, 0.25, true)).toEqual({ from: 1250, to: 2250 });
  });

  it("stops at the low end of the full range and keeps its width", () => {
    expect(pannedRange({ from: 500, to: 1000 }, FULL, 5, false)).toEqual({ from: 400, to: 900 });
  });

  it("stops at the high end of the full range and keeps its width", () => {
    expect(pannedRange({ from: 3000, to: 3500 }, FULL, 5, true)).toEqual({ from: 3500, to: 4000 });
  });

  it("leaves a view that shows the whole range where it is", () => {
    expect(pannedRange(FULL, FULL, 0.3, true)).toEqual(FULL);
  });
});

describe("zooming with the wheel", () => {
  it("halves the width about the pointer on a left-to-right axis", () => {
    // 100 at the left edge of 0 to 200; the pointer is a quarter across, at 50.
    expect(wheelZoom({ from: 0, to: 200 }, { from: 0, to: 1000 }, 0.25, 0.5, false)).toEqual({ from: 25, to: 125 });
  });

  it("halves the width about the pointer on a reversed axis", () => {
    // The pointer is a quarter across a view of 2000 down to 1000, at 1750.
    expect(wheelZoom({ from: 1000, to: 2000 }, FULL, 0.25, 0.5, true)).toEqual({ from: 1375, to: 1875 });
  });

  it("doubles the width about the pointer when zooming out", () => {
    expect(wheelZoom({ from: 1000, to: 1200 }, { from: 0, to: 4000 }, 0.5, 2, false)).toEqual({ from: 900, to: 1300 });
  });

  it("stops zooming out at the full range", () => {
    expect(wheelZoom({ from: 1000, to: 3000 }, FULL, 0.5, 10, false)).toEqual(FULL);
  });

  it("keeps a zoom-out near an edge inside the full range", () => {
    expect(wheelZoom({ from: 400, to: 1000 }, FULL, 0, 2, false)).toEqual({ from: 400, to: 1600 });
  });

  it("stops zooming in at 1% of the full range", () => {
    expect(wheelZoom({ from: 1000, to: 1100 }, { from: 0, to: 4000 }, 0.5, 0.01, false)).toEqual({ from: 1030, to: 1070 });
  });
});

describe("the chart surface", () => {
  const plot = { left: 0, right: 100, width: 100 };
  function surface(view: Range, onZoom: (r: Range) => void) {
    const { container } = render(<ZoomSurface view={view} full={{ from: 0, to: 1000 }} reversed={false} plot={plot} onZoom={onZoom} onReset={() => {}}><svg /></ZoomSurface>);
    const el = container.firstElementChild as HTMLElement;
    el.getBoundingClientRect = () => ({ left: 0, width: 100, top: 0, height: 50, right: 100, bottom: 50, x: 0, y: 0, toJSON: () => ({}) });
    return { el };
  }

  it("moves the view as the pointer is dragged", () => {
    const calls: Range[] = [];
    const { el } = surface({ from: 200, to: 300 }, (r) => calls.push(r));
    fireEvent.pointerDown(el, { button: 0, clientX: 50, pointerId: 1 });
    fireEvent.pointerMove(el, { clientX: 60, pointerId: 1 });
    expect(calls).toEqual([{ from: 190, to: 290 }]);
  });

  it("does nothing when a drag starts on a view that shows the whole range", () => {
    const calls: Range[] = [];
    const { el } = surface({ from: 0, to: 1000 }, (r) => calls.push(r));
    fireEvent.pointerDown(el, { button: 0, clientX: 50, pointerId: 1 });
    fireEvent.pointerMove(el, { clientX: 60, pointerId: 1 });
    expect(calls).toEqual([]);
  });

  it("zooms to the selected range when the drag is made with Shift held", () => {
    const calls: Range[] = [];
    const { el } = surface({ from: 0, to: 1000 }, (r) => calls.push(r));
    fireEvent.pointerDown(el, { button: 0, clientX: 20, pointerId: 1, shiftKey: true });
    fireEvent.pointerMove(el, { clientX: 40, pointerId: 1 });
    fireEvent.pointerUp(el, { pointerId: 1 });
    expect(calls).toEqual([{ from: 200, to: 400 }]);
  });

  it("zooms about the pointer and stops the page scrolling when Ctrl is held on the wheel", () => {
    const calls: Range[] = [];
    const { el } = surface({ from: 0, to: 1000 }, (r) => calls.push(r));
    const notCancelled = fireEvent.wheel(el, { ctrlKey: true, deltaY: Math.log(0.5) / 0.002, clientX: 50 });
    expect(notCancelled).toBe(false);
    expect(calls).toEqual([{ from: 250, to: 750 }]);
  });

  it("leaves a plain wheel to scroll the page", () => {
    const calls: Range[] = [];
    const { el } = surface({ from: 0, to: 1000 }, (r) => calls.push(r));
    expect(fireEvent.wheel(el, { deltaY: 100, clientX: 50 })).toBe(true);
    expect(calls).toEqual([]);
  });
});
