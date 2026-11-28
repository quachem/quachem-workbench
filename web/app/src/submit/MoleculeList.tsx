// The list mode of the new-job form: the molecules of a job set written as one list, a line for each,
// instead of one form section for each. A line is "name, SMILES" (the name may hold commas), "name<TAB>SMILES" or a bare SMILES
// string, which the molecule's formula names after the service has checked it. Every row goes through
// the same check as the SMILES field (POST /molecules/check), shown beside the row in compact form.
// Molecules that came in as XYZ (a file, a sketch) cannot be written as a line; they are listed
// below the text and kept, after the molecules of the list, so switching back to one molecule per row
// loses none. Changing the SMILES string of a line makes it a new molecule (charge and origin reset).
import { useQueries } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { Fieldset, Hint } from "@/components/app/layout";
import { Textarea } from "@/components/ui/textarea";
import type { CheckOut } from "../api/types";
import { useApi } from "../app/api-context";
import { Marking } from "../ui/Badges";
import { emptyMolecule, type DraftMolecule } from "./draft";
import { CHECK_DELAY_MS, useAfterQuietTime } from "./SmilesField";

/** A molecule of the list; `line` is its line in the text, counting the empty lines, from 1. */
export interface ListRow { name: string; smiles: string; line: number }

/**
 * Reads the list: one molecule on each non-empty line. A SMILES string never contains a comma or a
 * tab, so a line is split at its last tab when it has one and otherwise at its last comma; the name
 * before the split may hold commas. A problem names its line, and that line is not a row.
 */
export function parseMoleculeList(text: string): { rows: ListRow[]; problems: string[] } {
  const rows: ListRow[] = [];
  const problems: string[] = [];
  text.split(/\r?\n/).forEach((raw, i) => {
    const line = raw.trim();
    if (line === "") return;
    const cut = line.includes("\t") ? line.lastIndexOf("\t") : line.lastIndexOf(",");
    if (cut < 0) { rows.push({ name: "", smiles: line, line: i + 1 }); return; }
    const name = line.slice(0, cut).trim();
    const smiles = line.slice(cut + 1).trim();
    if (smiles === "") problems.push(`Line ${i + 1} has no SMILES string; write a name, a comma and one SMILES string.`);
    else rows.push({ name, smiles, line: i + 1 });
  });
  return { rows, problems };
}

/** The list text for molecules already in the form: "name, SMILES", which the last comma splits again. */
export function listText(molecules: readonly DraftMolecule[]): string {
  return molecules.filter((m) => m.kind === "smiles" && m.text.trim() !== "").map((m) => {
    const name = m.name.trim();
    return name === "" ? m.text.trim() : `${name}, ${m.text.trim()}`;
  }).join("\n");
}

/**
 * The molecules the rows stand for. A molecule already in the form with the same SMILES string keeps
 * its other settings (its charge, where it came from). A row whose SMILES string differs from every
 * molecule in the form is a new molecule: its charge and origin start afresh, and the hint of the list
 * says so. A row without a name takes the formula once the service has checked its SMILES string.
 */
export function moleculesFromRows(rows: readonly ListRow[], formulas: ReadonlyMap<string, string>,
  previous: readonly DraftMolecule[]): DraftMolecule[] {
  const free = previous.filter((m) => m.kind === "smiles");
  return rows.map((row) => {
    const same = (m: DraftMolecule) => m.text.trim() === row.smiles;
    const at = row.name === "" ? free.findIndex((m) => same(m) && m.nameTyped !== true)
      : free.findIndex((m) => same(m) && m.name.trim() === row.name) >= 0 ? free.findIndex((m) => same(m) && m.name.trim() === row.name)
        : free.findIndex(same);
    const base = at >= 0 ? free.splice(at, 1)[0] : undefined;
    if (row.name === "") {
      const formula = formulas.get(row.smiles) ?? "";
      if (base !== undefined && base.name.trim() !== "") return base;
      return { ...(base ?? { ...emptyMolecule(), origin: "Typed in the list of molecules" }), kind: "smiles" as const, text: row.smiles, name: formula,
        nameTyped: false, nameNote: "Name taken from the formula. Type a name to use your own." };
    }
    if (base !== undefined && base.name.trim() === row.name) return base;
    return { ...(base ?? { ...emptyMolecule(), origin: "Typed in the list of molecules" }), kind: "smiles" as const, text: row.smiles, name: row.name,
      nameTyped: true, nameNote: undefined };
  });
}

function result(smiles: string, settled: boolean, answer: { data?: CheckOut; isError: boolean }): string {
  if (!settled || (answer.data === undefined && !answer.isError)) return "Checking...";
  if (answer.isError) return "Could not be checked just now";
  const a = answer.data!;
  if (!a.ok) return a.problems[0]?.message ?? "RDKit cannot read this SMILES string";
  const dot = a.fragments > 1 ? `; ${a.fragments} separate molecules, so add each with One molecule per row` : "";
  return `${a.formula ?? smiles}${dot}`;
}

