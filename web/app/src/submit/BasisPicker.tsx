// The basis set for a method that does not fix its own. The select offers the curated sets, with the
// method's default first, and "Other basis set..." opens a search over every name the engine accepts
// (GET /api/v1/basis-sets). Once the molecules are known, the chosen name is checked against their
// elements (POST /api/v1/basis-sets/check), and a refused basis set blocks Submit with the check's message.
import { useQueries, useQuery } from "@tanstack/react-query";
import { useEffect, useId, useState } from "react";
import { Field, Hint } from "@/components/app/layout";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import type { BasisOut, MethodOut } from "../api/types";
import { useApi } from "../app/api-context";
import { Marking } from "../ui/Badges";
import type { DraftMolecule } from "./draft";

const OTHER = "__other__";

/** The element symbols an XYZ text names, in order of first appearance. */
export function xyzElements(text: string): string[] {
  const found = new Set<string>();
  for (const line of text.split(/\r?\n/)) {
    const p = line.trim().split(/\s+/);
    if (p.length >= 4 && /^[A-Za-z]{1,3}$/.test(p[0]!) && p.slice(1, 4).every((v) => Number.isFinite(Number(v)))) {
      found.add(p[0]![0]!.toUpperCase() + p[0]!.slice(1).toLowerCase());
    }
  }
  return [...found];
}

/** The element symbols of a Hill formula such as C2H6O. */
export function formulaElements(formula: string): string[] {
  return [...new Set(formula.match(/[A-Z][a-z]?/g) ?? [])];
}

/** The elements of every molecule on the form: read from XYZ text, and for SMILES from the service's check. */
export function useMoleculeElements(molecules: readonly DraftMolecule[]): string[] {
  const api = useApi();
  const smiles = [...new Set(molecules.filter((m) => m.kind === "smiles" && m.text.trim() !== "").map((m) => m.text.trim()))];
  const checks = useQueries({ queries: smiles.map((text) => ({
    queryKey: ["smiles-check", text], queryFn: () => api.checkSmiles(text), staleTime: Infinity, retry: false,
  })) });
  const found = new Set<string>();
  for (const m of molecules) if (m.kind === "xyz") xyzElements(m.text).forEach((e) => found.add(e));
  for (const c of checks) if (c.data?.ok && c.data.formula) formulaElements(c.data.formula).forEach((e) => found.add(e));
  return [...found].sort();
}

function useDebounced(value: string, ms: number): string {
  const [later, setLater] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setLater(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return later;
}

export function BasisPicker({ value, method, curated, molecules, onChange, onProblem, problemLabel = "Basis set" }: {
  value: string | null; method: Pick<MethodOut, "default_basis">; curated: readonly BasisOut[]; molecules: readonly DraftMolecule[];
  onChange: (basis: string | null) => void; onProblem?: (message: string | null) => void;
  /** What the problem message starts with, such as "UV-Vis basis set" when the picker serves a UV-Vis step. */
  problemLabel?: string;
}) {
  const api = useApi();
  const ids = { select: useId(), search: useId(), matches: useId() };
  const inList = value === null || curated.some((b) => b.name === value);
  const [searching, setSearching] = useState(!inList);
  const defaultDisplay = curated.find((b) => b.name === method.default_basis)?.display ?? method.default_basis;
  const elements = useMoleculeElements(molecules);
  const effective = value ?? method.default_basis;
  const query = useDebounced(value ?? "", 150);
  const found = useQuery({ queryKey: ["basis-sets", query], queryFn: () => api.basisSets(query), enabled: searching && query !== "",
    staleTime: Infinity });
  // The check waits as long as the search does, so a name still being typed raises no alert.
  const wanted = `${effective}|${elements.join(" ")}`;
  const checked = useDebounced(wanted, 250);
  const [checkName, checkElements] = checked.split("|") as [string, string];
  const settled = checked === wanted;
  const check = useQuery({ queryKey: ["basis-check", checkName, checkElements], queryFn: () => api.checkBasis(checkName, checkElements.split(" ")),
    enabled: checkElements !== "", staleTime: Infinity });
  const refused = settled && check.data && !check.data.ok ? check.data.message : null;
  useEffect(() => { onProblem?.(refused ? `${problemLabel}: ${refused}` : null); }, [refused, onProblem, problemLabel]);
  useEffect(() => () => onProblem?.(null), [onProblem]);
  const others = curated.filter((b) => b.name !== method.default_basis);
  return (
    <>
      <Field label="Basis set" htmlFor={ids.select}>
        <NativeSelect id={ids.select} value={searching ? OTHER : value ?? ""}
          onChange={(e) => {
            if (e.target.value === OTHER) { setSearching(true); return; }
            setSearching(false);
            onChange(e.target.value || null);
          }}>
          <NativeSelectOption value="">{defaultDisplay} (default, provisional)</NativeSelectOption>
          {others.map((b) => <NativeSelectOption key={b.name} value={b.name}>{b.display}</NativeSelectOption>)}
          <NativeSelectOption value={OTHER}>Other basis set...</NativeSelectOption>
        </NativeSelect>
      </Field>
      <Hint>The list of basis sets offered first is provisional, pending a chemist's review.</Hint>
      {searching && (
        <>
          <Field label="Search basis sets" htmlFor={ids.search}>
            <Input id={ids.search} className="font-mono" value={value ?? ""} autoComplete="off" aria-controls={ids.matches}
              onChange={(e) => onChange(e.target.value.trim() || null)} />
          </Field>
          <Hint>Type part of a name, such as 6-31g or cc-pvdz. The workbench uses the name exactly as you type it.</Hint>
          {found.data && found.data.matches.length > 0 && (
            <ul id={ids.matches} aria-label="Matching basis sets" className="m-0 mt-1 max-h-48 list-none overflow-auto rounded-md border border-border p-0">
              {found.data.matches.map((b) => (
                <li key={b.name}>
                  <button type="button" className="w-full cursor-pointer border-0 bg-transparent px-2 py-1 text-left font-mono hover:bg-brand-tint"
                    onClick={() => onChange(b.name)}>{b.display}</button>
                </li>
              ))}
            </ul>
          )}
          {found.data && found.data.matches.length === 0 && <Hint>No basis set name contains {query}.</Hint>}
        </>
      )}
      {refused && <Marking as="p" tone="error" role="alert">{refused}</Marking>}
      {settled && check.data?.ok && <Hint role="status">{check.data.message}</Hint>}
    </>
  );
}
