import { describe, expect, it } from "vitest";
import { relativeEnergies } from "./ScanView";

describe("the scan's energies", () => {
  it("are relative to the lowest converged point, in kJ/mol, and blank for a point without an energy", () => {
    const point = (e: number | null, converged = true) => ({ grid_index: [0], targets: [1], achieved: [1], energy_hartree: e,
      converged, steps: 3, coordinates_angstrom: null });
    const scan = { coordinates: [{ kind: "distance" as const, atoms: [1, 2], values: [1, 1.1, 1.2], unit: "angstrom" as const }],
      points: [point(-1.0), point(null, false), point(-0.99)], guess_point: 2, guess_warning: null, saddle_points: [] };
    const out = relativeEnergies(scan);
    expect(out[0]).toBe(0);
    expect(out[1]).toBeNull();
    expect(out[2]).toBeCloseTo(26.25499639479, 9);
  });
});
