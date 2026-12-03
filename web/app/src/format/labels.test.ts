import { describe, expect, it } from "vitest";
import { HOLD_LABEL, jobCalculation, notMinimumCause, notMinimumLabel, plainSetting, provisionalLine } from "./labels";

describe("the words for holds", () => {
  it("calls a rejected job's hold Rejected", () => {
    expect(HOLD_LABEL.rejected).toBe("Rejected");
  });
});

describe("the reason a structure is not a minimum", () => {
  it.each([
    [{ imaginary: [-844.91], gradientAbove: false }, "1 imaginary frequency (845i cm⁻¹)"],
    [{ imaginary: [-844.91, -120.2], gradientAbove: false }, "2 imaginary frequencies (845i and 120i cm⁻¹)"],
    [{ imaginary: [-844.91, -120.2, -50.5], gradientAbove: false }, "3 imaginary frequencies (845i, 120i and 51i cm⁻¹)"],
    [{ imaginary: [], gradientAbove: true }, "the residual gradient is above the optimiser's thresholds"],
    [{ imaginary: [-844.91], gradientAbove: true },
      "1 imaginary frequency (845i cm⁻¹) and the residual gradient is above the optimiser's thresholds"],
  ])("names the cause of %j as %s", (input, text) => {
    expect(notMinimumCause(input)).toBe(text);
  });

  it("counts imaginary frequencies in the short label and stays plain without them", () => {
    expect([notMinimumLabel(1), notMinimumLabel(2), notMinimumLabel(0)])
      .toEqual(["NOT A MINIMUM: 1 imaginary frequency", "NOT A MINIMUM: 2 imaginary frequencies", "NOT A MINIMUM"]);
  });
});

describe("what a job calculates", () => {
  const ground = { task: "opt-freq" as const, method_display: "r2SCAN-3c" };
  it("names the ground-state task and method for a job without a UV-Vis step", () => {
    expect(jobCalculation({ ...ground, uv_vis_display: null })).toBe("Optimisation then frequencies, r2SCAN-3c");
  });
  it("adds the UV-Vis step after the ground state", () => {
    expect(jobCalculation({ ...ground, uv_vis_display: "UV-Vis, 10 singlet states, CAM-B3LYP/def2-TZVP" })).toBe(
      "Optimisation then frequencies, r2SCAN-3c; then UV-Vis, 10 singlet states, CAM-B3LYP/def2-TZVP");
  });
});

describe("the readable name of a setting", () => {
  const labels = { grid_level: "integration grid", scf_conv_tol: "SCF convergence threshold", basis: "basis set" };
  it.each([
    ["grid_level", "integration grid"],
    ["scf_conv_tol", "SCF convergence threshold"],
    ["uv_vis.approximation", "UV-Vis approximation"],
    ["uv_vis.pcm_lebedev_order", "UV-Vis PCM Lebedev order"],
    ["uv_vis.states", "UV-Vis number of states"],
    ["uv_vis.fwhm_ev", "UV-Vis band width (FWHM)"],
    ["uv_vis.grid_level", "UV-Vis integration grid"],
    ["uv_vis.new_setting_nm", "UV-Vis new setting"],
    ["pcm_surface_points", "PCM surface points"],
    ["temperature_k", "temperature"],
  ])("names %s as %s", (key, name) => {
    expect(plainSetting(key, labels)).toBe(name);
  });

  it("takes the service's name before its own", () => {
    expect(plainSetting("uv_vis.spin", { "uv_vis.spin": "spin of the excited states" })).toBe("spin of the excited states");
  });

  it("writes the job page's line with readable names", () => {
    expect(provisionalLine(["grid_level", "uv_vis.approximation"], labels))
      .toBe("Provisional defaults, pending a chemist's review: integration grid, UV-Vis approximation.");
  });
});
