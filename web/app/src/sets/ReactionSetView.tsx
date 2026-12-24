// A reaction set's barrier table (GET /sets/{set_id}/reaction): the energy diagram, the forward,
// reverse and reaction energies, the rates, and whether the IRC connects the transition state to
// the reactants and products. Every number is the service's; the page converts it to the chosen
// unit. The researcher's choices of thermochemistry, standard state, the Wigner correction and the
// unit are saved with the set.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Download } from "lucide-react";
import { Hint, Panel } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { SegmentedControl } from "@/components/ui/segmented-control";
import type { BarrierTable, JobOut, ReactionAnnotationsIn } from "../api/types";
import { useApi } from "../app/api-context";
import { CopyBlock } from "../ui/CopyBlock";
import { ErrorNote, Marking, StateBadge } from "../ui/Badges";
import { niceTicks, tickLabel, useMeasuredWidth } from "../ui/chart";
import { downloadText } from "../ui/download";
import { TableScroll } from "../ui/TableScroll";
import { UnvalidatedNotes } from "../ui/UnvalidatedNotes";
import { barriersCsv, ROLE_LABEL, scientific } from "./reaction";

const KCAL = 4.184;
const VERDICT_TONE = { connects: "ok", differs: "error", "partly checked": "warning", "not checked": "warning" } as const;

type Unit = "kj" | "kcal";
const UNIT_LABEL = { kj: "kJ/mol", kcal: "kcal/mol" } as const;

const inUnit = (kj: number, unit: Unit) => (unit === "kcal" ? kj / KCAL : kj);

function num(kj: number | null | undefined, unit: Unit): string {
  if (kj === null || kj === undefined) return "—";
  return inUnit(kj, unit).toFixed(unit === "kcal" ? 2 : 1).replace(/^-(0\.0+)$/, "$1").replace("-", "−");
}

const H = 280;
const PAD = { left: 62, right: 12, top: 26, bottom: 44 };

