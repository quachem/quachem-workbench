import { createMemoryHistory, createRootRoute, createRouter, RouterProvider } from "@tanstack/react-router";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { TargetOut } from "../api/types";
import { targetView, type ConnectionView } from "../live/connection";
import { ConnectionBar, summaryText, worstView } from "./ConnectionBar";

const VIEW: ConnectionView = { key: "service", name: "Workbench service", tone: "warning", icon: "sync",
  label: "Reconnecting", tooltip: "The window lost its link to the workbench service." } as ConnectionView;

const TARGET: TargetOut = { name: "local", available: null, unavailable_reason: null, running: 0, queued: 1,
  checked_at: null, checking: false, config: { name: "local", kind: "local-docker", max_concurrent: 1, cpus_per_job: null,
    gpu_devices: null, jobs_per_gpu: 1, run_windows: [], min_free_disk_mb: 1024, engine: "real", remote: null },
  connection: null, image: null, automation_guard: null };

function renderBar(views: ConnectionView[] = [VIEW]) {
  const root = createRootRoute({ component: () => <ConnectionBar views={views} /> });
  const router = createRouter({ routeTree: root, history: createMemoryHistory() });
  render(<RouterProvider router={router} />);
}

describe("the connection chips", () => {
  it("show the name, the state label and an icon on every chip", async () => {
    renderBar();
    const chip = await screen.findByTestId("connection-service");
    expect(chip.textContent).toContain("Workbench service");
    expect(chip.textContent).toContain("Reconnecting");
    expect(chip.querySelector("svg")).not.toBeNull();
  });

  it("give each chip its explanation as an accessible description that is always there, once, open or closed", async () => {
    renderBar();
    const chip = await screen.findByTestId("connection-service");
    const described = () => (chip.getAttribute("aria-describedby") ?? "").split(/\s+/).filter(Boolean)
      .map((id) => document.getElementById(id)?.textContent);
    expect(described()).toEqual([VIEW.tooltip]);
    await userEvent.setup().tab();
    await screen.findByRole("tooltip");
    expect(described()).toEqual([VIEW.tooltip]); // the open tooltip adds no second description
  });

  it("show the tooltip on keyboard focus and hide it again with Escape", async () => {
    renderBar();
    await screen.findByTestId("connection-service");
    const user = userEvent.setup();
    await user.tab();
    expect((await screen.findByRole("tooltip")).textContent).toBe(VIEW.tooltip);
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("tooltip")).toBeNull());
  });

  it("show a target not checked yet and a target being checked with different tones, icons and labels", async () => {
    const notChecked = { ...targetView(TARGET, "open", null), key: "a" };
    const checking = { ...targetView({ ...TARGET, checking: true }, "open", null), key: "b" };
    renderBar([notChecked, checking]);
    const [a, b] = [await screen.findByTestId("connection-a"), await screen.findByTestId("connection-b")];
    expect([a.dataset.tone, b.dataset.tone]).toEqual(["warning", "busy"]);
    expect(a.textContent).toContain("Not checked yet");
    expect(b.textContent).toContain("Checking…");
    expect(a.querySelector("svg")!.getAttribute("class")).not.toBe(b.querySelector("svg")!.getAttribute("class"));
  });
});

describe("the narrow header's connection summary", () => {
  const ok = { ...VIEW, key: "service", tone: "ok", label: "Live" } as ConnectionView;
  const down = { ...VIEW, key: "hpc", name: "Target hpc", tone: "error", label: "Disconnected" } as ConnectionView;
  const busy = { ...VIEW, key: "local", name: "Target local", tone: "busy", label: "Checking…" } as ConnectionView;

  it("names the worst state and counts the others", () => {
    expect(summaryText([ok, down, busy, { ...ok, key: "x" }])).toBe("Target hpc · Disconnected, and 3 more");
  });

  it("names the only state without a count", () => {
    expect(summaryText([ok])).toBe("Workbench service · Live");
  });

  it("takes the first of two states that are equally bad", () => {
    expect(worstView([ok, { ...down, key: "a", name: "Target a" }, down])?.name).toBe("Target a");
  });
});
