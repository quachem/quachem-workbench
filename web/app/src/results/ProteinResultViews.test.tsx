// QM/MM and protein preparation against the mock: the New job form's setup check, its metal note and
// its submissions, the result pages' warnings, energies and pKa table, and the set comparison that
// never compares different environments.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { METAL_NOTE, standInSystem } from "../api/mock/protein";
import type { ProteinSystem } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { LiveProvider } from "../live/LiveProvider";
import { JobPage } from "../screens/JobScreen";
import { SetScreen } from "../screens/SetScreen";
import { ProteinJobForm } from "../submit/ProteinJobForm";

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
  return router;
}

const setup = (quantum: number[], charge = 0) => ({ schema_version: 1, system_hash: `sha256:${"0".repeat(64)}`,
  quantum_atoms: quantum, charge, multiplicity: 1 });

function zincSystem(): ProteinSystem {
  const system = standInSystem(null);
  system.atoms.push({ element: "Zn", name: "ZN", residue: "ZN", residue_number: 3, insertion_code: "", chain: "A", xyz: [3, 3, 3] });
  return system;
}

function file(name: string, value: unknown) {
  return new File([JSON.stringify(value)], name, { type: "application/json" });
}

async function submitProtein(mock: MockWorkbench, clock: { t: number }, setups: ReturnType<typeof setup>[], system = standInSystem(null)) {
  const files: Record<string, string> = { "s.system.json": btoa(JSON.stringify(system)) };
  setups.forEach((s, i) => { files[`state${i + 1}.qmmm.json`] = btoa(JSON.stringify(s)); });
  const out = await mock.submit({ project: "prj-thesis", input_toml: `[qmmm]\nsetup = [${setups.map((_, i) => `"state${i + 1}.qmmm.json"`).join(", ")}]\nsystem = "s.system.json"\n`,
    script_files: files, target: "stub", priority: 0 });
  for (const seconds of [5, 600]) { clock.t += seconds * 1000; mock.tick(); }
  return out;
}

function form(mock: MockWorkbench) {
  return routed(function Route() { return <ProteinJobForm project="prj-thesis" />; }, "/submit", "/submit", mock);
}

