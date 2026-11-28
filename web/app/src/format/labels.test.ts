import { describe, expect, it } from "vitest";
import { HOLD_LABEL, notMinimumCause, notMinimumLabel } from "./labels";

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
