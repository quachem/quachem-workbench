// The interface's guarantees, one test each, named in plain English (spec section 7).
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRoute, createRootRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it, vi } from "vitest";
import type { WorkbenchApi } from "../api/port";
import { SpectrumView } from "../results/SpectrumView";
import { mockUvVisJob, renderUvVis } from "../results/UvVisView.test";
import { mockNmrJob, renderNmr } from "../results/NmrView.test";
import { renderTs } from "../results/TsView.test";
import { PROVISIONAL_COLUMNS, Ranking } from "../sets/Ranking";
import { barriersCsv } from "../sets/reaction";
import { LastChecked, StateBadge, StateConfirmation } from "../ui/Badges";
import { downloadText } from "../ui/download";

vi.mock("../ui/download", () => ({ downloadText: vi.fn() }));
import { MockWorkbench } from "../api/mock/mockApi";
import reactionsJson from "../api/mock/reactions.json";
import results from "../api/mock/results.json";
import type { BarrierTable, JobOut, ResultOut } from "../api/types";
import { frequenciesCsv, frequenciesJcamp, moleculeXyz, resultSummaryText, setEnergiesCsv } from "../chem/export";
import { compareIsomers } from "../api/mock/isomers";
import { DISPLAY_DEFAULTS_SOURCE, scaleModes } from "../chem/spectrum";
import { isStub, STUB_NOTICE } from "../chem/stub";
import { GAS_PHASE } from "../format/labels";
import { serviceView, targetView } from "../live/connection";
import { applyEvent, LinkStore, LiveProvider } from "../live/LiveProvider";
import { ExportPanel, ResultSummaryPanel } from "../results/ResultPanels";
import { ApiProvider } from "../app/api-context";
import { emptyMolecule } from "../submit/draft";
import { MoleculeSources } from "../submit/MoleculeSources";
import { SubmitScreen } from "../screens/SubmitScreen";
import { JobPage } from "../screens/JobScreen";
import { SetScreen } from "../screens/SetScreen";
import { ScriptResultView } from "../results/ScriptResultView";

const RESULTS = results as unknown as Record<string, ResultOut>;
const reactions = reactionsJson as unknown as Record<string, BarrierTable>;
const job = (id: string) => ({ job_id: id, name: id, task: "opt-freq", method: "r2scan-3c",
  basis: "def2-mtzvpp", provisional_defaults: ["method"] }) as JobOut;
const clock = () => ({ t: Date.parse("2026-11-24T09:00:00Z"), now() { return this.t; } });

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? sourceFiles(path) : /\.(ts|tsx)$/.test(name) && !/\.test\./.test(name) ? [path] : [];
  });
}

