import { describe, expect, it } from "vitest";
import { frequenciesJcamp, STUB_EXPORT_LINE } from "./export";
import { parseJcamp } from "./jcamp";
import { scaleModes } from "./spectrum";

const MODES = scaleModes([-120.5, 1638.14, 3869.5], [0, 77.262, 4.162], 0.97);

describe("the JCAMP-DX export of predicted frequencies", () => {
  it("writes a peak table of the scaled wavenumbers and intensities, without imaginary modes", () => {
    expect(frequenciesJcamp("water", MODES, 0.97)).toBe([
      "##TITLE=water", "##JCAMP-DX=4.24", "##DATA TYPE=INFRARED SPECTRUM",
      "##ORIGIN=Quachem Workbench (predicted harmonic frequencies)", "##OWNER=",
      "$$ Gas-phase values; harmonic frequencies; intensities are computed IR intensities in km/mol",
      "$$ Scale factor 0.97 (chosen by the researcher)",
      "##XUNITS=1/CM", "##YUNITS=INTENSITY (KM/MOL)", "##XFACTOR=1", "##YFACTOR=1", "##NPOINTS=2", "##PEAK TABLE=(XY..XY)",
      "1588.9958, 77.262", "3753.415, 4.162", "##END=", ""].join("\n"));
  });

  it("reads back with the workbench's own JCAMP-DX reader", () => {
    const s = parseJcamp(frequenciesJcamp("water", MODES, 0.97), "wavenumber");
    expect(s.x).toEqual([1588.9958, 3753.415]);
    expect(s.y).toEqual([77.262, 4.162]);
    expect(s.kind).toBe("absorbance"); // intensities in km/mol run up, like absorbance
  });

  it("declares its units, and the reader honours them rather than defaulting", () => {
    const text = frequenciesJcamp("water", MODES, 1);
    expect(text).toContain("##XUNITS=1/CM");
    expect(text).toContain("##YUNITS=INTENSITY (KM/MOL)");
    expect(parseJcamp(text.replace("INTENSITY (KM/MOL)", "TRANSMITTANCE"), "wavenumber").kind).toBe("transmittance");
    expect(() => parseJcamp(text.replace("INTENSITY (KM/MOL)", "REFLECTANCE"), "wavenumber"))
      .toThrow("the y axis is in REFLECTANCE, which the comparison cannot read");
    expect(parseJcamp(text.replace(/##YUNITS=.*\n/, ""), "wavenumber").kind).toBe("absorbance");
  });

  it("states that a stand-in result is stand-in data in the title, in a comment and in a data line", () => {
    const text = frequenciesJcamp("water", MODES, 1, true);
    const lines = text.split("\n");
    expect(lines[0]).toBe("##TITLE=STAND-IN DATA - water");
    expect(lines).toContain(`$$ ${STUB_EXPORT_LINE}`);
    expect(lines).toContain(`##LONG DATE=${STUB_EXPORT_LINE}`);
    expect(text).toContain("$$ Scale factor 1 (unscaled)");
    expect(parseJcamp(text, "wavenumber").title).toBe("STAND-IN DATA - water");
  });

  it("keeps a job name with line breaks on one line", () => {
    expect(frequenciesJcamp("a\r\nb", MODES, 1).split("\n")[0]).toBe("##TITLE=a b");
  });
});
