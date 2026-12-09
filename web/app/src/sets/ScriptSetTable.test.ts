import { describe, expect, it } from "vitest";
import type { ScriptResultOut } from "../api/types";
import { scriptSetColumns } from "./ScriptSetTable";

const reported = (energies: string[], values: [string, string | null][]) => ({ result: { reported: {
  energies: energies.map((label) => ({ label, energy_hartree: -1, method: null })),
  values: values.map(([label, unit]) => ({ label, value: 1, unit })), structures: [] } } }) as unknown as ScriptResultOut;

describe("the columns of a set of script jobs", () => {
  it("has one column per energy label, then one per value label, in the order they first appear", () => {
    const columns = scriptSetColumns([reported(["Reactant", "Product"], [["Dipole", "D"]]), undefined,
      reported(["Product", "Transition state"], [["Converged", null], ["Dipole", "D"]])]);
    expect(columns.map((c) => c.header)).toEqual(["Reactant (hartree)", "Product (hartree)", "Transition state (hartree)",
      "Dipole (D)", "Converged"]);
  });
});