describe("invariants", () => {
  it("A dropped connection never marks a job as failed", async () => {
    const api = new MockWorkbench({ clock: clock() });
    const before = (await api.jobs()).items.map((j) => [j.job_id, j.state]);
    api.setTargetAvailable("local", false);
    api.setLink("down");
    api.setLink("open");
    expect((await api.jobs()).items.map((j) => [j.job_id, j.state])).toEqual(before);

    // The interface side: a lost link changes the link state and leaves every cached job as it was.
    const running = await api.job("job-running");
    const client = new QueryClient();
    client.setQueryData(["job", running.job_id], running);
    const store = new LinkStore();
    store.set({ link: "open" });
    applyEvent({ kind: "link", state: "retrying" }, client, store, () => {});
    expect(store.get().link).toBe("retrying");
    expect(client.getQueryData(["job", running.job_id])).toEqual(running);

    render(
      <QueryClientProvider client={client}>
        <LiveProvider api={{ subscribe: () => () => {} } as unknown as WorkbenchApi} store={store}>
          <StateBadge job={running} />
          <LastChecked job={running} now={Date.parse(running.last_confirmed_at) + 60_000} />
        </LiveProvider>
      </QueryClientProvider>);
    expect(screen.getByText("Running")).toBeTruthy();
    expect(screen.queryByText(/failed/i)).toBeNull();
    expect(screen.getByText(/^not checked since /)).toBeTruthy();
  });

  it("A job whose state the service cannot confirm is shown as its last known state", async () => {
    const api = new MockWorkbench({ clock: clock() });
    api.setTargetAvailable("local", false);
    const running = await api.job("job-running");
    expect([running.state, running.confirmed_current]).toEqual(["running", false]);
    expect(running.last_confirmed_at).toBeTruthy();
  });

  it("A job whose target has not been checked yet is never shown as unreachable or failed", async () => {
    const queued = { ...(await new MockWorkbench({ clock: clock() }).job("job-tonight")),
      confirmation: "checking", confirmed_current: false } as JobOut;
    const store = new LinkStore();
    store.set({ link: "open" });
    render(
      <QueryClientProvider client={new QueryClient()}>
        <LiveProvider api={{ subscribe: () => () => {} } as unknown as WorkbenchApi} store={store}>
          <StateBadge job={queued} /><StateConfirmation job={queued} />
          <LastChecked job={queued} now={Date.parse(queued.last_confirmed_at)} />
        </LiveProvider>
      </QueryClientProvider>);
    expect(screen.getByRole("status").textContent).toMatch(/^Checking target local; the job starts when the check ends\./);
    expect(screen.queryByText(/cannot be reached|failed|last known/i)).toBeNull();
  });

  it("Every connection state has a text label and an icon, so colour is never the only signal", () => {
    const t = { name: "local", available: false, unavailable_reason: "x", running: 0, queued: 0,
      config: { name: "local", max_concurrent: 1 } } as Parameters<typeof targetView>[0];
    for (const v of [serviceView("open", 0), serviceView("connecting", null), serviceView("retrying", 0),
      serviceView("signed-out", 0), targetView(t, "open", 0), targetView({ ...t, available: true }, "open", 0),
      targetView(t, "retrying", 0)]) {
      expect(v.label.length > 0 && v.icon.length > 0 && v.tooltip.length > 0).toBe(true);
    }
  });

  it("A target that is being checked keeps its last known state and never shows a job as failed", () => {
    const t = { name: "local", available: true, unavailable_reason: null, running: 1, queued: 0,
      checked_at: "2026-11-24T20:00:00Z", checking: true,
      config: { name: "local", max_concurrent: 1 } } as Parameters<typeof targetView>[0];
    for (const v of [targetView(t, "open", 0), targetView({ ...t, checked_at: null }, "open", 0),
      targetView({ ...t, available: false, unavailable_reason: "x" }, "open", 0)]) {
      expect(v.label).toContain("hecking");
      expect(v.icon.length > 0 && v.tooltip.length > 0).toBe(true);
      expect(`${v.label} ${v.tooltip}`).not.toMatch(/job (is|has) failed/i);
    }
  });

  it("Every job change the service pushes replaces the job shown on screen", async () => {
    const client = new QueryClient();
    const stale = await new MockWorkbench({ clock: clock() }).job("job-tonight");
    client.setQueryData(["job", "job-tonight"], stale);
    const fresh = { ...stale, priority: 9 };
    applyEvent({ kind: "job", id: "e:1", job: fresh }, client, new LinkStore(), () => {});
    expect(client.getQueryData(["job", "job-tonight"])).toEqual(fresh);
  });

  it("Every molecular result shown or exported is labelled as a gas-phase value", () => {
    for (const [id, out] of Object.entries(RESULTS)) {
      if (out.summary.status === "completed") expect(resultSummaryText(job(id), out), id).toContain(GAS_PHASE);
    }
    expect(frequenciesCsv(scaleModes([1000], [1], 1), 1, 10)).toContain("gas-phase values");
  });

  it("A stand-in result from the stub engine is always labelled and never cited", () => {
    for (const [id, out] of Object.entries(RESULTS)) {
      expect(isStub(out), id).toBe(true);
      expect(out.summary.citations, id).toEqual([]);
      if (out.summary.status === "completed") {
        const text = resultSummaryText(job(id), out);
        expect(text, id).toContain("STAND-IN DATA.");
        expect(text, id).not.toContain("References");
      }
    }
  });

  it("The service's stand_in flag and the stub-engine provenance entry agree for every stored result", () => {
    for (const [id, out] of Object.entries(RESULTS)) {
      expect(out.summary.stand_in, id).toBe("stub-engine" in out.result.provenance.engine_versions);
    }
  });

  it("A result is labelled as stand-in data when either the flag or the provenance says so", () => {
    const real = { ...RESULTS["job-water"]!, summary: { ...RESULTS["job-water"]!.summary, stand_in: false },
      result: { ...RESULTS["job-water"]!.result, provenance: { ...RESULTS["job-water"]!.result.provenance,
        engine_versions: { pyscf: "2.9.0" } } } };
    expect(isStub(real)).toBe(false);
    expect(isStub({ ...real, summary: { ...real.summary, stand_in: true } })).toBe(true);
    expect(isStub({ ...real, result: { ...real.result, provenance: { ...real.result.provenance,
      engine_versions: { "stub-engine": "1" } } } })).toBe(true);
  });

  it("Every export of a stand-in result carries the stand-in label", () => {
    const STAND_IN = "STAND-IN DATA: no calculation was run; these values must not be reported as results.";
    const downloads = vi.mocked(downloadText);
    for (const id of ["job-water", "job-acetaldehyde"]) {
      const out = RESULTS[id]!;
      downloads.mockClear();
      const { unmount } = render(<ApiProvider api={new MockWorkbench()}><QueryClientProvider client={new QueryClient()}>
        <ExportPanel job={job(id)} out={out} /></QueryClientProvider></ApiProvider>);
      for (const label of ["Download the structure (XYZ)", "Download the summary (text)",
        "Download the full result (JSON)"]) fireEvent.click(screen.getByText(label));
      const [xyz, summary, json] = downloads.mock.calls.map((c) => c[1]);
      expect(xyz!.split("\n")[1], id).toBe(`${STAND_IN} ${id} r2scan-3c/def2-mtzvpp job ${id} (gas phase)`);
      expect(summary, id).toContain(`STAND-IN DATA. ${STUB_NOTICE}`);
      expect(JSON.parse(json!).result.provenance.engine_versions["stub-engine"], id)
        .toBe("stand-in values; no calculation was run");
      expect(JSON.parse(json!).summary.citations, id).toEqual([]);
      unmount();

      downloads.mockClear();
      const view = render(<ApiProvider api={new MockWorkbench()}><QueryClientProvider client={new QueryClient()}>
        <SpectrumView job={job(id)} out={out} /></QueryClientProvider></ApiProvider>);
      fireEvent.click(screen.getByText("Download the frequencies (CSV)"));
      expect(downloads.mock.calls[0]![1].split("\n")[0], id).toBe(`# ${STAND_IN}`);
      fireEvent.click(screen.getByText("Download the frequencies (JCAMP-DX)"));
      const jcamp = downloads.mock.calls[1]![1].split("\n");
      expect(jcamp[0], id).toBe(`##TITLE=STAND-IN DATA - ${id}`);
      expect(jcamp, id).toContain(`$$ ${STAND_IN}`);
      expect(jcamp, id).toContain(`##LONG DATE=${STAND_IN}`);
      view.unmount();
    }
    expect(frequenciesCsv(scaleModes([1000], [1], 1), 1, 10, true).split("\n")[0]).toBe(`# ${STAND_IN}`);
    expect(frequenciesJcamp("c", scaleModes([1000], [1], 1), 1, true).split("\n")).toContain(`$$ ${STAND_IN}`);
    expect(setEnergiesCsv([], true).split("\n").slice(0, 2)).toEqual([`# ${STAND_IN}`, "# Relative energies; gas-phase values"]);
    expect(barriersCsv(reactions["rrho/1atm/false"]!, true).split("\n")[0]).toBe(`# ${STAND_IN}`);
    expect(moleculeXyz(RESULTS["job-water"]!.result.final_molecule!, "c", true).split("\n")[1]).toBe(`${STAND_IN} c`);
  });

  it("No molecule name is sent to PubChem while name lookup is turned off", async () => {
    const api = new MockWorkbench({ clock: clock() });
    await api.patchSettings({ name_lookup: false });
    const spy = vi.spyOn(api, "lookupName");
    render(<QueryClientProvider client={new QueryClient()}><ApiProvider api={api}>
      <MoleculeSources m={emptyMolecule()} onChange={() => {}} onReplace={() => {}} /></ApiProvider></QueryClientProvider>);
    const input = (await screen.findByLabelText("Look up a name")) as HTMLInputElement;
    expect(input.disabled).toBe(true); // disabled before the settings answer, and after they say off
    await screen.findByText(/Turn name lookup on in Settings/);
    expect(input.disabled).toBe(true);
    fireEvent.change(input, { target: { value: "benzene" } });
    fireEvent.keyDown(input, { key: "Enter" });
    fireEvent.click(screen.getByRole("button", { name: "Look up in PubChem" }));
    expect(spy).not.toHaveBeenCalled();
  });

  it("A structure that is not a minimum is never presented as a minimum", () => {
    const out = RESULTS["job-not-minimum"]!;
    render(<ResultSummaryPanel out={out} />);
    expect(screen.getByText("NOT A MINIMUM: 1 imaginary frequency (412i cm⁻¹)")).toBeTruthy();
    expect(screen.queryByText(/^A minimum/)).toBeNull();
    expect(resultSummaryText(job("job-not-minimum"), out)).toContain("NOT A MINIMUM");
  });

  it("A finished job whose structure is not a minimum is never shown as plainly finished wherever its state appears", async () => {
    const api = new MockWorkbench({ clock: clock() });
    const notMinimum = await api.job("job-not-minimum");
    expect([notMinimum.state, notMinimum.is_minimum]).toEqual(["finished", false]);
    render(<StateBadge job={notMinimum} />);
    expect([screen.getByTestId("state-badge").textContent, screen.getByTestId("state-badge").dataset.tone])
      .toEqual(["NOT A MINIMUM: 1 imaginary frequency", "error"]);
    expect(screen.queryByText("Finished")).toBeNull();
  });

  it("Thermochemistry is shown only for a result that is a minimum", () => {
    // The water fixture has thermochemistry; mark its frequency analysis as a non-minimum.
    const water = structuredClone(RESULTS["job-water"]!) as { result: { vibrations: { is_minimum: boolean } } } & ResultOut;
    expect(water.summary.thermochemistry).toBeTruthy();
    const asMinimum = render(<ResultSummaryPanel out={water} />);
    expect(screen.getByText("Gibbs energy G")).toBeTruthy();
    asMinimum.unmount();
    expect(resultSummaryText(job("job-water"), water)).toContain("Gibbs energy G");
    water.result.vibrations.is_minimum = false;
    render(<ResultSummaryPanel out={water} />);
    expect(screen.queryByText("Gibbs energy G")).toBeNull();
    expect(resultSummaryText(job("job-water"), water)).not.toContain("Gibbs energy G");
    const [group] = compareIsomers([{ job_id: "a", name: "a", method: "m", basis: "b", elements: ["H", "H"],
      energy_hartree: -1, gibbs_hartree: -0.99, zpe_hartree: 0.01, enthalpy_hartree: -0.98,
      conditions: { temperature_k: 298.15, pressure_pa: 101325 }, is_minimum: false, imaginary_frequencies_cm1: [-500],
      charge: 0, multiplicity: 1, pending: false, grid_level: null, ecp: null, stand_in: false }]);
    expect(group!.rows[0]!.delta_g_kj).toBeNull();
  });

  it("Every display default the interface applies records its source and is marked provisional", () => {
    expect(DISPLAY_DEFAULTS_SOURCE).toMatch(/provisional/);
  });

  it("The session key is read in one place and never stored outside sessionStorage", () => {
    // The 3D editor (web/editor) shares the rule: its demo sends the key through http.ts. Every
    // folder must exist, so a moved folder cannot silently drop out of the check.
    const web = join(process.cwd(), "..");
    const folders = ["app/src", "editor/src", "editor/demo", "editor/e2e", "editor/scripts"];
    expect(folders.filter((dir) => !existsSync(join(web, dir)))).toEqual([]);
    const files = folders.flatMap((dir) => sourceFiles(join(web, dir)));
    const name = (f: string) => f.slice(web.length + 1).replace(/\\/g, "/");
    const readers = files.filter((f) => readFileSync(f, "utf8").includes("qcwSessionKey"));
    expect(readers.map(name)).toEqual(["app/src/api/http.ts"]);
    // readSessionKey() is called only by http.ts itself and the 3D editor's transport, which the editor page and the editor demo use.
    const callers = files.filter((f) => /\breadSessionKey\(/.test(readFileSync(f, "utf8")));
    expect(callers.map(name).sort()).toEqual(["app/src/api/http.ts", "app/src/editorPage/transport.ts"]);
    // The sketcher page (app/src/sketcher) runs in a sandboxed frame with an opaque origin and no
    // session; its storage shim gives Ketcher an in-memory localStorage. No other file in either
    // package touches localStorage, and the sketcher never holds the session key.
    const sketcher = files.filter((f) => name(f).startsWith("app/src/sketcher/"));
    expect(files.filter((f) => !sketcher.includes(f) && readFileSync(f, "utf8").includes("localStorage"))).toEqual([]);
    expect(sketcher.filter((f) => readFileSync(f, "utf8").includes("qcwSessionKey"))).toEqual([]);
  });
});

describe("invariants: molecules", () => {
  it("a structure of several separate molecules never reaches the job with only one of them", async () => {
    const api = new MockWorkbench({ clock: clock() });
    const submit = vi.spyOn(api, "submit");
    const root = createRootRoute({ component: Outlet });
    const page = createRoute({ getParentRoute: () => root, path: "/submit", component: () => <SubmitScreen /> });
    const after = [createRoute({ getParentRoute: () => root, path: "/jobs/$jobId", component: () => null }),
      createRoute({ getParentRoute: () => root, path: "/sets/$setId", component: () => null })];
    const router = createRouter({ routeTree: root.addChildren([page, ...after]),
      history: createMemoryHistory({ initialEntries: ["/submit"] }) });
    render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <LiveProvider api={{ subscribe: () => () => {} } as unknown as WorkbenchApi} store={new LinkStore()}>
        <RouterProvider router={router} /></LiveProvider></QueryClientProvider></ApiProvider>);
    const user = userEvent.setup();
    await user.type(await screen.findByRole("textbox", { name: "SMILES" }), "O.C");
    await user.click(await screen.findByRole("button", { name: "Use these molecules" }));
    await user.click(await screen.findByRole("button", { name: "Add each as its own molecule" }));
    await waitFor(() => expect(document.activeElement).toBe(screen.getByDisplayValue("H2O")));
    await user.type(screen.getByLabelText("Job set name"), "water and methane");
    await user.click(screen.getByRole("button", { name: "Submit" }));
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    const toml = submit.mock.calls[0]![0].input_toml;
    expect([(toml.match(/\[\[molecule\]\]/g) ?? []).length, toml.includes('name = "H2O"'), toml.includes('name = "CH4"')])
      .toEqual([2, true, true]);
  });
  it("a SMILES string with a dot is never submitted as one molecule", async () => {
    const api = new MockWorkbench({ clock: clock() });
    const submit = vi.spyOn(api, "submit");
    const root = createRootRoute({ component: Outlet });
    const page = createRoute({ getParentRoute: () => root, path: "/submit", component: () => <SubmitScreen /> });
    const router = createRouter({ routeTree: root.addChildren([page]),
      history: createMemoryHistory({ initialEntries: ["/submit"] }) });
    render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <LiveProvider api={{ subscribe: () => () => {} } as unknown as WorkbenchApi} store={new LinkStore()}>
        <RouterProvider router={router} /></LiveProvider></QueryClientProvider></ApiProvider>);
    const user = userEvent.setup();
    await user.type(await screen.findByRole("textbox", { name: "SMILES" }), "O.C");
    await user.type(screen.getByLabelText(/^Name$/), "water and methane");
    await user.click(screen.getByRole("button", { name: "Submit" }));
    expect((await screen.findByRole("alert")).textContent).toContain("the dot in this SMILES string separates molecules");
    expect(submit).not.toHaveBeenCalled();
  });
});

