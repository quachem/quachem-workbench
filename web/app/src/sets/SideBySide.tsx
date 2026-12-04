// A job set's molecules side by side: each structure as a thumbnail with its dipole moment, its
// HOMO-LUMO gap and its electronic energy relative to the lowest (spec section 2, job 2). The
// relative energy is the service's (GET /sets/{set_id}/comparison) in the set page's unit.
import { Hint, Panel } from "@/components/app/layout";
import type { IsomerGroup } from "../api/types";
import { dipoleMagnitude, formatRelative, fromHartree, HARTREE_TO_KJ_PER_MOL, type EnergyUnit } from "../chem/units";
import { StructureSlot } from "../structure/StructureSlot";
import type { SetResult } from "./SetSpectra";

const THUMBNAIL = 160;

export function SideBySide({ results, groups, unit }: { results: readonly SetResult[]; groups: readonly IsomerGroup[];
  unit: EnergyUnit }) {
  const rows = new Map(groups.flatMap((g) => g.rows.map((r) => [r.job_id, r] as const)));
  const withStructure = results.filter((r) => r.out.result.final_molecule);
  if (withStructure.length === 0) return null;
  return (
    <Panel aria-labelledby="side-by-side-title">
      <h2 id="side-by-side-title" className="mb-3">Side by side</h2>
      <div className="grid grid-cols-[repeat(auto-fill,minmax(200px,1fr))] gap-3">
        {withStructure.map(({ job, out }) => {
          const r = out.result;
          const row = rows.get(job.job_id);
          const gap = r.orbitals && r.orbitals.lumo_hartree != null ? r.orbitals.lumo_hartree - r.orbitals.homo_hartree : null;
          const dE = row?.delta_e_kj ?? null;
          return (
            <article key={job.job_id} className="rounded-md border border-border bg-surface p-3">
              <h3 className="m-0 text-sm font-semibold">{job.name}</h3>
              <Hint>{row?.formula ?? ""}</Hint>
              <StructureSlot molecule={r.final_molecule!} label={`Structure of ${job.name}${row?.formula ? `, ${row.formula}` : ""}`} size={THUMBNAIL} />
              <ul className="mt-2 grid list-none gap-0.5 p-0 text-[13px]">
                <li>{r.dipole_debye ? `Dipole moment ${dipoleMagnitude(r.dipole_debye).toFixed(2)} D` : "No dipole moment computed"}</li>
                <li>{gap === null ? "No HOMO-LUMO gap (no LUMO computed)" : `HOMO-LUMO gap ${fromHartree(gap, "eV").toFixed(2)} eV`}</li>
                <li>{dE === null ? "E not compared" : dE === 0 ? "Lowest E of its level of theory"
                  : `E ${formatRelative(fromHartree(dE / HARTREE_TO_KJ_PER_MOL, unit), unit)} above the lowest`}</li>
              </ul>
            </article>
          );
        })}
      </div>
    </Panel>
  );
}
