import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Result } from "../api/types";
import { OptimisationSteps } from "./OptimisationSteps";
import { gradientAgainst, kjMol, optimisationVerdict, relativeKjMol, timesTen } from "./optimisation";

const TRAJECTORY: Result["optimisation_trajectory"] = [
  { step: 1, energy_hartree: -75.94753455859674, max_gradient_hartree_per_bohr: 0.10000402996150483,
    rms_gradient_hartree_per_bohr: 0.0712 },
  { step: 2, energy_hartree: -75.96080164430266, max_gradient_hartree_per_bohr: 0.023053618577125,
    rms_gradient_hartree_per_bohr: 0.0161 },
];

const WATER: Result["optimisation_trajectory"] = [
  { step: 1, energy_hartree: -76.41888939063364, max_gradient_hartree_per_bohr: 6.2e-3, rms_gradient_hartree_per_bohr: 4.4e-3 },
  { step: 2, energy_hartree: -76.41892031559041, max_gradient_hartree_per_bohr: 7.9e-4, rms_gradient_hartree_per_bohr: 5.6e-4 },
  { step: 3, energy_hartree: -76.41892104165714, max_gradient_hartree_per_bohr: 1.0e-4, rms_gradient_hartree_per_bohr: 7.3e-5 },
];

const SETTINGS = { opt_convergence: { origin: "default" as const, provisional: true, source: "geomeTRIC defaults",
  value: { convergence_energy: 1e-6, convergence_grms: 3e-4, convergence_gmax: 4.5e-4, convergence_drms: 1.2e-3,
    convergence_dmax: 1.8e-3 } } };

describe("the optimisation steps of a result", () => {
  it("lists each step's energy, change and gradients", () => {
    render(<OptimisationSteps result={{ optimisation_steps: 2, optimisation_trajectory: TRAJECTORY, optimisation_converged: true }} />);
    const table = screen.getByRole("table", { name: "Optimisation steps" });
    const rows = within(table).getAllByRole("row").map((r) => [...r.querySelectorAll("th, td")].map((c) => c.textContent));
    expect(rows).toEqual([
      ["Step", "Energy (hartree)", "Change (hartree)", "Max gradient (hartree/bohr)", "RMS gradient (hartree/bohr)"],
      ["1", "-75.947535", "", "1.0e-1", "7.1e-2"],
      ["2", "-75.960802", "down 1.3e-2", "2.3e-2", "1.6e-2"],
    ]);
    // The scrolling region is reachable from the keyboard.
    expect(screen.getByRole("region", { name: "Optimisation steps" }).tabIndex).toBe(0);
  });

  it("says a converged optimisation settled, then the remaining force against the threshold", () => {
    render(<OptimisationSteps result={{ optimisation_steps: 3, optimisation_trajectory: WATER, optimisation_converged: true,
      provenance: { settings: SETTINGS } }} />);
    expect(screen.getByTestId("optimisation-verdict").textContent).toBe("Optimisation converged: the structure settled in 3 steps.");
    expect(screen.getByTestId("optimisation-gradient").textContent)
      .toBe("Remaining force on the atoms (RMS gradient): 7.3 × 10⁻⁵ hartree/bohr, below the 3.0 × 10⁻⁴ needed.");
  });

  it("says an optimisation that did not converge may not have reached the lowest-energy shape", () => {
    render(<OptimisationSteps result={{ optimisation_steps: 2, optimisation_trajectory: TRAJECTORY, optimisation_converged: false,
      provenance: { settings: SETTINGS } }} />);
    expect(screen.getByTestId("optimisation-verdict").textContent)
      .toBe("Optimisation did not converge after 2 steps: the structure may not be at its lowest-energy shape.");
    expect(screen.getByTestId("optimisation-gradient").textContent)
      .toBe("Remaining force on the atoms (RMS gradient): 1.6 × 10⁻² hartree/bohr, still above the 3.0 × 10⁻⁴ needed.");
  });

  it("draws the energy chart with each step relative to step 1 in kJ/mol", () => {
    render(<OptimisationSteps result={{ optimisation_steps: 3, optimisation_trajectory: WATER, optimisation_converged: true }} />);
    expect(screen.getByRole("img", { name: "Energy at each optimisation step, relative to step 1, in kJ/mol: step 1, 0; step 2, −0.0812; step 3, −0.0831." }))
      .toBeTruthy();
    expect(screen.getByTestId("optimisation-chart").querySelectorAll("circle")).toHaveLength(3);
  });

  it("shows nothing for a result without an optimisation", () => {
    const { container } = render(<OptimisationSteps result={{ optimisation_steps: null, optimisation_trajectory: null, optimisation_converged: null }} />);
    expect(container.textContent).toBe("");
  });
});

describe("optimisation wording", () => {
  it("counts a single step without a plural", () => {
    expect(optimisationVerdict(true, 1)).toBe("Optimisation converged: the structure settled in 1 step.");
  });

  it("gives only the step count when convergence is not recorded", () => {
    expect(optimisationVerdict(null, 4)).toBe("Optimisation: 4 steps.");
  });

  it("writes the gradient alone when there is no threshold", () => {
    expect(gradientAgainst(7.3e-5, null)).toBe("7.3 × 10⁻⁵ hartree/bohr");
  });

  it("writes powers of ten with superscripts", () => {
    expect([timesTen(3e-4), timesTen(0.0161), timesTen(4.2), timesTen(1234)]).toEqual(["3.0 × 10⁻⁴", "1.6 × 10⁻²", "4.2", "1.2 × 10³"]);
  });
});

describe("energies relative to the first step", () => {
  it("converts hartree differences to kJ/mol at 2625.4996394799 kJ/mol per hartree", () => {
    const kj = relativeKjMol(WATER.map((s) => s.energy_hartree));
    expect(kj[0]).toBe(0);
    expect(kj[1]).toBeCloseTo(-0.0811934629, 9);
    expect(kj[2]).toBeCloseTo(-0.0830997508, 9);
    expect(relativeKjMol([0, -1])).toEqual([0, -2625.4996394799]);
  });

  it("formats kJ/mol to three significant figures with a minus sign", () => {
    expect([kjMol(0), kjMol(-0.08119346286349653), kjMol(12.345)]).toEqual(["0", "−0.0812", "12.3"]);
  });
});
