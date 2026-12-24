// The NMR tab of a job (NMR plan, Task 21). The service converts the result's shieldings into 1H and 13C shifts with
// the conversion the researcher chose (GET /jobs/{job_id}/nmr) and averages equivalent atoms; the tab draws one stick
// per group on a ppm axis that runs from high to low, lists the groups beside the structure, and pairs the measured
// shifts the researcher types or loads with the computed groups (chem/nmr.ts, the service's rules). The measured
// shifts, the merges and splits of groups and the conversion are saved with the job a second after each change.
import { SegmentedControl } from "@/components/ui/segmented-control";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useCallback, useId, useMemo, useState, type ChangeEvent } from "react";
import { Field, Fieldset, Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { SelectBox, SelectBoxItem } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import type { JobOut, NmrAnnotationsOut, NmrShiftsMatchOut, ResultOut } from "../api/types";
import { useApi } from "../app/api-context";
import { matchShifts, regroup, type MeasuredShift, type ShiftGroup } from "../chem/nmr";
import { parsePeakFile, parseShiftList, type Nucleus } from "../chem/nmrPeaks";
import { atomName, StructureSlot } from "../structure/StructureSlot";
import { Marking } from "../ui/Badges";
import { downloadText } from "../ui/download";
import { saveText, useSavedNmr } from "./useSavedIr";
import { TableScroll } from "../ui/TableScroll";

const NUCLEUS_NAME: Record<Nucleus, string> = { H: "1H", C: "13C" };
/** The ppm axis of each nucleus, high to low (NMR plan, Global Constraints). */
const AXIS: Record<Nucleus, { from: number; to: number; step: number }> = { H: { from: 12, to: 0, step: 2 },
  C: { from: 220, to: 0, step: 20 } };
const W = 640;
const H = 180;
const PAD = { left: 20, right: 20, top: 12, bottom: 40 };

const REASON: Record<string, string> = {
  single: "One atom",
  symmetry: "Averaged by symmetry",
  methyl: "Averaged: the three hydrogens of a methyl group rotate quickly",
  "symmetry and methyl": "Averaged: methyl groups related by symmetry",
  researcher: "Changed by you",
};

const ppm = (v: number | null | undefined) => (v === null || v === undefined ? "—" : v.toFixed(2));
const listText = (shifts: { value_ppm: number; atoms?: number[]; label?: string }[]) =>
  shifts.map((s) => [s.value_ppm, (s.atoms ?? []).length ? (s.atoms ?? []).map((a) => a + 1).join(",") : "", s.label ?? ""]
    .filter((x) => x !== "").join(" ")).join("\n");

/** The sentence that says how the nucleus's shifts were obtained. */
export function conversionText(view: NmrShiftsMatchOut, nucleus: Nucleus): string {
  const c = view.conversions[nucleus];
  const name = NUCLEUS_NAME[nucleus];
  if (!c) return `No ${name} shifts yet: only shieldings are shown.`;
  if (c.kind === "tms") return `${name} shifts are relative to tetramethylsilane optimised and computed at ${view.level}.`;
  const sign = (x: number, d: number) => `${x < 0 ? "−" : ""}${Math.abs(x).toFixed(d)}`;
  const error = c.kind === "regression" && c.loo_rmsd_ppm != null && c.n
    ? `, with a leave-one-out RMSD of ${c.loo_rmsd_ppm.toFixed(2)} ppm over the ${c.n} shifts it was fitted to` : "";
  const whose = c.kind === "published" ? `published by ${c.citation}`
    : `fitted by the workbench to the measured shifts of DELTA50${error}`;
  return `${name} shifts come from the linear regression δ = (σ − ${sign(c.intercept, 2)})/(${sign(c.slope, 4)}) ${whose}.`;
}

export function NmrView({ job, out }: { job: JobOut; out: ResultOut }) {
  const api = useApi();
  const client = useQueryClient();
  const ids = { measured: useId(), file: useId(), reference: useId() };
  const molecule = out.result.final_molecule!;
  const [nucleus, setNucleus] = useState<Nucleus>("H");
  const [reference, setReference] = useState("auto");
  const [texts, setTexts] = useState<Record<Nucleus, string>>({ H: "", C: "" });
  const [merges, setMerges] = useState<number[][]>([]);
  const [splits, setSplits] = useState<number[]>([]);
  const [numbered, setNumbered] = useState(true);
  const [hovered, setHovered] = useState<string | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [fileProblems, setFileProblems] = useState<string[]>([]);

  const view = useQuery({ queryKey: ["job-nmr", job.job_id, reference], queryFn: () => api.jobNmr(job.job_id, reference),
    retry: false });
  const apply = useCallback((record: NmrAnnotationsOut) => {
    setTexts({ H: listText(record.measured.H ?? []), C: listText(record.measured.C ?? []) });
    setMerges(record.merges);
    setSplits(record.splits);
    setReference(record.reference);
    setNucleus(record.nucleus_view);
  }, []);
  const saved = useSavedNmr(job.job_id, apply);

  const parsed = useMemo(() => ({ H: parseShiftList(texts.H), C: parseShiftList(texts.C) }), [texts]);
  const save = (change: Partial<{ texts: typeof texts; merges: number[][]; splits: number[]; reference: string;
    nucleus: Nucleus }>) => {
    const t = change.texts ?? texts;
    const toIn = (shifts: MeasuredShift[]) => shifts.map((s) => ({ value_ppm: s.valuePpm, atoms: s.atoms, label: s.label }));
    saved.schedule({ measured: { H: toIn(parseShiftList(t.H).shifts), C: toIn(parseShiftList(t.C).shifts) },
      merges: change.merges ?? merges, splits: change.splits ?? splits, reference: change.reference ?? reference,
      nucleus_view: change.nucleus ?? nucleus });
    // The service's groups follow the saved merges and splits; read them again once the save is through.
    setTimeout(() => void client.invalidateQueries({ queryKey: ["job-nmr", job.job_id] }), 1500);
  };

  const data = view.data;
  const groups: ShiftGroup[] = useMemo(() => {
    if (!data) return [];
    try {
      return regroup(data.atoms, data.groups as ShiftGroup[], merges, splits);
    } catch {
      return data.groups as ShiftGroup[];
    }
  }, [data, merges, splits]);
  const shown = groups.filter((g) => g.element === nucleus);
  const computed = shown.filter((g) => g.shift_ppm !== null).map((g) => ({ key: g.key, atoms: g.atoms, shiftPpm: g.shift_ppm! }));
  const pairing = useMemo(() => {
    const measured = parsed[nucleus].shifts;
    if (measured.length === 0 || computed.length === 0) return { result: null, error: null };
    try {
      return { result: matchShifts(measured, computed), error: null };
    } catch (e) {
      return { result: null, error: (e as Error).message };
    }
  }, [parsed, nucleus, computed]);

  if (view.isPending) return <p>Reading the shifts…</p>;
  if (view.isError || !data) return <Marking as="p" tone="error" role="alert">The workbench could not read the shifts:
    {" "}{(view.error as Error | null)?.message}</Marking>;

  const highlight = new Set(groups.filter((g) => g.key === hovered || selected.includes(g.key)).flatMap((g) => g.atoms));
  const axis = AXIS[nucleus];
  const x = (v: number) => PAD.left + (axis.from - v) / (axis.from - axis.to) * (W - PAD.left - PAD.right);
  const tallest = Math.max(1, ...shown.map((g) => g.count));
  const y = (count: number) => H - PAD.bottom - count / tallest * (H - PAD.top - PAD.bottom);
  const ticks = Array.from({ length: Math.round((axis.from - axis.to) / axis.step) + 1 }, (_, i) => axis.from - i * axis.step);
  const measured = parsed[nucleus].shifts;
  const sameElement = selected.length >= 2 && new Set(selected.map((k) => groups.find((g) => g.key === k)?.element)).size === 1;

  const changeTexts = (value: string) => { const next = { ...texts, [nucleus]: value }; setTexts(next); save({ texts: next }); };
  const loadFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const read = parsePeakFile(file.name, await file.text(), nucleus);
    setFileProblems(read.problems);
    if (read.shifts.length) changeTexts(listText(read.shifts.map((s) => ({ value_ppm: s.valuePpm, atoms: s.atoms, label: s.label }))));
  };
  const split = (atom: number) => { const next = [...splits, atom]; setSplits(next); save({ splits: next }); };
  const merge = () => {
    const atoms = selected.map((k) => groups.find((g) => g.key === k)!.atoms[0]!);
    const next = [...merges, atoms];
    setMerges(next);
    setSelected([]);
    save({ merges: next });
  };
  const exportFile = async (format: "csv" | "jcamp") => {
    const text = await api.jobNmrExport(job.job_id, nucleus, format);
    downloadText(`${job.name}-nmr-${NUCLEUS_NAME[nucleus]}.${format === "csv" ? "csv" : "jdx"}`, text,
      format === "csv" ? "text/csv" : "chemical/x-jcamp-dx");
  };
  const atomsText = (atoms: number[]) => atoms.map((a) => atomName(molecule.elements, a)).join(", ");

  return (
    <div className="spectrum">
      <div className="grid grid-cols-[repeat(auto-fit,minmax(340px,1fr))] gap-4">
        <div>
          <SegmentedControl label="Nucleus" name="nmr-nucleus" size="sm" className="my-1" value={nucleus}
            options={[{ value: "H" as Nucleus, label: "1H" }, { value: "C" as Nucleus, label: "13C" }]}
            onChange={(n) => { setNucleus(n); save({ nucleus: n }); }} />
          <Field label="Shifts from" htmlFor={ids.reference}>
            <SelectBox value={reference} onValueChange={(r) => { setReference(r); save({ reference: r }); }}>
              <SelectBoxItem value="auto">Automatic</SelectBoxItem>
              <SelectBoxItem value="tms">TMS at the same level</SelectBoxItem>
              <SelectBoxItem value="regression">Fitted regression</SelectBoxItem>
              {data.published.map((p) => <SelectBoxItem key={p.id} value={`published:${p.id}`}>Published: {p.citation}</SelectBoxItem>)}
            </SelectBox>
          </Field>
          <p className="my-1">{conversionText(data, nucleus)}</p>
          {data.reference_state === "failed" && (
            <Button type="button" size="sm" variant="outline" onClick={async () => {
              await api.submitNmrReference(job.job_id);
              await client.invalidateQueries({ queryKey: ["job-nmr", job.job_id] });
            }}>Compute the TMS reference again</Button>)}
          <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" className="mt-2"
            aria-label={`Predicted ${NUCLEUS_NAME[nucleus]} spectrum of ${job.name}, ${shown.length} groups, ${axis.from} to ${axis.to} ppm`}>
            <line x1={PAD.left} x2={W - PAD.right} y1={H - PAD.bottom} y2={H - PAD.bottom} className="axis" stroke="currentColor" />
            {ticks.map((t) => (
              <text key={t} x={x(t)} y={H - PAD.bottom + 16} textAnchor="middle" fontSize="14" fill="var(--text)">{t}</text>))}
            <text x={W / 2} y={H - 2} textAnchor="middle" fontSize="14" fill="var(--text)">Chemical shift (ppm)</text>
            {measured.filter((m) => m.valuePpm <= axis.from && m.valuePpm >= axis.to).map((m, i) => (
              <line key={`m${i}`} x1={x(m.valuePpm)} x2={x(m.valuePpm)} y1={H - PAD.bottom} y2={y(1)} className="measured"
                stroke="var(--measured, currentColor)" strokeDasharray="4 3" />))}
            {shown.filter((g) => g.shift_ppm !== null).map((g) => (
              <line key={g.key} x1={x(g.shift_ppm!)} x2={x(g.shift_ppm!)} y1={H - PAD.bottom} y2={y(g.count)}
                stroke="var(--accent)" strokeWidth={g.key === hovered || selected.includes(g.key) ? 4 : 2}>
                <title>{`${g.key}: ${ppm(g.shift_ppm)} ppm, ${g.count} ${g.count === 1 ? "atom" : "atoms"}`}</title></line>))}
          </svg>
          <TableScroll>
            <table className="mt-2 w-full text-sm [&_td]:pr-3 [&_th]:pr-3 [&_th]:text-left">
              <caption className="sr-only">Computed {NUCLEUS_NAME[nucleus]} groups</caption>
              <thead><tr><th scope="col">Group</th><th scope="col">Atoms</th><th scope="col">Count</th>
                <th scope="col">Shielding (ppm)</th><th scope="col">Shift (ppm)</th><th scope="col"><span className="sr-only">Change</span></th></tr></thead>
              <tbody>
                {shown.map((g) => (
                  <tr key={g.key} aria-selected={selected.includes(g.key)} title={REASON[g.reason] ?? g.reason}
                    className={selected.includes(g.key) ? "bg-brand-tint" : undefined}
                    onMouseEnter={() => setHovered(g.key)} onMouseLeave={() => setHovered(null)}
                    onFocus={() => setHovered(g.key)} onBlur={() => setHovered(null)}
                    onClick={() => setSelected((s) => s.includes(g.key) ? s.filter((k) => k !== g.key) : [...s, g.key])}>
                    <td>{g.key}</td><td>{atomsText(g.atoms)}</td><td>{g.count}</td><td>{ppm(g.shielding_ppm)}</td><td>{ppm(g.shift_ppm)}</td>
                    <td>{g.atoms.length > 1 && <Button type="button" size="sm" variant="ghost"
                      onClick={(e) => { e.stopPropagation(); split(g.atoms[g.atoms.length - 1]!); }}>Split</Button>}</td>
                  </tr>))}
              </tbody>
            </table>
          </TableScroll>
          {sameElement && <Button type="button" size="sm" variant="outline" className="mt-1" onClick={merge}>Merge the selected groups</Button>}
          <Hint>Choose rows to merge them. Split puts the last atom of a group in a group of its own. Both are saved with the job.</Hint>
          {/* The notes about the other nucleus wait until the researcher switches to it. */}
          {[...data.notes, ...data.warnings].filter((n) => !n.includes(NUCLEUS_NAME[nucleus === "H" ? "C" : "H"]))
            .map((n) => <Hint key={n}>{n}</Hint>)}
          <div className="mt-2 flex flex-wrap gap-2">
            <Button type="button" size="sm" variant="outline" onClick={() => void exportFile("csv")}><Download />Download the shifts (CSV)</Button>
            <Button type="button" size="sm" variant="outline" onClick={() => void exportFile("jcamp")}><Download />Download the peak table (JCAMP-DX)</Button>
          </div>
        </div>
        <div>
          <StructureSlot molecule={molecule} label={`Structure of ${job.name}`} numbered={numbered} highlight={highlight}
            onAtomClick={(atom) => {
              const g = groups.find((x) => x.atoms.includes(atom));
              if (g) { setNucleus(g.element === "C" ? "C" : g.element === "H" ? "H" : nucleus); setSelected([g.key]); }
            }} />
          <label className="mt-1 flex items-center gap-2"><input type="checkbox" checked={numbered}
            onChange={(e) => setNumbered(e.target.checked)} />Show atom numbers</label>
          <Fieldset legend={`Measured ${NUCLEUS_NAME[nucleus]} shifts`}>
            <Field label={`Measured ${NUCLEUS_NAME[nucleus]} shifts`} htmlFor={ids.measured}>
              <Textarea id={ids.measured} rows={5} value={texts[nucleus]} onChange={(e) => changeTexts(e.target.value)} />
            </Field>
            <Hint>Type one shift per line. Add atom numbers after a shift to assign it, for example 2.09 5,6,7. Atom numbers are shown on the structure.</Hint>
            {parsed[nucleus].problems.map((p) => <Hint key={p} className="text-warning">{p}</Hint>)}
            <Field label="Load a peak list (JCAMP-DX, TopSpin peaklist.xml or CSV)" htmlFor={ids.file}>
              <input id={ids.file} type="file" accept=".jdx,.dx,.jcamp,.xml,.csv,.txt" onChange={(e) => void loadFile(e)} />
            </Field>
            {fileProblems.map((p) => <Hint key={p} className="text-warning">{p}</Hint>)}
            {saved.state.kind !== "idle" && <Hint role="status">{saveText(saved.state, "NMR data")}</Hint>}
          </Fieldset>
          {pairing.error && <Marking as="p" tone="error" role="alert">{pairing.error}</Marking>}
          {pairing.result && (<>
            <TableScroll>
              <table className="w-full text-sm [&_td]:pr-3 [&_th]:pr-3 [&_th]:text-left" aria-label="Measured shifts and the computed shifts they pair with">
                <thead><tr><th scope="col">Measured (ppm)</th><th scope="col">Group</th><th scope="col">Computed (ppm)</th>
                  <th scope="col">Difference (ppm)</th><th scope="col">Paired</th></tr></thead>
                <tbody>{pairing.result.pairs.map((p, i) => (
                  <tr key={i}><td>{ppm(p.measured.valuePpm)}{p.measured.label ? ` ${p.measured.label}` : ""}</td>
                    <td>{p.groupKey ? atomsText(groups.find((g) => g.key === p.groupKey)?.atoms ?? []) || p.groupKey : "—"}</td>
                    <td>{ppm(p.computedPpm)}</td><td>{p.differencePpm === null ? "—" : `${p.differencePpm >= 0 ? "+" : ""}${p.differencePpm.toFixed(2)}`}</td>
                    <td>{p.how}</td></tr>))}</tbody>
              </table>
            </TableScroll>
            {pairing.result.maePpm !== null && <p className="my-1">Mean absolute difference {pairing.result.maePpm.toFixed(2)} ppm over{" "}
              {pairing.result.pairs.filter((p) => p.differencePpm !== null).length} pairs; largest {pairing.result.maxAbsPpm!.toFixed(2)} ppm.</p>}
            <Hint>Shifts without atom numbers are paired in order of their values. Treat this pairing as a reading aid; an assignment needs your own evidence, such as 2D spectra.</Hint>
          </>)}
        </div>
      </div>
    </div>
  );
}
