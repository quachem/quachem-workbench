// The set page's overlaid spectra and the match against a measured spectrum, with the mock's
// three finished C2H4O isomers (stand-in results from the stub engine).
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { SetSpectra, type SetResult } from "./SetSpectra";

async function setup() {
  const api = new MockWorkbench();
  const set = await api.set("set-c2h4o");
  const results: SetResult[] = await Promise.all(set.jobs.map(async (job) => ({ job, out: await api.result(job.job_id) })));
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
    <SetSpectra setId="set-c2h4o" results={results} /></QueryClientProvider></ApiProvider>);
}

describe("a set's IR spectra", () => {
  it("draws one curve per molecule", async () => {
    await setup();
    expect(screen.getByRole("img", { name: /IR spectra of 3 molecules, overlaid/ })).toBeTruthy();
  });

  it("hides a molecule's curve when its box is unticked", async () => {
    await setup();
    await userEvent.setup().click(screen.getByRole("checkbox", { name: "Show oxirane" }));
    expect(screen.getByRole("img", { name: /IR spectra of 2 molecules/ })).toBeTruthy();
  });

  it("starts with the published factor of the set's one level of theory and names its source", async () => {
    await setup();
    expect(await screen.findByText("Scale factor 0.9688, published by Tikhonov et al. 2024 for r2SCAN-3c (provisional).")).toBeTruthy();
    expect((screen.getByLabelText("Frequency scale factor") as HTMLInputElement).value).toBe("0.9688");
  });

  it("keeps a factor the researcher typed when the offers arrive", async () => {
    await setup();
    const box = screen.getByLabelText("Frequency scale factor");
    const user = userEvent.setup();
    await user.clear(box);
    await user.type(box, "0.95");
    await screen.findByText("Scale factor 0.95, your own value.");
    expect((box as HTMLInputElement).value).toBe("0.95");
  });

  it("stacks the curves when the researcher chooses Stacked", async () => {
    await setup();
    await userEvent.setup().click(screen.getByRole("radio", { name: "Stacked" }));
    expect(screen.getByRole("img", { name: /IR spectra of 3 molecules, stacked/ })).toBeTruthy();
  });

  it("ranks the molecules against a typed peak list, with the note that a score does not prove a structure", async () => {
    await setup();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Measured peaks"), "1748");
    await user.click(screen.getByRole("button", { name: "Compare with the peak list" }));
    const table = await screen.findByRole("table", { name: "Match with the measured spectrum" });
    expect(within(table).getAllByRole("row").slice(1)).toHaveLength(3);
    expect(screen.getByText(/does not prove the structure/)).toBeTruthy();
  });

  it("explains what a peak-list score means after ranking against a peak list", async () => {
    await setup();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Measured peaks"), "1748");
    await user.click(screen.getByRole("button", { name: "Compare with the peak list" }));
    expect(await screen.findByText(/^Peak-list score: 1 means every measured peak has a strong predicted band/)).toBeTruthy();
    expect(screen.getByText(/not on one scale/)).toBeTruthy();
  });
});
