// The set page's ranking, from the expected groups of the shared comparison fixture
// (tests/fixtures/isomer-comparison.json), so the interface reads what the service returns.
import { createMemoryHistory, createRootRoute, createRouter, RouterProvider } from "@tanstack/react-router";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState, type ReactNode } from "react";
import { describe, expect, it } from "vitest";
import fixture from "../../../../tests/fixtures/isomer-comparison.json";
import type { IsomerGroup } from "../api/types";
import { populationText, Ranking, type RankBy } from "./Ranking";

const group = (name: string) => (fixture.cases.find((c) => c.name === name)!.expected as unknown as IsomerGroup[])[0]!;
const GROUP = group("three C2H4O isomers");
const GROUP_E_ORDER = group("E and G disagree");
const SADDLE_GROUP = group("a saddle point lowest");
const ONE_ROW = group("different levels of theory");
const SPINS = group("different spin states");
const MIXED_STUB = group("a stand-in result beside a real one");

/** Render inside a router, because each molecule links to its job page. */
async function show(node: ReactNode) {
  const router = createRouter({ routeTree: createRootRoute({ component: () => node }),
    history: createMemoryHistory({ initialEntries: ["/"] }) });
  render(<RouterProvider router={router} />);
  await screen.findByRole("table");
}

function Host({ start }: { start: IsomerGroup }) {
  const [by, setBy] = useState<RankBy>("dG");
  return <Ranking group={start} unit="kJ/mol" by={by} onBy={setBy} />;
}

const names = () => within(screen.getByRole("table")).getAllByRole("row").slice(1)
  .map((r) => within(r).getAllByRole("cell")[1]!.textContent);

describe("the set ranking", () => {
  it("puts the lowest isomer first and marks it most stable", async () => {
    await show(<Ranking group={GROUP} unit="kJ/mol" by="dG" onBy={() => {}} />);
    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(names()).toEqual(["acetaldehyde", "vinyl alcohol", "oxirane"]);
    expect(within(rows[0]!).getByText("most stable")).toBeTruthy();
  });

  it("asks which isomer is most stable", async () => {
    await show(<Ranking group={GROUP} unit="kJ/mol" by="dG" onBy={() => {}} />);
    expect(screen.getByRole("heading", { level: 2 }).textContent).toBe("Which isomer is most stable?");
  });

  it("states the ranking in one sentence", async () => {
    await show(<Ranking group={GROUP} unit="kJ/mol" by="dG" onBy={() => {}} />);
    expect(screen.getByText("Acetaldehyde is lowest in G; vinyl alcohol is 42.01 kJ/mol higher and oxirane is 112.90 kJ/mol higher.")).toBeTruthy();
  });

  it("reorders the table when the researcher ranks by E", async () => {
    await show(<Host start={GROUP_E_ORDER} />);
    expect(names()).toEqual(["vinyl alcohol", "acetaldehyde"]);
    await userEvent.setup().click(screen.getByRole("radio", { name: "Rank by electronic energy E" }));
    expect(names()).toEqual(["acetaldehyde", "vinyl alcohol"]);
  });

  it("states the E ranking in its own sentence when the researcher ranks by E", async () => {
    await show(<Ranking group={GROUP_E_ORDER} unit="kJ/mol" by="dE" onBy={() => {}} />);
    expect(screen.getByText("Acetaldehyde is lowest in E; vinyl alcohol is 26.25 kJ/mol higher.")).toBeTruthy();
  });

  it("shows vinyl alcohol's ΔG as +10.04 kcal/mol in kcal/mol", async () => {
    await show(<Ranking group={GROUP} unit="kcal/mol" by="dG" onBy={() => {}} />);
    const row = within(screen.getByRole("table")).getAllByRole("row")[2]!;
    expect(within(row).getAllByRole("cell")[4]!.textContent).toBe("+10.04 kcal/mol");
  });

  it("draws one bar per isomer with the lowest at zero", async () => {
    await show(<Ranking group={GROUP} unit="kJ/mol" by="dG" onBy={() => {}} />);
    expect(screen.getByRole("img").getAttribute("aria-label")).toBe(
      "Relative G of 3 molecules, in kJ/mol: acetaldehyde 0.00 kJ/mol, vinyl alcohol +42.01 kJ/mol, oxirane +112.90 kJ/mol");
  });

  it("warns before ranking when the lowest structure is not a minimum", async () => {
    await show(<Ranking group={SADDLE_GROUP} unit="kJ/mol" by="dE" onBy={() => {}} />);
    expect(screen.getByRole("note").textContent).toContain("is not a minimum, so this ranking may be wrong");
  });

  it("offers no ranking by G when a structure has no Gibbs energy", async () => {
    await show(<Ranking group={SADDLE_GROUP} unit="kJ/mol" by="dG" onBy={() => {}} />);
    expect((screen.getByRole("radio", { name: /Rank by Gibbs energy G/ }) as HTMLInputElement).disabled).toBe(true);
  });

  it("states the ranking sentence in kcal/mol when the page shows kcal/mol", async () => {
    await show(<Ranking group={GROUP} unit="kcal/mol" by="dG" onBy={() => {}} />);
    expect(screen.getByText("Acetaldehyde is lowest in G; vinyl alcohol is 10.04 kcal/mol higher and oxirane is 26.98 kcal/mol higher.")).toBeTruthy();
  });

  it("calls a saddle point lowest in E, never most stable", async () => {
    await show(<Ranking group={SADDLE_GROUP} unit="kJ/mol" by="dE" onBy={() => {}} />);
    const first = within(screen.getByRole("table")).getAllByRole("row")[1]!;
    expect(within(first).getByText("lowest E (not a minimum)")).toBeTruthy();
    expect(screen.queryByText("most stable")).toBeNull();
  });

  it("states why G was withheld when the set is ranked by E", async () => {
    await show(<Ranking group={SADDLE_GROUP} unit="kJ/mol" by="dE" onBy={() => {}} />);
    expect(screen.getByText(/This group is ranked by E because a Gibbs energy needs a frequency calculation at a minimum, and planar ammonia is not a minimum\./)).toBeTruthy();
  });

  it("says a level with one result has nothing to compare, without asking which is most stable", async () => {
    await show(<Ranking group={ONE_ROW} unit="kJ/mol" by="dG" onBy={() => {}} />);
    expect(screen.getByText("Only acetaldehyde has a result at r2scan-3c/def2-mtzvpp, so there is nothing to compare at this level.")).toBeTruthy();
    expect(screen.queryByText("Which isomer is most stable?")).toBeNull();
    expect(screen.queryByText("most stable")).toBeNull();
  });

  it("names each row's spin state when the spin states differ", async () => {
    await show(<Ranking group={SPINS} unit="kJ/mol" by="dE" onBy={() => {}} />);
    expect(screen.getByText("triplet")).toBeTruthy();
  });

  it("marks the stand-in row when stand-in and real results are ranked together", async () => {
    await show(<Ranking group={MIXED_STUB} unit="kJ/mol" by="dG" onBy={() => {}} />);
    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(rows.map((r) => within(r).queryByText("stand-in values") !== null)).toEqual([false, true]);
  });

  it("shows populations as percentages with tiny ones as below 0.1%", () => {
    expect([populationText(0.999999956), populationText(4.37e-8), populationText(null)]).toEqual(["100.0%", "<0.1%", ""]);
  });
});
