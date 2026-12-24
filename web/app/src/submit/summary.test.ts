import { describe, expect, it } from "vitest";
import methods from "../api/mock/methods.json";
import type { MethodsOut, TargetOut } from "../api/types";
import type { Draft } from "./draft";
import { NO_NMR, NO_UV_VIS } from "./jobInput";
import { defaultRealTarget, provisionalTotal, summaryLines } from "./summary";

const LIST = methods as unknown as MethodsOut;
const TARGETS = [{ name: "stub", config: { kind: "stub" } }, { name: "local", config: { kind: "local-docker" } }] as TargetOut[];
const water = { name: "water", kind: "smiles", text: "O", charge: "" } as const;
const BASE: Draft = { project: "prj-thesis", molecules: [water], task: "opt-freq", method: null, basis: null, uvVis: NO_UV_VIS,
  target: "local", device: "auto", startAt: null, priority: "0", after: [], setName: "" };

describe("the summary lines of the New job form", () => {
  it("names one molecule, the task with the default method, and the target and device", () => {
    expect(summaryLines(BASE, LIST, TARGETS)).toEqual([
      "water",
      "Optimisation then frequencies, r2SCAN-3c",
      "Runs on local, on the GPU when it can run the method, otherwise the CPU",
    ]);
  });

  it("counts the molecules of a job set and gives the set's name", () => {
    const three = { ...BASE, molecules: [water, water, water] };
    expect(summaryLines(three, LIST, TARGETS)[0]).toBe("3 molecules, as a job set");
    expect(summaryLines({ ...three, setName: "C2H4O isomers" }, LIST, TARGETS)[0]).toBe("3 molecules, as the job set C2H4O isomers");
  });

  it("says when the form holds no molecule yet, or one without a name", () => {
    expect(summaryLines({ ...BASE, molecules: [{ ...water, name: "", text: "" }] }, LIST, TARGETS)[0]).toBe("No molecule yet");
    expect(summaryLines({ ...BASE, molecules: [{ ...water, name: "" }] }, LIST, TARGETS)[0]).toBe("1 molecule, not yet named");
  });

  it("adds a chosen basis set to a method that does not fix its own", () => {
    expect(summaryLines({ ...BASE, task: "single-point", method: "b3lyp-d3bj", basis: "def2-svp" }, LIST, TARGETS)[1])
      .toBe("Single point, B3LYP-D3(BJ)/def2-SVP");
  });

  it("describes the UV-Vis step at its defaults and with the researcher's choices", () => {
    const uv = { ...NO_UV_VIS, enabled: true };
    expect(summaryLines({ ...BASE, uvVis: uv }, LIST, TARGETS)[2]).toBe("then UV-Vis: CAM-B3LYP, 10 singlet states, in the gas phase");
    expect(summaryLines({ ...BASE, uvVis: { ...uv, spin: "both", states: 20, minWavelengthNm: 250, solvent: "diethylamine" } }, LIST, TARGETS)[2])
      .toBe("then UV-Vis: CAM-B3LYP, 20 singlet and triplet states, down to 250 nm, in diethylamine");
  });

  it("describes the NMR step, with and without the conformer search", () => {
    const nmr = { ...NO_NMR, enabled: true };
    expect(summaryLines({ ...BASE, nmr }, LIST, TARGETS)[2]).toBe("then NMR shifts: B3LYP/pcSseg-2, at this structure");
    expect(summaryLines({ ...BASE, nmr: { ...nmr, method: "pbe0", conformerSearch: true } }, LIST, TARGETS)[2])
      .toBe("then NMR shifts: PBE0/pcSseg-2, averaged over the conformers of each molecule");
  });

  it("leaves out a UV-Vis or NMR step that the chosen task does not run", () => {
    const d = { ...BASE, task: "ts" as const, uvVis: { ...NO_UV_VIS, enabled: true }, nmr: { ...NO_NMR, enabled: true } };
    expect(summaryLines(d, LIST, TARGETS)).toEqual(["water", "Transition state, r2SCAN-3c",
      "Runs on local, on the GPU when it can run the method, otherwise the CPU"]);
    expect(provisionalTotal(d, LIST)).toBe(provisionalTotal({ ...BASE, task: "ts" }, LIST));
  });

  it("marks a stand-in target and names a fixed device", () => {
    expect(summaryLines({ ...BASE, target: "stub", device: "cpu" }, LIST, TARGETS)[2])
      .toBe("Runs on stub (stand-in values, no calculation), on the CPU");
  });

  it("names the default method plainly before the method list has arrived", () => {
    expect(summaryLines(BASE, undefined, undefined)).toEqual(["water", "Optimisation then frequencies, the default method",
      "Runs on local, on the GPU when it can run the method, otherwise the CPU"]);
  });
});

describe("the count of provisional defaults in the summary", () => {
  it("counts the calculation's defaults, and the UV-Vis step's only when it is on", () => {
    expect(provisionalTotal(BASE, LIST)).toBe(11);
    expect(provisionalTotal({ ...BASE, uvVis: { ...NO_UV_VIS, enabled: true } }, LIST)).toBe(17);
  });

  it("counts the NMR step's defaults when it is on, and not its method once chosen", () => {
    const every = provisionalTotal({ ...BASE, nmr: { ...NO_NMR, enabled: true } }, LIST);
    expect(every - provisionalTotal(BASE, LIST)).toBe(Object.values(LIST.nmr_defaults).filter((d) => d.provisional).length);
    expect(provisionalTotal({ ...BASE, nmr: { ...NO_NMR, enabled: true, method: "pbe0" } }, LIST)).toBe(every - 1);
  });
});

describe("the default target of a job the stub engine cannot run", () => {
  const cluster = { name: "a-cluster", config: { kind: "slurm", engine: "stub" } } as unknown as TargetOut;
  const lab = { name: "lab", config: { kind: "ssh", engine: "real" } } as unknown as TargetOut;
  it("passes over every target that runs the stub engine", () => {
    expect(defaultRealTarget([TARGETS[0]!, cluster, lab])).toBe("lab");
  });
  it("prefers this computer to a target listed before it", () => {
    expect(defaultRealTarget([lab, ...TARGETS])).toBe("local");
  });
});
