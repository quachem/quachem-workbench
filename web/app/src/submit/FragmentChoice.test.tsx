import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { FragmentChoice } from "./FragmentChoice";

const two = [{ formula: "H2O", smiles: "O", xyz: "3\n\n", molecule: {} as never },
  { formula: "CH4", smiles: "C", xyz: "5\n\n", molecule: {} as never }];

describe("the choice for a structure of several molecules", () => {
  it("names each molecule it found", () => {
    render(<FragmentChoice fragments={two} canKeepTogether onSeparate={() => {}} onTogether={() => {}} onBack={() => {}} />);
    expect(screen.getByRole("dialog").textContent).toContain("The structure holds 2 separate molecules: H2O and CH4.");
  });

  it("adds each molecule as its own row when the researcher chooses that", async () => {
    const onSeparate = vi.fn();
    render(<FragmentChoice fragments={two} canKeepTogether onSeparate={onSeparate} onTogether={() => {}} onBack={() => {}} />);
    await userEvent.setup().click(screen.getByRole("button", { name: "Add each as its own molecule" }));
    expect(onSeparate).toHaveBeenCalledTimes(1);
  });
});
