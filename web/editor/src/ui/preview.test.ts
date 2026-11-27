import { describe, expect, it } from "vitest";
import type { PreviewOut } from "../api/types";
import type { Vec3 } from "../view/viewer";
import { previewMove, previewValue, valueFromDrag } from "./preview";

const round = (points: Vec3[]) => points.map((p) => p.map((c) => Number(c.toFixed(6)) + 0));

const H2: Vec3[] = [[0, 0, 0], [0, 0, 0.74]];
const STRETCH: PreviewOut = { kind: "distance", current: 0.74, atoms: [1], origin: [0, 0, 0], axis: [0, 0, 1], sign: 1 };

// Four atoms with dihedral 1-2-3-4 at 90 degrees, rotating atom 4 about the 2-3 bond (the x axis).
const CHAIN: Vec3[] = [[0, 1, 0], [0, 0, 0], [1, 0, 0], [1, 0, 1]];
const TWIST: PreviewOut = { kind: "dihedral", current: 90, atoms: [3], origin: [0, 0, 0], axis: [1, 0, 0], sign: 1 };

describe("previews", () => {
  it("moves the far atom along the bond to show a new distance", () => {
    expect(round(previewValue(H2, STRETCH, 1.0))).toEqual([[0, 0, 0], [0, 0, 1]]);
  });
  it("rotates the far side about the middle bond to show a new dihedral", () => {
    expect(round(previewValue(CHAIN, TWIST, 180))).toEqual([[0, 1, 0], [0, 0, 0], [1, 0, 0], [1, -1, 0]]);
  });
  it("takes the short way round when a dihedral crosses 180 degrees", () => {
    expect(round(previewValue(CHAIN, { ...TWIST, current: 170 }, -170))).toEqual(round(previewValue(CHAIN, { ...TWIST, current: 170 }, 190)));
  });
  it("turns 100 pixels of upward drag into 1 Å more length", () => {
    expect(valueFromDrag(STRETCH, -100)).toBe("1.740");
  });
  it("never offers a distance shorter than 0.3 Å or an angle outside 1 to 180 degrees", () => {
    expect(valueFromDrag(STRETCH, 1000)).toBe("0.300");
    expect(valueFromDrag({ ...STRETCH, kind: "angle", current: 104.5 }, -1000)).toBe("180.0");
  });
  it("translates only the dragged atoms", () => {
    expect(previewMove(H2, [1], [1, 0, 0])).toEqual([[0, 0, 0], [1, 0, 0.74]]);
  });
});
