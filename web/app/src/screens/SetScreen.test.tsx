import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { LiveProvider } from "../live/LiveProvider";
import { SetScreen } from "./SetScreen";

async function setup(seeded?: string) {
  const mock = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  const { set_id } = seeded ? { set_id: seeded } : await mock.submit({ project: "prj-thesis", input_toml: '[calculation]\ntask = "single-point"\n\n' +
    '[[molecule]]\nname = "a"\nsmiles = "C"\n\n[[molecule]]\nname = "b"\nsmiles = "O"\n', files: {}, target: "local",
  device: null, not_before: null, after: [], priority: 0, set_name: "pair" });
  const root = createRootRoute({ component: Outlet });
  const page = createRoute({ getParentRoute: () => root, path: "/sets/$setId",
    component: function Route() { return <SetScreen setId={page.useParams().setId} />; } });
  const others = ["/jobs/$jobId", "/projects/$projectId", "/projects"].map((path) =>
    createRoute({ getParentRoute: () => root, path, component: () => null }));
  const router = createRouter({ routeTree: root.addChildren([page, ...others]),
    history: createMemoryHistory({ initialEntries: [`/sets/${set_id}`] }) });
  render(<ApiProvider api={mock}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <LiveProvider api={mock}><RouterProvider router={router} /></LiveProvider></QueryClientProvider></ApiProvider>);
  return mock;
}

describe("scheduling a job set", () => {
  it("applies a chosen time at once, then sends no start time when As soon as possible is chosen", async () => {
    const mock = await setup();
    const rescheduleSet = vi.spyOn(mock, "rescheduleSet");
    const user = userEvent.setup();
    const schedule = await screen.findByRole("group", { name: "Schedule the queued jobs of this set" });
    expect(schedule.textContent).toContain("As soon as possible");
    await user.click(within(schedule).getByRole("button", { name: "Change start time" }));
    await user.click(screen.getByRole("radio", { name: "At a set time" }));
    await user.click(within(screen.getByRole("dialog", { name: "Choose a date and time" })).getByRole("button", { name: "Set" }));
    await waitFor(() => expect(rescheduleSet).toHaveBeenCalledTimes(1));
    expect(rescheduleSet.mock.calls[0]![1]).toEqual(expect.any(String));
    await user.click(screen.getByRole("button", { name: "Change start time" }));
    await user.click(within(screen.getByRole("dialog", { name: "Choose a date and time" })).getByRole("radio", { name: "As soon as possible" }));
    await waitFor(() => expect(rescheduleSet).toHaveBeenLastCalledWith(expect.any(String), null));
  });
});

describe("cancelling a job set", () => {
  it("cancels the set only after the researcher confirms", async () => {
    const mock = await setup();
    const cancelSet = vi.spyOn(mock, "cancelSet");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Cancel the set" }));
    const dialog = screen.getByRole("dialog", { name: "Cancel every unfinished job in this set?" });
    expect(cancelSet).not.toHaveBeenCalled();
    await user.click(within(dialog).getByRole("button", { name: "Cancel the set" }));
    expect(cancelSet).toHaveBeenCalledTimes(1);
  });
});

// The mock's C2H4O isomers have stand-in results from the stub engine (api/mock/results.json):
// acetaldehyde's dipole moment is 3.01 D and its HOMO-LUMO gap 10.77 eV, and vinyl alcohol's E
// is 8.40 kJ/mol above acetaldehyde's.
function showIsomers() {
  const mock = new MockWorkbench();
  const root = createRootRoute({ component: Outlet });
  const page = createRoute({ getParentRoute: () => root, path: "/sets/$setId",
    component: function Route() { return <SetScreen setId={page.useParams().setId} />; } });
  const others = ["/jobs/$jobId", "/projects/$projectId", "/submit", "/projects"].map((path) =>
    createRoute({ getParentRoute: () => root, path, component: () => null }));
  const router = createRouter({ routeTree: root.addChildren([page, ...others]),
    history: createMemoryHistory({ initialEntries: ["/sets/set-c2h4o"] }) });
  render(<ApiProvider api={mock}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <LiveProvider api={mock}><RouterProvider router={router} /></LiveProvider></QueryClientProvider></ApiProvider>);
}

describe("a set's molecules side by side", () => {
  it("shows each molecule's dipole moment and HOMO-LUMO gap side by side", async () => {
    showIsomers();
    const region = await screen.findByRole("region", { name: "Side by side" });
    expect(within(region).getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["acetaldehyde", "vinyl alcohol", "oxirane"]);
    expect(within(region).getByText("Dipole moment 3.01 D")).toBeTruthy();
    expect(within(region).getByText("HOMO-LUMO gap 10.77 eV")).toBeTruthy();
  });

  it("shows a 160-pixel structure for each molecule", async () => {
    showIsomers();
    const region = await screen.findByRole("region", { name: "Side by side" });
    expect(within(region).getAllByRole("img").map((svg) => svg.getAttribute("width"))).toEqual(["160", "160", "160"]);
  });

  it("states vinyl alcohol's E as +8.40 kJ/mol above the lowest", async () => {
    showIsomers();
    const region = await screen.findByRole("region", { name: "Side by side" });
    expect(await within(region).findByText("E +8.40 kJ/mol above the lowest")).toBeTruthy();
  });
});

describe("the set page's ranking", () => {
  it("puts vinyl alcohol first, lowest in G among the mock's isomers", async () => {
    showIsomers();
    const table = await screen.findByRole("table", { name: /^Relative energies/ });
    const first = within(table).getAllByRole("row")[1]!;
    expect(within(first).getAllByRole("cell")[1]!.textContent).toBe("vinyl alcohol");
  });
});

