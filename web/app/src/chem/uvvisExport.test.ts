import { describe, expect, it } from "vitest";
import results from "../api/mock/results.json";
import type { ResultOut } from "../api/types";
import { uvVisCsv, uvVisJcamp, uvVisStatesCsv } from "./uvvisExport";

const block = (results as unknown as Record<string, ResultOut>)["job-acetophenone-uvvis"]!.result.excited_states!;

describe("the UV-Vis files", () => {
  it("state the width, the shift and the phase in the CSV header and give 611 rows from 190 to 800 nm", () => {
    const lines = uvVisCsv("acetophenone", block, "CAM-B3LYP/def2-tzvp", 0.3, -0.2, true).trimEnd().split("\n");
    expect(lines.slice(0, 5)).toEqual([
      "# STAND-IN DATA: no calculation was run; these values must not be reported as results.",
      "# acetophenone: computed UV-Vis spectrum, CAM-B3LYP/def2-tzvp, IEF-PCM (ethanol); vibronic structure and specific interactions with the solvent, such as hydrogen bonds, are not modelled; epsilon in L mol-1 cm-1",
      "# Gaussian broadening, FWHM 0.3 eV, on the energy axis",
      "# Uniform energy shift -0.2 eV (an empirical adjustment)",
      "wavelength_nm,energy_ev,epsilon_l_per_mol_cm"]);
    expect([lines.length - 5, lines[5]!.split(",")[0], lines[lines.length - 1]!.split(",")[0]]).toEqual([611, "190.0", "800.0"]);
  });

  it("state the width and the shift in the JCAMP-DX labels", () => {
    const text = uvVisJcamp("acetophenone", block, "CAM-B3LYP/def2-tzvp", 0.45, 0, false);
    expect(text).toContain("##$QCW BROADENING=0.45 eV\n##$QCW SHIFT=0 eV\n");
    expect(text).toContain("$$ No energy shift");
  });

  it("list every state with its computed energy and orbital pairs in the states file", () => {
    const lines = uvVisStatesCsv("acetophenone", block, "CAM-B3LYP/def2-tzvp").trimEnd().split("\n");
    expect(lines[3]).toBe('1,singlet,4.000000,309.96,0,0.6000,true,"HOMO → LUMO (1.00)"');
  });
});
