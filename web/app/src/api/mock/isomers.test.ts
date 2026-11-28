// The mock's comparison against the fixture the service's tests read (tests/unit/test_isomers.py),
// so the TypeScript copy cannot drift from src/qchem_workbench/core/isomers.py.
import { describe, expect, it } from "vitest";
import fixture from "../../../../../tests/fixtures/isomer-comparison.json";
import { compareIsomers, hillFormula, type IsomerInput } from "./isomers";
import { MockWorkbench } from "./mockApi";

type Case = { name: string; inputs: IsomerInput[]; expected: unknown };
const CASES = fixture.cases as unknown as Case[];

/** Walk objects and arrays, comparing numbers to a relative 1e-6 and everything else exactly. */
function expectClose(got: unknown, want: unknown, path = ""): void {
  if (typeof want === "number") {
    expect(typeof got, path).toBe("number");
    const tolerance = Math.max(1e-6 * Math.abs(want), 1e-9);
    expect(Math.abs((got as number) - want), `${path}: ${String(got)} != ${want}`).toBeLessThanOrEqual(tolerance);
  } else if (Array.isArray(want)) {
    expect(Array.isArray(got) && got.length === want.length, path).toBe(true);
    want.forEach((w, i) => expectClose((got as unknown[])[i], w, `${path}[${i}]`));
  } else if (want !== null && typeof want === "object") {
    expect(Object.keys(got as object).sort(), path).toEqual(Object.keys(want).sort());
    for (const [k, w] of Object.entries(want)) expectClose((got as Record<string, unknown>)[k], w, `${path}.${k}`);
  } else {
    expect(got, path).toBe(want);
  }
}

describe("the mock's comparison", () => {
  it.each(CASES.map((c) => [c.name, c] as const))("matches the shared fixture: %s", (_name, c) => {
    expectClose(compareIsomers(c.inputs), c.expected);
  });

  it("writes formulas in Hill order", () => {
    expect([hillFormula(["C", "C", "O", "H", "H", "H", "H"]), hillFormula(["O", "H", "H"])]).toEqual(["C2H4O", "H2O"]);
  });

  it("ranks the mock's C2H4O isomers by G with vinyl alcohol lowest", async () => {
    const [group] = (await new MockWorkbench().setComparison("set-c2h4o")).groups;
    expect([group!.rank_by, group!.rows.map((r) => r.name)]).toEqual(["dG", ["vinyl alcohol", "acetaldehyde", "oxirane"]]);
  });

  it("marks the mock's comparison as stand-in values", async () => {
    expect((await new MockWorkbench().setComparison("set-c2h4o")).stand_in).toBe(true);
  });
});
