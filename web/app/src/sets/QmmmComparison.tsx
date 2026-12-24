// A QM/MM job set's comparison: one table per partition (the same system, quantum atoms, boundary
// scheme and fixed atoms), each job's energy relative to the lowest of its table. Jobs in different
// partitions are never compared, and the page says "different environments" between the tables.
import { Hint, Panel } from "@/components/app/layout";
import type { QmmmComparison } from "../api/types";
import { Marking } from "../ui/Badges";
import { TableScroll } from "../ui/TableScroll";

export function QmmmComparisonPanel({ comparison }: { comparison: QmmmComparison | null | undefined }) {
  if (!comparison) return null;
  return (
    <Panel aria-labelledby="qmmm-comparison-title">
      <h2 id="qmmm-comparison-title" className="mb-2">QM/MM energies</h2>
      {comparison.note && <Marking as="p" tone="warning" role="note" data-testid="different-environments">{comparison.note}</Marking>}
      {comparison.groups.length === 0 && <p>No job of the set has a completed QM/MM result yet.</p>}
      {comparison.groups.map((g, i) => (
        <TableScroll key={g.partition_hash}><table className="mb-3" data-testid="qmmm-group">
          <caption className="text-left">{comparison.groups.length > 1 ? `Environment ${i + 1}: ` : ""}{g.label}</caption>
          <thead><tr><th scope="col">Job</th><th scope="col" className="text-right">Total energy (hartree)</th><th scope="col" className="text-right">Relative (kJ/mol)</th></tr></thead>
          <tbody>{g.rows.map((r) => (
            <tr key={r.name}><td>{r.name}</td><td className="mono text-right">{r.total_hartree.toFixed(8)}</td>
              <td className="mono text-right">{r.relative_kj_per_mol.toFixed(2)}</td></tr>))}</tbody>
        </table></TableScroll>))}
      {comparison.left_out.length > 0 && <Hint>Not compared: {comparison.left_out.join(", ")} (no completed QM/MM result).</Hint>}
    </Panel>
  );
}