describe("invariants: job-set comparison", () => {
  it("The set ranking always marks ΔE+ZPE, ΔH and the populations as provisional", async () => {
    const [group] = await new MockWorkbench().setComparison("set-c2h4o").then((c) => c.groups);
    const router = createRouter({ routeTree: createRootRoute({ component: () => <Ranking group={group!} unit="kJ/mol" by="dG" onBy={() => {}} /> }),
      history: createMemoryHistory({ initialEntries: ["/"] }) });
    render(<RouterProvider router={router} />);
    expect(await screen.findByText(PROVISIONAL_COLUMNS)).toBeTruthy();
    for (const name of ["ΔE+ZPE", "ΔH", "Population"]) {
      expect(screen.getByRole("columnheader", { name }).getAttribute("title")).toMatch(/^Provisional/);
    }
  });

  it("A structure that is not a minimum is never called most stable", async () => {
    const [group] = compareIsomers([
      { job_id: "p", name: "planar", method: "m", basis: "b", elements: ["N", "H", "H", "H"], energy_hartree: -56.5,
        charge: 0, multiplicity: 1, pending: false, gibbs_hartree: null, zpe_hartree: null, enthalpy_hartree: null,
        conditions: null, is_minimum: false, imaginary_frequencies_cm1: [-845], grid_level: null, ecp: null, stand_in: false },
      { job_id: "q", name: "pyramidal", method: "m", basis: "b", elements: ["N", "H", "H", "H"], energy_hartree: -56.49,
        charge: 0, multiplicity: 1, pending: false, gibbs_hartree: null, zpe_hartree: null, enthalpy_hartree: null,
        conditions: null, is_minimum: true, imaginary_frequencies_cm1: [], grid_level: null, ecp: null, stand_in: false }]);
    const router = createRouter({ routeTree: createRootRoute({ component: () => <Ranking group={group!} unit="kJ/mol" by="dE" onBy={() => {}} /> }),
      history: createMemoryHistory({ initialEntries: ["/"] }) });
    render(<RouterProvider router={router} />);
    await screen.findByRole("table");
    expect(screen.queryAllByText("most stable")).toEqual([]);
    expect(screen.getAllByText("lowest E (not a minimum)").length).toBe(2); // the table and the chart
  });

  it("Every spectrum match the interface shows says that a score does not prove a structure", async () => {
    const out = await new MockWorkbench().spectrumMatch("set-c2h4o", { factor: 1, fwhm: 10, peaks: [1748] });
    expect(out.note).toContain("does not prove the structure");
  });
});

