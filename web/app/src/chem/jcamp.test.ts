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
    const s = parseJcamp(read(name), "wavenumber");
    const w = want as { title: string; x: number[]; y: number[]; kind: string };
    expect([s.title, s.kind]).toEqual([w.title, w.kind]);
    s.x.forEach((v, i) => expect(v).toBeCloseTo(w.x[i]!, 9));
    s.y.forEach((v, i) => expect(v).toBeCloseTo(w.y[i]!, 9));
    expect([s.x.length, s.y.length]).toEqual([w.x.length, w.y.length]);
  });

  it.each(FILES.filter(([, want]) => "error" in want))("refuses the shared file %s with a plain message", (name, want) => {
    expect(() => parseJcamp(read(name), "wavenumber")).toThrow((want as { error: string }).error);
  });
});

describe("UV-Vis JCAMP-DX spectra in nanometres", () => {
  it("reads a UV-Vis spectrum in nanometres with log epsilon as molar absorptivity", () => {
    const s = parseJcamp("##TITLE=uv\n##XUNITS=NANOMETERS\n##YUNITS=LOGARITHM EPSILON\n##PEAK TABLE=(XY..XY)\n254,4.0 280,3.0\n##END=", "wavelength");
    expect(s).toEqual({ title: "uv", x: [254, 280], y: [10000, 1000], kind: "epsilon" });
  });

  it("reads micrometres as nanometres and wavenumbers as wavelengths", () => {
    const um = parseJcamp("##XUNITS=MICROMETERS\n##YUNITS=ABSORBANCE\n##PEAK TABLE=(XY..XY)\n0.25,0.5\n##END=", "wavelength");
    expect([um.x, um.y, um.kind]).toEqual([[250], [0.5], "absorbance"]);
    const cm = parseJcamp("##XUNITS=1/CM\n##YUNITS=L/(MOL*CM)\n##PEAK TABLE=(XY..XY)\n40000,100\n##END=", "wavelength");
    expect([cm.x[0], cm.y, cm.kind]).toEqual([250, [100], "epsilon"]);
  });

  it("reads the NIST Chemistry WebBook spelling LOG(EPSILON)", () => {
    const s = parseJcamp("##XUNITS=NANOMETERS\n##YUNITS=LOG(EPSILON)\n##PEAK TABLE=(XY..XY)\n254,2\n##END=", "wavelength");
    expect([s.y, s.kind]).toEqual([[100], "epsilon"]);
  });

  it("still refuses a spectrum in nanometres where the IR comparison needs wavenumbers", () => {
    expect(() => parseJcamp("##XUNITS=NANOMETERS\n##PEAK TABLE=(XY..XY)\n254,1\n##END=", "wavenumber"))
      .toThrow("the x axis is in NANOMETERS, and the comparison needs wavenumbers in 1/cm");
  });

  it("reads a wavenumber UV-Vis file in ascending nanometres with each y value kept beside its x", () => {
    const s = parseJcamp("##XUNITS=1/CM\n##YUNITS=ABSORBANCE\n##PEAK TABLE=(XY..XY)\n20000,7 25000,4 50000,9\n##END=", "wavelength");
    expect(s).toEqual({ title: "", x: [200, 400, 500], y: [9, 4, 7], kind: "absorbance" });
  });

  it("reads LOGARITHM ABSORBANCE as absorbance, not as log epsilon", () => {
    const s = parseJcamp("##XUNITS=NANOMETERS\n##YUNITS=LOGARITHM ABSORBANCE\n##PEAK TABLE=(XY..XY)\n254,0.5\n##END=", "wavelength");
    expect(s).toEqual({ title: "", x: [254], y: [0.5], kind: "absorbance" });
  });

  // This file is UV-Vis, so it is read here and is left out of expected.json, which lists IR spectra.
  it("reads the service's own UV-Vis export (tests/fixtures/jcamp/uvvis-service-export.jdx)", () => {
    // Written by uvvis_jcamp for sticks (5.0 eV, f 0.1) and (4.1 eV, f 0.02), 0.3 eV width, no shift.
    const s = parseJcamp(read("uvvis-service-export.jdx"), "wavelength");
    expect([s.title, s.kind, s.x.length]).toEqual(["stand-in", "epsilon", 611]);
    expect([s.x[0], s.x[57], s.x[58], s.x[610]]).toEqual([190, 247, 248, 800]);
    expect([s.y[0], s.y[1], s.y[57], s.y[58]]).toEqual([6.59442e-28, 1.57813e-26, 8883.59, 8989.27]);
  });
});
