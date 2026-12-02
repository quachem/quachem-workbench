import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import methods from "../api/mock/methods.json";
import { MockWorkbench } from "../api/mock/mockApi";
import type { MethodsOut } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { NO_UV_VIS, type UvVisChoice } from "./jobInput";
import { UvVisStep, uvVisDefaultsLeft } from "./UvVisStep";

const LIST = methods as unknown as MethodsOut;

function Harness({ start = NO_UV_VIS }: { start?: UvVisChoice }) {
  const [v, setV] = useState(start);
  return <><UvVisStep value={v} molecules={[]} onChange={setV} /><output data-testid="choice">{JSON.stringify(v)}</output></>;
}

function setup(start?: UvVisChoice) {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}><Harness start={start} /></QueryClientProvider></ApiProvider>);
  return userEvent.setup();
}

const choice = () => JSON.parse(screen.getByTestId("choice").textContent!) as UvVisChoice;

describe("the UV-Vis step of the form", () => {
  it("shows only the checkbox until it is ticked", () => {
    setup();
    expect(screen.getByLabelText<HTMLInputElement>("Also compute a UV-Vis spectrum").checked).toBe(false);
    expect(screen.queryByLabelText(/^Number of states/)).toBeNull();
  });

  it("preselects CAM-B3LYP as a provisional default and lists the service's methods", async () => {
    const user = setup();
    await user.click(screen.getByLabelText("Also compute a UV-Vis spectrum"));
    const select = await screen.findByLabelText("UV-Vis method");
    expect([...select.querySelectorAll("option")][0]!.textContent).toBe("Default: CAM-B3LYP (provisional)");
    expect(choice().enabled).toBe(true);
    expect(choice().method).toBeNull();
  });

  it("takes the refused methods and their reasons from the service", async () => {
    const user = setup({ ...NO_UV_VIS, enabled: true });
    await screen.findByLabelText("UV-Vis method");
    await user.click(screen.getByText("Methods the UV-Vis step does not offer"));
    for (const r of LIST.uv_vis_refused) expect(screen.getByText(r.reason, { exact: false })).toBeTruthy();
  });

  it("fixes the basis set for a method defined with its own basis", async () => {
    const user = setup({ ...NO_UV_VIS, enabled: true });
    await user.selectOptions(await screen.findByLabelText("UV-Vis method"), "ωB97X-3c");
    expect(screen.queryByLabelText("Basis set")).toBeNull();
    expect(screen.getByText(/which the method defines/)).toBeTruthy();
  });

  it("records the number of states, the wavelength, the spin and the solvent as typed or picked", async () => {
    const user = setup({ ...NO_UV_VIS, enabled: true });
    await user.type(await screen.findByLabelText(/^Number of states/), "20");
    await user.type(screen.getByLabelText(/^Compute states down to/), "250");
    await user.selectOptions(screen.getByLabelText("Spin"), "both");
    await user.type(screen.getByLabelText(/^Solvent of your measurement/), "ethan");
    await user.click(screen.getByRole("button", { name: "ethanol" }));
    expect(choice()).toMatchObject({ states: 20, minWavelengthNm: 250, spin: "both", solvent: "ethanol" });
  });

  it("offers None (gas phase) first in the solvent list", async () => {
    setup({ ...NO_UV_VIS, enabled: true });
    await screen.findByLabelText("UV-Vis method");
    const first = screen.getByRole("list", { name: "Solvents" }).querySelector("button")!;
    expect(first.textContent).toBe("None (gas phase)");
  });

  it("names the settings left at provisional defaults, each with its source", () => {
    const left = uvVisDefaultsLeft(LIST.uv_vis_defaults, { ...NO_UV_VIS, enabled: true, spin: "both" }, false);
    expect(left.map((l) => l.name)).toEqual(["the method", "the basis set", "the approximation", "the number of states",
      "the gas phase when no solvent is chosen"]);
    expect(left[0]!.source).toContain("Yanai, Tew and Handy");
  });
});