describe("the New job form for proteins", () => {
  it("shows the metal note for a quantum region that holds zinc", async () => {
    const { mock } = clocked();
    form(mock);
    fireEvent.click(await screen.findByRole("radio", { name: "QM/MM" }));
    fireEvent.change(screen.getByLabelText("Protein system file"), { target: { files: [file("zn.system.json", zincSystem())] } });
    fireEvent.change(screen.getByLabelText("Setup files"), { target: { files: [file("zn.qmmm.json", setup([8], 2))] } });
    expect((await screen.findByTestId("metal-note")).textContent).toBe(METAL_NOTE);
  });

  it("warns about a high-spin iron quantum region and still lets the job be submitted", async () => {
    const { mock } = clocked();
    form(mock);
    fireEvent.click(await screen.findByRole("radio", { name: "QM/MM" }));
    const system = standInSystem(null);
    system.atoms.push({ element: "Fe", name: "FE", residue: "FE2", residue_number: 3, insertion_code: "", chain: "A", xyz: [3, 3, 3] });
    fireEvent.change(screen.getByLabelText("Protein system file"), { target: { files: [file("fe.system.json", system)] } });
    fireEvent.change(screen.getByLabelText("Setup files"), { target: { files: [file("fe.qmmm.json", { ...setup([8], 2), multiplicity: 5 })] } });
    expect((await screen.findByTestId("open-shell-note")).textContent)
      .toMatch(/^The quantum region holds Fe in a state of multiplicity 5\. .*an iron\(II\) quintet did not converge/);
    await waitFor(() => expect((screen.getByRole("button", { name: "Submit" }) as HTMLButtonElement).disabled).toBe(false));
  });

  it("lists each setup's problems and keeps Submit disabled while any remain", async () => {
    const { mock } = clocked();
    form(mock);
    fireEvent.click(await screen.findByRole("radio", { name: "QM/MM" }));
    fireEvent.change(screen.getByLabelText("Protein system file"), { target: { files: [file("ala.system.json", standInSystem(null))] } });
    // The carbonyl oxygen alone: its cut bond C=O has order 2.
    fireEvent.change(screen.getByLabelText("Setup files"), { target: { files: [file("o.qmmm.json", setup([7]))] } });
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("o.qmmm.json: The selection cuts the bond of order 2"));
    expect((screen.getByRole("button", { name: "Submit" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Setup files"), { target: { files: [file("cb.qmmm.json", setup([2, 3, 4, 5]))] } });
    await waitFor(() => expect((screen.getByRole("button", { name: "Submit" }) as HTMLButtonElement).disabled).toBe(false));
  });

  it("opens the system in the 3D editor and submits the job with the quantum region chosen there", async () => {
    const { mock } = clocked();
    const submit = vi.spyOn(mock, "submit");
    const opened = vi.spyOn(mock, "openEditorSession").mockResolvedValue({ session_id: "editor-session-1", revision: 0, structures: [],
      active: 0, selection: [], can_undo: false, can_redo: false, log_lines: 0 });
    form(mock);
    fireEvent.click(await screen.findByRole("radio", { name: "QM/MM" }));
    const choose = screen.getByRole("button", { name: "Choose the quantum region in the 3D editor" }) as HTMLButtonElement;
    expect(choose.disabled).toBe(true);
    const system = standInSystem(null);
    fireEvent.change(screen.getByLabelText("Protein system file"), { target: { files: [file("ala.system.json", system)] } });
    await waitFor(() => expect(choose.disabled).toBe(false));
    fireEvent.click(choose);
    expect(opened).toHaveBeenCalledWith({ file: { name: "ala.system.json", text: JSON.stringify(system) } });
    const frame = await screen.findByTitle("3D editor") as HTMLIFrameElement;
    const say = (data: unknown) => act(() => { window.dispatchEvent(new MessageEvent("message", { origin: location.origin, source: frame.contentWindow, data })); });
    say({ type: "qcw:editor-session", session_id: "editor-session-1" });
    fireEvent.click(screen.getByRole("button", { name: "Use this quantum region" }));
    say({ type: "qcw:editor-use-qmmm", setup: JSON.stringify(setup([2, 3, 4, 5])) });
    expect(await screen.findByText(/^ala-region-1\.qmmm\.json: the setup can run/)).toBeTruthy();
    const target = screen.getByRole("button", { name: "Submit" }) as HTMLButtonElement;
    await waitFor(() => expect(target.disabled).toBe(false));
    fireEvent.click(target);
    await waitFor(() => expect(submit).toHaveBeenCalled());
    const body = submit.mock.calls[0]![0];
    expect(body.input_toml).toContain('setup = ["ala-region-1.qmmm.json"]\nsystem = "ala.system.json"\n');
    expect(JSON.parse(atob(body.script_files!["ala-region-1.qmmm.json"]!))).toEqual(setup([2, 3, 4, 5]));
  });

  it("shows the QM/MM defaults as provisional", async () => {
    const { mock } = clocked();
    form(mock);
    fireEvent.click(await screen.findByRole("radio", { name: "QM/MM" }));
    expect(screen.getByText(/ωB97X-3c is the provisional default/)).toBeTruthy();
    expect(screen.getByText(/RCD is the provisional default/)).toBeTruthy();
    expect(screen.getByText(/5.0 Å is the provisional default/)).toBeTruthy();
  });

  it("submits a [prepare] job with the pH and the water choice", async () => {
    const { mock } = clocked();
    const submit = vi.spyOn(mock, "submit");
    form(mock);
    fireEvent.change(await screen.findByLabelText("Structure file"), { target: { files: [new File(["END\n"], "1l2y.pdb")] } });
    fireEvent.change(screen.getByLabelText("pH"), { target: { value: "6.5" } });
    fireEvent.click(screen.getByRole("checkbox", { name: "Remove the crystal waters" }));
    await waitFor(() => expect(screen.getByLabelText("Structure file")).toBeTruthy());
    await new Promise((r) => setTimeout(r, 0));
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));
    await waitFor(() => expect(submit).toHaveBeenCalled());
    const body = submit.mock.calls[0]![0];
    expect(body.input_toml).toContain('[prepare]\nstructure = "1l2y.pdb"\nph = 6.5\nremove_waters = true\n');
    expect(Object.keys(body.script_files ?? {})).toEqual(["1l2y.pdb"]);
  });
});

describe("a QM/MM job's page", () => {
  it("shows the recorded metal warning at the top", async () => {
    const { clock, mock } = clocked();
    const out = await submitProtein(mock, clock, [setup([8], 2)], zincSystem());
    const id = out.jobs[0]!.job_id;
    routed(function Route() { return <JobPage jobId={id} />; }, "/jobs/$jobId", `/jobs/${id}`, mock);
    const warnings = await screen.findAllByTestId("qmmm-warning");
    expect(warnings[0]!.textContent).toBe(METAL_NOTE);
  });

  it("carries the metal note among its unvalidated notes, which the approval step shows", async () => {
    const { clock, mock } = clocked();
    const out = await submitProtein(mock, clock, [setup([8], 2)], zincSystem());
    expect((await mock.job(out.jobs[0]!.job_id)).unvalidated.map((u) => u.note)).toContain(METAL_NOTE);
  });

  it("shows each energy part and the total in hartree and kJ/mol", async () => {
    const { clock, mock } = clocked();
    const out = await submitProtein(mock, clock, [setup([2, 3, 4, 5])]);
    const id = out.jobs[0]!.job_id;
    const result = await mock.qmmmResult(id);
    routed(function Route() { return <JobPage jobId={id} />; }, "/jobs/$jobId", `/jobs/${id}`, mock);
    const total = await screen.findByTestId("energy-total_hartree");
    const value = result.result.energies!.total_hartree;
    expect(within(total).getAllByRole("cell").map((c) => c.textContent)).toEqual(
      [value.toFixed(8), (value * 2625.499639479).toFixed(3)]);
    expect(screen.getByTestId("energy-boundary_bonded_hartree").textContent).toContain("Bonded terms across the boundary");
  });
});

describe("a QM/MM job set's page", () => {
  it("shows different environments rather than a number for jobs with different partition hashes", async () => {
    const { clock, mock } = clocked();
    const out = await submitProtein(mock, clock, [setup([2, 3, 4, 5]), setup([2, 3, 4, 5])]);
    // The second job's result names another partition.
    const second = (mock as unknown as { jobsById: Map<string, { protein: { result: { result: { partition_hash: string } } } }> })
      .jobsById.get(out.jobs[1]!.job_id)!;
    second.protein.result.result.partition_hash = `sha256:${"9".repeat(64)}`;
    routed(function Route() { return <SetScreen setId={out.set_id!} />; }, "/sets/$setId", `/sets/${out.set_id}`, mock);
    expect((await screen.findByTestId("different-environments")).textContent).toMatch(/^different environments/);
    const groups = screen.getAllByTestId("qmmm-group");
    expect(groups).toHaveLength(2);
    for (const g of groups) expect(within(g).getAllByRole("row")).toHaveLength(2);
  });
});

describe("a protein preparation's page", () => {
  it("lists every titratable residue's pKa and state", async () => {
    const { clock, mock } = clocked();
    const out = await mock.submit({ project: "prj-thesis", input_toml: '[prepare]\nstructure = "p.pdb"\nph = 2.0\n',
      script_files: { "p.pdb": btoa("END\n") }, target: "stub", priority: 0 });
    for (const seconds of [5, 600]) { clock.t += seconds * 1000; mock.tick(); }
    const id = out.jobs[0]!.job_id;
    routed(function Route() { return <JobPage jobId={id} />; }, "/jobs/$jobId", `/jobs/${id}`, mock);
    const rows = await screen.findAllByTestId("pka-row");
    expect(rows.map((r) => within(r).getAllByRole("cell").map((c) => c.textContent))).toEqual([
      ["LYS A8", "10.42", "LYS", "PROPKA"], ["ASP A9", "3.88", "ASH", "PROPKA"]]);
    expect(screen.getByRole("button", { name: "Start QM/MM from this structure" })).toBeTruthy();
  });
});
