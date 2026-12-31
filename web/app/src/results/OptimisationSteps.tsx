// A result's geometry optimisation (Result.optimisation_trajectory, which the runner records
// whether or not the optimisation converged): a plain verdict, the remaining force on the atoms
// against what convergence needs, a chart of the energy at each step and the table of steps.
import type { Result } from "../api/types";
import { OptimisationChart } from "./OptimisationChart";
import { gradientAgainst, optimisationVerdict, RMS_FORCE } from "./optimisation";

const sci = (x: number) => Math.abs(x).toExponential(1);

type Optimised = Pick<Result, "optimisation_steps" | "optimisation_trajectory" | "optimisation_converged"> &
  { provenance?: Pick<Result["provenance"], "settings"> };

/** The optimiser's RMS gradient threshold from the job's resolved opt_convergence setting, if recorded. */
function rmsThreshold(result: Optimised): number | null {
  const value = result.provenance?.settings?.["opt_convergence"]?.value as { convergence_grms?: unknown } | null | undefined;
  return typeof value?.convergence_grms === "number" ? value.convergence_grms : null;
}

export function OptimisationSteps({ result, title = "Optimisation steps", verdict }: {
  result: Optimised; title?: string;
  /** The first line, when the steps are not a plain optimisation's. */
  verdict?: string;
}) {
  const steps = result.optimisation_trajectory;
  if (!steps || steps.length === 0) return null;
  const last = steps[steps.length - 1]!;
  return (
    <section aria-label={title.replace(/ steps$/, "")} className="my-3">
      <p className="m-0 font-medium" data-testid="optimisation-verdict">
        {verdict ?? optimisationVerdict(result.optimisation_converged, result.optimisation_steps ?? steps.length)}</p>
      <p className="m-0 mt-0.5 text-xs text-muted-foreground" data-testid="optimisation-gradient">
        {RMS_FORCE}: {gradientAgainst(last.rms_gradient_hartree_per_bohr, rmsThreshold(result))}.</p>
      <OptimisationChart energiesHartree={steps.map((s) => s.energy_hartree)} firstStep={steps[0]!.step} />
      <div role="region" aria-label={title} tabIndex={0} className="max-h-64 overflow-auto rounded-md border border-border">
        <table aria-label={title} className="w-full border-collapse text-[13px] [&_td]:px-3 [&_td]:py-0.5 [&_th]:px-3 [&_th]:text-left">
          <caption className="eyebrow px-3 py-1.5 text-left">{title}</caption>
          <thead><tr className="bg-head text-[11px] text-head-foreground">
            <th scope="col">Step</th><th scope="col">Energy (hartree)</th><th scope="col">Change (hartree)</th>
            <th scope="col">Max gradient (hartree/bohr)</th><th scope="col">RMS gradient (hartree/bohr)</th>
          </tr></thead>
          <tbody className="mono">
            {steps.map((s, i) => {
              const change = i === 0 ? null : s.energy_hartree - steps[i - 1]!.energy_hartree;
              return (
                <tr key={s.step} className="border-t border-row-line">
                  <td>{s.step}</td><td>{s.energy_hartree.toFixed(6)}</td>
                  <td>{change === null ? "" : change === 0 ? "unchanged" : `${change < 0 ? "down" : "up"} ${sci(change)}`}</td>
                  <td>{sci(s.max_gradient_hartree_per_bohr)}</td><td>{sci(s.rms_gradient_hartree_per_bohr)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
