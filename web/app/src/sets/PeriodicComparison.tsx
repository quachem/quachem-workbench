// A periodic set's comparison: polymorphs by energy per formula unit, or the adsorption energy of
// a slab, its adsorbate and both together, or the reason the workbench does not compare them.
import { Facts, Hint, Panel } from "@/components/app/layout";
import type { PeriodicComparison } from "../api/types";
import { fromHartree, HARTREE_TO_KJ_PER_MOL, type EnergyUnit } from "../chem/units";
import { Marking } from "../ui/Badges";
import { TableScroll } from "../ui/TableScroll";

const convertKj = (kj: number, unit: EnergyUnit) => fromHartree(kj / HARTREE_TO_KJ_PER_MOL, unit);

export function PeriodicComparisonPanel({ comparison, unit }: { comparison: PeriodicComparison | null | undefined; unit: EnergyUnit }) {
  if (!comparison) return null;
  const table = comparison.polymorphs;
  const energy = comparison.adsorption;
  return (
    <Panel aria-labelledby="periodic-comparison-title">
      <h2 id="periodic-comparison-title" className="mb-2">{energy ? "Adsorption energy" : "Energies of the crystals"}</h2>
      {comparison.reason && <Marking as="p" tone="warning" role="note">{comparison.reason}</Marking>}
      {table && <TableScroll><table className="rows" data-testid="polymorphs">
        <caption className="text-left">{table.formula}: energy per formula unit relative to the lowest</caption>
        <thead><tr><th>Crystal</th><th>Space group</th><th className="num">Volume per formula unit (Å³)</th><th className="num">Relative ({unit})</th></tr></thead>
        <tbody>{table.rows.map((r) => (
          <tr key={r.name}><td>{r.name}</td><td>{r.space_group ?? ""}</td><td className="num mono">{r.volume_per_formula_unit_angstrom3.toFixed(2)}</td>
            <td className="num mono">{convertKj(r.relative_kj_per_mol, unit).toFixed(2)}</td></tr>))}</tbody></table></TableScroll>}
      {energy && <Facts>
        <dt>Adsorption energy</dt><dd data-testid="adsorption">{convertKj(energy.kj_per_mol, unit).toFixed(2)} {unit}; negative when the adsorbate binds</dd>
        <dt>Slab with adsorbate</dt><dd className="mono">{energy.combined_hartree.toFixed(8)} hartree</dd>
        <dt>Slab</dt><dd className="mono">{energy.slab_hartree.toFixed(8)} hartree</dd>
        <dt>Adsorbate in the same cell</dt><dd className="mono">{energy.adsorbate_hartree.toFixed(8)} hartree</dd></Facts>}
      {(comparison.left_out ?? []).length > 0 && <Hint>Without a completed result: {comparison.left_out!.join(", ")}.</Hint>}
    </Panel>
  );
}
