import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { emptyMolecule, type DraftMolecule } from "./draft";
import { listText, MoleculeList, moleculesFromRows, parseMoleculeList } from "./MoleculeList";

describe("the list of molecules", () => {
  it("reads a name and a SMILES string from each line", () => {
    expect(parseMoleculeList("acetaldehyde, CC=O\nvinyl alcohol\tC=CO\n\noxirane, C1CO1").rows).toEqual([
      { name: "acetaldehyde", smiles: "CC=O", line: 1 }, { name: "vinyl alcohol", smiles: "C=CO", line: 2 }, { name: "oxirane", smiles: "C1CO1", line: 4 }]);
  });

  it("keeps a bare SMILES string without a name, for the formula to name it", () => {
    expect(parseMoleculeList("CCO").rows).toEqual([{ name: "", smiles: "CCO", line: 1 }]);
  });

  it("splits a line at its last comma, so the name may hold commas", () => {
    expect(parseMoleculeList("2,3-dimethylbutane, CCC(C)C(C)C\n1,2,3-propanetriol,OCC(O)CO").rows).toEqual([
      { name: "2,3-dimethylbutane", smiles: "CCC(C)C(C)C", line: 1 }, { name: "1,2,3-propanetriol", smiles: "OCC(O)CO", line: 2 }]);
  });

  it("splits a line at its last tab when it has one, even if the name holds a comma", () => {
    expect(parseMoleculeList("a, b\tCC").rows).toEqual([{ name: "a, b", smiles: "CC", line: 1 }]);
  });

  it("gives each row the number of its line, counting the empty lines before it", () => {
    expect(parseMoleculeList("\n\nCCO\n\nname, CC").rows.map((r) => r.line)).toEqual([3, 5]);
  });

  it("counts the empty lines when it names the line of a problem", () => {
    expect(parseMoleculeList("CCO\n\nname,\n").problems).toEqual([
      "Line 3 has no SMILES string; write a name, a comma and one SMILES string."]);
  });

  it("writes a name with commas as name, comma, SMILES, and reads it back unchanged", () => {
    const molecule: DraftMolecule = { ...emptyMolecule(), name: "2,3-dimethylbutane", text: "CC(C)C(C)C" };
    expect(listText([molecule])).toBe("2,3-dimethylbutane, CC(C)C(C)C");
    expect(parseMoleculeList(listText([molecule])).rows).toEqual([{ name: "2,3-dimethylbutane", smiles: "CC(C)C(C)C", line: 1 }]);
  });

  it("resets the charge and origin of a line whose SMILES string was changed", () => {
    const before: DraftMolecule = { ...emptyMolecule(), name: "ion", text: "[NH4+]", charge: "1", origin: "From PubChem: ammonium" };
    const [after] = moleculesFromRows([{ name: "ion", smiles: "[NH2-]", line: 1 }], new Map(), [before]);
    expect([after!.charge, after!.origin]).toEqual(["", "Typed in the list of molecules"]);
  });

  it("names a row without a name by its formula once the formula is known, and keeps the charge of a molecule already in the form", () => {
    const before: DraftMolecule = { ...emptyMolecule(), name: "", text: "[NH4+]", charge: "1" };
    const rows = moleculesFromRows([{ name: "", smiles: "[NH4+]", line: 1 }], new Map([["[NH4+]", "H4N+"]]), [before]);
    expect(rows.map((r) => [r.name, r.text, r.charge])).toEqual([["H4N+", "[NH4+]", "1"]]);
  });
});

function Host({ initial, seen }: { initial: DraftMolecule[]; seen: { molecules: DraftMolecule[]; problems: string[] } }) {
  const [molecules, setMolecules] = useState(initial);
  seen.molecules = molecules;
  return <MoleculeList molecules={molecules} onChange={setMolecules} onProblems={(p) => { seen.problems = p; }} />;
}

