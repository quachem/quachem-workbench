// How the researcher turns the structure view: by dragging across it or with the keys, and back to
// the first view with the Home key or Reset view.
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { Molecule } from "../api/types";
import { dragAngle, StructureSlot } from "./StructureSlot";

const WATER = { name: "water", elements: ["O", "H", "H"], charge: 0, multiplicity: 1,
  coordinates_angstrom: [[0, 0, 0.1173], [0, 0.7572, -0.4692], [0, -0.7572, -0.4692]] } as unknown as Molecule;

describe("turning the structure by dragging", () => {
  it("turns one full turn for a drag across the whole viewer", () => {
    expect(dragAngle(360, 360)).toBeCloseTo(2 * Math.PI, 12);
  });

  it("turns a quarter turn for a drag across a quarter of the viewer", () => {
    expect(dragAngle(90, 360)).toBeCloseTo(Math.PI / 2, 12);
  });

  it("does not turn when the viewer has no size yet", () => {
    expect(dragAngle(90, 0)).toBe(0);
  });
});

describe("the first view", () => {
  const firstAtomX = () => document.querySelector("circle")!.getAttribute("cx");

  it("returns to the first view with Reset view", async () => {
    render(<StructureSlot molecule={WATER} label="Structure of water" />);
    const before = firstAtomX();
    const figure = screen.getByRole("img", { name: /Structure of water/ });
    fireEvent.keyDown(figure, { key: "ArrowLeft" });
    fireEvent.keyDown(figure, { key: "ArrowLeft" });
    const turned = firstAtomX();
    await userEvent.setup().click(screen.getByRole("button", { name: "Reset view" }));
    expect([turned !== before, firstAtomX()]).toEqual([true, before]);
  });

  it("returns to the first view with the Home key", () => {
    render(<StructureSlot molecule={WATER} label="Structure of water" />);
    const before = firstAtomX();
    const figure = screen.getByRole("img", { name: /Structure of water/ });
    fireEvent.keyDown(figure, { key: "ArrowUp", shiftKey: true });
    fireEvent.keyDown(figure, { key: "Home" });
    expect(firstAtomX()).toBe(before);
  });
});
