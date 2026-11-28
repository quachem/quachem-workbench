// The job page's IR tab with the mock's water result (a stand-in from the stub engine,
// computed with r2SCAN-3c).
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import type { ScaleFactorsOut } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { SpectrumView } from "./SpectrumView";

const FITTED: ScaleFactorsOut = {
  fitted: { factor: 0.9702, label: "r2SCAN-3c", source: "Fitted by validation tier C; docs/evidence/r/report.md",
    citation: "the workbench's validation", provisional: true, kind: "fitted" },
  fitted_note: null, published: [],
};

async function setup(api = new MockWorkbench(), jobId = "job-water") {
  const [job, out] = await Promise.all([api.job(jobId), api.result(jobId)]);
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <SpectrumView job={job} out={out} /></QueryClientProvider></ApiProvider>);
  return api;
}

const factorField = () => screen.getByLabelText("Frequency scale factor") as HTMLInputElement;

describe("the scale factor on the IR tab", () => {
  it("starts with the fitted factor when the service offers one", async () => {
    const api = new MockWorkbench();
    vi.spyOn(api, "scaleFactors").mockResolvedValue(FITTED);
    await setup(api);
    expect(await screen.findByText("Scale factor 0.9702, fitted by the workbench's validation against measured fundamentals (provisional).")).toBeTruthy();
    expect(factorField().value).toBe("0.9702");
  });

  it("starts with the published factor and names its source when the workbench has fitted none", async () => {
    await setup();
    expect(await screen.findByText("Scale factor 0.9688, published by Tikhonov et al. 2024 for r2SCAN-3c (provisional).")).toBeTruthy();
    expect(factorField().value).toBe("0.9688");
    expect(screen.getByText("The workbench has not fitted a factor for r2SCAN-3c yet.")).toBeTruthy();
  });

  it("applies a published factor when the researcher chooses it", async () => {
    await setup();
    const user = userEvent.setup();
    await screen.findByText(/^Scale factor 0\.9688/);
    await user.clear(factorField());
    await user.type(factorField(), "0.95");
    await user.click(screen.getByRole("button", { name: "Use 0.9688 (Tikhonov et al. 2024)" }));
    expect(factorField().value).toBe("0.9688");
  });

  it("keeps the researcher's own factor and says it is theirs", async () => {
    await setup();
    const user = userEvent.setup();
    await screen.findByText(/^Scale factor 0\.9688/);
    await user.clear(factorField());
    await user.type(factorField(), "0.97");
    expect(screen.getByText("Scale factor 0.97, your own value.")).toBeTruthy();
  });

  it("stays unscaled at 1 when no factor is on offer", async () => {
    const api = new MockWorkbench();
    vi.spyOn(api, "scaleFactors").mockResolvedValue({ fitted: null,
      fitted_note: "The workbench has not fitted a factor for Hartree-Fock yet.", published: [] });
    await setup(api);
    expect(await screen.findByText("The workbench has not fitted a factor for Hartree-Fock yet.")).toBeTruthy();
    expect(factorField().value).toBe("1");
  });
});

describe("measured peaks on the IR chart", () => {
  it("names each measured line by its wavenumber and label, and lists the peaks in the chart's text alternative", async () => {
    await setup();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Measured peaks"), "1715 C=O");
    const chart = screen.getByRole("img", { name: /Predicted IR spectrum of water/ });
    expect([chart.querySelector("line.measured title")?.textContent, chart.getAttribute("aria-label")?.endsWith("; measured peaks: 1715 cm⁻¹ C=O")])
      .toEqual(["Measured peak 1715 cm⁻¹, C=O", true]);
  });
});

describe("measured peaks saved with the job", () => {
  it("saves typed peaks with their intensity letters a second after the change and says so", async () => {
    const api = await setup();
    await userEvent.setup().type(screen.getByLabelText("Measured peaks"), "1715 s C=O");
    expect(await screen.findByText("Saved with the job", {}, { timeout: 3000 })).toBeTruthy();
    expect((await api.irAnnotations("job-water")).peaks).toEqual([{ wavenumber: 1715, label: "C=O", intensity: "s" }]);
  });

  it("shows the peaks and the factor saved with the job when the IR tab opens", async () => {
    const api = new MockWorkbench();
    await api.saveIrAnnotations("job-water", { peaks: [{ wavenumber: 1595, label: "H-O-H bend", intensity: "m" }],
      trace: null, scale_factor: 0.95, fwhm: 12 });
    await setup(api);
    const peaks = screen.getByLabelText("Measured peaks") as HTMLTextAreaElement;
    await vi.waitFor(() => expect(peaks.value).toBe("1595 m H-O-H bend"));
    expect([factorField().value, (screen.getByLabelText("Line width (FWHM, cm⁻¹)") as HTMLInputElement).value]).toEqual(["0.95", "12"]);
  });

  it("does not save anything the researcher has not changed", async () => {
    const api = new MockWorkbench();
    const save = vi.spyOn(api, "saveIrAnnotations");
    await setup(api);
    await screen.findByText(/^Scale factor 0\.9688/);
    await new Promise((r) => setTimeout(r, 1200));
    expect(save).not.toHaveBeenCalled();
  });
});
