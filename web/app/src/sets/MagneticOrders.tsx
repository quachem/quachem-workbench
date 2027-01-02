// The page of a comparison of magnetic orders: each order's energy, the order it ended in and its
// moments, or the reason the workbench does not compare them.
import { useMutation } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { Hint, Panel } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import type { ComparisonOut } from "../api/types";
import { useApi } from "../app/api-context";
import { momentsText, momentText } from "../results/periodic";
import { ErrorNote, Marking } from "../ui/Badges";
import { downloadText } from "../ui/download";
import { PaperDownload } from "../ui/PaperDownload";
import { TableScroll } from "../ui/TableScroll";
import { SetMethods } from "./SetMethods";

export function MagneticOrdersPanel({ comparison }: { comparison: ComparisonOut | undefined }) {
  const found = comparison?.periodic;
  if (!found) return null;
  const orders = found.magnetic_orders;
  return (
    <Panel aria-labelledby="orders-title">
      <h2 id="orders-title" className="mb-2">Magnetic orders{orders ? ` of ${orders.formula}` : ""}</h2>
      {found.reason && <Marking as="p" tone="warning" role="note">{found.reason}</Marking>}
      {(orders?.warnings ?? []).map((w) => <Marking key={w} as="p" tone="warning" role="note">{w}</Marking>)}
      {orders && <><TableScroll><table className="rows" data-testid="magnetic-orders">
        <caption className="text-left">Energy per formula unit relative to the lowest, and moments in Bohr magnetons</caption>
        <thead><tr><th>Started as</th><th>Ended as</th><th className="num">Relative (meV)</th><th className="num">Energy of the cell (hartree)</th><th className="num">Total moment</th><th>Atom moments</th></tr></thead>
        <tbody>{orders.rows.map((r) => (
          <tr key={r.name}><td>{r.order}</td><td>{r.ended_as}{r.changed ? " (changed)" : ""}</td><td className="num mono">{r.relative_mev_per_formula_unit.toFixed(2)}</td>
            <td className="num mono">{r.energy_hartree.toFixed(8)}</td><td className="num mono">{momentText(r.total_moment)}</td>
            <td>{momentsText(orders.elements, r.atom_moments)}</td></tr>))}</tbody></table></TableScroll>
        {orders.notes.map((n) => <Hint key={n}>{n}</Hint>)}</>}
      {(found.left_out ?? []).length > 0 && <Hint>Without a completed result: {found.left_out!.join("; ")}.</Hint>}
    </Panel>
  );
}

export function MagneticOrdersExport({ setId, name, comparison }: { setId: string; name: string; comparison: ComparisonOut | undefined }) {
  const api = useApi();
  const csv = useMutation({ mutationFn: () => api.setMagneticOrders(setId), onSuccess: (text) => downloadText(`${name}.csv`, text, "text/csv") });
  if (!comparison?.periodic?.magnetic_orders) return null;
  return (
    <Panel aria-labelledby="set-export-title">
      <h2 id="set-export-title" className="mb-1">Export</h2>
      <Hint className="mb-3">The ZIP holds the table of energies and moments, a folder for each order, and the methods paragraph with its references.</Hint>
      <div className="my-2 flex flex-wrap gap-2">
        <PaperDownload fetchLink={() => api.setPaper(setId)}>Download for a paper (ZIP)</PaperDownload>
        <Button type="button" variant="outline" disabled={csv.isPending} onClick={() => csv.mutate()}><Download />Download the energies and moments (CSV)</Button>
      </div>
      <ErrorNote error={csv.error} />
      <SetMethods comparison={comparison} />
    </Panel>
  );
}
