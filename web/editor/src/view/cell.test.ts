import { describe, expect, it } from "vitest";
import { bondHalves, cellEdges, imageShifts, translation } from "./cell";

const CUBE = [[2, 0, 0], [0, 2, 0], [0, 0, 2]] as const;

describe("cell", () => {
  it("has twelve edges of the lattice vectors' lengths", () => {
    const edges = cellEdges(CUBE);
    expect(edges.length).toBe(12);
    expect(edges.every(([p, q]) => Math.hypot(q[0] - p[0], q[1] - p[1], q[2] - p[2]) === 2)).toBe(true);
  });

  it("lists images only along periodic directions", () => {
    expect(imageShifts([1, 1, 1], [true, true, false]).length).toBe(8);
    expect(imageShifts([1, 0, 0], [true, true, true])).toEqual([[-1, 0, 0], [1, 0, 0]]);
  });

  it("splits a bond across a face into two half-bonds that meet the images", () => {
    // Atom a at x = 0.1 bonds to the image of b (x = 1.9) one cell back along a.
    const halves = bondHalves([0.1, 0, 0], [1.9, 0, 0], CUBE, [-1, 0, 0]);
    const rounded = halves.map((half) => half.map((p) => p.map((v) => Math.round(v * 1e9) / 1e9 + 0)));
    expect(rounded).toEqual([[[0.1, 0, 0], [0, 0, 0]], [[1.9, 0, 0], [2, 0, 0]]]);
    expect(translation(CUBE, [1, -1, 0])).toEqual([2, -2, 0]);
  });
});
