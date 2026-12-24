import { describe, expect, it } from "vitest";
import { parsePeakFile, parseShiftList } from "./nmrPeaks";

describe("measured NMR shifts", () => {
  it("reads values, atom numbers, ranges and labels from a typed list", () => {
    expect(parseShiftList("2.09 5,6,7 CH3\n7.26 (d, J = 8.1 Hz, 2H)\n206.5 C2\n1.2 8-10").shifts).toEqual([
      { valuePpm: 2.09, atoms: [4, 5, 6], label: "CH3" },
      { valuePpm: 7.26, atoms: [], label: "(d, J = 8.1 Hz, 2H)" },
      { valuePpm: 206.5, atoms: [1], label: "" },
      { valuePpm: 1.2, atoms: [7, 8, 9], label: "" }]);
  });
  it("names the line of a value that is not a shift", () => {
    expect(parseShiftList("7.26\nabc").problems).toEqual(["Line 2: “abc” is not a shift in ppm."]);
  });
  it("reads a TopSpin peak list in ppm", () => {
    const xml = '<PeakList><PeakList1D><Peak1D F1="7.2600" intensity="100" type="0"/><Peak1D F1="2.0900" intensity="300" type="0"/></PeakList1D></PeakList>';
    expect(parsePeakFile("peaklist.xml", xml, "H").shifts.map((s) => s.valuePpm)).toEqual([7.26, 2.09]);
  });
  it("converts a JCAMP-DX peak table in hertz with the observe frequency", () => {
    const text = "##TITLE=x\n##.OBSERVE NUCLEUS=^1H\n##.OBSERVE FREQUENCY=400.0\n##XUNITS=HZ\n##YUNITS=ARBITRARY UNITS\n##PEAK TABLE=(XY..XY)\n2904,1 836,3\n##END=";
    expect(parsePeakFile("x.jdx", text, "H").shifts.map((s) => s.valuePpm)).toEqual([7.26, 2.09]);
  });
  it("refuses a 13C file in the 1H list", () => {
    const text = "##.OBSERVE NUCLEUS=^13C\n##XUNITS=PPM\n##PEAK TABLE=(XY..XY)\n206.5,1\n##END=";
    expect(parsePeakFile("x.jdx", text, "H").problems).toEqual(["This file holds 13C peaks; choose the 13C list."]);
  });
  it("reads the ppm column of a CSV with a header", () => {
    expect(parsePeakFile("p.csv", "No,ppm,Intensity\n1,7.26,100\n2,2.09,300", "H").shifts.map((s) => s.valuePpm)).toEqual([7.26, 2.09]);
  });
});
