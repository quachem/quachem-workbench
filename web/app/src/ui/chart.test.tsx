import { describe, expect, it } from "vitest";
import { dragRange, niceTicks, niceTop, tickLabel, zoomedOut } from "./chart";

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
