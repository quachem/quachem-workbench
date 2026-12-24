// The job page's NMR tab with the mock's 2-butanone job (stand-in shieldings from the stub engine, converted against the
// stub TMS reference; nmr.json holds what the service's NMR route answers). Atoms: C1 C2 C3 C4 O5, then the hydrogens
// H6-H8 on C1, H9-H10 on C2 and H11-H13 on C4.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { NMR_VIEWS } from "../api/mock/nmr";
import results from "../api/mock/results.json";
import type { JobOut, NmrShiftsMatchOut, ResultOut } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { NmrView, conversionText } from "./NmrView";

const JOB_ID = "job-butanone-nmr";
const OUT = (results as unknown as Record<string, ResultOut>)[JOB_ID]!;

/** The mock's NMR job; `pending` makes the route answer as while the TMS reference has not finished. */
export function mockNmrJob(options: { pending?: boolean } = {}) {
  const api = new MockWorkbench();
  if (options.pending) {
    const view = structuredClone(NMR_VIEWS.jobs[JOB_ID]!.auto!) as NmrShiftsMatchOut;
    view.conversions = {};
    view.reference_state = "pending";
    view.notes = ["The shifts appear when the TMS reference job TMS reference has finished.", ...view.notes.slice(-1)];
    view.atoms = view.atoms.map((a) => ({ ...a, shift_ppm: null }));
    view.groups = view.groups.map((g) => ({ ...g, shift_ppm: null }));
    vi.spyOn(api, "jobNmr").mockResolvedValue(view);
  }
  return { api, job: { job_id: JOB_ID, name: "2-butanone, NMR" } as JobOut, out: structuredClone(OUT) };
}

export function renderNmr({ api, job, out }: ReturnType<typeof mockNmrJob>) {
  return render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <NmrView job={job} out={out} /></QueryClientProvider></ApiProvider>);
}

describe("the NMR tab", () => {
  it("draws the 1H stick spectrum on a reversed axis from 12 to 0 ppm", async () => {
    renderNmr(mockNmrJob());
    expect(await screen.findByRole("img", { name: "Predicted 1H spectrum of 2-butanone, NMR, 3 groups, 12 to 0 ppm" })).toBeTruthy();
  });

  it("highlights a group's atoms in the structure when its row is hovered", async () => {
    renderNmr(mockNmrJob());
    const table = await screen.findByRole("table", { name: "Computed 1H groups" });
    await userEvent.setup().hover(within(table).getAllByRole("row")[1]!);
    expect(screen.getByText("Highlighted: H6, H7, H8")).toBeTruthy();
  });

  it("selects a group's row when one of its atoms is clicked in the structure", async () => {
    renderNmr(mockNmrJob());
    await userEvent.setup().click(await screen.findByRole("button", { name: "Atom H9" }));
    const table = screen.getByRole("table", { name: "Computed 1H groups" });
    expect(within(table).getByRole("row", { selected: true }).textContent).toContain("H9, H10");
  });

  it("pairs a typed shift with its assigned atoms and shows the difference", async () => {
    renderNmr(mockNmrJob());
    await userEvent.setup().type(await screen.findByLabelText("Measured 1H shifts"), "2.13 6,7,8");
    const table = screen.getByRole("table", { name: "Measured shifts and the computed shifts they pair with" });
    // The stand-in methyl group H6-H8 has a computed shift of 0.30 ppm: 0.30 - 2.13 = -1.83.
    expect(within(table).getAllByRole("row")[1]!.textContent).toBe("2.13H6, H7, H80.30-1.83assigned");
  });

  it("says when the TMS reference has not finished and shows no shifts", async () => {
    renderNmr(mockNmrJob({ pending: true }));
    expect(await screen.findByText(/The shifts appear when the TMS reference job/)).toBeTruthy();
    expect(screen.getByText("No 1H shifts yet: only shieldings are shown.")).toBeTruthy();
  });

  it("merges two selected groups into one", async () => {
    renderNmr(mockNmrJob());
    const user = userEvent.setup();
    const table = await screen.findByRole("table", { name: "Computed 1H groups" });
    const rows = within(table).getAllByRole("row");
    await user.click(rows[1]!);
    await user.click(rows[3]!);
    await user.click(screen.getByRole("button", { name: "Merge the selected groups" }));
    expect(within(table).getAllByRole("row")[1]!.textContent).toContain("H6, H7, H8, H11, H12, H13");
  });
});


describe("conversionText", () => {
  it("states the fitted line's leave-one-out error over its DELTA50 shifts", () => {
    const view = { level: "B3LYP/pcSseg-2 at r2SCAN-3c structures", conversions: { C: {
      kind: "regression", nucleus: "C", slope: -1.0571, intercept: 177.718, rmsd_ppm: 2.04,
      source: "fit", provisional: true, loo_rmsd_ppm: 2.072, n: 143 } } } as unknown as NmrShiftsMatchOut;
    expect(conversionText(view, "C")).toContain(
      "fitted by the workbench to the measured shifts of DELTA50, with a leave-one-out RMSD of 2.07 ppm over the 143 shifts it was fitted to");
  });
});
