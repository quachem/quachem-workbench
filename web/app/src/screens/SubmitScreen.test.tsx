import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import type { WorkbenchApi } from "../api/port";
import { ApiProvider } from "../app/api-context";
import { LinkStore, LiveProvider } from "../live/LiveProvider";
import { LOOKUP_NOTICE } from "../submit/MoleculeSources";
import type { TargetOut } from "../api/types";
import { handToNewJob } from "../submit/handoff";
import { handScriptToNewJob } from "../submit/scriptHandoff";
import { SubmitScreen, targetLabel } from "./SubmitScreen";
import { choose, optionNames } from "../test/select";

function show(live = false) {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  const root = createRootRoute({ component: Outlet });
  const page = createRoute({ getParentRoute: () => root, path: "/submit", component: () => <SubmitScreen /> });
  const after = [createRoute({ getParentRoute: () => root, path: "/jobs/$jobId", component: () => null }),
    createRoute({ getParentRoute: () => root, path: "/sets/$setId", component: () => null })];
  const router = createRouter({ routeTree: root.addChildren([page, ...after]), history: createMemoryHistory({ initialEntries: ["/submit"] }) });
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <LiveProvider api={live ? api : { subscribe: () => () => {} } as unknown as WorkbenchApi} store={new LinkStore()}>
      <RouterProvider router={router} /></LiveProvider></QueryClientProvider></ApiProvider>);
  return { api };
}

describe("the molecules of a new job", () => {
  it("shows the PubChem notice once above the molecules, however many there are", async () => {
    show();
    const user = userEvent.setup();
    await screen.findByRole("textbox", { name: "SMILES" });
    await user.click(screen.getByRole("button", { name: "Add another molecule" }));
    await waitFor(() => expect(screen.getAllByRole("textbox", { name: "SMILES" })).toHaveLength(2));
    expect(screen.getAllByText(LOOKUP_NOTICE)).toHaveLength(1);
  });

  it("keeps every molecule when the researcher switches to the list and back", async () => {
    const { api } = show();
    const submit = vi.spyOn(api, "submit");
    const user = userEvent.setup();
    await user.type(await screen.findByRole("textbox", { name: "SMILES" }), "CCO");
    await user.type(screen.getByLabelText(/^Name$/), "ethanol");
    await user.click(screen.getByRole("radio", { name: "List of molecules" }));
    const list = (await screen.findByRole("textbox", { name: "Molecules, one per line" })) as HTMLTextAreaElement;
    expect(list.value).toBe("ethanol, CCO");
    await user.click(list);
    await user.paste("\nvinyl alcohol, C=CO");
    await user.click(screen.getByRole("radio", { name: "One molecule per row" }));
    await waitFor(() => expect(screen.getAllByRole("textbox", { name: "SMILES" }).map((t) => (t as HTMLInputElement).value)).toEqual(["CCO", "C=CO"]));
    expect(screen.getAllByLabelText(/^Name$/).map((t) => (t as HTMLInputElement).value)).toEqual(["ethanol", "vinyl alcohol"]);
    expect(submit).not.toHaveBeenCalled();
  });

  it("does not send the job while a line of the list has no SMILES string, and shows that problem once", async () => {
    const { api } = show();
    const submit = vi.spyOn(api, "submit");
    const user = userEvent.setup();
    await screen.findByRole("textbox", { name: "SMILES" });
    await user.click(screen.getByRole("radio", { name: "List of molecules" }));
    const list = await screen.findByRole("textbox", { name: "Molecules, one per line" });
    await user.click(list);
    await user.paste("water,");
    await user.click(screen.getByRole("button", { name: "Submit" }));
    await screen.findByText(/Line 1 has no SMILES string/);
    expect(screen.getAllByText(/Line 1 has no SMILES string/)).toHaveLength(1);
    expect(submit).not.toHaveBeenCalled();
  });

  it("names the line of the list when the service refuses a molecule", async () => {
    const { api } = show();
    vi.spyOn(api, "submit").mockRejectedValue(new Error("molecule 'water': RDKit cannot read this SMILES string"));
    const user = userEvent.setup();
    await screen.findByRole("textbox", { name: "SMILES" });
    await user.click(screen.getByRole("radio", { name: "List of molecules" }));
    const list = await screen.findByRole("textbox", { name: "Molecules, one per line" });
    await user.click(list);
    await user.paste("\nethanol, CCO\n\nwater, O");
    await user.click(screen.getByRole("button", { name: "Submit" }));
    expect((await screen.findAllByRole("alert")).map((a) => a.textContent)).toContain("Line 4 of the list has a problem.");
  });

  it("does not send a SMILES string whose mistake its field has explained", async () => {
    const { api } = show();
    const submit = vi.spyOn(api, "submit");
    const user = userEvent.setup();
    await user.type(await screen.findByRole("textbox", { name: "SMILES" }), "O2");
    await user.type(screen.getByLabelText(/^Name$/), "oxygen");
    await screen.findByText("The 2 after O opens a ring that never closes.");
    await user.click(screen.getByRole("button", { name: "Submit" }));
    expect((await screen.findAllByRole("alert")).map((a) => a.textContent))
      .toContain("Molecule 1: the SMILES string has a mistake, which its SMILES field explains.");
    expect(submit).not.toHaveBeenCalled();
  });

  it("points to the XYZ structure when the service refuses a molecule given as coordinates", async () => {
    const { api } = show();
    vi.spyOn(api, "submit").mockRejectedValue(new Error("molecule 'pair': atoms 1 and 2 are 0.10 Å apart"));
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText(/^Name$/), "pair");
    await user.click(screen.getByRole("radio", { name: "XYZ coordinates (ångström)" }));
    await user.click(screen.getByRole("textbox", { name: "XYZ structure" }));
    await user.paste("H 0 0 0\nH 0 0 0.1");
    await user.click(screen.getByRole("button", { name: "Submit" }));
    const alerts = (await screen.findAllByRole("alert")).map((a) => a.textContent);
    expect([alerts.includes("Molecule 1 has a problem; see the message under its XYZ structure."),
      alerts.some((a) => a?.includes("0.10 Å apart"))]).toEqual([true, true]);
  });

  it("points to the one-molecule-per-row mode for name lookup while the list is shown", async () => {
    show();
    const user = userEvent.setup();
    await screen.findByRole("textbox", { name: "SMILES" });
    await user.click(screen.getByRole("radio", { name: "List of molecules" }));
    expect(screen.getByText("Name lookup is available in the One molecule per row mode.")).toBeTruthy();
    expect(screen.queryByText(LOOKUP_NOTICE)).toBeNull();
  });
});

