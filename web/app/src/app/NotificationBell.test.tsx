// The notification bell and the Login needed dialog against the mock service, which seeds one job
// waiting for approval ("large ester") and asks for a login to hpc when told to connect.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRouter, RouterProvider } from "@tanstack/react-router";
import { act, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "./api-context";
import { LoginPromptDialog } from "../live/LoginPrompts";
import { PromptHostProvider } from "../live/prompt-host";
import { NotificationBell, NUDGE_MS, useRing } from "./NotificationBell";

function show(api: MockWorkbench) {
  const root = createRootRoute({ component: () => <><NotificationBell /><LoginPromptDialog /></> });
  const router = createRouter({ routeTree: root, history: createMemoryHistory({ initialEntries: ["/"] }) });
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <PromptHostProvider><RouterProvider router={router} /></PromptHostProvider></QueryClientProvider></ApiProvider>);
}

const mock = () => new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });

afterEach(() => vi.useRealTimers());

describe("the notification bell", () => {
  it("counts the jobs waiting for approval and the login prompts together", async () => {
    const api = mock();
    await api.connectTarget("hpc");
    show(api);
    expect(await screen.findByRole("button", { name: "2 items wait for you" })).toBeTruthy();
  });

  it("approves a waiting job from its list", async () => {
    const api = mock();
    const approve = vi.spyOn(api, "approve");
    show(api);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "1 item waits for you" }));
    const list = screen.getByRole("dialog", { name: "Waiting for you" });
    await user.click(within(list).getByRole("button", { name: "Approve large ester" }));
    expect(approve).toHaveBeenCalledWith("job-awaiting");
    expect(await screen.findByRole("button", { name: "Nothing waits for you" })).toBeTruthy();
  });

  it("closes its list on Escape", async () => {
    show(mock());
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "1 item waits for you" }));
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog", { name: "Waiting for you" })).toBeNull();
  });
});

describe("a new login prompt", () => {
  it("opens the Login needed dialog, and Later leaves the prompt in the bell", async () => {
    const api = mock();
    await api.connectTarget("hpc");
    show(api);
    const user = userEvent.setup();
    const dialog = await screen.findByRole("dialog", { name: "Login needed" });
    await user.click(within(dialog).getByRole("button", { name: "Later" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Login needed" })).toBeNull());
    await user.click(screen.getByRole("button", { name: "2 items wait for you" }));
    const list = screen.getByRole("dialog", { name: "Waiting for you" });
    expect(within(list).getByRole("button", { name: "Trust this key" })).toBeTruthy();
  });
});

describe("the bell's motion", () => {
  it("rings when the count rises, not when it falls, and again every 30 seconds while items wait", () => {
    vi.useFakeTimers();
    const { result, rerender } = renderHook(({ n }) => useRing(n), { initialProps: { n: 1 } });
    expect(result.current).toBe(0);
    rerender({ n: 2 });
    expect(result.current).toBe(1);
    rerender({ n: 1 });
    expect(result.current).toBe(1);
    act(() => { vi.advanceTimersByTime(NUDGE_MS); });
    expect(result.current).toBe(2);
    rerender({ n: 0 });
    act(() => { vi.advanceTimersByTime(NUDGE_MS * 2); });
    expect(result.current).toBe(2);
  });
});

describe("an agent's script in the bell", () => {
  it("shows the whole script in its item and approves it there", async () => {
    const api = mock();
    const { jobs: [job] } = api.submitScriptFromCommandLine("claude-code");
    show(api);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "2 items wait for you" }));
    const list = screen.getByRole("dialog", { name: "Waiting for you" });
    expect((await within(list).findByLabelText("The script agent_check.py")).textContent).toContain('qcw.report_value("Answer", 42)');
    expect(within(list).getByRole("link", { name: "Read it on the job page" }).getAttribute("href")).toBe(`/jobs/${job!.job_id}`);
    await user.click(within(list).getByRole("button", { name: `Approve ${job!.name}` }));
    await waitFor(async () => expect((await api.job(job!.job_id)).approval).toBe("approved"));
  });
});

describe("don't ask again for scripts from my agents, in the bell", () => {
  it("approves the agent's script and turns the approval of agent scripts off", async () => {
    const api = mock();
    const approve = vi.spyOn(api, "approve");
    const { jobs: [job] } = api.submitScriptFromCommandLine("claude-code");
    show(api);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "2 items wait for you" }));
    const list = screen.getByRole("dialog", { name: "Waiting for you" });
    await within(list).findByLabelText("The script agent_check.py");
    await user.click(await within(list).findByRole("checkbox", { name: "Don't ask again for scripts from my agents" }));
    await user.click(within(list).getByRole("button", { name: `Approve ${job!.name}` }));
    await waitFor(() => expect(approve).toHaveBeenCalledWith(job!.job_id, { stop_asking_for_agent_scripts: true }));
    expect((await api.service()).scripts.agent_script_approval).toBe("off");
  });
});
