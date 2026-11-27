import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Result } from "../api/types";
import { OptimisationSteps } from "./OptimisationSteps";

const TRAJECTORY: Result["optimisation_trajectory"] = [
  { step: 1, energy_hartree: -75.94753455859674, max_gradient_hartree_per_bohr: 0.10000402996150483,
    rms_gradient_hartree_per_bohr: 0.0712 },
  { step: 2, energy_hartree: -75.96080164430266, max_gradient_hartree_per_bohr: 0.023053618577125,
    rms_gradient_hartree_per_bohr: 0.0161 },
];

describe("the optimisation steps of a result", () => {
  it("states the step count and lists each step's energy, change and gradients", () => {
    render(<OptimisationSteps result={{ optimisation_steps: 2, optimisation_trajectory: TRAJECTORY }} />);
    const table = screen.getByRole("table", { name: "Optimisation: 2 steps" });
    const rows = within(table).getAllByRole("row").map((r) => [...r.querySelectorAll("th, td")].map((c) => c.textContent));
    expect(rows).toEqual([
      ["Step", "Energy (hartree)", "Change (hartree)", "Max gradient (hartree/bohr)", "RMS gradient (hartree/bohr)"],
      ["1", "-75.947535", "", "1.0e-1", "7.1e-2"],
      ["2", "-75.960802", "down 1.3e-2", "2.3e-2", "1.6e-2"],
    ]);
    // The scrolling region is reachable from the keyboard.
    expect(screen.getByRole("region", { name: "Optimisation: 2 steps" }).tabIndex).toBe(0);
  });

  it("shows nothing for a result without an optimisation", () => {
    const { container } = render(<OptimisationSteps result={{ optimisation_steps: null, optimisation_trajectory: null }} />);
    expect(container.textContent).toBe("");
  });
});
