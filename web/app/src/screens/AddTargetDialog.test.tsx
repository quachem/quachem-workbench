import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import type { WorkbenchApi } from "../api/port";
import { ApiProvider } from "../app/api-context";
import { LinkStore, LiveProvider } from "../live/LiveProvider";
import { LoginPromptDialog } from "../live/LoginPrompts";
import { PromptHostProvider } from "../live/prompt-host";
import { SubmitScreen } from "./SubmitScreen";

function show() {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  const root = createRootRoute({ component: () => <><LoginPromptDialog /><Outlet /></> });
  const page = createRoute({ getParentRoute: () => root, path: "/submit", component: () => <SubmitScreen /> });
  const after = [createRoute({ getParentRoute: () => root, path: "/jobs/$jobId", component: () => null }),
    createRoute({ getParentRoute: () => root, path: "/sets/$setId", component: () => null })];
  const router = createRouter({ routeTree: root.addChildren([page, ...after]), history: createMemoryHistory({ initialEntries: ["/submit"] }) });
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <LiveProvider api={{ subscribe: () => () => {} } as unknown as WorkbenchApi} store={new LinkStore()}>
      <PromptHostProvider><RouterProvider router={router} /></PromptHostProvider></LiveProvider></QueryClientProvider></ApiProvider>);
  return { api };
}

async function addClusterB(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: "Add a target" }));
  const dialog = await screen.findByRole("dialog", { name: "Add a target" });
  await user.click(within(dialog).getByRole("radio", { name: /enter the settings myself/ }));
  await user.type(within(dialog).getByLabelText("Name"), "cluster-b");
  await user.type(within(dialog).getByLabelText("Host"), "login.example.org");
  await user.type(within(dialog).getByLabelText("Your user name there"), "you");
  await user.type(within(dialog).getByLabelText("The workbench's folder there"), "/home/you/qcw");
  await user.click(within(dialog).getByRole("button", { name: "Add target" }));
  return dialog;
}

describe("adding a target from the New job form", () => {
  it("selects the new target in the job form when the dialog closes", async () => {
    show();
    const user = userEvent.setup();
    await screen.findByRole("textbox", { name: "SMILES" });
    const dialog = await addClusterB(user);
    await user.click(await within(dialog).findByRole("button", { name: "Done" }));
    await waitFor(() => expect(screen.getByLabelText("Target").textContent).toBe("cluster-b"));
    expect(screen.queryByRole("dialog", { name: "Add a target" })).toBeNull();
  });

  it("keeps the molecule typed so far and sends no job while a target is added", async () => {
    const { api } = show();
    const submit = vi.spyOn(api, "submit");
    const user = userEvent.setup();
    await user.type(await screen.findByRole("textbox", { name: "SMILES" }), "CCO");
    const dialog = await addClusterB(user);
    await user.click(await within(dialog).findByRole("button", { name: "Done" }));
    expect((screen.getByRole("textbox", { name: "SMILES" }) as HTMLInputElement).value).toBe("CCO");
    expect(submit).not.toHaveBeenCalled();
  });

  it("keeps the molecule typed so far when saving the target fails", async () => {
    const { api } = show();
    vi.spyOn(api, "createTarget").mockRejectedValue(new Error("the service refused the target"));
    const user = userEvent.setup();
    await user.type(await screen.findByRole("textbox", { name: "SMILES" }), "CCO");
    const dialog = await addClusterB(user);
    expect(await within(dialog).findByText(/the service refused the target/)).toBeTruthy();
    expect((screen.getByRole("textbox", { name: "SMILES" }) as HTMLInputElement).value).toBe("CCO");
  });

  it("keeps the molecule typed so far while the login prompt is answered in the dialog", async () => {
    show();
    const user = userEvent.setup();
    await user.type(await screen.findByRole("textbox", { name: "SMILES" }), "CCO");
    const dialog = await addClusterB(user);
    await user.click(await within(dialog).findByRole("button", { name: "Connect" }));
    await user.click(await within(dialog).findByRole("button", { name: "Trust this key" }));
    await within(dialog).findByRole("form", { name: "Login for cluster-b" });
    expect((screen.getByRole("textbox", { name: "SMILES" }) as HTMLInputElement).value).toBe("CCO");
  });

  it("shows the new target's login prompt in the dialog and not in the Login needed dialog", async () => {
    const { api } = show();
    const user = userEvent.setup();
    const dialog = await addClusterB(user);
    await user.click(await within(dialog).findByRole("button", { name: "Connect" }));
    await user.click(await within(dialog).findByRole("button", { name: "Trust this key" }));
    expect(await within(dialog).findByRole("form", { name: "Login for cluster-b" })).toBeTruthy();
    expect(screen.queryByRole("dialog", { name: "Login needed" })).toBeNull();
    expect((await api.authPrompts()).map((p) => p.target)).toEqual(["cluster-b"]);
  });

  it("opens a device sign-in page in a new tab", async () => {
    const { api } = show();
    const user = userEvent.setup();
    const dialog = await addClusterB(user);
    api.demoLoginFlow("cluster-b", "cilogon");
    await user.click(await within(dialog).findByRole("button", { name: "Connect" }));
    await user.click(await within(dialog).findByRole("button", { name: "Trust this key" }));
    const link = await within(dialog).findByRole("link", { name: "Open the sign-in page" });
    expect([link.getAttribute("target"), link.getAttribute("rel")]).toEqual(["_blank", "noopener noreferrer"]);
  });
});
