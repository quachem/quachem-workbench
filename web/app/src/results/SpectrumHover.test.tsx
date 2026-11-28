// The IR chart's crosshair: what it reads at the cursor, and how the keyboard moves it.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { nearestAt, type MeasuredPeak, type Mode } from "../chem/spectrum";
import { ANNOUNCE_PAUSE_MS, hoverLines, SpectrumHover } from "./SpectrumHover";

const modes: Mode[] = [{ number: 5, harmonic: 1773.6, scaled: 1718.2, intensity: 210.4, imaginary: false }];
const peaks: MeasuredPeak[] = [{ wavenumber: 1715, label: "C=O" }];
const curve = { x: [1714, 1716], y: [180, 184] };

describe("the value under the IR chart's cursor", () => {
  it("names the predicted mode and the measured peak near the cursor", () => {
    expect(nearestAt(1715, modes, peaks, curve)).toEqual({ wavenumber: 1715, intensity: 182, mode: modes[0], peak: peaks[0] });
  });

  it("names no mode further away than the tolerance", () => {
    expect(nearestAt(1650, modes, [], curve).mode).toBeNull();
  });

  it("names the stronger of two modes within the tolerance", () => {
    const two: Mode[] = [{ number: 4, harmonic: 1760, scaled: 1712, intensity: 20, imaginary: false }, modes[0]!];
    expect(nearestAt(1715, two, [], curve).mode?.number).toBe(5);
  });

  it("never names an imaginary mode", () => {
    const imaginary: Mode[] = [{ number: 1, harmonic: -1715, scaled: -1715, intensity: 300, imaginary: true }];
    expect(nearestAt(-1715, imaginary, [], curve).mode).toBeNull();
  });

  it("reads the tooltip as the wavenumber and intensity, then the mode, then the measured peak", () => {
    expect(hoverLines(nearestAt(1715, modes, [{ wavenumber: 1715, label: "C=O", intensity: "s" }], curve))).toEqual([
      "1715 cm⁻¹, 182 km/mol", "Mode 5: 1718.2 cm⁻¹, 210.4 km/mol", "Measured: 1715 cm⁻¹ (s), C=O"]);
  });
});

describe("the crosshair from the keyboard", () => {
  function setup() {
    render(<SpectrumHover from={400} to={4000} modes={modes} peaks={peaks} curve={curve} plot={{ left: 48, right: 748, width: 760, height: 300, top: 12, bottom: 264 }}>
      <svg />
    </SpectrumHover>);
    return screen.getByRole("group", { name: /IR spectrum/ });
  }
  /** The tooltip's lines, joined as the live region joins them. */
  const said = () => [...document.querySelectorAll(".spectrum-tooltip div")].map((d) => d.textContent).join(". ");

  it("starts at the strongest band when the chart takes focus", () => {
    fireEvent.focus(setup());
    expect(said()).toMatch(/^1718 cm⁻¹/);
  });

  it("moves 2 cm⁻¹ to lower wavenumbers with the Right arrow key and 20 with Shift", () => {
    const chart = setup();
    fireEvent.focus(chart);
    fireEvent.keyDown(chart, { key: "ArrowRight" });
    expect(said()).toMatch(/^1716 cm⁻¹/);
    fireEvent.keyDown(chart, { key: "ArrowRight", shiftKey: true });
    expect(said()).toMatch(/^1696 cm⁻¹/);
  });

  it("keeps the crosshair of a keyboard user when the pointer leaves the chart, and removes it when the chart loses focus", () => {
    const chart = setup();
    act(() => chart.focus());
    fireEvent.pointerLeave(chart);
    const kept = said();
    act(() => chart.blur());
    expect([document.activeElement === document.body, kept, said()])
      .toEqual([true, "1718 cm⁻¹, 184 km/mol. Mode 5: 1718.2 cm⁻¹, 210.4 km/mol. Measured: 1715 cm⁻¹, C=O", ""]);
  });

  it("jumps to the ends of the axis with the Home and End keys", () => {
    const chart = setup();
    fireEvent.focus(chart);
    fireEvent.keyDown(chart, { key: "Home" });
    expect(said()).toMatch(/^4000 cm⁻¹/);
    fireEvent.keyDown(chart, { key: "End" });
    expect(said()).toMatch(/^400 cm⁻¹/);
  });

  it("speaks the reading in the live region only once the crosshair rests", () => {
    vi.useFakeTimers();
    try {
      const chart = setup();
      fireEvent.focus(chart);
      fireEvent.keyDown(chart, { key: "ArrowRight" });
      const early = screen.getByRole("status").textContent;
      act(() => { vi.advanceTimersByTime(ANNOUNCE_PAUSE_MS); });
      expect([early, screen.getByRole("status").textContent]).toEqual(["", "1716 cm⁻¹, 184 km/mol. Mode 5: 1718.2 cm⁻¹, 210.4 km/mol. Measured: 1715 cm⁻¹, C=O"]);
    } finally {
      vi.useRealTimers();
    }
  });

  it("keeps the crosshair where a pointer press puts it, instead of jumping to the strongest band", () => {
    const chart = setup();
    chart.getBoundingClientRect = () => ({ left: 0, top: 0, width: 760, height: 300, right: 760, bottom: 300, x: 0, y: 0, toJSON: () => ({}) });
    fireEvent.pointerDown(chart, { clientX: 398 }); // halfway along the axis: 2200 cm-1
    fireEvent.focus(chart);
    expect(said()).toMatch(/^2200 cm⁻¹/);
  });
});
