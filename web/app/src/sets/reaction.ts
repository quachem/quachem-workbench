// The words for a reaction set's roles, and its barrier table as a file.
import type { BarrierTable, ReactionRole } from "../api/types";
import { STUB_EXPORT_LINE } from "../chem/export";

export const ROLES: readonly ReactionRole[] = ["reactant", "ts", "product", "reactant-complex", "product-complex"];
export const ROLE_LABEL: Record<ReactionRole, string> = { reactant: "Reactant", ts: "Transition state", product: "Product",
  "reactant-complex": "Reactant complex", "product-complex": "Product complex" };

/** Three significant figures, with a power of ten outside 0.001 to 100,000: 1.20 × 10⁻¹⁸. */
export function scientific(v: number): string {
  if (v === 0 || (Math.abs(v) >= 1e-3 && Math.abs(v) < 1e5)) return String(Number(v.toPrecision(3)));
  const [mantissa, power] = v.toExponential(2).split("e") as [string, string];
  return `${mantissa} × 10${[...String(Number(power))].map((c) => (c === "-" ? "⁻" : "⁰¹²³⁴⁵⁶⁷⁸⁹"[Number(c)])).join("")}`;
}

const cell = (v: number | null | undefined) => (v === null || v === undefined ? "" : v.toFixed(4));

/** The service's barrier table in kJ/mol, with the choices and the notes the numbers depend on. */
export function barriersCsv(table: BarrierTable, stub = false): string {
  return [
    ...(stub ? [`# ${STUB_EXPORT_LINE}`] : []),
    "# Barriers and reaction energies in kJ/mol; gas-phase values",
    `# Standard state for Gibbs energies: ${table.choices.standard_state === "1M" ? "1 mol/L" : "1 atm"}`
      + (table.temperature_k ? `; temperature: ${table.temperature_k} K` : ""),
    ...[...table.warnings, table.connection.text].filter((w) => w !== "").map((w) => `# ${w}`),
    "quantity,forward_kj_mol,forward_from_reactant_complex_kj_mol,reverse_kj_mol,reaction_kj_mol",
    ...table.rows.map((r) => [r.quantity, cell(r.forward_kj), cell(r.forward_from_complex_kj), cell(r.reverse_kj), cell(r.reaction_kj)].join(",")),
  ].join("\n") + "\n";
}
