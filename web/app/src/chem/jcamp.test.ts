// The JCAMP-DX reader against the files in tests/fixtures/jcamp/, which the command line's reader
// (src/qchem_workbench/chem/measured.py, tests/unit/test_measured.py) is tested with too.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import expected from "../../../../tests/fixtures/jcamp/expected.json";
import { parseJcamp, tokenize } from "./jcamp";

const FOLDER = join(process.cwd(), "..", "..", "tests", "fixtures", "jcamp");
type Want = { title: string; x: number[]; y: number[]; kind: string } | { error: string };
const FILES = Object.entries(expected.files as Record<string, Want>);
const read = (name: string) => readFileSync(join(FOLDER, name), "utf8");

describe("JCAMP-DX spectra", () => {
  it("reads the compressed characters of JCAMP-DX 4.24", () => {
    expect(tokenize("100@A1%J2T").map((t) => `${t.kind}:${t.value}`))
      .toEqual(["abs:100", "abs:0", "abs:11", "dif:0", "dif:12", "dup:2"]);
  });

  it.each(FILES.filter(([, want]) => !("error" in want)))("reads the shared file %s as expected", (name, want) => {
    const s = parseJcamp(read(name));
    const w = want as { title: string; x: number[]; y: number[]; kind: string };
    expect([s.title, s.kind]).toEqual([w.title, w.kind]);
    s.x.forEach((v, i) => expect(v).toBeCloseTo(w.x[i]!, 9));
    s.y.forEach((v, i) => expect(v).toBeCloseTo(w.y[i]!, 9));
    expect([s.x.length, s.y.length]).toEqual([w.x.length, w.y.length]);
  });

  it.each(FILES.filter(([, want]) => "error" in want))("refuses the shared file %s with a plain message", (name, want) => {
    expect(() => parseJcamp(read(name))).toThrow((want as { error: string }).error);
  });
});