describe("the Project list", () => {
  it("shows the project on the protein form too, and files the job in the one chosen there", async () => {
    const { api } = show();
    const submit = vi.spyOn(api, "submit");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("radio", { name: "Protein (QM/MM)" }));
    const projects = await api.projects();
    const last = projects.at(-1)!;
    expect(last.project_id).not.toBe(projects[0]!.project_id);
    await choose(user, screen.getByRole("combobox", { name: "Project" }), last.name);
    await user.upload(screen.getByLabelText("Structure file"), new File(["END\n"], "1l2y.pdb"));
    await user.click(screen.getByRole("button", { name: "Submit" }));
    await waitFor(() => expect(submit).toHaveBeenCalled());
    expect(submit.mock.calls[0]![0].project).toBe(last.project_id);
  });

  it("creates a project from its New project item and chooses it", async () => {
    const { api } = show();
    const user = userEvent.setup();
    const list = await screen.findByLabelText("Project");
    await waitFor(() => expect(list.textContent).toBe("Thesis chapter 3"));
    await choose(user, list, "New project…");
    const dialog = screen.getByRole("dialog", { name: "New project" });
    await user.type(within(dialog).getByLabelText("Name"), "Keto-enol tautomers");
    await user.click(within(dialog).getByRole("button", { name: "Create the project" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "New project" })).toBeNull());
    expect((await api.projects()).map((p) => p.name)).toContain("Keto-enol tautomers");
    await waitFor(() => expect(list.textContent).toBe("Keto-enol tautomers"));
  });
});

describe("the Target list", () => {
  it("labels a Slurm target with the stub engine as stand-in values", () => {
    expect(targetLabel({ name: "cluster-a", config: { kind: "slurm", engine: "stub" } } as TargetOut))
      .toBe("cluster-a (stand-in values, no calculation)");
  });

  it("leaves a real target's name as it is", () => {
    expect(targetLabel({ name: "cluster-a", config: { kind: "slurm", engine: "real" } } as TargetOut)).toBe("cluster-a");
  });

  it("shows a project created elsewhere in the open form's Project list", async () => {
    const { api } = show(true);
    await screen.findByRole("textbox", { name: "SMILES" });
    await api.createProject({ name: "Made elsewhere" });
    const user = userEvent.setup();
    await waitFor(async () => expect(await optionNames(user, screen.getByLabelText("Project"))).toContain("Made elsewhere"));
  });
});

