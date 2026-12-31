// Crystals against the mock: the New job form's check and submission, the result page's labels,
// bands and density of states, and the comparison of a periodic set.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import type { BandPath, Dos } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { LiveProvider } from "../live/LiveProvider";
import { JobPage } from "../screens/JobScreen";
import { SetScreen } from "../screens/SetScreen";
import { CrystalJobForm } from "../submit/CrystalJobForm";
import { bandLines, gapText, labelRows, pathTicks, shiftedDos } from "./periodic";

function clocked() {
  const clock = { t: Date.parse("2026-12-23T09:00:00Z"), now() { return this.t; } };
  return { clock, mock: new MockWorkbench({ clock }) };
}

function routed(element: () => React.ReactNode, path: string, at: string, mock: MockWorkbench) {
  const root = createRootRoute({ component: Outlet });
  const page = createRoute({ getParentRoute: () => root, path, component: element });
  const others = ["/jobs/$jobId", "/sets/$setId", "/projects/$projectId", "/submit", "/projects"].filter((p) => p !== path)
    .map((p) => createRoute({ getParentRoute: () => root, path: p, component: () => <p>Another page</p> }));
  const router = createRouter({ routeTree: root.addChildren([page, ...others]), history: createMemoryHistory({ initialEntries: [at] }) });
  render(<ApiProvider api={mock}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <LiveProvider api={mock}><RouterProvider router={router} /></LiveProvider></QueryClientProvider></ApiProvider>);
}

const crystal = (name: string, extra = "") => `[[crystal]]\nname = "${name}"\nfile = "crystal-1.cif"\n${extra}`;
async function finished(crystals: string, table = 'task = "relax-cell"\nbands = true\n\n[periodic.band_gap]\n') {
  const { clock, mock } = clocked();
  const out = await mock.submit({ project: "prj-thesis", input_toml: `[periodic]\n${table}\n${crystals}`,
    script_files: { "crystal-1.cif": btoa("data_si\n") }, target: "local", priority: 0 });
  for (let i = 0; i < 24; i++) { clock.t += 600_000; mock.tick(); }
  return { mock, out };
}

const BANDS: BandPath = { labels: ["G", "X", "U", "K"], label_positions: [0, 1, 1, 1.5], distances: [0, 0.5, 1, 1.5],
  energies_ev: [[6.4, 9], [6, 8], [5, 7], [5.2, 7.4]] };

describe("what the views derive from a periodic result", () => {
  it("places a tick for each special point at its distance and joins the two sides of a jump", () => {
    expect(pathTicks(BANDS)).toEqual([{ at: 0, label: "Γ" }, { at: 1, label: "X|U" }, { at: 1.5, label: "K" }]);
  });
  it("moves a path label one row down when it would touch the label before it", () => {
    expect(labelRows([{ x: 60, label: "Γ" }, { x: 300, label: "K|U" }, { x: 312, label: "X" }, { x: 340, label: "L" }])).toEqual([0, 0, 1, 0]);
  });
  it("gives each band relative to the valence-band maximum and tells valence from conduction", () => {
    const [valence, conduction] = bandLines(BANDS, 6.4);
    expect(valence!.energies.map((e) => Number(e.toFixed(6)))).toEqual([0, -0.4, -1.4, -1.2]);
    expect([valence!.occupied, conduction!.occupied]).toEqual([true, false]);
  });
  it("shifts the density of states so the valence-band maximum is 0 eV", () => {
    const dos: Dos = { energies_ev: [5.4, 6.4, 7.4], total: [1, 2, 0.5], per_element: { Si: [1, 2, 0.5] }, broadening_ev: 0.1 };
    expect(shiftedDos(dos, 6.4).energies).toEqual([-1, 0, 1]);
  });
  it("states an indirect gap with both k-points", () => {
    expect(gapText({ vbm_ev: 6.4, vbm_kpoint: [0, 0, 0], cbm_ev: 7.1, cbm_kpoint: [0.5, 0, 0.5], gap_ev: 0.7, direct: false }))
      .toBe("0.70 eV, indirect, from Γ to (0.5, 0, 0.5)");
  });
});

