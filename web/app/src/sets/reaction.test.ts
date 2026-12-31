import { describe, expect, it } from "vitest";
import type { BarrierTable } from "../api/types";
import { likelyRole, missing } from "./AssembleReactionDialog";
import { barriersCsv, scientific } from "./reaction";

const TABLE: BarrierTable = {
  set_id: "s", choices: { thermo: "rrho", standard_state: "1M", wigner: false }, members: [],
  rows: [{ quantity: "E", forward_kj: 209.98765, reverse_kj: null, reaction_kj: null, forward_from_complex_kj: 221.5 },
    { quantity: "G (RRHO)", forward_kj: 200.1, reverse_kj: 160.25, reaction_kj: 39.85, forward_from_complex_kj: null }],
  rates: [], imaginary_cm1: -1199.7, diagram: [], diagram_quantity: "G (RRHO)",
  connection: { verdict: "not checked", text: "The IRC was not followed.", forward: null, backward: null },
  refusal: null, warnings: [], notes: [], temperature_k: 298.15, pressure_pa: 101325, methods_sentences: "",
};

describe("the barrier table as a file", () => {
  it("holds the service's kJ/mol values, an empty cell for a value the service left out, and the choices they depend on", () => {
    expect(barriersCsv(TABLE)).toBe([
      "# Barriers and reaction energies in kJ/mol; gas-phase values",
      "# Standard state for Gibbs energies: 1 mol/L; temperature: 298.15 K",
      "# The IRC was not followed.",
      "quantity,forward_kj_mol,forward_from_reactant_complex_kj_mol,reverse_kj_mol,reaction_kj_mol",
      "E,209.9877,221.5000,,",
      "G (RRHO),200.1000,,160.2500,39.8500", ""].join("\n"));
  });
});

describe("choosing the jobs of a reaction set", () => {
  it("gives a transition-state job the transition state role once, then a reactant, then products", () => {
    expect(likelyRole({ task: "ts" }, [])).toBe("ts");
    expect(likelyRole({ task: "ts" }, [{ role: "ts" }])).toBe("reactant");
    expect(likelyRole({ task: "opt-freq" }, [{ role: "ts" }])).toBe("reactant");
    expect(likelyRole({ task: "opt-freq" }, [{ role: "ts" }, { role: "reactant" }])).toBe("product");
  });

  it("names what is missing until there is one transition state and a reactant with whole counts", () => {
    const ts = { role: "ts" as const, count: 1 };
    expect(missing([])).toBe("Choose the job that found the transition state.");
    expect(missing([ts, ts])).toBe("Give only one job the transition state role.");
    expect(missing([ts])).toBe("Choose at least one reactant.");
    expect(missing([ts, { role: "reactant", count: 1.5 }])).toBe("Each count is a whole number, 1 or more.");
    expect(missing([ts, { role: "reactant", count: 2 }])).toBeNull();
  });
});

describe("a rate constant", () => {
  it("shows three significant figures, with a power of ten when it is very small or very large", () => {
    expect([1.2e-18, 5.79e17, 0.0123, 42.13, 0].map(scientific)).toEqual(["1.20 × 10⁻¹⁸", "5.79 × 10¹⁷", "0.0123", "42.1", "0"]);
  });
});
