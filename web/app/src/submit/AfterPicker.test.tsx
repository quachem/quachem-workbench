import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { AfterPicker } from "./AfterPicker";

function show(project: string, onChange = vi.fn(), value: string[] = [], api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } })) {
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <AfterPicker project={project} value={value} onChange={onChange} /></QueryClientProvider></ApiProvider>);
  return { api, onChange };
}

describe("the jobs and job sets a new job waits for", () => {
  it("lists the project's job sets and jobs as checkboxes", async () => {
    show("prj-thesis");
    expect(await screen.findByRole("checkbox", { name: "C2H4O isomers, 3 of 3 finished" })).toBeTruthy();
    expect(screen.getByRole("checkbox", { name: "water, Finished" })).toBeTruthy();
    expect(screen.getByRole("checkbox", { name: "water, tight convergence, Running" })).toBeTruthy();
  });

  it("lists unfinished jobs before finished ones", async () => {
    show("prj-thesis");
    await screen.findByRole("checkbox", { name: "water, Finished" });
    const names = screen.getAllByRole("checkbox").map((c) => c.closest("label")!.textContent);
    expect(names.indexOf("water, tight convergence, Running")).toBeLessThan(names.indexOf("water, Finished"));
  });

  it("says that the new job starts at once after finished jobs and finished job sets", async () => {
    show("prj-thesis");
    await screen.findByRole("checkbox", { name: "water, Finished" });
    expect(screen.getAllByText("Finished jobs (the new job starts at once after these)")).toHaveLength(1);
    expect(screen.getAllByText("Finished job sets (the new job starts at once after these)")).toHaveLength(1);
  });

  it("offers a job set that has a failed job only as unavailable, saying why", async () => {
    const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
    const page = await api.sets("prj-thesis");
    const broken = { ...page.items.find((s) => s.set_id === "set-c2h4o")!, name: "Broken set", jobs: page.items.find((s) => s.set_id === "set-c2h4o")!.jobs.map((j, i) => i === 0 ? { ...j, outcome: "failed" as const } : j) };
    vi.spyOn(api, "sets").mockResolvedValue({ ...page, items: [broken] });
    show("prj-thesis", vi.fn(), [], api);
    const box = await screen.findByRole("checkbox", { name: /^Broken set, 2 of 3 finished; 1 failed or cancelled/ });
    expect((box as HTMLInputElement).disabled).toBe(true);
  });

  it("says so when the project has nothing to wait for", async () => {
    const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
    const empty = await api.createProject({ name: "Empty project" });
    show(empty.project_id, vi.fn(), [], api);
    expect(await screen.findByText("No jobs or job sets in this project to wait for.")).toBeTruthy();
  });

  it("sends a chosen set's ID in after", async () => {
    const onChange = vi.fn();
    show("prj-thesis", onChange);
    await userEvent.setup().click(await screen.findByRole("checkbox", { name: "C2H4O isomers, 3 of 3 finished" }));
    expect(onChange).toHaveBeenLastCalledWith(["set-c2h4o"]);
  });

  it("narrows the list to what the filter names", async () => {
    show("prj-thesis");
    const user = userEvent.setup();
    await screen.findByRole("checkbox", { name: "water, Finished" });
    await user.type(screen.getByRole("textbox", { name: "Filter the jobs and job sets" }), "oxirane");
    await waitFor(() => expect(screen.getAllByRole("checkbox").map((c) => c.closest("label")!.textContent)).toEqual(["oxirane, Finished"]));
  });
});
