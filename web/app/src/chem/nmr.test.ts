import { describe, expect, it } from "vitest";
import cases from "../../../../tests/fixtures/nmr-shifts.json";
import { matchShifts, regroup } from "./nmr";

describe("NMR pairing shared with the service", () => {
  it.each(cases.match.map((c) => [c.name, c] as const))("%s", (_name, c) => {
    const groups = c.groups.map(([key, atoms, shiftPpm]) => ({ key: key as string, atoms: atoms as number[], shiftPpm: shiftPpm as number }));
    const measured = c.measured.map(([valuePpm, atoms]) => ({ valuePpm: valuePpm as number, atoms: atoms as number[], label: "" }));
    const got = matchShifts(measured, groups);
    expect(got.pairs.map((p) => [p.groupKey, p.how])).toEqual(c.pairs.map(([k, , h]) => [k, h]));
    got.pairs.forEach((p, i) => {
      const d = c.pairs[i]![1] as number | null;
      if (d === null) expect(p.differencePpm).toBeNull(); else expect(p.differencePpm!).toBeCloseTo(d, 12);
    });
    expect(got.unpairedGroups).toEqual(c.unpaired_groups);
    expect(got.maePpm!).toBeCloseTo(c.mae_ppm, 12);
  });
});

describe("merges and splits previewed in the interface", () => {
  const atoms = [0, 1, 2].map((atom) => ({ atom, element: "H", shielding_ppm: 30 + atom, shift_ppm: 1 + atom }));
  const groups = [{ key: "H1", element: "H", atoms: [0, 1], count: 2, shielding_ppm: 30.5, shift_ppm: 1.5, reason: "symmetry" },
    { key: "H3", element: "H", atoms: [2], count: 1, shielding_ppm: 32, shift_ppm: 3, reason: "single" }];

  it("splits one atom into its own group and keeps the rest together", () => {
    expect(regroup(atoms, groups, [], [1]).map((g) => [g.key, g.atoms, g.shift_ppm])).toEqual([
      ["H1", [0], 1], ["H2", [1], 2], ["H3", [2], 3]]);
  });

  it("merges two groups into one whose shift is the mean of its atoms", () => {
    expect(regroup(atoms, groups, [[0, 2]], []).map((g) => [g.key, g.atoms, g.shift_ppm])).toEqual([["H1", [0, 1, 2], 2]]);
  });
});
