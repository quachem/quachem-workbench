import { describe, expect, it } from "vitest";
import { parseJcamp, tokenize } from "./jcamp";

describe("JCAMP-DX spectra", () => {
  it("reads the compressed characters of JCAMP-DX 4.24", () => {
    expect(tokenize("100@A1%J2T").map((t) => `${t.kind}:${t.value}`))
      .toEqual(["abs:100", "abs:0", "abs:11", "dif:0", "dif:12", "dup:2"]);
  });

  it("reads an uncompressed (AFFN) table with its factors and transmittance units", () => {
    const s = parseJcamp(["##TITLE=test", "##JCAMP-DX=4.24", "##XUNITS=1/CM", "##YUNITS=TRANSMITTANCE",
      "##XFACTOR=1", "##YFACTOR=0.5", "##FIRSTX=4000", "##LASTX=3997", "##NPOINTS=4",
      "##XYDATA=(X++(Y..Y))", "4000 190 188", "3998 186 184", "##END="].join("\n"));
    expect(s).toEqual({ title: "test", x: [4000, 3999, 3998, 3997], y: [95, 94, 93, 92], kind: "transmittance" });
  });

  it("reads a DIF/DUP compressed table and drops each line's repeated check value", () => {
    // Values 10, 11, 12, 12, 12, 13 written as SQZ starts, DIF steps and a DUP count, over three
    // lines; the second and third lines start with the previous line's last value as a check.
    const s = parseJcamp(["##TITLE=difdup", "##XUNITS=1/CM", "##YUNITS=ABSORBANCE", "##FIRSTX=1000",
      "##LASTX=1005", "##NPOINTS=6", "##XYDATA=(X++(Y..Y))", "1000A0JJ", "1002A2%T", "1004A2J", "##END="].join("\n"));
    expect(s.y).toEqual([10, 11, 12, 12, 12, 13]);
    expect(s.kind).toBe("absorbance");
  });

  it("reads a peak table as x,y pairs", () => {
    expect(parseJcamp("##TITLE=p\n##XUNITS=1/CM\n##PEAK TABLE=(XY..XY)\n1715,0.9 2970,0.3\n##END=").x)
      .toEqual([1715, 2970]);
  });

  it("refuses a spectrum whose x axis is not in wavenumbers", () => {
    expect(() => parseJcamp("##XUNITS=MICROMETERS\n##PEAK TABLE=(XY..XY)\n5.8,1\n##END="))
      .toThrow("the x axis is in MICROMETERS, and the comparison needs wavenumbers in 1/cm");
  });
});
