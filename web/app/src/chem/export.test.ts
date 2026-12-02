import { describe, expect, it } from "vitest";
import results from "../api/mock/results.json";
import shared from "../../../../tests/fixtures/step-failed-summary.json";
import type { JobOut, ResultOut } from "../api/types";
import { frequenciesCsv, moleculeXyz, resultSummaryText } from "./export";
import { scaleModes } from "./spectrum";

// The stub engine's result for the water fixture (scripts/make_mock_results.py).
const water = (results as unknown as Record<string, ResultOut>)["job-water"]!;
const notMinimum = (results as unknown as Record<string, ResultOut>)["job-not-minimum"]!;
const job = { job_id: "job-water", name: "water", task: "opt-freq", method: "r2scan-3c",
  basis: "def2-mtzvpp", provisional_defaults: ["method", "scf_conv_tol"] } as JobOut;

describe("exports for a paper", () => {
  it("writes the final structure as an XYZ file", () => {
    expect(moleculeXyz(water.result.final_molecule!, "water  r2SCAN-3c\nfinal")).toBe(
      "3\nwater r2SCAN-3c final\n" +
      "O      0.00000000     0.00000000     0.11730000\n" +
      "H      0.00000000     0.75720000    -0.46920000\n" +
      "H      0.00000000    -0.75720000    -0.46920000\n");
  });

  it("states the gas phase, the dipole, the orbitals and the provisional defaults", () => {
    const text = resultSummaryText(job, water, { scf_conv_tol: "SCF convergence threshold" });
    expect(text).toContain("All results are gas-phase values.\n");
    expect(text).toContain("Electronic energy: -76.1305314079 hartree\n");
    expect(text).toContain("Dipole moment about the centre of mass: 0.5850 D (x -0.1450, y -0.3750, z -0.4250 D)\n");
    expect(text).toContain("HOMO: -0.320400 hartree (-8.719 eV)\nLUMO: 0.038400 hartree (1.045 eV)\n" +
      "HOMO-LUMO gap: 9.763 eV\n");
    expect(text).toContain("Provisional defaults, pending a chemist's review: method, SCF convergence threshold.\n");
  });

  it("labels a stub-engine result as stand-in data and lists no references", () => {
    const text = resultSummaryText(job, water);
    expect(text.split("\n")[1]).toBe("STAND-IN DATA. Stand-in data: no calculation was run. The " +
      "workbench's stub engine wrote these values to show how the app works; they must not be " +
      "reported as results.");
    expect(text).not.toContain("References");
  });

  it("marks a structure that is not a minimum as the command line does", () => {
    expect(resultSummaryText(job, notMinimum)).toContain("NOT A MINIMUM: 1 imaginary frequency (412i cm⁻¹)\n");
  });

  it("writes the frequencies with the scale factor and line width used", () => {
    expect(frequenciesCsv(scaleModes([1636.55, -20], [79.2, 1], 0.96), 0.96, 10)).toBe(
      "# Harmonic frequencies and IR intensities; gas-phase values\n" +
      "# Scale factor 0.96 (chosen by the researcher); Lorentzian line width 10 cm-1 for display only\n" +
      "mode,harmonic_cm1,scaled_cm1,intensity_km_mol,imaginary\n" +
      "1,1636.55,1571.088,79.2,false\n2,-20,-19.2,1,true\n");
  });
});

describe("the summary of a job whose UV-Vis step failed", () => {
  it("opens with the lines the paper bundle's summary opens with (tests/fixtures/step-failed-summary.json)", () => {
    const failure = { ...shared.failure, suggestions: [] };
    const kept = { ...water, summary: { ...water.summary, status: "failed", failure, ground_state_kept: true } } as ResultOut;
    expect(resultSummaryText(job, kept).split("\n").slice(1, 3)).toEqual(shared.lines_after_the_first);
  });
});
