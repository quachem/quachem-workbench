// A reaction set's barrier table (GET /sets/{set_id}/reaction): the energy diagram, the forward,
// reverse and reaction energies, the rates, and whether the IRC connects the transition state to
// the reactants and products. The researcher's choices of thermochemistry, standard state, the
// Wigner correction and the unit are saved with the set.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Hint, Panel } from "@/components/app/layout";
import { SegmentedControl } from "@/components/ui/segmented-control";
import type { BarrierTable, ReactionAnnotationsIn } from "../api/types";
import { useApi } from "../app/api-context";
import { CopyBlock } from "../ui/CopyBlock";
import { ErrorNote, Marking } from "../ui/Badges";
import { TableScroll } from "../ui/TableScroll";

const KCAL = 4.184;
const VERDICT_TONE = { connects: "ok", differs: "error", "partly checked": "warning", "not checked": "warning" } as const;

function num(kj: number | null | undefined, unit: "kj" | "kcal"): string {
  if (kj === null || kj === undefined) return "—";
  return unit === "kcal" ? (kj / KCAL).toFixed(2) : kj.toFixed(1);
}

const W = 520;
const H = 240;

/** The energy diagram: one level per stage, joined by dashed lines, reactants at 0. */
export function EnergyDiagram({ table, unit }: { table: BarrierTable; unit: "kj" | "kcal" }) {
  const levels = table.diagram;
  if (levels.length < 2) return null;
  const values = levels.map((l) => l.relative_kj);
  const [lo, hi] = [Math.min(...values, 0), Math.max(...values, 0)];
  const y = (v: number) => 20 + (1 - (v - lo) / (hi - lo || 1)) * (H - 60);
  const step = W / levels.length;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Energy diagram (${table.diagram_quantity})`} className="w-full max-w-[520px]">
      {levels.map((l, i) => {
        const x0 = i * step + 12;
        const x1 = (i + 1) * step - 12;
        const next = levels[i + 1];
        return (
          <g key={l.role}>
            <line x1={x0} x2={x1} y1={y(l.relative_kj)} y2={y(l.relative_kj)} className="stroke-foreground" strokeWidth={3} />
            {next && <line x1={x1} x2={x1 + 24} y1={y(l.relative_kj)} y2={y(next.relative_kj)} className="stroke-muted-foreground" strokeDasharray="3 3" />}
            <text x={(x0 + x1) / 2} y={y(l.relative_kj) - 6} textAnchor="middle" className="fill-foreground text-[12px]">{num(l.relative_kj, unit)}</text>
            <text x={(x0 + x1) / 2} y={H - 10} textAnchor="middle" className="fill-muted-foreground text-[11px]">{l.label}</text>
          </g>
        );
      })}
    </svg>
  );
}

export function ReactionSetView({ setId }: { setId: string }) {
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
  const unitLabel = unit === "kcal" ? "kcal/mol" : "kJ/mol";
  const change = (patch: Partial<ReactionAnnotationsIn>) => c && save.mutate({ thermo: c.thermo, standard_state: c.standard_state,
    wigner: c.wigner, unit: c.unit, ...patch });
  return (
    <Panel aria-labelledby="reaction-title">
      <h2 id="reaction-title" className="mb-1">Barrier and reaction energy</h2>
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
      {t && t.rows.length > 0 && (
        <>
          <EnergyDiagram table={t} unit={unit} />
          <TableScroll>
            <table className="rows mt-2" aria-label={`Barriers in ${unitLabel}`}>
              <thead><tr><th>Quantity</th><th className="num">Forward barrier</th><th className="num">Reverse barrier</th><th className="num">Reaction</th></tr></thead>
              <tbody>
                {t.rows.map((r) => (
                  <tr key={r.quantity}>
                    <td>{r.quantity}</td><td className="num">{num(r.forward_kj, unit)}</td>
                    <td className="num">{num(r.reverse_kj, unit)}</td><td className="num">{num(r.reaction_kj, unit)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableScroll>
          <Hint>{unitLabel}. ΔE‡, ΔH‡ and ΔG‡ are the transition state's energy minus the reactants'; the reverse barrier is measured from the products.</Hint>
        </>
      )}
      {t && t.rates.length > 0 && (
        <ul className="my-2">
          {t.rates.map((r) => (
            <li key={r.direction}>{r.direction === "forward" ? "Forward" : "Reverse"} rate constant: {r.k.toPrecision(3)} {r.unit.replace("^-1", "⁻¹")}
              {r.half_life_s !== null && r.half_life_s !== undefined ? `, half-life ${r.half_life_s.toPrecision(3)} s` : ""}</li>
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
