// A job set's comparison as a ranking (spec section 2, job 2): which isomer is most stable, in one
// sentence, a bar chart of the relative energies and the table, ranked by G or by E. The service
// computes the comparison (core/isomers.py); this screen converts its kJ/mol values to the
// researcher's unit. ΔE+ZPE, ΔH and the populations are provisional (docs/decisions.md).
import { Link } from "@tanstack/react-router";
import { useId } from "react";
import { Hint, Panel } from "@/components/app/layout";
import type { IsomerGroup, IsomerRow } from "../api/types";
import { formatRelative, fromHartree, HARTREE_TO_KJ_PER_MOL, type EnergyUnit } from "../chem/units";
import { Marking } from "../ui/Badges";
import { TableScroll } from "../ui/TableScroll";

export type RankBy = "dG" | "dE";

export const PROVISIONAL_COLUMNS = "ΔE+ZPE, ΔH and the populations are provisional until a chemist " +
  "reviews how the workbench computes them.";
const PROVISIONAL_TIP = "Provisional until a chemist reviews how the workbench computes it.";

/** A Boltzmann population as a percentage; the command line prints the same (cli/job_cmds.py). */
export function populationText(value: number | null): string {
  if (value === null) return "";
  return value >= 0.0005 ? `${(value * 100).toFixed(1)}%` : "<0.1%";
}

function conditionsText(c: { temperature_k: number; pressure_pa: number }): string {
  const pressure = c.pressure_pa === 101325 ? "1 atm" : c.pressure_pa === 100000 ? "1 bar" : `${c.pressure_pa} Pa`;
  return `${c.temperature_k} K and ${pressure}`;
}

/** The rows in the chosen order: the service's order for its own ranking, otherwise by ΔE. */
export function rankedRows(group: IsomerGroup, by: RankBy): { row: IsomerRow; rank: number | null; value: number | null }[] {
  const key = (r: IsomerRow) => (by === "dG" ? r.delta_g_kj : r.delta_e_kj);
  const rows = by === group.rank_by ? group.rows
    : [...group.rows].sort((a, b) => (key(a) === null ? 1 : 0) - (key(b) === null ? 1 : 0) || (key(a) ?? 0) - (key(b) ?? 0));
  let rank = 0;
  return rows.map((row) => {
    const value = key(row);
    return { row, rank: value === null ? null : ++rank, value };
  });
}

