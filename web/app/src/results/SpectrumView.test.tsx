// The job page's IR tab with the mock's water result (a stand-in from the stub engine,
// computed with r2SCAN-3c).
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import type { ScaleFactorsOut } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { placeLabels, SpectrumView } from "./SpectrumView";

const FITTED: ScaleFactorsOut = {
  fitted: { factor: 0.9702, label: "r2SCAN-3c", source: "Fitted by the workbench's validation suite; docs/evidence/r/report.md",
    citation: "the workbench's validation", provisional: true, kind: "fitted" },
  fitted_note: null, published: [],
};

let unmount = () => {};

/** Render the IR tab and wait until it has read the IR data saved with the job. */
async function setup(api = new MockWorkbench(), jobId = "job-water") {
  const [job, out] = await Promise.all([api.job(jobId), api.result(jobId)]);
  ({ unmount } = render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <SpectrumView job={job} out={out} /></QueryClientProvider></ApiProvider>));
  await vi.waitFor(() => expect((screen.getByLabelText("Measured peaks") as HTMLTextAreaElement).disabled).toBe(false));
  return api;
}

const peaksField = () => screen.getByLabelText("Measured peaks") as HTMLTextAreaElement;

const factorField = () => screen.getByLabelText("Frequency scale factor") as HTMLInputElement;

describe("the scale factor on the IR tab", () => {
  it("starts with the fitted factor when the service offers one", async () => {
    const api = new MockWorkbench();
    vi.spyOn(api, "scaleFactors").mockResolvedValue(FITTED);
    await setup(api);
    expect(await screen.findByText("Fitted by the workbench's validation against measured fundamentals (provisional).")).toBeTruthy();
    expect(factorField().value).toBe("0.9702");
  });

  it("starts with the published factor and names its source when the workbench has fitted none", async () => {
    await setup();
    expect(await screen.findByText("Published by Tikhonov et al. 2024 for r2SCAN-3c (provisional).")).toBeTruthy();
    expect(factorField().value).toBe("0.9688");
    expect(screen.getByText("The workbench has not fitted a factor for r2SCAN-3c yet.")).toBeTruthy();
  });

  it("applies a published factor when the researcher chooses it", async () => {
    await setup();
    const user = userEvent.setup();
    await screen.findByText(/^Published by Tikhonov et al\. 2024/);
    await user.clear(factorField());
    await user.type(factorField(), "0.95");
    await user.click(screen.getByRole("button", { name: "Use published 0.9688" }));
    expect(factorField().value).toBe("0.9688");
  });

  it("keeps the researcher's own factor and says it is theirs", async () => {
    await setup();
    const user = userEvent.setup();
    await screen.findByText(/^Published by Tikhonov et al\. 2024/);
    await user.clear(factorField());
    await user.type(factorField(), "0.97");
    expect(screen.getByText("Your own value.")).toBeTruthy();
  });

  it("resets the line width to the default with the button beside the field", async () => {
    await setup();
    const user = userEvent.setup();
    const width = screen.getByLabelText("Line width (FWHM, cm⁻¹)") as HTMLInputElement;
    await user.clear(width);
    await user.type(width, "25");
    await user.click(screen.getByRole("button", { name: "Reset to 10" }));
    expect(width.value).toBe("10");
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
      trace: null, scale_factor: 0.95, fwhm: 12, base_updated_at: null });
    await setup(api);
    const peaks = screen.getByLabelText("Measured peaks") as HTMLTextAreaElement;
    await vi.waitFor(() => expect(peaks.value).toBe("1595 m H-O-H bend"));
    expect([factorField().value, (screen.getByLabelText("Line width (FWHM, cm⁻¹)") as HTMLInputElement).value]).toEqual(["0.95", "12"]);
  });

  it("does not save anything the researcher has not changed", async () => {
    const api = new MockWorkbench();
    const save = vi.spyOn(api, "saveIrAnnotations");
    await setup(api);
    await screen.findByText(/^Published by Tikhonov et al\. 2024/);
    await new Promise((r) => setTimeout(r, 1200));
    expect(save).not.toHaveBeenCalled();
  });
});

describe("saving the IR data without losing a change", () => {
  it("saves a pending change when the tab closes before the pause ends", async () => {
    const api = await setup();
    await userEvent.setup().type(peaksField(), "1715 s");
    unmount();
    await vi.waitFor(async () => expect((await api.irAnnotations("job-water")).peaks).toEqual([{ wavenumber: 1715, label: "", intensity: "s" }]));
  });

  it("saves a pending change when the page is hidden", async () => {
    const api = await setup();
    const save = vi.spyOn(api, "saveIrAnnotations");
    await userEvent.setup().type(peaksField(), "2970 m");
    window.dispatchEvent(new Event("pagehide"));
    await vi.waitFor(() => expect(save).toHaveBeenCalledWith("job-water", expect.objectContaining({
      peaks: [{ wavenumber: 2970, label: "", intensity: "m" }] }), { keepalive: true }));
  });

  it("shows the saved version and says so when another window saved after the tab read the data", async () => {
    const api = await setup();
    await api.saveIrAnnotations("job-water", { peaks: [{ wavenumber: 1595, label: "from the command line", intensity: null }],
      trace: null, scale_factor: null, fwhm: null, base_updated_at: null });
    await userEvent.setup().type(peaksField(), "1715");
    expect(await screen.findByText(/^Another window or the command line changed the IR data/, {}, { timeout: 3000 })).toBeTruthy();
    expect(peaksField().value).toBe("1595 from the command line");
  });

  it("does not save the starting factor the workbench filled in", async () => {
    const api = await setup();
    await userEvent.setup().type(peaksField(), "1715");
    await screen.findByText("Saved with the job", {}, { timeout: 3000 });
    expect((await api.irAnnotations("job-water")).scale_factor).toBeNull();
  });

  it("keeps the spectrum saved before when the researcher loads one too long to save", async () => {
    const api = new MockWorkbench();
    await api.saveIrAnnotations("job-water", { peaks: [], trace: { name: "small.csv", kind: "absorbance", x: [1000, 2000], y: [0.1, 0.5] },
      scale_factor: null, fwhm: null, base_updated_at: null });
    await setup(api);
    const rows = Array.from({ length: 20001 }, (_, i) => `${400 + i * 0.18},${i % 7}`).join("\n");
    await userEvent.setup().upload(screen.getByLabelText("Measured spectrum file"), new File([rows], "big.csv"));
    expect(await screen.findByText(/The job keeps the spectrum saved before, small\.csv\./)).toBeTruthy();
    await userEvent.setup().type(peaksField(), "1715");
    await screen.findByText("Saved with the job", {}, { timeout: 3000 });
    expect((await api.irAnnotations("job-water")).trace?.name).toBe("small.csv");
  });
});

describe("the labels of measured peaks", () => {
  it("go to the next row when they would run into the label before them", () => {
    expect(placeLabels([{ x: 100, text: "C=O" }, { x: 110, text: "C=C" }, { x: 300, text: "O-H" }]).map((l) => [l.text, l.row]))
      .toEqual([["C=O", 0], ["C=C", 1], ["O-H", 0]]);
  });
});
