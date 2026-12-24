import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import methods from "../api/mock/methods.json";
import { MockWorkbench } from "../api/mock/mockApi";
import type { MethodsOut } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { BasisPicker, formulaElements, xyzElements } from "./BasisPicker";
import { choose, optionNames } from "../test/select";
import type { DraftMolecule } from "./draft";

const LIST = methods as unknown as MethodsOut;
const B3LYP = LIST.methods.find((m) => m.name === "b3lyp-d3bj")!;
const iodomethane: DraftMolecule = { name: "iodomethane", kind: "xyz", charge: "", text: "2\nCH3I\nC 0 0 0\nI 0 0 2.1\n" };

function Harness({ molecules = [], onProblem }: { molecules?: DraftMolecule[]; onProblem?: (m: string | null) => void }) {
  const [basis, setBasis] = useState<string | null>(null);
  return <>
    <BasisPicker value={basis} method={B3LYP} curated={LIST.bases} molecules={molecules} onChange={setBasis} onProblem={onProblem} />
    <span data-testid="basis">{basis ?? "none"}</span>
  </>;
}

function setup(props: Parameters<typeof Harness>[0] = {}) {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}><Harness {...props} /></QueryClientProvider></ApiProvider>);
}

describe("the basis set picker", () => {
  it("offers the method's default first, marked provisional, then the other curated sets and an Other option", async () => {
    setup();
    const labels = await optionNames(userEvent.setup(), await screen.findByLabelText("Basis set"));
    expect(labels).toEqual(["def2-TZVP (default, provisional)", "def2-mTZVPP", "def2-QZVP", "def2-SVP", "def2-TZVPP", "vDZP", "Other basis set..."]);
  });

  it("finds a basis set outside the curated list by a loose name and chooses it", async () => {
    setup();
    const user = userEvent.setup();
    await choose(user, await screen.findByLabelText("Basis set"), "Other basis set...");
    await user.type(screen.getByLabelText("Search basis sets"), "CC PVDZ");
    const first = (await screen.findAllByRole("button", { name: /cc-pVDZ/i }))[0]!;
    await user.click(first);
    expect(screen.getByTestId("basis").textContent).toBe("cc-pvdz");
  });

  it("names the element a basis set lacks and reports a problem, so that Submit is blocked", async () => {
    const problems: (string | null)[] = [];
    setup({ molecules: [iodomethane], onProblem: (m) => problems.push(m) });
    const user = userEvent.setup();
    await choose(user, await screen.findByLabelText("Basis set"), "Other basis set...");
    await user.type(screen.getByLabelText("Search basis sets"), "6-31g");
    expect(screen.queryByRole("alert")).toBeNull(); // still within the typing pause
    expect((await screen.findByRole("alert")).textContent).toMatch(/^6-31G does not cover I;/);
    await waitFor(() => expect(problems.at(-1)).toMatch(/^Basis set: 6-31G does not cover I;/));
  });

  it("confirms a basis set that covers every element of the molecules", async () => {
    setup({ molecules: [iodomethane] });
    expect((await screen.findByRole("status")).textContent).toBe("def2-TZVP covers C, I.");
  });

  it("reads the elements of an XYZ text and of a formula", () => {
    expect(xyzElements(iodomethane.text)).toEqual(["C", "I"]);
    expect(formulaElements("C2H6OCl2")).toEqual(["C", "H", "O", "Cl"]);
  });
});
