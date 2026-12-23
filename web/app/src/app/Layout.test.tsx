import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, RouterProvider } from "@tanstack/react-router";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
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

describe("the app shell on a phone-width screen", () => {
  let restore: () => void;
  beforeEach(() => {
    const before = window.matchMedia;
    window.matchMedia = vi.fn().mockReturnValue({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() }) as never;
    restore = () => { window.matchMedia = before; };
  });
  afterEach(() => restore());

  it("hides the section list until the Sections button opens it as a dialog that lists every section", async () => {
    setup("/jobs");
    const user = userEvent.setup();
    const button = await screen.findByRole("button", { name: "Sections" });
    expect(screen.queryByRole("link", { name: "Projects" })).toBeNull();
    await user.click(button);
    const dialog = screen.getByRole("dialog", { name: "Sections" });
    expect(within(dialog).getAllByRole("link").map((a) => a.textContent!.replace(/\(\d+\)$/, ""))).toEqual(
      ["Jobs", "Projects", "New job", "Targets and queues", "Approvals", "Settings"]);
  });

  it("closes the Sections dialog when the researcher chooses a section and returns the focus to the button", async () => {
    setup("/jobs");
    const user = userEvent.setup();
    const button = await screen.findByRole("button", { name: "Sections" });
    await user.click(button);
    await user.click(within(screen.getByRole("dialog", { name: "Sections" })).getByRole("link", { name: "Projects" }));
    expect(screen.queryByRole("dialog", { name: "Sections" })).toBeNull();
    expect(document.activeElement).toBe(button);
  });

  it("shows one connection chip with the worst state and a count of the others, and lists them all when opened", async () => {
    setup("/jobs");
    const user = userEvent.setup();
    const chip = await screen.findByTestId("connection-summary");
    await waitFor(() => expect(chip.textContent).toMatch(/, and \d+ more$/));
    expect(screen.queryByRole("navigation", { name: "Connection state" })).toBeNull();
    await user.click(chip);
    const dialog = screen.getByRole("dialog", { name: "Connection state" });
    expect(within(dialog).getAllByRole("listitem").length).toBe(Number(/and (\d+) more/.exec(chip.textContent!)![1]) + 1);
  });
});
