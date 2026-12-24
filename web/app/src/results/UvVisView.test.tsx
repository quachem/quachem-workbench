// The job page's UV-Vis tab with the mock's acetophenone result (stand-ins from the stub engine:
// ten states from 4.0 to 9.4 eV; state 1 has f = 0, state 2 at 4.6 eV has f = 0.05, state 3 at 5.2 eV
// has f = 0.3) and the bands saved with the demo job (invented, labelled as illustrative).
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import results from "../api/mock/results.json";
import type { JobOut, ResultOut, UvVisAnnotations } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { placeBandLabels, UvVisView } from "./UvVisView";

const JOB_ID = "job-acetophenone-uvvis";
const NAME = "acetophenone, UV-Vis in ethanol";
const RESULT = (results as unknown as Record<string, ResultOut>)[JOB_ID]!;

interface MockOptions { fwhmEv?: number; shiftEv?: number; solvent?: string | null; failed?: boolean; axis?: "nm" | "ev" | "cm-1" }

/** The mock's UV-Vis job, with the width and shift the annotation route answers, the solvent, or a failed
 *  status with its first two converged states and one that did not converge. Built without waiting, so a test renders it at once. */
export function mockUvVisJob(options: MockOptions = {}) {
  const api = new MockWorkbench();
  const out = structuredClone(RESULT);
  const block = out.result.excited_states!;
  if (options.solvent === null) block.solvation = null;
  else if (options.solvent) block.solvation = { ...block.solvation!, solvent: options.solvent };
  out.summary.warnings = [];
  if (options.failed) {
    // Two converged states and a third that did not converge, which the table leaves out.
    block.states = block.states.slice(0, 3).map((st, i) => ({ ...st, converged: i < 2 }));
    out.summary.status = "failed";
    out.summary.failure = { reason: "excited_states_not_converged", message: "2 of 5 excited states converged",
      suggestions: ["Ask for fewer states or loosen the convergence."], last_energy_hartree: null };
  }
  const record: UvVisAnnotations = { schema_version: 1, bands: [], trace: null, fwhm_ev: options.fwhmEv ?? 0.3,
    shift_ev: options.shiftEv ?? 0, axis: options.axis ?? "nm", updated_at: null, route: null, actor: null };
  vi.spyOn(api, "uvVisAnnotations").mockResolvedValue(record);
  const job = { job_id: JOB_ID, name: NAME } as JobOut;
  return { api, job, out };
}

export function renderUvVis({ api, job, out }: ReturnType<typeof mockUvVisJob>) {
  return render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <UvVisView job={job} out={out} /></QueryClientProvider></ApiProvider>);
}

/** Render the tab with the record the demo job has saved, and wait until it is read. */
async function setup(api = new MockWorkbench()) {
  const [job, out] = await Promise.all([api.job(JOB_ID), api.result(JOB_ID)]);
  const view = render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <UvVisView job={job} out={out} /></QueryClientProvider></ApiProvider>);
  await vi.waitFor(() => expect((screen.getByLabelText("Measured bands") as HTMLTextAreaElement).disabled).toBe(false));
  return { api, view };
}

const bandsField = () => screen.getByLabelText("Measured bands") as HTMLTextAreaElement;

describe("the UV-Vis chart", () => {
  it("draws the predicted spectrum against wavelength in nm from 190 to 800 by default", async () => {
    await setup();
    expect(await screen.findByRole("img", { name: /UV-Vis spectrum of acetophenone, UV-Vis in ethanol, 10 states, 190 to 800 nm/ })).toBeTruthy();
  });

  it("states the broadening width and the shift in the legend", async () => {
    await setup();
    const user = userEvent.setup();
    const shift = screen.getByLabelText("Energy shift (eV)");
    await user.clear(shift);
    await user.type(shift, "-0.2");
    expect(screen.getByText(/Gaussian width 0.3 eV, shifted by −0.20 eV/)).toBeTruthy();
  });

  it("converts the range to energy when the researcher chooses eV", async () => {
    await setup();
    await userEvent.setup().click(screen.getByLabelText("Energy (eV)"));
    expect([(screen.getByLabelText("From (eV)") as HTMLInputElement).value, (screen.getByLabelText("To (eV)") as HTMLInputElement).value])
      .toEqual(["1.55", "6.53"]);
    expect(screen.getByRole("img", { name: /10 states, 1.55 to 6.53 eV/ })).toBeTruthy();
  });

  it("labels the left axis with ε and the right axis with the oscillator strength", async () => {
    await setup();
    const chart = await screen.findByRole("img", { name: /UV-Vis spectrum/ });
    expect(Array.from(chart.querySelectorAll("text.tick")).map((t) => t.textContent))
      .toEqual(expect.arrayContaining(["ε (L mol⁻¹ cm⁻¹)", "Oscillator strength"]));
  });
});