describe("the UV-Vis step on the New job screen", () => {
  it("sends a UV-Vis step that the job page then describes", async () => {
    const { api } = show();
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Name"), "ethanol");
    await user.type(screen.getByRole("textbox", { name: "SMILES" }), "CCO");
    await user.click(await screen.findByRole("switch", { name: "UV-Vis spectrum" }));
    await user.type(await screen.findByLabelText("Number of states"), "20");
    await user.type(screen.getByLabelText("Solvent of your measurement"), "ethanol");
    await user.click(screen.getByRole("button", { name: "ethanol" }));
    await user.click(screen.getByRole("button", { name: "Submit" }));
    await waitFor(async () => {
      const jobs = await api.jobs({});
      expect(jobs.items.some((j) => j.uv_vis_display === "UV-Vis, 20 singlet states, CAM-B3LYP/def2-TZVP, in ethanol (IEF-PCM)")).toBe(true);
    });
  });
});

describe("the layout of the New job form", () => {
  it("summarises the job in plain words beside the sections", async () => {
    show();
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Name"), "ethanol");
    await user.click(await screen.findByRole("switch", { name: "UV-Vis spectrum" }));
    const summary = screen.getByRole("region", { name: "This job" });
    await waitFor(() => expect(within(summary).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "ethanol",
      "Optimisation then frequencies, r2SCAN-3c",
      "then UV-Vis: CAM-B3LYP, 10 singlet states, in the gas phase",
      "Runs on stub (stand-in values, no calculation), on the GPU when it can run the method, otherwise the CPU",
    ]));
    expect(within(summary).getByRole("button", { name: "17 settings use provisional defaults" })).toBeTruthy();
  });

  it("keeps Start, Priority and the jobs to wait for folded under Scheduling until it is opened", async () => {
    show();
    const user = userEvent.setup();
    const scheduling = (await screen.findByText("Scheduling")).closest("details")!;
    expect(scheduling.open).toBe(false);
    await user.click(screen.getByText("Scheduling"));
    expect(scheduling.open).toBe(true);
    expect(within(scheduling).getByLabelText("Priority")).toBeTruthy();
  });

  it("returns the start time to As soon as possible from the picker", async () => {
    show();
    const user = userEvent.setup();
    await user.click(await screen.findByText("Scheduling"));
    const field = screen.getByRole("button", { name: "Start" });
    expect(field.textContent).toBe("As soon as possible");
    await user.click(field);
    await user.click(screen.getByRole("radio", { name: "At a set time" }));
    await user.click(within(screen.getByRole("dialog", { name: "Choose a date and time" })).getByRole("button", { name: "Set" }));
    expect(field.textContent).not.toBe("As soon as possible");
    await user.click(field);
    await user.click(within(screen.getByRole("dialog", { name: "Choose a date and time" })).getByRole("radio", { name: "As soon as possible" }));
    expect(field.textContent).toBe("As soon as possible");
  });

  it("numbers the four sections in reading order", async () => {
    show();
    await screen.findByRole("textbox", { name: "SMILES" });
    expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent))
      .toEqual(["1Molecules", "2Calculation", "3Spectra", "4Where and when", "This job"]);
  });
});

describe("a script job on the New job form", () => {
  const template = async (user: ReturnType<typeof userEvent.setup>) => {
    await user.click(await screen.findByRole("radio", { name: "Your script" }));
    await choose(user, await screen.findByLabelText("Start from a template"), "Single point");
  };

  it("hides the Spectra section and the Device field, and numbers Where and when third", async () => {
    show();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("radio", { name: "Your script" }));
    expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent))
      .toEqual(["1Molecules", "2Calculation", "3Where and when", "This job"]);
    expect(screen.queryByLabelText("Device")).toBeNull();
  });

  it("sends the template's text as base64 in script_files, with one job per molecule", async () => {
    const { api } = show();
    const submit = vi.spyOn(api, "submit");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Name"), "water");
    await user.type(screen.getByRole("textbox", { name: "SMILES" }), "O");
    await template(user);
    const text = (await api.scriptTemplates())[0]!.text;
    await user.click(screen.getByRole("button", { name: "Submit" }));
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    const body = submit.mock.calls[0]![0];
    expect(Object.keys(body.script_files ?? {})).toEqual(["single_point.py"]);
    expect(new TextDecoder().decode(Uint8Array.from(atob(body.script_files!["single_point.py"]!), (c) => c.charCodeAt(0)))).toBe(text);
    expect(body.input_toml).toBe('[script]\nfile = "single_point.py"\ndevice = "cpu"\n\n[[molecule]]\nname = "water"\nsmiles = "O"\n');
  });

  it("shows the unvalidated note of every script job before it is sent", async () => {
    show();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("radio", { name: "Your script" }));
    const summary = screen.getByRole("region", { name: "This job" });
    expect(await within(summary).findByText(/Your own scripts are unvalidated\. Please check your work\./)).toBeTruthy();
  });

  it("states the script in the summary", async () => {
    show();
    const user = userEvent.setup();
    await template(user);
    const summary = screen.getByRole("region", { name: "This job" });
    await waitFor(() => expect(within(summary).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "No molecule: one job runs the script", "Your script single_point.py, on the CPU, stops after 1 day",
      "Runs on stub (stand-in values, no calculation)"]));
  });

  it("says that script jobs are switched off in place of the Submit button, and sends nothing", async () => {
    const { api } = show();
    await api.setScriptJobs(false);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("radio", { name: "Your script" }));
    const summary = screen.getByRole("region", { name: "This job" });
    expect(await within(summary).findByText("Script jobs are switched off. Switch them on in Settings, unless the administrator of this computer switched them off.")).toBeTruthy();
    expect(within(summary).queryByRole("button", { name: "Submit" })).toBeNull();
  });
});

