// The page of a set of elastic constants: the matrix that the service fitted, the averages for a
// polycrystal, the mechanical stability and the stress of each strained cell, or the reason there
// is no fit.
import { useMutation } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Download } from "lucide-react";
import { Facts, Hint, Panel } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import type { ComparisonOut, ElasticConstants } from "../api/types";
import { useApi } from "../app/api-context";
import { ErrorNote, Marking } from "../ui/Badges";
import { downloadText } from "../ui/download";
import { PaperDownload } from "../ui/PaperDownload";
import { TableScroll } from "../ui/TableScroll";
import { SetMethods } from "./SetMethods";
import { strainText, VOIGT } from "./voigt";

/** A number with a minus sign, and no minus sign on a zero. */
const fixed = (x: number, places: number) => x.toFixed(places).replace(/^-(?=[0.]*$)/, "").replace("-", "−");
const maybe = (x: number | null, places: number) => (x === null ? "" : fixed(x, places));

export function ElasticConstantsPanel({ comparison }: { comparison: ComparisonOut | undefined }) {
  const found = comparison?.periodic;
  if (!found) return null;
  const elastic = found.elastic_constants;
  const fit = elastic?.fit;
  const moduli = fit?.moduli;
  const cell = elastic?.conventional_cell;
  return (
    <Panel aria-labelledby="elastic-title">
      <h2 id="elastic-title" className="mb-2">Elastic constants{elastic ? ` of ${elastic.formula}` : ""}</h2>
      {found.reason && <Marking as="p" tone="warning" role="note">{found.reason}</Marking>}
      {(elastic?.warnings ?? []).map((w) => <Marking key={w} as="p" tone="warning" role="note">{w}</Marking>)}
      {elastic && cell && <Facts data-testid="elastic-facts">
        {moduli && <>
          <dt>Bulk modulus</dt><dd>{moduli.bulk_hill_gpa.toFixed(1)} GPa (Hill), between {moduli.bulk_reuss_gpa.toFixed(1)} (Reuss) and {moduli.bulk_voigt_gpa.toFixed(1)} (Voigt)</dd>
          <dt>Shear modulus</dt><dd>{moduli.shear_hill_gpa.toFixed(1)} GPa (Hill), between {moduli.shear_reuss_gpa.toFixed(1)} (Reuss) and {moduli.shear_voigt_gpa.toFixed(1)} (Voigt)</dd>
          <dt>Young's modulus</dt><dd>{moduli.young_gpa.toFixed(1)} GPa, from Hill's averages</dd>
          <dt>Poisson's ratio</dt><dd>{fixed(moduli.poisson, 3)}, from Hill's averages</dd></>}
        {fit && <><dt>Mechanically stable</dt><dd>{fit.stable ? "Yes" : "No"}; the smallest eigenvalue is {fixed(fit.eigenvalues_gpa[0], 1)} GPa</dd></>}
        {elastic.equations_of_state!.map((e) => <EosRow key={e.set_id} eos={e} />)}
        <dt>Space group</dt><dd>{elastic.space_group.symbol} ({elastic.space_group.number}), {elastic.crystal_system}</dd>
        <dt>Conventional cell</dt><dd>a, b, c: {[cell.a_angstrom, cell.b_angstrom, cell.c_angstrom].map((x) => x.toFixed(4)).join(", ")} Å; α, β, γ: {
          [cell.alpha_degrees, cell.beta_degrees, cell.gamma_degrees].map((x) => x.toFixed(2)).join(", ")}°</dd>
        {fit && <><dt>Fit residual</dt><dd>{fit.rms_residual_gpa.toPrecision(2)} GPa (root mean square)</dd></>}</Facts>}
      {elastic && fit && <><Matrix fit={fit} /><Hint className="mb-4">{elastic.axes_note} The shaded entries are the independent constants. The others follow from them by symmetry, and an entry shown as 0 is zero by symmetry.</Hint>
        <TableScroll><table className="rows" data-testid="elastic-constants">
          <caption className="text-left">The independent constants (GPa)</caption>
          <thead><tr><th>Constant</th><th className="num">Value</th><th className="num">Standard error</th><th className="num">From the smaller strains</th><th className="num">From the larger strains</th></tr></thead>
          <tbody>{fit.constants.map((c) => (
            <tr key={c.name}><td>{c.name}</td><td className="num mono">{fixed(c.value_gpa, 1)}</td><td className="num mono">{c.standard_error_gpa.toPrecision(2)}</td>
              <td className="num mono">{maybe(c.smaller_strains_gpa, 1)}</td><td className="num mono">{maybe(c.larger_strains_gpa, 1)}</td></tr>))}</tbody></table></TableScroll></>}
      {elastic && <><TableScroll><table className="rows" data-testid="elastic-points">
        <caption className="text-left">The stress of each strained cell (GPa)</caption>
        <thead><tr><th>Strained</th><th className="num">Strain</th>{VOIGT.map((v) => <th key={v} className="num">σ {v}</th>)}<th className="num">Largest residual</th></tr></thead>
        <tbody>{elastic.points.map((p) => (
          <tr key={p.name}><td>{VOIGT[p.component - 1]}</td><td className="num mono">{strainText(p.strain)}</td>
            {p.stress_gpa.map((s, i) => <td key={i} className="num mono">{fixed(s, 3)}</td>)}
            <td className="num mono">{p.residual_gpa === null ? "" : Math.max(...p.residual_gpa.map(Math.abs)).toFixed(3)}</td></tr>))}</tbody></table></TableScroll>
        <Hint>A stress is positive when the cell wants to shrink.</Hint></>}
      {fit && (found.left_out ?? []).length > 0 && <Hint>Without a completed result: {found.left_out!.join("; ")}.</Hint>}
    </Panel>
  );
}