describe("the crosshair and the table of states", () => {
  it("reads the position, ε and the nearest state when the chart has the keyboard focus", async () => {
    await setup();
    await screen.findByRole("img", { name: /UV-Vis spectrum/ });
    screen.getByRole("group", { name: /UV-Vis spectrum chart/ }).focus();
    // State 3 (5.2 eV, 238.4 nm, f 0.3) is the strongest, so the crosshair starts on it.
    expect(await screen.findByText(/^State 3: 238.4 nm, f 0.300, HOMO → LUMO 1.00$/)).toBeTruthy();
    expect(screen.getByText(/^238 nm \(5.20 eV\), ε /)).toBeTruthy();
  });

  it("highlights the stick of a state the researcher focuses in the table, and the row of the state under the crosshair", async () => {
    await setup();
    const user = userEvent.setup();
    await screen.findByRole("img", { name: /UV-Vis spectrum/ });
    const table = screen.getByRole("table", { name: "Computed excited states" });
    const row = within(table).getAllByRole("row")[2]!; // state 2
    await user.hover(row);
    expect(row.hasAttribute("data-highlighted")).toBe(true);
    expect(document.querySelectorAll("line.stick.active")).toHaveLength(1);
    await user.unhover(row);
    expect(document.querySelectorAll("line.stick.active")).toHaveLength(0);
    // The crosshair starts on state 3, the strongest, when the chart gets the focus.
    act(() => screen.getByRole("group", { name: /UV-Vis spectrum chart/ }).focus());
    expect(within(table).getAllByRole("row")[3]!.hasAttribute("data-highlighted")).toBe(true);
  });
});

describe("measured bands", () => {
  it("pairs a typed band with the nearest state strong enough to see", async () => {
    // State 1 at 4.0 eV (310.0 nm) has f = 0, so 310 nm pairs with state 2 at 4.6 eV (269.5 nm, f = 0.05).
    await setup();
    const user = userEvent.setup();
    await user.clear(bandsField());
    await user.type(bandsField(), "310");
    expect(within(screen.getByRole("table", { name: "Measured bands and the nearest computed state" }))
      .getAllByRole("row")[1]!.textContent).toContain("State 2");
  });

  it("shows the bands saved with the job, which the demo labels as illustrative", async () => {
    await setup();
    expect(bandsField().value).toContain("244 12000 example maximum, illustrative value");
  });
});

describe("the UV-Vis data saved with the job", () => {
  it("saves a typed band with the width and the axis a second after the change and says so", async () => {
    const { api } = await setup();
    const user = userEvent.setup();
    await user.clear(bandsField());
    await user.type(bandsField(), "254 11800 B band");
    expect(await screen.findByText("Saved with the job", {}, { timeout: 3000 })).toBeTruthy();
    expect(await api.uvVisAnnotations(JOB_ID)).toMatchObject({ bands: [{ wavelength_nm: 254, epsilon: 11800, label: "B band" }],
      fwhm_ev: 0.3, shift_ev: 0, axis: "nm" });
  });

  it("does not save anything the researcher has not changed", async () => {
    const api = new MockWorkbench();
    const save = vi.spyOn(api, "saveUvVisAnnotations");
    await setup(api);
    vi.useFakeTimers();
    try {
      await act(async () => { await vi.advanceTimersByTimeAsync(1200); });
      expect(save).not.toHaveBeenCalled();
    } finally { vi.useRealTimers(); }
  });

  it("shows the saved version and says so when another window saved after the tab read the data", async () => {
    const { api } = await setup();
    const saved = await api.uvVisAnnotations(JOB_ID);
    await api.saveUvVisAnnotations(JOB_ID, { bands: [{ wavelength_nm: 300, label: "from the command line" }], fwhm_ev: 0.3, shift_ev: 0,
      axis: "nm", base_updated_at: saved.updated_at ?? null });
    await userEvent.setup().type(bandsField(), "9");
    expect(await screen.findByText(/^Another window or the command line changed the UV-Vis data/, {}, { timeout: 3000 })).toBeTruthy();
    expect(bandsField().value).toBe("300 from the command line");
  });
});

