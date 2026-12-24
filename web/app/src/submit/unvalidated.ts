// The notes of unvalidated capabilities for the job on the form, from the service
// (POST /api/v1/validation-status/check), so the researcher reads them before submitting.
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import type { UnvalidatedCapability } from "../api/types";
import { useApi } from "../app/api-context";
import { buildJobInput, DEFAULT_SCAN, DEFAULT_TS, tomlString, type MoleculeEntry } from "./jobInput";
import { propertySteps, scanProblems, type Draft } from "./draft";

/** The job input the check reads: the form's calculation and every molecule that has a structure, or
 *  methane while none has, so the method's and the task's notes show before a molecule is entered. Every step
 *  that adds a note is part of it: the UV-Vis and NMR steps, the transition-state search and the scan. A number the
 *  form cannot use yet is left at its default here, so a half-typed field does not hide the notes. */
export function checkInput(d: Draft): string {
  // A script job carries the custom-script note whatever it runs, so the check needs only the [script] table.
  if (d.mode === "script") return `[script]\nfile = ${tomlString(d.script?.fileName || "script.py")}\n`;
  const molecules: MoleculeEntry[] = d.molecules
    .filter((m) => m.text.trim() !== "" && !(m.kind === "smiles" && m.text.includes(".")))
    .map((m, i) => ({ name: `molecule-${i + 1}`,
      source: m.kind === "smiles" ? { kind: "smiles", smiles: m.text.trim() } : { kind: "xyz", xyz: m.text },
      charge: /^[+-]?\d+$/.test(m.charge.trim()) ? Number(m.charge) : null }));
  const entries = molecules.length > 0 ? molecules : [{ name: "molecule-1", source: { kind: "smiles", smiles: "C" }, charge: null } as MoleculeEntry];
  const { uvVis, nmr } = propertySteps(d);
  const number = (x: number | null) => (x !== null && Number.isFinite(x) ? x : null);
  const scan = d.scan ?? DEFAULT_SCAN;
  return buildJobInput({ task: d.task, method: d.method, basis: d.basis }, entries,
    uvVis && { ...uvVis, states: number(uvVis.states), minWavelengthNm: number(uvVis.minWavelengthNm) }, nmr,
    { ts: d.ts ?? DEFAULT_TS, scan: scanProblems(scan).length === 0 ? scan : DEFAULT_SCAN });
}

function useDebounced(value: string, ms: number): string {
  const [later, setLater] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setLater(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return later;
}

/** The notes for the draft; a check the service refuses shows none, because the form explains the mistake. */
export function useUnvalidatedNotes(d: Draft): UnvalidatedCapability[] {
  const api = useApi();
  let text = "";
  try { text = checkInput(d); } catch { text = ""; }
  const input = useDebounced(text, 300);
  const check = useQuery({ queryKey: ["unvalidated-check", input],
    queryFn: ({ signal }) => api.checkUnvalidated({ input_toml: input, files: {} }, signal),
    enabled: input !== "", retry: false, staleTime: Infinity, placeholderData: keepPreviousData });
  return check.isError ? [] : check.data?.unvalidated ?? [];
}
