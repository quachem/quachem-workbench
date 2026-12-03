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
  return <><UvVisStep value={v} molecules={[]} onChange={setV} /><output data-testid="choice">{JSON.stringify(v)}</output>
    <button type="button" onClick={() => setV({ ...v, states: null, minWavelengthNm: null })}>reset</button></>;
}

function setup(start?: UvVisChoice) {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}><Harness start={start} /></QueryClientProvider></ApiProvider>);
  return userEvent.setup();
}

const choice = () => JSON.parse(screen.getByTestId("choice").textContent!) as UvVisChoice;

describe("the UV-Vis step of the form", () => {
  it("shows only the UV-Vis card until its switch is on", () => {
    setup();
    expect(screen.getByRole<HTMLInputElement>("switch", { name: "UV-Vis spectrum" }).checked).toBe(false);
    expect(screen.queryByLabelText("Number of states")).toBeNull();
  });

  it("turns the step on with the keyboard and off with a click anywhere on the card", async () => {
    const user = setup();
    const toggle = screen.getByRole<HTMLInputElement>("switch", { name: "UV-Vis spectrum" });
    toggle.focus();
    await user.keyboard(" ");
    expect([toggle.checked, choice().enabled]).toEqual([true, true]);
    await user.click(screen.getByText("Excited states and the predicted UV-Vis spectrum, computed after the structure is ready."));
    expect([toggle.checked, choice().enabled]).toEqual([false, false]);
  });

  it("preselects CAM-B3LYP as a provisional default and lists the service's methods", async () => {
    const user = setup();
    await user.click(screen.getByRole("switch", { name: "UV-Vis spectrum" }));
    const select = await screen.findByLabelText("UV-Vis method");
    expect([...select.querySelectorAll("option")][0]!.textContent).toBe("Default: CAM-B3LYP (provisional)");
    expect(choice().enabled).toBe(true);
    expect(choice().method).toBeNull();
  });

  it("takes the refused methods and their reasons from the service", async () => {
    const user = setup({ ...NO_UV_VIS, enabled: true });
    await screen.findByLabelText("UV-Vis method");
    await user.click(screen.getByText("Methods the UV-Vis step does not offer"));
    expect(screen.getByText("ωB97X-V cannot run its excitations", { exact: false })).toBeTruthy();
  });

  it("fixes the basis set for a method defined with its own basis", async () => {
    const user = setup({ ...NO_UV_VIS, enabled: true });
    await user.selectOptions(await screen.findByLabelText("UV-Vis method"), "ωB97X-3c");
    expect(screen.queryByLabelText("Basis set")).toBeNull();
    expect(screen.getByText(/which the method defines/)).toBeTruthy();
  });

  it("records the number of states as typed", async () => {
    const user = setup({ ...NO_UV_VIS, enabled: true });
    await user.type(await screen.findByLabelText("Number of states"), "20");
    expect(choice().states).toBe(20);
  });

  it("records the wavelength as typed", async () => {
    const user = setup({ ...NO_UV_VIS, enabled: true });
    await user.type(await screen.findByLabelText("Compute states down to … nm"), "250");
    expect(choice().minWavelengthNm).toBe(250);
  });

  it("records the spin as picked", async () => {
    const user = setup({ ...NO_UV_VIS, enabled: true });
    await user.selectOptions(await screen.findByLabelText("Spin"), "both");
    expect(choice().spin).toBe("both");
  });

  it("records the solvent as picked from the search results", async () => {
    const user = setup({ ...NO_UV_VIS, enabled: true });
    await user.type(await screen.findByLabelText("Solvent of your measurement"), "ethan");
    await user.click(screen.getByRole("button", { name: "ethanol" }));
    expect(choice().solvent).toBe("ethanol");
  });

  it("names each field by its label alone and describes it with its hint", async () => {
    setup({ ...NO_UV_VIS, enabled: true });
    const states = await screen.findByRole("textbox", { name: "Number of states" });
    expect(states.getAttribute("aria-describedby")).toBeTruthy();
    expect(document.getElementById(states.getAttribute("aria-describedby")!)!.textContent)
      .toBe("How many excited states the step reports. The default is 10; the most is 50.");
  });

  it("words the wavelength hint with the largest number of states from the service", async () => {
    setup({ ...NO_UV_VIS, enabled: true });
    const nm = await screen.findByRole("textbox", { name: "Compute states down to … nm" });
    expect(document.getElementById(nm.getAttribute("aria-describedby")!)!.textContent)
      .toBe("The app computes more states until the last one reaches this wavelength, up to 50. The number of states above is the minimum it reports.");
  });

  it("reads the default spin, approximation and solvent model from the service", async () => {
    setup({ ...NO_UV_VIS, enabled: true });
    expect([...(await screen.findByLabelText("Spin")).querySelectorAll("option")][0]!.textContent).toBe("Default: Singlet states (provisional)");
    expect([...screen.getByLabelText("Approximation").querySelectorAll("option")][0]!.textContent)
      .toBe("Default: Full linear response (TDDFT) (provisional)");
  });

  it("follows the draft when the number of states is reset from outside", async () => {
    const user = setup({ ...NO_UV_VIS, enabled: true, states: 20, minWavelengthNm: 300 });
    const states = await screen.findByLabelText<HTMLInputElement>("Number of states");
    expect(states.value).toBe("20");
    await user.click(screen.getByRole("button", { name: "reset" }));
    expect(states.value).toBe("");
    expect(screen.getByLabelText<HTMLInputElement>("Compute states down to … nm").value).toBe("");
  });

  it("keeps None (gas phase) in the list while a solvent search is active", async () => {
    const user = setup({ ...NO_UV_VIS, enabled: true });
    await user.type(await screen.findByLabelText("Solvent of your measurement"), "ethan");
    expect(screen.getByRole("button", { name: "None (gas phase)" })).toBeTruthy();
  });

  it("offers None (gas phase) first in the solvent list", async () => {
    setup({ ...NO_UV_VIS, enabled: true });
    await screen.findByLabelText("UV-Vis method");
    const first = screen.getByRole("list", { name: "Solvents" }).querySelector("button")!;
    expect(first.textContent).toBe("None (gas phase)");
  });

  it("names the settings left at provisional defaults, each with its source", () => {
    const left = uvVisDefaultsLeft(LIST.uv_vis_defaults, { ...NO_UV_VIS, enabled: true, spin: "both" }, false);
    expect(left.map((l) => l.name)).toEqual(["UV-Vis method", "UV-Vis basis set", "UV-Vis approximation", "UV-Vis number of states",
      "UV-Vis solvent"]);
    expect(left[0]!.source).toContain("Yanai, Tew and Handy");
  });
});