export function MoleculeList({ molecules, onChange, onProblems, onLines }: { molecules: readonly DraftMolecule[];
  onChange: (molecules: DraftMolecule[]) => void;
  /** The list's own problems (a line with no SMILES string), which keep the form from being sent. */
  onProblems?: (problems: string[]) => void;
  /** The line of each molecule that is written in the list, in the molecules' order. */
  onLines?: (lines: number[]) => void }) {
  const api = useApi();
  const [text, setText] = useState(() => listText(molecules));
  const settledText = useAfterQuietTime(text, CHECK_DELAY_MS);
  const parsed = useMemo(() => parseMoleculeList(text), [text]);
  const settled = useMemo(() => parseMoleculeList(settledText), [settledText]);
  const unique = useMemo(() => [...new Set(settled.rows.map((r) => r.smiles))], [settled]);
  const checks = useQueries({ queries: unique.map((smiles) => ({ queryKey: ["smiles-check", smiles],
    queryFn: ({ signal }: { signal: AbortSignal }) => api.checkSmiles(smiles, signal), staleTime: Infinity, retry: false })) });
  const answers = new Map(unique.map((s, i) => [s, checks[i]!] as const));
  const formulas = new Map([...answers].flatMap(([s, q]) => q.data?.ok && q.data.formula ? [[s, q.data.formula] as const] : []));
  const kept = molecules.filter((m) => m.kind !== "smiles");
  // The draft follows the list: each change of the text or of a formula that names a bare row.
  const latest = useRef(molecules);
  latest.current = molecules;
  const formulaKey = JSON.stringify([...formulas]);
  useEffect(() => {
    const next = [...moleculesFromRows(parsed.rows, formulas, latest.current), ...latest.current.filter((m) => m.kind !== "smiles")];
    if (JSON.stringify(next) !== JSON.stringify(latest.current)) onChange(next);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `formulas` is rebuilt every render; formulaKey stands for it
  }, [parsed, formulaKey]);
  useEffect(() => { onProblems?.(parsed.problems); }, [parsed.problems.join("\n")]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { onLines?.(parsed.rows.map((r) => r.line)); }, [parsed.rows.map((r) => r.line).join(",")]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => onProblems?.([]), []); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <Fieldset legend="Molecules">
      <Textarea aria-label="Molecules, one per line" className="font-mono" rows={8} spellCheck={false} value={text}
        onChange={(e) => setText(e.target.value)} placeholder={"acetaldehyde, CC=O\nvinyl alcohol, C=CO\noxirane, C1CO1"} />
      <Hint>Write each molecule on its own line as a name, a comma and a SMILES string, or as a name, a tab and a SMILES
        string. The SMILES string is the text after the last comma (or the last tab), so a name may contain commas. A line
        with only a SMILES string is named by its formula. If you change the SMILES string of a line, the molecule counts as
        a new one, and its charge and its origin are reset.</Hint>
      {parsed.problems.length > 0 && (
        <Marking as="ul" tone="error" role="alert" className="list-disc pl-8">{parsed.problems.map((p) => <li key={p}>{p}</li>)}</Marking>
      )}
      {parsed.rows.length > 0 && (
        <ul aria-label="Checked molecules" className="m-0 mt-2 list-none space-y-1 p-0 text-sm">
          {parsed.rows.map((row, i) => {
            const q = answers.get(row.smiles);
            const bad = q?.data !== undefined && !q.data.ok;
            return (
              <li key={`${i}-${row.smiles}`} className="flex flex-wrap gap-x-3">
                <span className="font-medium">{row.name || formulas.get(row.smiles) || "(named by its formula)"}</span>
                <span className="font-mono text-muted-foreground">{row.smiles}</span>
                <span className={bad ? "text-destructive" : "text-muted-foreground"}>
                  {result(row.smiles, settled.rows.some((r) => r.smiles === row.smiles), q ?? { isError: false })}</span>
              </li>
            );
          })}
        </ul>
      )}
      {kept.length > 0 && (
        <>
          <Hint>These molecules have 3D structures that cannot be written as a line. They stay in the job set, after the molecules of the list.</Hint>
          <ul aria-label="Molecules kept as they are" className="m-0 list-none space-y-1 p-0 text-sm">
            {kept.map((m, i) => <li key={`${i}-${m.name}`}><span className="font-medium">{m.name}</span>{m.origin ? `: ${m.origin}` : ""}</li>)}
          </ul>
        </>
      )}
    </Fieldset>
  );
}
