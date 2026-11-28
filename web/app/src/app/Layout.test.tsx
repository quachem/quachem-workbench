import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, RouterProvider } from "@tanstack/react-router";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { LiveProvider } from "../live/LiveProvider";
import { ProjectScreen } from "../screens/ProjectScreen";
import { ApiProvider } from "./api-context";
import { Layout } from "./Layout";

function setup(path: string) {
  const mock = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  const root = createRootRoute({ component: Layout });
  const project = createRoute({ getParentRoute: () => root, path: "/projects/$projectId",
    component: function Route() { return <ProjectScreen projectId={project.useParams().projectId} />; } });
  const others = ["/jobs", "/submit", "/projects", "/targets", "/approvals", "/settings"].map((p) =>
    createRoute({ getParentRoute: () => root, path: p, component: () => null }));
  const router = createRouter({ routeTree: root.addChildren([project, ...others]),
    history: createMemoryHistory({ initialEntries: [path] }) });
  render(<ApiProvider api={mock}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <LiveProvider api={mock}><RouterProvider router={router} /></LiveProvider></QueryClientProvider></ApiProvider>);
}

describe("the side navigation's New job", () => {
  it("preselects the project of the page the researcher is on", async () => {
    setup("/projects/prj-thesis");
    await screen.findByRole("heading", { name: "Thesis chapter 3" });
    expect((await screen.findByRole("link", { name: "New job" })).getAttribute("href")).toBe("/submit?project=prj-thesis");
  });

  it("names no project on a page outside any project", async () => {
    setup("/jobs");
    expect((await screen.findByRole("link", { name: "New job" })).getAttribute("href")).toBe("/submit");
  });
});
