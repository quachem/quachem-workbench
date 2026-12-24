// The NMR section of a set page (NMR plan, Task 22). The service averages each candidate's shifts over its conformers
// with Boltzmann weights (GET /sets/{set_id}/nmr) and ranks the candidates against the measured shifts saved with the
// set. The section lists each candidate's conformers with their weights or why they were left out, the averaged
// groups, and the ranking, and takes the measured shifts, which name no atoms because atom numbers differ between
// candidates.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useState } from "react";
import { Field, Hint, Panel } from "@/components/app/layout";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "../api/port";
import type { NmrCandidateAverage } from "../api/types";
import { useApi } from "../app/api-context";
import { parseShiftList, type Nucleus } from "../chem/nmrPeaks";
import { Marking } from "../ui/Badges";
import { TableScroll } from "../ui/TableScroll";

const NUCLEUS_NAME: Record<Nucleus, string> = { H: "1H", C: "13C" };
const ppm = (v: number | null | undefined) => (v === null || v === undefined ? "—" : v.toFixed(2));

function conformerNote(r: NmrCandidateAverage["conformers"][number]): string {
  if (r.excluded_reason) return `Left out: ${r.excluded_reason}`;
  if (r.duplicate_of !== null) return `The same structure as conformer ${r.duplicate_of}`;
  return r.weight === null ? "" : `${(r.weight * 100).toFixed(1)} %`;
}

/** The set's NMR section, or nothing for a set that is not an NMR set (the route answers 404 for those). */
export function NmrSetView({ setId }: { setId: string }) {
  const api = useApi();
  const client = useQueryClient();
  const ids = { measured: useId() };
  const [nucleus, setNucleus] = useState<Nucleus>("C");
  const average = useQuery({ queryKey: ["set", setId, "nmr"], queryFn: () => api.setNmr(setId), retry: false });
  const saved = useQuery({ queryKey: ["set", setId, "nmr-annotations"], queryFn: () => api.setNmrAnnotations(setId),
    retry: false, enabled: average.isSuccess });
  const [texts, setTexts] = useState<Record<Nucleus, string>>({ H: "", C: "" });
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!saved.data) return;
    const lines = (n: Nucleus) => (saved.data.measured[n] ?? []).map((v) => [v.value_ppm, v.label].filter(Boolean).join(" ")).join("\n");
    setTexts({ H: lines("H"), C: lines("C") });
  }, [saved.data]);
  if (average.error instanceof ApiError && average.error.status === 404) return null;
  if (!average.data) return null;
  const data = average.data;

  const saveMeasured = async () => {
    const toIn = (text: string) => parseShiftList(text).shifts.map((s) => ({ value_ppm: s.valuePpm, atoms: s.atoms, label: s.label }));
    try {
      setError(null);
      await api.saveSetNmrAnnotations(setId, { measured: { H: toIn(texts.H), C: toIn(texts.C) }, reference: "auto",
        base_updated_at: saved.data?.updated_at ?? null });
      await client.invalidateQueries({ queryKey: ["set", setId] });
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <Panel aria-labelledby="set-nmr-title">
      <h2 id="set-nmr-title" className="mb-1">NMR shifts</h2>
      <SegmentedControl label="Nucleus" name="set-nmr-nucleus" size="sm" className="my-1" value={nucleus}
        options={[{ value: "H" as Nucleus, label: "1H" }, { value: "C" as Nucleus, label: "13C" }]} onChange={setNucleus} />
      {data.candidates.map((c) => (
        <section key={c.name} aria-label={`Candidate ${c.name}`} className="mt-3">
          <h3 className="mb-1">{c.name}</h3>
          <TableScroll>
            <table className="w-full text-sm [&_td]:pr-3 [&_th]:pr-3 [&_th]:text-left" aria-label={`Conformers of ${c.name}`}>
              <thead><tr><th scope="col">Conformer</th><th scope="col">State</th>
                <th scope="col">{c.weights_from === "gibbs" ? "ΔG" : "ΔE"} (kJ/mol)</th><th scope="col">Weight</th></tr></thead>
              <tbody>{c.conformers.map((r) => (
                <tr key={r.conformer}><td>{r.conformer}</td><td>{r.state}</td>
                  <td>{r.relative_energy_kj_mol === null ? "—" : r.relative_energy_kj_mol.toFixed(2)}</td><td>{conformerNote(r)}</td></tr>))}</tbody>
            </table>
          </TableScroll>
          {c.weights_from && <Hint>Boltzmann weights from {c.weights_from === "gibbs" ? "Gibbs" : "electronic"} energies at {c.temperature_k} K.</Hint>}
          {c.warnings.map((w) => <Hint key={w} className="text-warning">{w}</Hint>)}
          {c.shifts ? (
            <TableScroll>
              <table className="mt-2 w-full text-sm [&_td]:pr-3 [&_th]:pr-3 [&_th]:text-left" aria-label={`Averaged ${NUCLEUS_NAME[nucleus]} shifts of ${c.name}`}>
                <thead><tr><th scope="col">Group</th><th scope="col">Count</th><th scope="col">Shielding (ppm)</th><th scope="col">Shift (ppm)</th></tr></thead>
                <tbody>{c.shifts.groups.filter((g) => g.element === nucleus).map((g) => (
                  <tr key={g.key}><td>{g.key}</td><td>{g.count}</td><td>{ppm(g.shielding_ppm)}</td><td>{ppm(g.shift_ppm)}</td></tr>))}</tbody>
              </table>
            </TableScroll>
          ) : <Hint>No conformer of {c.name} has finished with shieldings yet.</Hint>}
        </section>))}
      {data.ranking.length > 0 && (
        <TableScroll>
          <table className="mt-3 w-full text-sm [&_td]:pr-3 [&_th]:pr-3 [&_th]:text-left" aria-label="Candidates ranked against your measured shifts">
            <thead><tr><th scope="col">Nucleus</th><th scope="col">Candidate</th><th scope="col">Mean absolute difference (ppm)</th>
              <th scope="col">Largest (ppm)</th><th scope="col">Pairs</th></tr></thead>
            <tbody>{data.ranking.map((s) => (
              <tr key={`${s.nucleus}-${s.name}`}><td>{NUCLEUS_NAME[s.nucleus]}</td><td>{s.name}</td><td>{ppm(s.mae_ppm)}</td>
                <td>{ppm(s.max_abs_ppm)}</td><td>{s.paired}</td></tr>))}</tbody>
          </table>
        </TableScroll>)}
      {data.notes.map((n) => <Hint key={n}>{n}</Hint>)}
      <Field label={`Measured ${NUCLEUS_NAME[nucleus]} shifts`} htmlFor={ids.measured}>
        <Textarea id={ids.measured} rows={4} value={texts[nucleus]} onChange={(e) => setTexts({ ...texts, [nucleus]: e.target.value })}
          onBlur={() => void saveMeasured()} />
      </Field>
      <Hint>Type one shift per line, without atom numbers: atom numbers differ between candidates. The workbench saves the shifts with the set when you leave the field.</Hint>
      {error && <Marking as="p" tone="error" role="alert">{error}</Marking>}
      <Hint>{data.methods_sentences}</Hint>
      <Hint>These are gas-phase shifts. Measured shifts depend on the solvent, which these values do not include.</Hint>
    </Panel>
  );
}
