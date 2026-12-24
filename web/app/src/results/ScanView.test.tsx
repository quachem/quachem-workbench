import { readFileSync } from "node:fs";
import { join } from "node:path";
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

describe("the scan and IRC charts", () => {
  // Read from the source, because both charts draw the same corner and neither is exported.
  it.each(["ScanView.tsx", "TsView.tsx"])("%s writes the unit above the plot, clear of the top tick's label", (file) => {
    const source = readFileSync(join(process.cwd(), "src/results", file), "utf8");
    const top = Number(/PAD = \{[^}]*top: (\d+)/.exec(source)![1]);
    const unit = Number(/y=\{(\d+)\} className="[^"]*">kJ\/mol</.exec(source)![1]);
    expect(top + 4 - unit).toBeGreaterThan(12); // the tick's baseline is 4 below the plot's top; the text is 11 px high
  });
});