function show(initial: DraftMolecule[]) {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  const seen = { molecules: initial, problems: [] as string[] };
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <Host initial={initial} seen={seen} /></QueryClientProvider></ApiProvider>);
  return seen;
}

describe("the list of molecules in the form", () => {
  it("turns each typed line into a molecule of the job set", async () => {
    const seen = show([]);
    const user = userEvent.setup();
    await user.click(screen.getByRole("textbox", { name: "Molecules, one per line" }));
    await user.paste("acetaldehyde, CC=O\nvinyl alcohol\tC=CO");
    await waitFor(() => expect(seen.molecules.map((m) => [m.name, m.kind, m.text])).toEqual([
      ["acetaldehyde", "smiles", "CC=O"], ["vinyl alcohol", "smiles", "C=CO"]]));
  });

  it("names a bare SMILES string by its formula after the check", async () => {
    const seen = show([]);
    const user = userEvent.setup();
    await user.click(screen.getByRole("textbox", { name: "Molecules, one per line" }));
    await user.paste("CCO");
    await waitFor(() => expect(seen.molecules.map((m) => m.name)).toEqual(["C2H6O"]), { timeout: 3000 });
    expect(await screen.findByText("C2H6O", { selector: "span.text-muted-foreground" })).toBeTruthy();
  });

  it("reports a line with no SMILES string as a problem, once, and leaves it out of the molecules", async () => {
    const seen = show([]);
    const user = userEvent.setup();
    await user.click(screen.getByRole("textbox", { name: "Molecules, one per line" }));
    await user.paste("CCO\nwater,");
    const message = "Line 2 has no SMILES string; write a name, a comma and one SMILES string.";
    expect((await screen.findByRole("alert")).textContent).toBe(message);
    expect(seen.problems).toEqual([message]);
    await waitFor(() => expect(seen.molecules.map((m) => m.text)).toEqual(["CCO"]));
  });

  it("reports the list line of each molecule written in it", async () => {
    let lines: number[] = [];
    const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
    render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
      <MoleculeList molecules={[]} onChange={() => {}} onLines={(l) => { lines = l; }} /></QueryClientProvider></ApiProvider>);
    const user = userEvent.setup();
    await user.click(screen.getByRole("textbox", { name: "Molecules, one per line" }));
    await user.paste("\nCCO\n\nwater, O");
    await waitFor(() => expect(lines).toEqual([2, 4]));
  });

  it("puts a molecule that is a 3D structure after the molecules of the list and says so", async () => {
    const xyz: DraftMolecule = { ...emptyMolecule(), name: "methanol", kind: "xyz", text: "6\n\nC 0 0 0\n", origin: "From the file methanol.xyz: CH4O" };
    const seen = show([xyz]);
    const user = userEvent.setup();
    await user.click(screen.getByRole("textbox", { name: "Molecules, one per line" }));
    await user.paste("ethanol, CCO");
    await waitFor(() => expect(seen.molecules.map((m) => m.name)).toEqual(["ethanol", "methanol"]));
    expect(screen.getByText(/after the molecules of the list/)).toBeTruthy();
  });

  it("starts from the molecules already in the form and keeps a molecule that is a 3D structure", () => {
    const smiles: DraftMolecule = { ...emptyMolecule(), name: "ethanol", text: "CCO" };
    const xyz: DraftMolecule = { ...emptyMolecule(), name: "methanol", kind: "xyz", text: "6\n\nC 0 0 0\n", origin: "From the file methanol.xyz: CH4O" };
    const seen = show([smiles, xyz]);
    expect((screen.getByRole("textbox", { name: "Molecules, one per line" }) as HTMLTextAreaElement).value).toBe("ethanol, CCO");
    expect(screen.getByRole("list", { name: "Molecules kept as they are" }).textContent).toBe("methanol: From the file methanol.xyz: CH4O");
    expect(seen.molecules).toEqual([smiles, xyz]);
  });
});
