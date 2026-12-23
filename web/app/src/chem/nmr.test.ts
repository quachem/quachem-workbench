import { describe, expect, it } from "vitest";
import cases from "../../../../tests/fixtures/nmr-shifts.json";
import { matchShifts } from "./nmr";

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