describe("the job page of a periodic job", () => {
  it("shows the label Periodic solid, both gaps and never says gas phase", async () => {
    const { mock, out } = await finished(crystal("silicon"));
    routed(function Route() { return <JobPage jobId={out.jobs[0]!.job_id} />; }, "/jobs/$jobId", `/jobs/${out.jobs[0]!.job_id}`, mock);
    expect((await screen.findByTestId("phase")).textContent).toContain("Periodic solid");
    expect((screen.getByTestId("gap")).textContent).toContain("indirect, from Γ");
    expect((screen.getByTestId("hybrid-gap")).textContent).toContain("on a 4 × 4 × 4 k-mesh");
    expect(document.body.textContent).not.toMatch(/gas.phase/i);
  });
  it("draws the bands, the density of states and the unit cell in their tabs", async () => {
    const { mock, out } = await finished(crystal("silicon"));
    routed(function Route() { return <JobPage jobId={out.jobs[0]!.job_id} />; }, "/jobs/$jobId", `/jobs/${out.jobs[0]!.job_id}`, mock);
    fireEvent.click(await screen.findByRole("tab", { name: "Bands" }));
    expect(within(screen.getByTestId("bands-chart")).getAllByTestId("path-tick")[0]!.textContent).toContain("Γ");
    fireEvent.click(screen.getByRole("tab", { name: "Density of states" }));
    expect(screen.getByTestId("dos-chart")).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "Structure" }));
    expect(screen.getAllByTestId("cell-edge")).toHaveLength(12);
  });
});

describe("the page of a periodic set", () => {
  it("shows the adsorption energy of a slab with an adsorbate", async () => {
    const { mock, out } = await finished(crystal("He on BN", "slab = true\nadsorbate_atoms = [2]\n"), 'task = "relax-atoms"\n');
    routed(function Route() { return <SetScreen setId={out.set_id!} />; }, "/sets/$setId", `/sets/${out.set_id}`, mock);
    expect((await screen.findByTestId("adsorption")).textContent).toContain("-26.25 kJ/mol");
    expect(document.body.textContent).not.toMatch(/gas.phase/i);
  });
});

describe("the New job form for crystals", () => {
  const form = (mock: MockWorkbench) => routed(function Route() { return <CrystalJobForm project="prj-thesis" />; }, "/submit", "/submit", mock);

  it("shows the k-mesh 7 × 7 × 7 for silicon and submits its cell relaxation with the defaults", async () => {
    const { mock } = clocked();
    const submit = vi.spyOn(mock, "submit");
    form(mock);
    fireEvent.change(await screen.findByLabelText("Read crystal files"), { target: { files: [new File(["data_si\n"], "silicon.cif")] } });
    expect((await screen.findByTestId("kmesh")).textContent).toContain("k-mesh: 7 × 7 × 7");
    fireEvent.click(screen.getByRole("radio", { name: /Relax the cell/ }));
    await waitFor(() => expect((screen.getByTestId("periodic-job")).textContent).toContain("Relax the cell, PBE-D3(BJ)/DZVP-MOLOPT-SR-GTH"));
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));
    await waitFor(() => expect(submit).toHaveBeenCalledOnce());
    expect(submit.mock.calls[0]![0].input_toml).toBe('[periodic]\ntask = "relax-cell"\n\n[[crystal]]\nname = "silicon"\nfile = "crystal-1.cif"\n');
  });
  it("shows the service's reason and sends nothing when a crystal is refused", async () => {
    const { mock } = clocked();
    const submit = vi.spyOn(mock, "submit");
    vi.spyOn(mock, "checkPeriodic").mockResolvedValue({ problem: "the cell has an odd number of electrons", jobs: [] });
    form(mock);
    fireEvent.change(await screen.findByLabelText("Read crystal files"), { target: { files: [new File(["x"], "POSCAR")] } });
    expect((await screen.findByRole("alert")).textContent).toContain("the cell has an odd number of electrons");
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));
    expect(submit).not.toHaveBeenCalled();
  });
});