describe("invariants: UV-Vis spectrum", () => {
  it("every UV-Vis spectrum shown states its broadening width and any energy shift", async () => {
    renderUvVis(mockUvVisJob({ fwhmEv: 0.45, shiftEv: 0.1 }));
    expect(await screen.findByText(/Gaussian width 0.45 eV, shifted by \+0.10 eV/)).toBeTruthy();
  });

  it("a spectrum is never drawn for excited states that did not converge", async () => {
    renderUvVis(mockUvVisJob({ failed: true }));
    expect(await screen.findByText(/did not converge/)).toBeTruthy();
    expect(screen.queryByRole("img", { name: /UV-Vis spectrum/ })).toBeNull();
  });

  it("every UV-Vis spectrum shown states whether it is a gas-phase or a solvent calculation", async () => {
    const gas = renderUvVis(mockUvVisJob({ solvent: null }));
    expect(await screen.findByText(/These are gas-phase vertical excitations/)).toBeTruthy();
    gas.unmount();
    renderUvVis(mockUvVisJob({ solvent: "ethanol" }));
    expect(await screen.findByText(/continuum model of ethanol/)).toBeTruthy();
  });
});

describe("invariants: script jobs", () => {
  /** A finished set of two script jobs on the stub target, as the New job form submits it. */
  async function scriptSet() {
    const c = clock();
    const api = new MockWorkbench({ clock: c });
    const { set_id } = await api.submit({ project: "prj-teaching", input_toml: '[script]\nfile = "s.py"\n\n' +
      '[[molecule]]\nname = "a"\nsmiles = "C"\n\n[[molecule]]\nname = "b"\nsmiles = "O"\n', script_files: { "s.py": btoa("print(1)\n") },
    files: {}, target: "stub", device: null, not_before: null, after: [], priority: 0, set_name: "scripts" });
    for (let i = 0; i < 4; i++) { c.t += 200_000; api.tick(); }
    return { api, setId: set_id! };
  }

  /** The job page or the set page at `path`, with the routes their links lead to. */
  function page(api: WorkbenchApi, path: string, element: () => React.ReactNode) {
    const root = createRootRoute({ component: Outlet });
    const routes = ["/jobs/$jobId", "/sets/$setId", "/projects/$projectId", "/projects", "/submit"].map((p) =>
      createRoute({ getParentRoute: () => root, path: p, component: path.startsWith(p.slice(0, 5)) ? element : () => null }));
    const router = createRouter({ routeTree: root.addChildren(routes), history: createMemoryHistory({ initialEntries: [path] }) });
    render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <LiveProvider api={api}><RouterProvider router={router} /></LiveProvider></QueryClientProvider></ApiProvider>);
  }

  it("A script result is always shown with the label Computed by your script", async () => {
    const { api, setId } = await scriptSet();
    const { jobs } = await api.set(setId);
    for (const job of [...jobs, await api.job("job-script-scan")]) {
      expect((await api.scriptResult(job.job_id)).trust_label).toBe("Computed by your script");
    }
    const job = await api.job("job-script-scan");
    const out = await api.scriptResult("job-script-scan");
    const view = render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}><LiveProvider api={api}>
      <RouterProvider router={createRouter({ routeTree: createRootRoute({ component: () =>
        <ScriptResultView job={job} out={out} /> }), history: createMemoryHistory({ initialEntries: ["/"] }) })} />
    </LiveProvider></QueryClientProvider></ApiProvider>);
    expect((await screen.findByTestId("trust-label")).textContent).toBe("Computed by your script");
    view.unmount();
    page(api, "/jobs/job-script-scan", function Route() { return <JobPage jobId="job-script-scan" />; });
    await screen.findByRole("tab", { name: "Reported values" });
    expect(screen.getByTestId("trust-label").textContent).toBe("Computed by your script");
    cleanup();
    page(api, `/sets/${setId}`, function Route() { return <SetScreen setId={setId} />; });
    await screen.findByRole("table", { name: "Reported values of the set's scripts" });
    expect(screen.getByTestId("trust-label").textContent).toBe("Computed by your script");
  });

  it("A script job's energies never appear in a job set's energy ranking", async () => {
    const { api, setId } = await scriptSet();
    await expect(api.setComparison(setId)).rejects.toThrow("whose results have no energy comparison");
    const comparison = vi.spyOn(api, "setComparison");
    page(api, `/sets/${setId}`, function Route() { return <SetScreen setId={setId} />; });
    const table = await screen.findByRole("table", { name: "Reported values of the set's scripts" });
    await waitFor(() => expect(table.textContent).toContain("-1.1700000000"));
    expect(screen.queryByRole("region", { name: /^Ranking/ })).toBeNull();
    expect(screen.queryByText("Which isomer is most stable?")).toBeNull();
    expect(screen.queryByText("Relative energies")).toBeNull();
    expect(comparison).not.toHaveBeenCalled();
  });
});

describe("invariants: transition states", () => {
  it("a structure is never called a transition state or a first-order saddle point unless it is a first-order saddle point", async () => {
    for (const stationary_point of ["higher-order saddle", "minimum", "not stationary", null] as const) {
      await renderTs({ stationary_point, message: null });
      const heading = (await screen.findAllByRole("heading", { level: 2 }))[0]!;
      expect(heading.textContent, String(stationary_point)).not.toMatch(/transition state|first-order/i);
      expect(screen.getByRole("alert"), String(stationary_point)).toBeTruthy();
      cleanup();
    }
  });
});

describe("invariants: NMR shifts", () => {
  it("every NMR shift shown is labelled as a gas-phase value", async () => {
    renderNmr(mockNmrJob());
    expect(await screen.findByText(/These are gas-phase shifts/)).toBeTruthy();
  });

  it("every NMR shift shown states the conversion that produced it", async () => {
    renderNmr(mockNmrJob());
    expect(await screen.findByText(/1H shifts are relative to tetramethylsilane/)).toBeTruthy();
  });
});
