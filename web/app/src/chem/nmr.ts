/**
 * NMR arithmetic for the interface: the pairing of measured with computed shifts and group means,
 * with the rules of src/qchem_workbench/core/nmr.py. Both are tested against
 * tests/fixtures/nmr-shifts.json, so the view and the service pair shifts the same way.
 */

export interface MeasuredShift {
  valuePpm: number;
  atoms: number[]; // 0-based; empty when the shift is not assigned
  label: string;
}

export interface ComputedGroup {
  key: string;
  atoms: number[];
  shiftPpm: number;
}

export type PairHow = "assigned" | "ordered" | "unpaired";

export interface ShiftPair {
  measured: MeasuredShift;
  groupKey: string | null;
  computedPpm: number | null;
  differencePpm: number | null; // computed minus measured
  how: PairHow;
}

export interface MatchResult {
  pairs: ShiftPair[];
  unpairedGroups: string[];
  maePpm: number | null;
  maxAbsPpm: number | null;
}

export function groupMean(valuesByAtom: Map<number, number>, atoms: number[]): number {
  return atoms.reduce((sum, a) => sum + valuesByAtom.get(a)!, 0) / atoms.length;
}

/** Pairs [i, j] of sorted computed c and sorted measured m: every item of the shorter list pairs
 * with one of the longer, in order, with the smallest sum of |c_i - m_j|. Ties prefer pairing
 * earlier items. */
function orderedMatching(c: number[], m: number[]): [number, number][] {
  const swap = m.length > c.length;
  const [a, b] = swap ? [m, c] : [c, m];
  const n = a.length;
  const k = b.length;
  const f: number[][] = Array.from({ length: n + 1 }, () => new Array<number>(k + 1).fill(Infinity));
  for (let i = 0; i <= n; i++) f[i]![0] = 0;
  for (let i = 1; i <= n; i++) {
    for (let j = 1; j <= Math.min(i, k); j++) {
      const take = f[i - 1]![j - 1]! + Math.abs(a[i - 1]! - b[j - 1]!);
      const skip = f[i - 1]![j]!;
      f[i]![j] = take <= skip ? take : skip;
    }
  }
  const pairs: [number, number][] = [];
  let i = n;
  let j = k;
  while (j > 0) {
    if (f[i]![j] === f[i - 1]![j - 1]! + Math.abs(a[i - 1]! - b[j - 1]!)) {
      pairs.push([i - 1, j - 1]);
      i -= 1;
      j -= 1;
    } else {
      i -= 1;
    }
  }
  pairs.reverse();
  return swap ? pairs.map(([p, q]) => [q, p]) : pairs;
}

export function matchShifts(measured: MeasuredShift[], groups: ComputedGroup[]): MatchResult {
  const byAtom = new Map<number, ComputedGroup>();
  for (const g of groups) for (const a of g.atoms) byAtom.set(a, g);
  const out: (ShiftPair | null)[] = measured.map(() => null);
  const used = new Set<string>();
  measured.forEach((ms, idx) => {
    if (ms.atoms.length === 0) return;
    const missing = ms.atoms.filter((a) => !byAtom.has(a));
    if (missing.length > 0) {
      throw new Error(`measured shift ${ms.valuePpm} ppm names atom ${missing[0]! + 1}, which has no computed shift of this nucleus`);
    }
    const named = ms.atoms.map((a) => byAtom.get(a)!);
    const value = named.reduce((s, g) => s + g.shiftPpm, 0) / named.length;
    const keys = [...new Set(named.map((g) => g.key))].sort();
    keys.forEach((k) => used.add(k));
    out[idx] = { measured: ms, groupKey: keys.join("+"), computedPpm: value, differencePpm: value - ms.valuePpm, how: "assigned" };
  });
  const free = groups.filter((g) => !used.has(g.key)).sort((x, y) => x.shiftPpm - y.shiftPpm);
  const loose = measured.map((_, i) => i).filter((i) => measured[i]!.atoms.length === 0)
    .sort((x, y) => measured[x]!.valuePpm - measured[y]!.valuePpm);
  for (const [gi, mi] of orderedMatching(free.map((g) => g.shiftPpm), loose.map((i) => measured[i]!.valuePpm))) {
    const g = free[gi]!;
    const idx = loose[mi]!;
    out[idx] = { measured: measured[idx]!, groupKey: g.key, computedPpm: g.shiftPpm, differencePpm: g.shiftPpm - measured[idx]!.valuePpm, how: "ordered" };
    used.add(g.key);
  }
  const pairs = out.map((p, i) => p ?? { measured: measured[i]!, groupKey: null, computedPpm: null, differencePpm: null, how: "unpaired" as const });
  const diffs = pairs.filter((p) => p.differencePpm !== null).map((p) => Math.abs(p.differencePpm!));
  return {
    pairs,
    unpairedGroups: groups.filter((g) => !used.has(g.key)).map((g) => g.key),
    maePpm: diffs.length ? diffs.reduce((s, d) => s + d, 0) / diffs.length : null,
    maxAbsPpm: diffs.length ? Math.max(...diffs) : null,
  };
}
