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

  it("stops turning when the browser cancels the drag", () => {
    render(<StructureSlot molecule={WATER} label="Structure of water" />);
    const figure = screen.getByRole("img", { name: /Structure of water/ });
    figure.getBoundingClientRect = () => ({ left: 0, top: 0, width: 360, height: 360, right: 360, bottom: 360, x: 0, y: 0, toJSON: () => ({}) });
    const before = firstAtomX();
    fireEvent.pointerDown(figure, { clientX: 100, clientY: 100 });
    fireEvent.pointerCancel(figure);
    fireEvent.pointerMove(figure, { clientX: 190, clientY: 100 });
    expect(firstAtomX()).toBe(before);
  });
});

describe("atom numbers, highlights and atom clicks", () => {
  it("numbers each atom with its element and 1-based index", () => {
    render(<StructureSlot molecule={WATER} label="water" numbered />);
    expect(screen.getAllByText(/^(O1|H2|H3)$/).map((e) => e.textContent).sort()).toEqual(["H2", "H3", "O1"]);
  });

  it("marks the highlighted atoms and names them in the caption", () => {
    render(<StructureSlot molecule={WATER} label="water" highlight={new Set([1, 2])} />);
    expect(document.querySelectorAll(".atom.highlighted")).toHaveLength(2);
    expect(screen.getByText("Highlighted: H2, H3")).toBeTruthy();
  });

  it("reports the atom a researcher clicks", async () => {
    const clicked: number[] = [];
    render(<StructureSlot molecule={WATER} label="water" onAtomClick={(i) => clicked.push(i)} />);
    await userEvent.setup().click(screen.getByRole("button", { name: "Atom H3" }));
    expect(clicked).toEqual([2]);
  });

  it("reports an atom chosen with the Enter key", async () => {
    const clicked: number[] = [];
    render(<StructureSlot molecule={WATER} label="water" onAtomClick={(i) => clicked.push(i)} />);
    screen.getByRole("button", { name: "Atom O1" }).focus();
    await userEvent.setup().keyboard("{Enter}");
    expect(clicked).toEqual([0]);
  });
});
