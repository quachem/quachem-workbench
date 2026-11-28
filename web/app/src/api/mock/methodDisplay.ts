// The method and basis set as researchers write them, as the service writes method_display
// (src/qchem_workbench/core/methods.py), for the mock's jobs and its job-set comparison.
import basisJson from "./basis.json";
import methodsJson from "./methods.json";

export function methodDisplay(method: string, basis: string): string {
  const spec = (methodsJson as { methods: { name: string; display: string; basis_fixed: boolean }[] }).methods
    .find((m) => m.name === method);
  if (!spec) return `${method}/${basis}`;
  if (spec.basis_fixed) return spec.display;
  const shown = (basisJson as [string, string, string][]).find(([key]) => key === basis.toLowerCase())?.[1] ?? basis;
  return `${method === "hf" ? "HF" : spec.display}/${shown}`;
}
