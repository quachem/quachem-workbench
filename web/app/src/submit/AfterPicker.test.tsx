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

  it("puts the unfinished jobs before the finished ones and says finished ones start the job at once", async () => {
    show("prj-thesis");
    await screen.findByRole("checkbox", { name: "water, Finished" });
    const names = screen.getAllByRole("checkbox").map((c) => c.closest("label")!.textContent);
    expect(names.indexOf("water, tight convergence, Running")).toBeLessThan(names.indexOf("water, Finished"));
    expect(screen.getByText("Finished jobs (the new job starts at once after these)")).toBeTruthy();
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
