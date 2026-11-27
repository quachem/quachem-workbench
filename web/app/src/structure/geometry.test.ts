import { describe, expect, it } from "vitest";
import { guessBonds, project, rotate, type Vec3 } from "./geometry";

const WATER: Vec3[] = [[0, 0, 0.1173], [0, 0.7572, -0.4692], [0, -0.7572, -0.4692]];

describe("the structure view's geometry", () => {
  it("bonds water's oxygen to both hydrogens and not the hydrogens to each other", () => {
    expect(guessBonds(["O", "H", "H"], WATER)).toEqual([[0, 1], [0, 2]]);
  });

  it("turns a point a quarter turn about the vertical axis", () => {
    const [p] = rotate([[1, 0, 0], [-1, 0, 0]], Math.PI / 2, 0);
    expect(p!.map((v) => Number(v.toFixed(6)) + 0)).toEqual([0, 0, -1]);
  });

  it("fits the structure inside the view with its margin", () => {
    const points = project([[-2, 0, 0], [2, 1, 0]], 400, 40);
    expect(points.map((p) => [p.x, p.y])).toEqual([[40, 200], [360, 120]]);
  });
});
