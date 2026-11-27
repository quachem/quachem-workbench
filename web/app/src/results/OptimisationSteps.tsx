// The steps of a result's geometry optimisation (Result.optimisation_trajectory), which the
// runner records whether or not the optimisation converged.
import type { Result } from "../api/types";

const sci = (x: number) => Math.abs(x).toExponential(1);

export function OptimisationSteps({ result }: { result: Pick<Result, "optimisation_steps" | "optimisation_trajectory"> }) {
  const steps = result.optimisation_trajectory;
  if (!steps || steps.length === 0) return null;
  const title = `Optimisation: ${result.optimisation_steps} step${result.optimisation_steps === 1 ? "" : "s"}`;
  return (
    <section role="region" aria-label={title} tabIndex={0} className="my-3 max-h-64 overflow-auto rounded-md border border-border">
      <table aria-label={title} className="w-full border-collapse text-[13px] [&_td]:px-3 [&_td]:py-0.5 [&_th]:px-3 [&_th]:text-left">
        <caption className="px-3 py-1 text-left text-[11px] font-semibold tracking-[0.04em] text-head-foreground uppercase">{title}</caption>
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
    </section>
  );
}
