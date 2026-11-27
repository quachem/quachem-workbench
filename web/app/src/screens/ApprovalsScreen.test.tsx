import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { ApprovalsScreen } from "./ApprovalsScreen";

function setup() {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  const root = createRootRoute({ component: Outlet });
  const page = createRoute({ getParentRoute: () => root, path: "/approvals", component: ApprovalsScreen });
  const job = createRoute({ getParentRoute: () => root, path: "/jobs/$jobId", component: () => null });
  const router = createRouter({ routeTree: root.addChildren([page, job]),
    history: createMemoryHistory({ initialEntries: ["/approvals"] }) });
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
    <RouterProvider router={router} /></QueryClientProvider></ApiProvider>);
  return api;
}

describe("the approvals page", () => {
  it("shows who submitted a waiting job and why it waits, and approves it", async () => {
    const api = setup();
    const row = (await screen.findByText("large ester")).closest("tr")!;
    expect(within(row).getByText("claude-code")).toBeTruthy();
    expect(within(row).getByText("a molecule with 64 atoms is above the limit of 50 atoms")).toBeTruthy();
    await userEvent.setup().click(within(row).getByRole("button", { name: "Approve large ester" }));
    expect((await api.job("job-awaiting")).approval).toBe("approved");
  });

  it("asks for confirmation before rejecting, then cancels the job", async () => {
    const api = setup();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Reject large ester" }));
    expect((await api.job("job-awaiting")).state).toBe("queued");
    await user.click(screen.getByRole("button", { name: "Reject and cancel large ester" }));
    expect((await api.job("job-awaiting")).state).toBe("cancelled");
  });

  it("explains the refusal and refreshes the list when the job is no longer queued", async () => {
    const api = setup();
    await screen.findByText("large ester");
    await api.cancel("job-awaiting");
    await userEvent.setup().click(screen.getByRole("button", { name: "Approve large ester" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("job job-awaiting is not waiting for approval");
    expect(await screen.findByText("No job is waiting for approval.")).toBeTruthy();
  });
});
