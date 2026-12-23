import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { ProjectsScreen } from "./ProjectsScreen";

function setup() {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  const root = createRootRoute({ component: Outlet });
  const list = createRoute({ getParentRoute: () => root, path: "/projects", component: ProjectsScreen });
  const one = createRoute({ getParentRoute: () => root, path: "/projects/$projectId",
    component: function One() { return <h1>opened {one.useParams().projectId}</h1>; } });
  const router = createRouter({ routeTree: root.addChildren([list, one]),
    history: createMemoryHistory({ initialEntries: ["/projects"] }) });
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
    <RouterProvider router={router} /></QueryClientProvider></ApiProvider>);
  return api;
}

describe("the projects page", () => {
  it("lists the projects and opens a new one after creating it", async () => {
    const api = setup();
    expect(await screen.findByText("Thesis chapter 3")).toBeTruthy();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Name"), "Keto-enol tautomers");
    await user.click(screen.getByRole("button", { name: "Create the project" }));
    const created = (await api.projects()).find((p) => p.name === "Keto-enol tautomers")!;
    expect(created.path).toBe("/home/researcher/qchem-workbench/keto-enol-tautomers");
    expect(await screen.findByText(`opened ${created.project_id}`)).toBeTruthy();
  });

  it("opens a project with one click on its row", async () => {
    setup();
    const user = userEvent.setup();
    await user.click((await screen.findByText("Teaching examples")).closest("tr")!);
    expect(await screen.findByText("opened prj-teaching")).toBeTruthy();
  });

  it("counts each project's jobs and job sets", async () => {
    setup();
    const row = (await screen.findByText("Thesis chapter 3")).closest("tr")!;
    const cells = [...row.querySelectorAll("td")].map((c) => c.textContent);
    expect(cells.slice(2, 4)).toEqual(["12", "3"]);
  });

  it("shows the folder a new project goes in as the Folder field's placeholder", async () => {
    setup();
    const field = await screen.findByLabelText("Folder (optional)");
    await vi.waitFor(() => expect(field.getAttribute("placeholder")).toBe("/home/researcher/qchem-workbench (the default)"));
  });

  it("keeps a project's folder on one line, with the whole path in the cell's text and its title", async () => {
    setup();
    const row = (await screen.findByText("Thesis chapter 3")).closest("tr")!;
    const folder = row.querySelectorAll("td")[1]!;
    const shown = folder.querySelector("[title]")!;
    expect(shown.getAttribute("title")).toBe(folder.textContent);
    expect(folder.textContent).toMatch(/^\/home\/researcher\/qchem-workbench\//);
    expect(shown.classList.contains("truncate")).toBe(true);
  });
});
