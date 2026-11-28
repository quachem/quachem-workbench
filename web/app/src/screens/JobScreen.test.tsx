import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { LiveProvider } from "../live/LiveProvider";
import { JobScreen } from "./JobScreen";

function setup(jobId: string) {
  const mock = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  const root = createRootRoute({ component: Outlet });
  const job = createRoute({ getParentRoute: () => root, path: "/jobs/$jobId",
    component: function Route() { return <JobScreen jobId={job.useParams().jobId} />; } });
  const others = ["/sets/$setId", "/projects/$projectId", "/submit", "/projects"].map((path) =>
    createRoute({ getParentRoute: () => root, path, component: () => null }));
  const router = createRouter({ routeTree: root.addChildren([job, ...others]),
    history: createMemoryHistory({ initialEntries: [`/jobs/${jobId}`] }) });
  render(<ApiProvider api={mock}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <LiveProvider api={mock}><RouterProvider router={router} /></LiveProvider></QueryClientProvider></ApiProvider>);
}

describe("a job page's way back and on", () => {
  it("links to the job set the job belongs to by the set's name", async () => {
    setup("job-vinyl-alcohol");
    const link = await screen.findByRole("link", { name: "Part of job set: C2H4O isomers" });
    expect(link.getAttribute("href")).toBe("/sets/set-c2h4o");
  });

  it("offers New job in this project with the project's identifier in the address", async () => {
    setup("job-vinyl-alcohol");
    const link = await screen.findByRole("link", { name: "New job in this project" });
    expect(link.getAttribute("href")).toBe("/submit?project=prj-thesis");
  });

  it("shows the breadcrumbs Projects, project, job set, job", async () => {
    setup("job-vinyl-alcohol");
    const nav = await screen.findByRole("navigation", { name: "Breadcrumbs" });
    expect(within(nav).getAllByRole("listitem").filter((li) => li.getAttribute("aria-hidden") !== "true").map((li) => li.textContent))
      .toEqual(["Projects", "Thesis chapter 3", "C2H4O isomers", "vinyl alcohol"]);
  });

  it("names the provisional defaults in plain words and links to the Provenance tab once, not on the Summary tab", async () => {
    setup("job-vinyl-alcohol");
    const notes = await screen.findAllByText(/^Provisional defaults, pending a chemist's review: /);
    expect(notes).toHaveLength(1);
    expect(notes[0]!.textContent).toMatch(/integration grid/);
    expect(notes[0]!.textContent).not.toMatch(/grid_level/);
    await userEvent.setup().click(await screen.findByRole("button", { name: "Provenance tab" }));
    expect((await screen.findByRole("tab", { name: "Provenance" })).getAttribute("aria-selected")).toBe("true");
  });
});
