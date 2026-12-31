import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import type { TsOut } from "../api/types";
import { renderJobTab } from "../test/renderJobTab";
import { bondsOnlyIn, pathOrder, TsView } from "./TsView";

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

/** The Transition state tab of the demo's job, with parts of the service's answer replaced. */
export async function renderTs(change: Partial<TsOut> = {}) {
  const api = new MockWorkbench();
  const details = { ...await api.tsDetails("job-hcn-ts"), ...change };
  vi.spyOn(api, "tsDetails").mockResolvedValue(details);
  await renderJobTab(api, "job-hcn-ts", (job, out) => <TsView job={job} out={out} />);
  return api;
}

describe("the Transition state tab", () => {
  it("names a first-order saddle point and its imaginary frequency", async () => {
    await renderTs();
    expect((await screen.findByRole("heading", { name: /saddle point/ })).textContent).toBe("First-order saddle point: one imaginary frequency, 1345.8i cm⁻¹");
  });

  it("shows the service's reason when the structure has more than one imaginary frequency", async () => {
    const message = "This structure has 2 imaginary frequencies (1000.0i, 300.0i cm⁻¹), so it is a higher-order saddle point and not a transition state.";
    await renderTs({ stationary_point: "higher-order saddle", message, imaginary_cm1: -1000 });
    expect((await screen.findByRole("alert")).textContent).toBe(message);
    expect(screen.queryByRole("button", { name: "Compute a barrier from finished jobs" })).toBeNull();
  });

  it("shows the energy of the path point the slider is on, relative to the saddle point", async () => {
    await renderTs();
    const slider = await screen.findByRole("slider", { name: "Point on the reaction path" });
    expect(screen.getByTestId("irc-point").textContent).toContain("Saddle point: 0.0 kJ/mol");
    fireEvent.change(slider, { target: { value: "0" } });
    // The backward end is 0.0799 hartree below the saddle point: -0.0798882499 x 2625.499639479.
    expect(screen.getByTestId("irc-point").textContent).toContain("Backward direction: −209.7 kJ/mol");
  });

  it("gives each end its optimised energy and the bonds the other end lacks", async () => {
    await renderTs();
    const rows = within(await screen.findByRole("table", { name: "The ends of the reaction path" })).getAllByRole("row");
    expect(rows.slice(1).map((r) => r.textContent)).toEqual(["ForwardCHNN2–H3−169.1", "BackwardCHNC1–H3−210.0"]);
  });

  it("shows the reaction set's own verdict on the ends, with a link to the set", async () => {
    await renderTs();
    expect((await screen.findByRole("link", { name: "HCN isomerisation" })).getAttribute("href")).toContain("/sets/set-hcn");
    expect(await screen.findByText(/connects this transition state to the reactants and to the products/)).toBeTruthy();
  });

  it("offers to compute a barrier, with this job as the transition state, when the job is in no reaction set", async () => {
    await renderTs({ reaction_sets: [], standalone_note: "This transition state is not part of a reaction set." });
    await userEvent.setup().click(await screen.findByRole("button", { name: "Compute a barrier from finished jobs" }));
    const chosen = await screen.findByRole("table", { name: "Chosen jobs" });
    expect(within(chosen).getAllByRole("row")[1]!.textContent).toContain("HCN isomerisation: transition state");
  });

  it("starts the animation paused when the system asks for reduced motion", async () => {
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: query.includes("reduced-motion"), addEventListener: () => {}, removeEventListener: () => {} }));
    await renderTs();
    expect(await screen.findByRole("button", { name: "Play" })).toBeTruthy();
    expect(screen.getByText("Animation is paused because your system asks for reduced motion. Press Play to start it.")).toBeTruthy();
  });
});

describe("the reaction path's data", () => {
  it("runs from the backward end through the saddle point once to the forward end", () => {
    const p = (direction: "forward" | "backward", s: number, index: number) => ({ direction, signed_path_bohr_amu: s, relative_kj_mol: 0, index });
    const ordered = pathOrder([p("forward", 0, 0), p("forward", 1, 1), p("backward", 0, 2), p("backward", -1, 3)]);
    expect(ordered.map((q) => q.index)).toEqual([3, 2, 1]);
  });

  it("compares bonds whichever order their atoms are written in", () => {
    const end = (bonds: [number, number][]) => ({ direction: "forward" as const, fragments: [], bonds, relative_kj_mol: null, optimisation_converged: null, problem: null });
    expect(bondsOnlyIn(end([[0, 1], [0, 2]]), end([[1, 0], [1, 2]]), ["C", "N", "H"])).toEqual(["C1–H3"]);
  });
});
