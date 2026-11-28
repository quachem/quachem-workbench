import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { LiveProvider } from "../live/LiveProvider";
import { SetScreen } from "./SetScreen";

async function setup() {
  const mock = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  const { set_id } = await mock.submit({ project: "prj-thesis", input_toml: '[calculation]\ntask = "single-point"\n\n' +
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