export function Ranking({ group, unit, by, onBy }: { group: IsomerGroup; unit: EnergyUnit; by: RankBy;
  onBy: (by: RankBy) => void }) {
  const name = useId();
  const chosen: RankBy = group.rank_by === "dG" ? by : "dE";
  const ranked = rankedRows(group, chosen);
  const sentence = (chosen === "dG" ? group.sentences : group.sentences_e)?.[unit] ?? null;
  const convert = (kj: number) => fromHartree(kj / HARTREE_TO_KJ_PER_MOL, unit);
  const show = (kj: number | null) => (kj === null ? "" : formatRelative(convert(kj), unit));
  const isomers = group.lowest !== null;
  const formula = isomers ? group.rows.find((r) => r.formula !== null)?.formula : undefined;
  const lead = ranked[0]?.row;
  // A saddle point is never called most stable: it is only the lowest in E.
  const leadLabel = lead?.minimum_check.startsWith("not a minimum") ? "lowest E (not a minimum)" : "most stable";
  const mixedSpin = new Set(group.rows.flatMap((r) => (r.spin_state ? [r.spin_state] : []))).size > 1;
  const mixedStub = new Set(group.rows.filter((r) => r.formula !== null).map((r) => r.stand_in)).size > 1;
  return (
    <Panel aria-label={`Ranking, ${group.level_display}`}>
      <h2 className="mb-1">{isomers ? "Which isomer is most stable?" : "Relative energies"}</h2>
      <Hint className="mb-3">{formula ? `${formula}, ` : ""}{group.level_display}</Hint>
      {group.warnings.map((w) => <Marking as="p" key={w} tone="warning" role="note">{w}</Marking>)}
      {group.summary_note && <p className="my-2">{group.summary_note}</p>}
      {isomers && (
        <>
          {sentence && <p className="my-3 rounded-lg border-l-4 border-brand bg-head px-4 py-3 text-base font-semibold tracking-[-0.01em] text-foreground">{sentence}</p>}
          <fieldset className="my-3">
            <legend className="sr-only">Rank by</legend>
            <div className="flex flex-wrap items-center gap-4">
              <label className="flex items-center gap-2"><input type="radio" name={name} checked={chosen === "dG"}
                disabled={group.rank_by !== "dG"} onChange={() => onBy("dG")} /> Rank by Gibbs energy G (includes temperature and entropy)</label>
              <label className="flex items-center gap-2"><input type="radio" name={name} checked={chosen === "dE"}
                onChange={() => onBy("dE")} /> Rank by electronic energy E</label>
            </div>
            <Hint className="mt-2">E is the electronic energy of the structure.{group.conditions
              ? ` G adds the zero-point energy and the effect of temperature and entropy at ${conditionsText(group.conditions)}, so it is the better guide to which isomer dominates at that temperature.`
              : ` ${group.rank_by_reason ?? ""}`}</Hint>
          </fieldset>
          <EnergyChart bars={ranked.filter((r) => r.value !== null).map((r) => ({ name: r.row.name, value: convert(r.value!) }))}
            unit={unit} symbol={chosen === "dG" ? "G" : "E"} leadLabel={leadLabel} />
        </>
      )}
      <TableScroll>
        <table className="rows" aria-label={`Relative energies, ${group.level_display}`}>
          <thead><tr><th className="num">Rank</th><th>Molecule</th><th className="num">ΔE</th>
            <th className="num" title={PROVISIONAL_TIP}>ΔE+ZPE</th><th className="num">ΔG</th>
            <th className="num" title={PROVISIONAL_TIP}>ΔH</th><th className="num" title={PROVISIONAL_TIP}>Population</th>
            <th>Check</th></tr></thead>
          <tbody>
            {ranked.map(({ row: r, rank }) => (
              <tr key={r.job_id}>
                <td className="num">{rank ?? ""}{rank === 1 && isomers && <> <span className={leadLabel === "most stable" ? "ml-1 rounded-full bg-ok-bg px-2 py-0.5 font-sans text-xs text-ok"
                  : "ml-1 rounded-full bg-error-bg px-2 py-0.5 font-sans text-xs text-error"}>{leadLabel}</span></>}</td>
                <td><Link to="/jobs/$jobId" params={{ jobId: r.job_id }}>{r.name}</Link>
                  {mixedSpin && r.spin_state && <Hint as="span" className="block">{r.spin_state}</Hint>}
                  {mixedStub && r.stand_in && <span className="ml-2 rounded-full bg-standin-bg px-2 py-0.5 text-xs text-standin">stand-in values</span>}</td>
                <td className="num">{show(r.delta_e_kj)}</td>
                <td className="num">{show(r.delta_e_zpe_kj)}</td>
                <td className="num">{show(r.delta_g_kj)}</td>
                <td className="num">{show(r.delta_h_kj)}</td>
                <td className="num">{populationText(r.population)}</td>
                <td className={r.minimum_check.startsWith("not a minimum") ? "text-error" : undefined}>{r.minimum_check}
                  {r.note && r.note !== "no result yet" && <Hint as="span" className="block">{r.note}</Hint>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableScroll>
      <Hint className="mt-3">{PROVISIONAL_COLUMNS}</Hint>
      {group.population_note && <Hint className="mt-1">{group.population_note}</Hint>}
    </Panel>
  );
}

const ROW = 28;
const LABEL = 150;
const W = 640;
const VALUE = 110;

/** A horizontal bar per structure, lowest first: the lowest at zero and labelled "most stable", or "lowest E
 *  (not a minimum)" for a saddle point. */
export function EnergyChart({ bars, unit, symbol, leadLabel = "most stable" }: { bars: { name: string; value: number }[];
  unit: EnergyUnit; symbol: "G" | "E"; leadLabel?: string }) {
  if (bars.length === 0) return null;
  const max = Math.max(...bars.map((b) => b.value), 0) || 1;
  const span = W - LABEL - VALUE;
  const H = bars.length * ROW + 8;
  return (
    <svg className="energy-chart" viewBox={`0 0 ${W} ${H}`} role="img"
      aria-label={`Relative ${symbol} of ${bars.length} molecules, in ${unit}: ${bars.map((b) => `${b.name} ${formatRelative(b.value, unit)}`).join(", ")}`}>
      <line className="axis" x1={LABEL} x2={LABEL} y1={2} y2={H - 4} />
      {bars.map((b, i) => {
        const y = 4 + i * ROW;
        const width = Math.max(2, (b.value / max) * span);
        return (
          <g key={b.name + i}>
            <text className="label" x={LABEL - 8} y={y + ROW / 2 + 4} textAnchor="end">{b.name.length > 22 ? `${b.name.slice(0, 21)}…` : b.name}</text>
            <rect className="bar" x={LABEL} y={y + 5} width={width} height={ROW - 10} rx={2} />
            <text className="value" x={LABEL + width + 6} y={y + ROW / 2 + 4}>{i === 0 ? leadLabel : formatRelative(b.value, unit, 1)}</text>
          </g>
        );
      })}
    </svg>
  );
}