describe("a failed result", () => {
  it("shows no chart and lists only its converged states", () => {
    renderUvVis(mockUvVisJob({ failed: true }));
    expect(screen.queryByRole("img", { name: /UV-Vis spectrum/ })).toBeNull();
    expect(screen.getAllByRole("row")).toHaveLength(3);
  });
});

describe("the files", () => {
  it("keeps the downloads disabled until the method and basis set display names are read", async () => {
    const api = new MockWorkbench();
    vi.spyOn(api, "basisSets").mockReturnValue(new Promise(() => {}));
    await setup(api);
    for (const name of ["Download the spectrum (CSV)", "Download the spectrum (JCAMP-DX)", "Download the states (CSV)"]) {
      expect((screen.getByRole("button", { name }) as HTMLButtonElement).disabled).toBe(true);
    }
  });

  it("offers the spectrum as CSV and JCAMP-DX and the states as CSV", async () => {
    await setup();
    for (const name of ["Download the spectrum (CSV)", "Download the spectrum (JCAMP-DX)", "Download the states (CSV)"]) {
      await vi.waitFor(() => expect((screen.getByRole("button", { name }) as HTMLButtonElement).disabled).toBe(false));
    }
  });
});

describe("the labels of measured bands", () => {
  it("end at their own line when the next band's line is too close for them to start there", () => {
    // 254 nm and 280 nm on the default 190 to 800 nm axis, 27.5 viewBox units apart.
    expect(placeBandLabels([{ x: 131, text: "B band" }, { x: 158.5, text: "" }], 64, 704))
      .toEqual([{ x: 128, text: "B band", anchor: "end" }]);
  });

  it("start at their own line when the space up to the next line holds them", () => {
    expect(placeBandLabels([{ x: 131, text: "B band" }, { x: 300, text: "E band" }], 64, 704))
      .toEqual([{ x: 134, text: "B band", anchor: "start" }, { x: 303, text: "E band", anchor: "start" }]);
  });

  it("are cut short with an ellipsis when neither side has room", () => {
    expect(placeBandLabels([{ x: 90, text: "B band" }, { x: 110, text: "" }], 64, 704))
      .toEqual([{ x: 93, text: "B…", anchor: "start" }]);
  });

  it("leave out the text when the space beside the line holds not even one character and the ellipsis", () => {
    // At the left edge: 2 viewBox units from the edge and 14 from the next line.
    expect(placeBandLabels([{ x: 66, text: "B band" }, { x: 80, text: "" }], 64, 704)).toEqual([]);
  });

  it("end at a line near the right edge when the space before it holds them", () => {
    expect(placeBandLabels([{ x: 700, text: "B band" }], 64, 704))
      .toEqual([{ x: 697, text: "B band", anchor: "end" }]);
  });

  it("cut short on the side behind the line when that side has more room", () => {
    expect(placeBandLabels([{ x: 120, text: "Long band name" }, { x: 130, text: "" }], 64, 704))
      .toEqual([{ x: 117, text: "Long ban…", anchor: "end" }]);
  });

  it("keep three close bands apart, dropping the label that has no room", () => {
    expect(placeBandLabels([{ x: 100, text: "AA" }, { x: 110, text: "BB" }, { x: 120, text: "CC" }], 64, 704))
      .toEqual([{ x: 97, text: "AA", anchor: "end" }, { x: 123, text: "CC", anchor: "start" }]);
  });

  it("keep two coincident bands from overlapping", () => {
    expect(placeBandLabels([{ x: 200, text: "B band" }, { x: 200.3, text: "E band" }], 64, 704))
      .toEqual([{ x: 197, text: "B band", anchor: "end" }, { x: 203.3, text: "E band", anchor: "start" }]);
  });
});
