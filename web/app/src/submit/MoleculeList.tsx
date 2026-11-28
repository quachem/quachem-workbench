// The list mode of the new-job form: the molecules of a job set written as one list, a line for each,
// instead of one form section for each. A line is "name, SMILES", "name<TAB>SMILES" or a bare SMILES
// string, which the molecule's formula names after the service has checked it. Every row goes through
// the same check as the SMILES field (POST /molecules/check), shown beside the row in compact form.
// Molecules that came in as XYZ (a file, a sketch) cannot be written as a line; they are listed
// below the text and kept, so switching back to one molecule per row loses none.
import { useQueries } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { Fieldset, Hint } from "@/components/app/layout";
import { Textarea } from "@/components/ui/textarea";
import type { CheckOut } from "../api/types";
import { useApi } from "../app/api-context";
import { Marking } from "../ui/Badges";
import { emptyMolecule, type DraftMolecule } from "./draft";
import { CHECK_DELAY_MS, useAfterQuietTime } from "./SmilesField";

export interface ListRow { name: string; smiles: string }

/** Reads the list: one molecule on each non-empty line. A problem names its line, and that line is not a row. */
export function parseMoleculeList(text: string): { rows: ListRow[]; problems: string[] } {
  const rows: ListRow[] = [];
  const problems: string[] = [];
  text.split(/\r?\n/).forEach((raw, i) => {
    const line = raw.trim();
    if (line === "") return;
    const separator = line.includes("\t") ? "\t" : line.includes(",") ? "," : null;
    if (separator === null) { rows.push({ name: "", smiles: line }); return; }
    const fields = line.split(separator).map((f) => f.trim());
    if (fields.length !== 2) {
      problems.push(`Line ${i + 1} has ${fields.length} fields; write a name, a comma and one SMILES string.`);
    } else if (fields[1] === "") {
      problems.push(`Line ${i + 1} has no SMILES string; write a name, a comma and one SMILES string.`);
    } else rows.push({ name: fields[0]!, smiles: fields[1]! });
  });
  return { rows, problems };
}

/** The list text for molecules already in the form; a name with a comma is separated by a tab. */
export function listText(molecules: readonly DraftMolecule[]): string {
  return molecules.filter((m) => m.kind === "smiles" && m.text.trim() !== "").map((m) => {
    const name = m.name.trim();
    return name === "" ? m.text.trim() : `${name}${name.includes(",") ? "\t" : ", "}${m.text.trim()}`;
  }).join("\n");
}

/**
 * The molecules the rows stand for. A molecule already in the form with the same SMILES string keeps
 * its other settings (its charge, where it came from); a row without a name takes the formula once
 * the service has checked its SMILES string.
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

export function MoleculeList({ molecules, onChange, onProblems }: { molecules: readonly DraftMolecule[];
  onChange: (molecules: DraftMolecule[]) => void;
  /** The list's own problems (a line with three fields), which keep the form from being sent. */
  onProblems?: (problems: string[]) => void }) {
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
  useEffect(() => () => onProblems?.([]), []); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <Fieldset legend="Molecules">
      <Textarea aria-label="Molecules, one per line" className="font-mono" rows={8} spellCheck={false} value={text}
        onChange={(e) => setText(e.target.value)} placeholder={"acetaldehyde, CC=O\nvinyl alcohol, C=CO\noxirane, C1CO1"} />
      <Hint>Write each molecule on its own line as a name, a comma and a SMILES string, or as a name, a tab and a SMILES
        string. A line with only a SMILES string is named by its formula.</Hint>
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
          <Hint>These molecules have 3D structures that cannot be written as a line. They stay in the job set.</Hint>
          <ul aria-label="Molecules kept as they are" className="m-0 list-none space-y-1 p-0 text-sm">
            {kept.map((m, i) => <li key={`${i}-${m.name}`}><span className="font-medium">{m.name}</span>{m.origin ? `: ${m.origin}` : ""}</li>)}
          </ul>
        </>
      )}
    </Fieldset>
  );
}
