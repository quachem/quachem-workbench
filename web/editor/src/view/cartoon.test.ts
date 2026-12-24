import { describe, expect, it } from "vitest";
import { cartoonGeometry, crossSection, segments, SIDES, vertexCount, type CartoonResidue } from "./cartoon";

const residue = (x: number, over: Partial<CartoonResidue> = {}): CartoonResidue => ({
  ca: [x, 0, 0], o: [x, 1, 0], chain: "A", secondary: "none", colour: "#ffffff", ...over,
});

describe("cartoon", () => {
  it("test_segment_breaks_at_a_chain_gap", () => {
    const chain = [residue(0), residue(3.8), residue(7.6), residue(20), residue(23.8)];
    expect(segments(chain).map((run) => run.length)).toEqual([3, 2]);
  });

  it("breaks at a change of chain and leaves out a lone residue", () => {
    const chain = [residue(0), residue(3.8), residue(7.6, { chain: "B" })];
    expect(segments(chain).map((run) => run.length)).toEqual([2]);
  });

  it("test_a_strand_ends_in_an_arrowhead", () => {
    expect(crossSection("strand", 0, true)[0]).toBeCloseTo(1.1);
    expect(crossSection("strand", 1, true)[0]).toBe(0);
    expect(crossSection("strand", 0.5, false)[0]).toBe(0.6);
    expect(crossSection("helix", 0.5, false)[0]).toBeGreaterThan(crossSection("none", 0.5, false)[0]);
  });

  it("test_vertex_count_bounded_per_residue", () => {
    const chain = Array.from({ length: 10 }, (_, i) => residue(3.8 * i, { secondary: i < 5 ? "helix" : "strand" }));
    const geometry = cartoonGeometry(chain);
    expect(geometry.getAttribute("position").count).toBe(vertexCount(10));
    expect(vertexCount(10) / 10).toBeLessThanOrEqual(6 * SIDES);
  });
});
