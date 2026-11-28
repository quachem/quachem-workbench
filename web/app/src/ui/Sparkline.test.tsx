import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Sparkline } from "./Sparkline";

const points = (label: string) =>
  screen.getByRole("img", { name: label }).querySelector("polyline")!.getAttribute("points");

describe("the energy sparkline", () => {
  it("draws the lowest energy at the bottom and the highest at the top", () => {
    render(<Sparkline values={[-1.0, -1.2, -1.3]} label="Energy at each step" />);
    expect(points("Energy at each step")).toBe("0,0 60,16 120,24");
  });

  it("draws equal energies as a level line across the middle", () => {
    render(<Sparkline values={[-2.0, -2.0]} label="Flat" />);
    expect(points("Flat")).toBe("0,12 120,12");
  });

  it("draws nothing for no energies", () => {
    const { container } = render(<Sparkline values={[]} label="None" />);
    expect(container.innerHTML).toBe("");
  });
});
