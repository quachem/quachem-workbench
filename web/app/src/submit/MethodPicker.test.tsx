import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import methods from "../api/mock/methods.json";
import { MockWorkbench } from "../api/mock/mockApi";
import type { MethodsOut } from "../api/types";
import { ApiProvider } from "../app/api-context";
import type { Task } from "./jobInput";
import { MethodPicker } from "./MethodPicker";

const LIST = methods as MethodsOut;

function Harness({ task = "opt", device = "auto" }: { task?: Task; device?: "auto" | "cpu" | "gpu" }) {
  const [v, setV] = useState<{ method: string | null; basis: string | null }>({ method: null, basis: null });
  return <MethodPicker method={v.method} basis={v.basis} task={task} device={device} onChange={setV} />;
}

function setup(props: { task?: Task; device?: "auto" | "cpu" | "gpu" } = {}) {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}><Harness {...props} /></QueryClientProvider></ApiProvider>);
}

/** The Setting column of the provisional defaults table, opened first with Show them. */
async function provisionalNames(): Promise<string[]> {
  const panel = document.getElementById("provisional-calculation")!;
  const details = panel.querySelector("details")!;
  if (!details.open) await userEvent.setup().click(within(panel).getByText("Show them"));
  return [...panel.querySelectorAll("tbody tr")].map((tr) => tr.querySelector("td")!.textContent!);
}

describe("the method picker", () => {
  it("offers the methods the service lists, with the default marked provisional in the CLI's wording", async () => {
    setup();
    const select = await screen.findByLabelText("Method");
    const labels = [...select.querySelectorAll("option")].map((o) => o.textContent);
    expect(labels).toEqual(["Default: r2SCAN-3c (provisional)", "r2SCAN-3c (default, provisional)", "B3LYP-D3(BJ)",
      "PBE0-D3(BJ)", "ωB97X-3c", "ωB97X-V", "Hartree-Fock"]);
    expect(screen.getByText("8 settings use provisional defaults until a chemist has reviewed them.")).toBeTruthy();
    expect((await provisionalNames()).slice(0, 2)).toEqual(["Method", "Integration grid"]);
    expect(screen.getByText(/Grimme et al\./)).toBeTruthy();
  });

  it("marks the defaults left in place as provisional in plain words when another method is chosen", async () => {
    setup();
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Method"), "b3lyp-d3bj");
    expect(await provisionalNames()).toEqual(["Basis set def2-TZVP", "Density fitting", "Integration grid", "SCF convergence threshold",
      "Maximum SCF iterations", "Optimiser", "Maximum optimisation steps", "Optimisation thresholds", "Effective core potentials", "Device"]);
    await user.selectOptions(screen.getByLabelText("Basis set"), "def2-svp");
    expect((await provisionalNames())[0]).toBe("Integration grid");
  });

  it("shows the chosen method's caveat notes and, for a method that fixes its basis, that basis", async () => {
    setup();
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Method"), "r2scan-3c");
    expect(screen.getByText(LIST.methods.find((m) => m.name === "r2scan-3c")!.notes)).toBeTruthy();
    expect(screen.getByText(/Basis set: def2-mTZVPP, which the method defines\./)).toBeTruthy();
    expect(screen.queryByLabelText("Basis set")).toBeNull();
    await user.selectOptions(screen.getByLabelText("Method"), "b3lyp-d3bj");
    expect(screen.getByLabelText("Basis set")).toBeTruthy();
    expect(screen.queryByText(/provisional until/)).toBeNull();
  });

  it("warns, for the task and device chosen, when a method cannot run there", async () => {
    setup({ task: "opt", device: "cpu" });
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Method"), "wb97x-v");
    expect(screen.getByText(/^ωB97X-V has no CPU gradients in this engine, so this task needs a usable NVIDIA GPU/)).toBeTruthy();
  });

  it("is operated with the keyboard alone", async () => {
    setup();
    const user = userEvent.setup();
    const select = await screen.findByLabelText("Method");
    await user.tab();
    expect(document.activeElement).toBe(select);
    await user.selectOptions(select, "hf");  // user-event drives a select through its options
    await user.tab();
    expect(document.activeElement).toBe(screen.getByLabelText("Basis set"));
    await user.selectOptions(screen.getByLabelText("Basis set"), "def2-svp");
    expect((document.activeElement as HTMLSelectElement).value).toBe("def2-svp");
  });

  it("lists the source of each default left in place in the provisional defaults table", async () => {
    setup();
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Method"), "b3lyp-d3bj");
    await provisionalNames();
    const rows = [...document.querySelectorAll("#provisional-calculation tbody tr")].map((tr) => [...tr.querySelectorAll("td")].map((td) => td.textContent));
    expect(rows).toContainEqual(["Integration grid", "PySCF 2.15.1 default (dft.gen_grid.Grids.level); a method can set a finer grid for frequency tasks (MethodSpec.hessian_grid_level)"]);
    expect(rows.find((r) => r[0] === "Density fitting")![1]).toMatch(/^The workbench chose exact Coulomb and exchange/);
  });

  it("leaves the optimiser and thermochemistry settings out of the list for a single point", async () => {
    setup({ task: "single-point" });
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Method"), "b3lyp-d3bj");
    expect(await provisionalNames()).toEqual(["Basis set def2-TZVP", "Density fitting", "Integration grid", "SCF convergence threshold",
      "Maximum SCF iterations", "Effective core potentials", "Device"]);
  });

  it("names the density fitting of a method whose basis is fixed when the workbench chose it provisionally", async () => {
    setup({ task: "single-point" });
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Method"), "wb97x-3c");
    const names = await provisionalNames();
    expect(names).toContain("Density fitting");
    expect(names.some((n) => n.startsWith("Basis set"))).toBe(false);
  });
});
