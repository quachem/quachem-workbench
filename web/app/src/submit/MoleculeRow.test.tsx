import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import type { NameLookupOut } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { emptyMolecule, type DraftMolecule } from "./draft";
import { MoleculeRow } from "./MoleculeRow";

// jsdom has no modal dialogs; a browser's showModal opens the dialog.
HTMLDialogElement.prototype.showModal ??= function showModal(this: HTMLDialogElement) { this.setAttribute("open", ""); };
HTMLDialogElement.prototype.close ??= function close(this: HTMLDialogElement) { this.removeAttribute("open"); };

const ACETALDEHYDE_MATCH = { cid: 177, title: "Acetaldehyde", smiles: "CC=O",
  formula: "C2H4O", charge: 0, url: "https://pubchem.ncbi.nlm.nih.gov/compound/177",
  attribution: "Structure from PubChem (National Library of Medicine), compound 177" };
const ACETALDEHYDE: NameLookupOut = { query: "acetaldehyde", ...ACETALDEHYDE_MATCH, matches: [ACETALDEHYDE_MATCH] };
const ETHANOL_MOL = "\n  Ketcher\n\n  3  2  0  0  0  0  0  0  0  0999 V2000\nM  END\n";
const METHANOL_XYZ = "6\nmethanol\nC 0 0 0\nO 1.4 0 0\nH -0.4 1 0\nH -0.4 -0.5 0.9\nH -0.4 -0.5 -0.9\nH 1.7 0.9 0\n";

async function setup() {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  const water = await api.prepareMolecule({ format: "smiles", text: "O" });
  const prepare = vi.spyOn(api, "prepareMolecule").mockImplementation(async (body) =>
    ({ ...water, formula: body.format === "mol" ? "C2H6O" : "CH4O" }));
  vi.spyOn(api, "lookupName").mockResolvedValue(ACETALDEHYDE);
  function Row() {
    const [m, setM] = useState<DraftMolecule>(emptyMolecule());
    return <MoleculeRow m={m} index={0} onChange={setM} onReplace={() => {}} />;
  }
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <Row /></QueryClientProvider></ApiProvider>);
  const user = userEvent.setup();
  const name = () => (screen.getByLabelText("Name") as HTMLInputElement);
  const readFile = () => user.upload(screen.getByLabelText(/Read a structure file/),
    new File([METHANOL_XYZ], "methanol.xyz", { type: "chemical/x-xyz" }));
  const lookUp = async () => {
    const field = screen.getByLabelText("Look up a name") as HTMLInputElement;
    await waitFor(() => expect(field.disabled).toBe(false));
    await user.clear(field);
    await user.type(field, "acetaldehyde{Enter}");
    // The lookup replaces nothing until a compound is chosen and, for a field that already holds
    // a structure, the replacement is confirmed.
    await user.click(await screen.findByRole("button", { name: "Use this compound" }));
    await user.click(await screen.findByRole("button", { name: "Replace it" }));
  };
  const draw = async () => {
    await user.click(screen.getByRole("button", { name: "Draw it" }));
    const frame = screen.getByTitle("2D sketcher") as HTMLIFrameElement;
    const send = (data: unknown) => act(() => {
      window.dispatchEvent(new MessageEvent("message", { data, source: frame.contentWindow }));
    });
    send({ type: "qcw:ready" });
    await user.click(screen.getByRole("button", { name: "Use this structure" }));
    send({ type: "qcw:molfile", molfile: ETHANOL_MOL });
  };
  return { prepare, user, name, readFile, lookUp, draw };
}

describe("the Name field of a molecule", () => {
  it("takes each new structure's name in turn while the researcher has typed none: methanol, Acetaldehyde, C2H6O", async () => {
    const { name, readFile, lookUp, draw } = await setup();
    await readFile();
    await waitFor(() => expect(name().value).toBe("methanol"));
    expect(screen.getByRole("status").textContent).toBe("Name taken from the file methanol.xyz. Type a name to use your own.");
    await lookUp();
    await waitFor(() => expect(name().value).toBe("Acetaldehyde"));
    expect(screen.getByRole("status").textContent).toBe("Name taken from PubChem. Type a name to use your own.");
    await draw();
    await waitFor(() => expect(name().value).toBe("C2H6O"));
    expect(screen.getByRole("status").textContent).toBe("Name taken from the drawing's formula. Type a name to use your own.");
  });

  it("keeps a typed name when a structure arrives, says so, and sends that name with the structure", async () => {
    const { prepare, user, name, readFile, lookUp } = await setup();
    await user.type(name(), "product A");
    await readFile();
    await waitFor(() => expect(prepare).toHaveBeenCalledWith({ format: "xyz", text: METHANOL_XYZ, name: "product A" }));
    await waitFor(() => expect(screen.getByRole("status").textContent).toBe(
      "The job keeps the name you typed, product A. The file methanol.xyz names this structure methanol."));
    await lookUp();
    await waitFor(() => expect(screen.getByRole("status").textContent).toBe(
      "The job keeps the name you typed, product A. PubChem names this structure Acetaldehyde."));
    expect(name().value).toBe("product A");
    expect(name().getAttribute("aria-describedby")).toBe(screen.getByRole("status").id);
  });
});
