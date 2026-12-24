import { describe, expect, it } from "vitest";
import methods from "../api/mock/methods.json";
import { MockWorkbench } from "../api/mock/mockApi";
import { crc32 } from "../api/mock/zip";
import type { MethodsOut } from "../api/types";
import { deviceCaveat } from "./MethodPicker";
import { formatOf } from "./MoleculeSources";
import { isSketchMessage, molfileAtoms } from "./SketchDialog";

const LIST = methods as MethodsOut;
const method = (name: string) => LIST.methods.find((m) => m.name === name)!;
const clock = { now: () => Date.parse("2026-11-24T09:00:00Z") };

describe("molecule sources", () => {
  it("reads XYZ, MOL, SDF and PDB files and nothing else", () => {
    expect(["w.xyz", "a.MOL", "b.sdf", "c.sd", "d.pdb", "e.cif"].map(formatOf))
      .toEqual(["xyz", "mol", "sdf", "sdf", "pdb", null]);
  });

  it("counts the atoms on a MOL block's counts line, so an empty drawing is refused", () => {
    const empty = "\n  -INDIGO-\n\n  0  0  0  0  0  0  0  0  0  0999 V2000\nM  END\n";
    const three = "\n  -INDIGO-\n\n  3  2  0  0  0  0  0  0  0  0999 V2000\n";
    expect([molfileAtoms(empty), molfileAtoms(three)]).toEqual([0, 3]);
  });

  it("hears only the sketcher's three messages", () => {
    expect(isSketchMessage({ type: "qcw:molfile", molfile: "x" })).toBe(true);
    expect(isSketchMessage({ type: "qcw:molfile", molfile: 3 })).toBe(false);
    expect(isSketchMessage({ type: "other" })).toBe(false);
  });
});

describe("the method list", () => {
  it("warns that a CPU optimisation with ωB97X-V needs the GPU", () => {
    expect(deviceCaveat(method("wb97x-v"), "opt", "cpu")).toMatch(/^ωB97X-V has no CPU gradients/);
    expect(deviceCaveat(method("wb97x-v"), "single-point", "cpu")).toBeNull();
  });

  it("warns that a method not enabled on the GPU runs on the CPU only", () => {
    const cpuOnly = { ...method("b3lyp-d3bj"), display: "CPU-only B3LYP", gpu_enabled: false };
    expect(deviceCaveat(cpuOnly, "opt-freq", "gpu")).toBe(
      "CPU-only B3LYP runs on the CPU only for now, so the service refuses a GPU request for it.");
  });

  it("has no device caveat for r2SCAN-3c on the GPU", () => {
    expect(deviceCaveat(method("r2scan-3c"), "opt-freq", "gpu")).toBeNull();
  });
});

describe("the mock's name lookup and archive", () => {
  it("sends no name anywhere while lookup is off, and says so", async () => {
    const api = new MockWorkbench({ clock });
    await api.patchSettings({ name_lookup: false });
    await expect(api.lookupName("acetaldehyde")).rejects.toMatchObject({ status: 409 });
  });

  it("writes ZIP entries with the standard CRC-32", () => {
    expect(crc32(new TextEncoder().encode("123456789"))).toBe(0xcbf43926);
  });
});