describe("a job set's Export section", () => {
  it("shows one methods paragraph naming every finished molecule", async () => {
    await setup("set-c2h4o");
    const paragraph = await screen.findByTestId("set-methods-paragraph");
    expect(paragraph.textContent).toBe("The values for the three molecules acetaldehyde, vinyl alcohol and oxirane are " +
      "stand-in values from the workbench's stub engine. No calculation was run, so they must not be reported as results.");
  });

  it("asks the service for the set's ZIP for a paper", async () => {
    const mock = await setup("set-c2h4o");
    const setPaper = vi.spyOn(mock, "setPaper");
    await userEvent.click(await screen.findByRole("button", { name: "Download for a paper (ZIP)" }));
    expect(setPaper).toHaveBeenCalledTimes(1);
  });
});

describe("a set of script jobs", () => {
  it("shows one row per job and one column per reported label, with the trust label and no energy ranking", async () => {
    const clock = { t: Date.parse("2026-11-24T09:00:00Z"), now() { return this.t; } };
    const mock = new MockWorkbench({ clock });
    const text = 'import qcw_script as qcw\n';
    const { set_id } = await mock.submit({ project: "prj-teaching", input_toml: '[script]\nfile = "s.py"\n\n' +
      '[[molecule]]\nname = "a"\nsmiles = "C"\n\n[[molecule]]\nname = "b"\nsmiles = "O"\n', script_files: { "s.py": btoa(text) },
    files: {}, target: "stub", device: null, not_before: null, after: [], priority: 0, set_name: "two scripts" });
    for (let i = 0; i < 4; i++) {
      clock.t += 200_000;
      mock.tick();
    }
    expect((await mock.set(set_id!)).jobs.map((j) => [j.state, j.kind])).toEqual([["finished", "script"], ["finished", "script"]]);
    const comparison = vi.spyOn(mock, "setComparison");
    const root = createRootRoute({ component: Outlet });
    const page = createRoute({ getParentRoute: () => root, path: "/sets/$setId",
      component: function Route() { return <SetScreen setId={page.useParams().setId} />; } });
    const others = ["/jobs/$jobId", "/projects/$projectId", "/projects"].map((path) =>
      createRoute({ getParentRoute: () => root, path, component: () => null }));
    const router = createRouter({ routeTree: root.addChildren([page, ...others]),
      history: createMemoryHistory({ initialEntries: [`/sets/${set_id}`] }) });
    render(<ApiProvider api={mock}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <LiveProvider api={mock}><RouterProvider router={router} /></LiveProvider></QueryClientProvider></ApiProvider>);
    const table = await screen.findByRole("table", { name: "Reported values of the set's scripts" });
    await waitFor(() => expect(within(table).getAllByRole("columnheader").map((h) => h.textContent))
      .toEqual(["Job", "State", "Stand-in energy (hartree)"]));
    await waitFor(() => expect(within(table).getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell")[2]!.textContent))
      .toEqual(["-1.1700000000", "-1.1700000000"]));
    expect(screen.getByTestId("trust-label").textContent).toBe("Computed by your script");
    expect(screen.queryByRole("table", { name: /ranking/i })).toBeNull();
    expect(comparison).not.toHaveBeenCalled();
  });
});

describe("a reaction set", () => {
  it("shows the HCN to HNC barriers, saves a unit change, and says that the IRC connects the ends", async () => {
    const mock = await setup("set-hcn");
    const save = vi.spyOn(mock, "saveReactionAnnotations");
    const user = userEvent.setup();
    const table = await screen.findByRole("table", { name: "Barriers in kJ/mol" });
    expect(within(table).getAllByRole("row")[1]!.textContent).toBe("E210.0169.140.9");
    expect(screen.getByText(/connects this transition state to the reactants and to the products/)).toBeTruthy();
    await user.click(screen.getByRole("radio", { name: "kcal/mol" }));
    await waitFor(() => expect(save).toHaveBeenCalledWith("set-hcn", expect.objectContaining({ unit: "kcal" })));
    const kcal = await screen.findByRole("table", { name: "Barriers in kcal/mol" });
    expect(within(kcal).getAllByRole("row")[1]!.textContent).toBe("E50.1940.429.77");
  });

  it("shows the reason in place of a barrier when the service refuses one", async () => {
    const refusal = "HNC was computed with b3lyp/def2-SVP and the transition state with hf/def2-SVP, so no barrier can be computed.";
    const table = MockWorkbench.prototype.reactionTable;
    const refused = vi.spyOn(MockWorkbench.prototype, "reactionTable").mockImplementation(async function (this: MockWorkbench, id, choices) {
      return { ...await table.call(this, id, choices), rows: [], rates: [], diagram: [], refusal };
    });
    await setup("set-hcn");
    expect((await screen.findByRole("alert")).textContent).toBe(refusal);
    expect(screen.queryByRole("table", { name: "Barriers in kJ/mol" })).toBeNull();
    expect(screen.queryByRole("img", { name: /Energy diagram/ })).toBeNull();
    expect(screen.getByRole("table", { name: "Molecules of the reaction" })).toBeTruthy();
    refused.mockRestore();
  });

  it("gives each molecule its role and the kind of stationary point its job found", async () => {
    await setup("set-hcn");
    const rows = within(await screen.findByRole("table", { name: "Molecules of the reaction" })).getAllByRole("row");
    expect(rows).toHaveLength(4);
    expect(rows[2]!.textContent).toContain("HCN isomerisation: transition stateTransition state1");
    expect(rows[2]!.textContent).toContain("first-order saddle");
  });
});
