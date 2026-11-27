import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import methods from "../api/mock/methods.json";
import { MockWorkbench } from "../api/mock/mockApi";
import type { MethodsOut } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { provisionalLine } from "../format/labels";
import type { Task } from "./jobInput";
import { MethodPicker } from "./MethodPicker";

const LIST = methods as MethodsOut;

function Harness({ task = "opt", device = "auto" }: { task?: Task; device?: "auto" | "cpu" | "gpu" }) {
  const [v, setV] = useState<{ method: string | null; basis: string | null }>({ method: null, basis: null });
  return <MethodPicker method={v.method} basis={v.basis} task={task} device={device} onChange={setV} />;
}

function setup(props: { task?: Task; device?: "auto" | "cpu" | "gpu" } = {}) {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}><Harness {...props} /></QueryClientProvider></ApiProvider>);
}

describe("the method picker", () => {
  it("offers the methods the service lists, with the default marked provisional in the CLI's wording", async () => {
    setup();
    const select = await screen.findByLabelText("Method");
    const labels = [...select.querySelectorAll("option")].map((o) => o.textContent);
    expect(labels).toEqual(["Default: r2SCAN-3c (provisional)", "r2SCAN-3c (default, provisional)", "B3LYP-D3(BJ)",
      "PBE0-D3(BJ)", "ωB97X-3c", "ωB97X-V", "Hartree-Fock"]);
    expect(screen.getByText(`${provisionalLine(["method", "basis"])} Source of the method: ${LIST.default_method_source}`)).toBeTruthy();
    expect(provisionalLine(["method", "basis"])).toBe("Provisional defaults (pending expert review): method, basis.");
  });

  it("shows the chosen method's caveat notes and, for a method that fixes its basis, that basis", async () => {
    setup();
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Method"), "r2scan-3c");
    expect(screen.getByText(LIST.methods.find((m) => m.name === "r2scan-3c")!.notes)).toBeTruthy();
    expect(screen.getByText(/Basis set: def2-mTZVPP, which the method defines\./)).toBeTruthy();
    expect(screen.queryByLabelText("Basis set")).toBeNull();
    await user.selectOptions(screen.getByLabelText("Method"), "b3lyp-d3bj");
    expect(screen.getByLabelText("Basis set")).toBeTruthy();
    expect(screen.queryByText(/provisional until/)).toBeNull();
  });

  it("warns, for the task and device chosen, when a method cannot run there", async () => {
    setup({ task: "opt", device: "cpu" });
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Method"), "wb97x-v");
    expect(screen.getByText(/^ωB97X-V has no CPU gradients in this engine, so this task needs a usable NVIDIA GPU/)).toBeTruthy();
  });

  it("is operated with the keyboard alone", async () => {
    setup();
    const user = userEvent.setup();
    const select = await screen.findByLabelText("Method");
    await user.tab();
    expect(document.activeElement).toBe(select);
    await user.selectOptions(select, "hf");  // user-event drives a select through its options
    await user.tab();
    expect(document.activeElement).toBe(screen.getByLabelText("Basis set"));
    await user.keyboard("def2-svp");
    expect((document.activeElement as HTMLInputElement).value).toBe("def2-svp");
  });
});