/** The energy diagram: one level per stage, joined by dashed lines, with the reactants at 0. */
export function EnergyDiagram({ table, unit }: { table: BarrierTable; unit: Unit }) {
  const [box, W] = useMeasuredWidth(560, 280);
  const levels = table.diagram;
  if (levels.length < 2) return null;
  const values = levels.map((l) => inUnit(l.relative_kj, unit));
  const [low, high] = [Math.min(...values, 0), Math.max(...values, 0)];
  const ticks = niceTicks(low, high, 5).map((t) => (Math.abs(t) < 1e-9 ? 0 : t));
  const y = (v: number) => PAD.top + ((high - v) / (high - low || 1)) * (H - PAD.top - PAD.bottom);
  const step = (W - PAD.left - PAD.right) / levels.length;
  const gap = Math.min(18, step * 0.14);
  const middle = PAD.top + (H - PAD.top - PAD.bottom) / 2;
  const label = `Energy diagram (${table.diagram_quantity}, relative to the reactants): `
    + levels.map((l) => `${l.label.toLowerCase()} ${num(l.relative_kj, unit)}`).join(", ") + ` ${UNIT_LABEL[unit]}.`;
  return (
    <div ref={box} className="spectrum my-2 max-w-2xl">
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" aria-label={label}>
        {ticks.map((t) => (
          <g key={t}>
            <line className="grid" x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} />
            <text className="tick" x={PAD.left - 7} y={y(t) + 4} textAnchor="end">{tickLabel(t).replace("-", "−")}</text>
          </g>
        ))}
        <line className="axis" x1={PAD.left} x2={PAD.left} y1={PAD.top} y2={H - PAD.bottom} />
        <text className="tick" x={14} y={middle} transform={`rotate(-90 14 ${middle})`} textAnchor="middle">
          {`Relative ${table.diagram_quantity} (${UNIT_LABEL[unit]})`}</text>
        {levels.map((l, i) => {
          const x0 = PAD.left + i * step + gap;
          const x1 = PAD.left + (i + 1) * step - gap;
          const next = levels[i + 1];
          const words = l.label.split(" ");
          return (
            <g key={l.role}>
              <line x1={x0} x2={x1} y1={y(values[i]!)} y2={y(values[i]!)} className="stroke-brand" strokeWidth={3} />
              {next && <line x1={x1} x2={x1 + 2 * gap} y1={y(values[i]!)} y2={y(values[i + 1]!)} className="stroke-muted-foreground" strokeDasharray="3 3" />}
              <text x={(x0 + x1) / 2} y={y(values[i]!) - 7} textAnchor="middle" className="fill-foreground text-[12px] font-medium">{num(l.relative_kj, unit)}</text>
              {words.map((w, k) => <text key={w} className="tick" x={(x0 + x1) / 2} y={H - PAD.bottom + 18 + k * 14} textAnchor="middle">{w}</text>)}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

/** The set's molecules with the part each plays, and what its job found. */
function Members({ table, jobs }: { table: BarrierTable; jobs: readonly JobOut[] }) {
  return (
    <TableScroll>
      <table className="rows mt-2" aria-label="Molecules of the reaction">
        <thead><tr><th>Molecule</th><th>Role</th><th className="num">Count</th><th>State</th><th>Stationary point</th><th className="num">E (hartree)</th></tr></thead>
        <tbody>
          {table.members.map((m) => {
            const job = jobs.find((j) => j.job_id === m.job_id);
            return (
              <tr key={m.job_id}>
                <td><Link to="/jobs/$jobId" params={{ jobId: m.job_id }}>{m.name}</Link></td>
                <td>{ROLE_LABEL[m.role]}</td>
                <td className="num">{m.count}</td>
                <td className="min-w-40">{job ? <StateBadge job={job} /> : m.state}</td>
                <td>{m.stationary_point ?? "—"}</td>
                <td className="num">{m.energy_hartree?.toFixed(6) ?? "—"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </TableScroll>
  );
}

export function ReactionSetView({ setId, name = setId, jobs = [], standIn = false }: {
  setId: string; name?: string; jobs?: readonly JobOut[]; standIn?: boolean;
}) {
  const api = useApi();
  const queryClient = useQueryClient();
  const choices = useQuery({ queryKey: ["set", setId, "reaction-choices"], queryFn: () => api.reactionAnnotations(setId) });
  const table = useQuery({ queryKey: ["set", setId, "reaction", choices.data?.updated_at ?? null],
    queryFn: () => api.reactionTable(setId), enabled: !!choices.data });
  const save = useMutation({ mutationFn: (body: ReactionAnnotationsIn) => api.saveReactionAnnotations(setId, body),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["set", setId] }) });
  const c = choices.data;
  const t = table.data;
  const unit = c?.unit ?? "kj";
  const unitLabel = UNIT_LABEL[unit];
  const notes = [...new Map(jobs.flatMap((j) => j.unvalidated).map((n) => [n.key, n])).values()];
  const complex = t?.rows.some((r) => r.forward_from_complex_kj !== null && r.forward_from_complex_kj !== undefined) ?? false;
  const change = (patch: Partial<ReactionAnnotationsIn>) => c && save.mutate({ thermo: c.thermo, standard_state: c.standard_state,
    wigner: c.wigner, unit: c.unit, ...patch });
  return (
    <Panel aria-labelledby="reaction-title">
      <h2 id="reaction-title" className="mb-1">Barrier and reaction energy</h2>
      <UnvalidatedNotes notes={notes} />
      <ErrorNote error={choices.error ?? table.error ?? save.error} />
      {c && (
        <div className="my-2 flex flex-wrap gap-4">
          <SegmentedControl label="Gibbs energy" value={c.thermo} onChange={(v) => change({ thermo: v })}
            options={[{ value: "rrho", label: "RRHO" }, { value: "qrrho", label: "Quasi-RRHO" }]} />
          <SegmentedControl label="Standard state" value={c.standard_state} onChange={(v) => change({ standard_state: v })}
            options={[{ value: "1atm", label: "1 atm" }, { value: "1M", label: "1 mol/L" }]} />
          <SegmentedControl label="Unit" value={c.unit} onChange={(v) => change({ unit: v })}
            options={[{ value: "kj", label: "kJ/mol" }, { value: "kcal", label: "kcal/mol" }]} />
          <label className="flex items-center gap-2 self-end pb-1">
            <input type="checkbox" checked={c.wigner} onChange={(e) => change({ wigner: e.target.checked })} />
            Wigner tunnelling correction
          </label>
        </div>
      )}
      {t?.refusal && <Marking as="p" tone="error" role="alert">{t.refusal}</Marking>}
      {t?.warnings.map((w) => <Marking key={w} as="p" tone="warning" role="note">{w}</Marking>)}
      {t && <Members table={t} jobs={jobs} />}
      {t && t.rows.length > 0 && (
        <>
          <EnergyDiagram table={t} unit={unit} />
          <TableScroll>
            <table className="rows mt-2" aria-label={`Barriers in ${unitLabel}`}>
              <thead><tr><th>Quantity</th><th className="num">Forward barrier</th>{complex && <th className="num">From the reactant complex</th>}<th className="num">Reverse barrier</th><th className="num">Reaction</th></tr></thead>
              <tbody>
                {t.rows.map((r) => (
                  <tr key={r.quantity}>
                    <td>{r.quantity}</td><td className="num">{num(r.forward_kj, unit)}</td>
                    {complex && <td className="num">{num(r.forward_from_complex_kj, unit)}</td>}
                    <td className="num">{num(r.reverse_kj, unit)}</td><td className="num">{num(r.reaction_kj, unit)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableScroll>
          <Hint>{unitLabel}. ΔE‡, ΔH‡ and ΔG‡ are the transition state's energy minus the reactants'; the reverse barrier is measured from the products.</Hint>
          <Button type="button" variant="outline" className="mt-2" onClick={() => downloadText(`${name}-barriers.csv`, barriersCsv(t, standIn), "text/csv")}>
            <Download />Download the barriers (CSV)</Button>
        </>
      )}
      {t && t.rates.length > 0 && (
        <ul className="my-2">
          {t.rates.map((r) => (
            <li key={r.direction}>{r.direction === "forward" ? "Forward" : "Reverse"} rate constant: {scientific(r.k)} {r.unit.replaceAll("^-1", "⁻¹")}
              {r.half_life_s !== null && r.half_life_s !== undefined ? `, half-life ${scientific(r.half_life_s)} s` : ""}</li>
          ))}
        </ul>
      )}
      {t?.connection.text && <Marking as="p" tone={VERDICT_TONE[t.connection.verdict]} role="note">{t.connection.text}</Marking>}
      {t?.notes.map((n) => <Hint key={n}>{n}</Hint>)}
      {t?.methods_sentences && (
        <>
          <h3 className="mt-4 mb-2">Methods sentences for the barrier</h3>
          <CopyBlock label="barrier methods sentences" text={t.methods_sentences}
            className="methods rounded-md bg-head px-3 py-2 leading-relaxed">{t.methods_sentences}</CopyBlock>
        </>
      )}
    </Panel>
  );
}