function EosRow({ eos }: { eos: NonNullable<ElasticConstants["equations_of_state"]>[number] }) {
  return <><dt>Bulk modulus from an equation of state</dt><dd>{eos.b0_gpa.toFixed(1)} GPa, from <Link to="/sets/$setId" params={{ setId: eos.set_id }}>{eos.name}</Link>. Compare it with Voigt's average.</dd></>;
}

function Matrix({ fit }: { fit: NonNullable<ElasticConstants["fit"]> }) {
  return (
    <TableScroll><table className="rows" data-testid="elastic-matrix">
      <caption className="text-left">The elastic matrix C (GPa)</caption>
      <thead><tr><th><span className="sr-only">Component</span></th>{VOIGT.map((v) => <th key={v} className="num">{v}</th>)}</tr></thead>
      <tbody>{fit.matrix_gpa.map((row, i) => (
        <tr key={i}><th scope="row">{VOIGT[i]}</th>{row.map((x, j) => {
          const kind = fit.entries[i]![j]!;
          return <td key={j} className={`num mono${kind === "independent" && j >= i ? " bg-head" : ""}`}>{kind === "zero" ? "0" : fixed(x, 1)}</td>;
        })}</tr>))}</tbody></table></TableScroll>
  );
}

export function ElasticConstantsExport({ setId, name, comparison }: { setId: string; name: string; comparison: ComparisonOut | undefined }) {
  const api = useApi();
  const csv = useMutation({ mutationFn: () => api.setElasticConstants(setId), onSuccess: (text) => downloadText(`${name}.csv`, text, "text/csv") });
  if (!comparison?.periodic?.elastic_constants) return null;
  return (
    <Panel aria-labelledby="set-export-title">
      <h2 id="set-export-title" className="mb-1">Export</h2>
      <Hint className="mb-3">The ZIP holds the table of stresses with the fitted constants, a folder for each strained cell, and the methods paragraph with its references.</Hint>
      <div className="my-2 flex flex-wrap gap-2">
        <PaperDownload fetchLink={() => api.setPaper(setId)}>Download for a paper (ZIP)</PaperDownload>
        <Button type="button" variant="outline" disabled={csv.isPending} onClick={() => csv.mutate()}><Download />Download the constants and stresses (CSV)</Button>
      </div>
      <ErrorNote error={csv.error} />
      <SetMethods comparison={comparison} />
    </Panel>
  );
}