describe("a script handed over by a finished job", () => {
  it("opens the form on Your script with it, and submits it without a molecule", async () => {
    handScriptToNewJob({ name: "water-opt.py", text: "print('hello')\n", device: "gpu" });
    const { api } = show();
    const submit = vi.spyOn(api, "submit");
    expect((await screen.findByRole("radio", { name: "Your script" }) as HTMLInputElement).checked).toBe(true);
    expect((screen.getByLabelText("Script file name") as HTMLInputElement).value).toBe("water-opt.py");
    expect((screen.getByRole("radio", { name: "GPU" }) as HTMLInputElement).checked).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Submit" }));
    await waitFor(() => expect(submit).toHaveBeenCalled());
    const body = submit.mock.calls[0]![0];
    expect(body.script_files).toEqual({ "water-opt.py": btoa("print('hello')\n") });
    expect(body.input_toml).not.toContain("[[molecule]]");
  });

  it("fills one form only", async () => {
    handScriptToNewJob({ name: "water-opt.py", text: "print('hello')\n", device: "gpu" });
    show();
    await screen.findByLabelText("Script file name");
    cleanup();
    show();
    expect((await screen.findByRole("radio", { name: "Preset" }) as HTMLInputElement).checked).toBe(true);
  });
});

describe("a reaction barrier on the New job form", () => {
  const H = (x: number) => `1\n\nH ${x} 0 0`;
  it("submits the molecules as one reaction set with their roles and counts, and opens the set", async () => {
    const { api } = show();
    const reaction = vi.spyOn(api, "submitReactionSet");
    const plain = vi.spyOn(api, "submit");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Add another molecule" }));
    const names = screen.getAllByLabelText(/^Name$/);
    await user.type(names[0]!, "HCN");
    await user.type(names[1]!, "guess");
    await user.type(screen.getAllByRole("textbox", { name: "SMILES" })[0]!, "C#N");
    await user.type(screen.getAllByRole("textbox", { name: "SMILES" })[1]!, "C=N");
    await user.click(screen.getByRole("radio", { name: "Reaction barrier" }));
    expect(screen.queryByRole("group", { name: "Task" })).toBeNull();
    expect(screen.getByText(/The transition-state guess is a SMILES string/)).toBeTruthy();
    const count = await screen.findByRole("spinbutton", { name: "Count of HCN" });
    await user.clear(count);
    await user.type(count, "2");
    await user.click(screen.getByRole("button", { name: "Submit" }));
    await waitFor(() => expect(reaction).toHaveBeenCalledTimes(1));
    const body = reaction.mock.calls[0]![0];
    expect(body.name).toBe("HCN, barrier");
    expect(body.input_toml).toContain('role = "reactant"\ncount = 2');
    expect(body.input_toml).toContain('role = "ts"\ncount = 1');
    expect(body.input_toml).not.toContain("task =");
    expect(plain).not.toHaveBeenCalled();
  });

  it("opens on a transition-state search with a scan point's structure", async () => {
    handToNewJob({ name: "scan, point 5", kind: "xyz", text: H(0), charge: "0" }, { task: "ts" });
    show();
    expect((await screen.findByRole("radio", { name: /^Transition state/ }) as HTMLInputElement).checked).toBe(true);
    expect((screen.getByLabelText(/^Name$/) as HTMLInputElement).value).toBe("scan, point 5");
  });

  it("opens on a scan of the marked coordinate and counts its points", async () => {
    handToNewJob({ name: "m", kind: "xyz", text: "2\n\nH 0 0 0\nH 0 0 0.74", charge: "0" }, { task: "scan", coordinate: { kind: "distance", atoms: [1, 3], value: 0.74 } });
    show();
    expect((await screen.findByLabelText("End of scan coordinate 1") as HTMLInputElement).value).toBe("1.74");
    expect(screen.getByText("11 points, each one an optimisation.")).toBeTruthy();
    expect(screen.getByText("Atom 3 is not in this molecule, which has 2 atoms.")).toBeTruthy();
  });
});
