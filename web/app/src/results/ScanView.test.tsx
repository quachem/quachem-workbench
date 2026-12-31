import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import type { ScanOut } from "../api/types";
import { clearHandedStructure, handedPurpose, handedStructure } from "../submit/handoff";
import { renderJobTab } from "../test/renderJobTab";
import { pointProblem, ScanView } from "./ScanView";

afterEach(() => { clearHandedStructure(); vi.restoreAllMocks(); });

async function setup(change: (scan: ScanOut) => ScanOut = (s) => s) {
  const api = new MockWorkbench();
  const details = change(await api.scanDetails("job-hcn-scan"));
  vi.spyOn(api, "scanDetails").mockResolvedValue(details);
  await renderJobTab(api, "job-hcn-scan", (job, out) => <ScanView job={job} out={out} />);
  return api;
}

const SEARCH = "Search for a transition state from this point";
/** The same scan with its third point left without an energy, as an optimisation that failed leaves it. */
const thirdFailed = (s: ScanOut): ScanOut => ({ ...s, points: s.points.map((p, i) => (i === 2 ? { ...p, converged: false, relative_kj_mol: null } : p)) });

describe("the Scan tab", () => {
  it("shows the service's energies relative to the lowest point, in kJ/mol", async () => {
    await setup();
    const rows = within(await screen.findByRole("table", { name: "The points of the scan" })).getAllByRole("row");
    // The stub scan rises 0.01 hartree to its middle point: 26.25499639479 kJ/mol.
    expect(rows[1]!.textContent).toBe("11.0000.0Yes");
    expect(rows[5]!.textContent).toBe("51.40026.3YesSuggested guess");
  });

  it("starts a transition-state search from the suggested guess unless the researcher chooses another point", async () => {
    const api = await setup();
    const post = vi.spyOn(api, "tsFromScan");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: SEARCH }));
    expect(post).toHaveBeenLastCalledWith("job-hcn-scan", { point: 4, irc: true, priority: 0 });
  });

  it("refuses a search from a point that did not converge and says why", async () => {
    await setup(thirdFailed);
    await userEvent.setup().click(await screen.findByRole("radio", { name: "Point 3" }));
    const button = screen.getByRole<HTMLButtonElement>("button", { name: SEARCH });
    expect(button.disabled).toBe(true);
    expect(document.getElementById(button.getAttribute("aria-describedby")!)!.textContent).toBe("This point did not converge.");
    expect(screen.getByTestId("scan-point").textContent).toContain("no energy");
  });

  it("asks for a point when the scan suggests none", async () => {
    const scan = await new MockWorkbench().scanDetails("job-hcn-scan");
    expect(pointProblem(scan, null)).toBe("Choose a point first.");
    expect(pointProblem(scan, 4)).toBeNull();
  });

  it("hands the chosen point's structure to New job as a transition-state guess", async () => {
    await setup();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("radio", { name: "Point 9" }));
    await user.click(screen.getByRole("button", { name: "Open in New job" }));
    expect(handedPurpose()).toEqual({ task: "ts" });
    expect(handedStructure()!.name).toBe("HCN, C–H scan, point 9");
    expect(handedStructure()!.text).toMatch(/H\s+-1\.8/);
  });

  it("draws a cell for every point of a two-coordinate scan and marks its saddle points", async () => {
    const api = new MockWorkbench();
    const job = await api.job("job-hcn-scan");
    const out = structuredClone(await api.result("job-hcn-scan"));
    const grid = [0, 1].flatMap((i) => [0, 1].map((j) => ({ grid_index: [i, j], targets: [1 + i, 90 + 10 * j], achieved: null, relative_kj_mol: 10 * i + j, converged: !(i === 1 && j === 0) })));
    vi.spyOn(api, "scanDetails").mockResolvedValue({ coordinates: [{ kind: "distance", atoms: [1, 3], values: [1, 2], unit: "angstrom" },
      { kind: "angle", atoms: [3, 1, 2], values: [90, 100], unit: "degree" }], points: grid, guess_point: 3, guess_warning: null, saddle_points: [3] });
    out.result.scan!.points = out.result.scan!.points.slice(0, 4);
    await renderJobTab(api, job.job_id, () => <ScanView job={job} out={out} />);
    const chart = await screen.findByRole("img", { name: /Relative energy over distance C1–H3 and angle H3–C1–N2, from 0 to 11.0 kJ\/mol/ });
    expect([...chart.querySelectorAll("title")].map((t) => t.textContent)).toEqual(["Point 1: 0.0 kJ/mol", "Point 2: 1.0 kJ/mol", "Point 3: did not converge", "Point 4: 11.0 kJ/mol"]);
    expect(chart.querySelectorAll("g > path")).toHaveLength(1);
  });
});
