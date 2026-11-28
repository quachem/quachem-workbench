import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import type { NameMatch } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { compoundPage, NameMatches } from "./NameMatches";

const match = (cid: number, title: string, smiles: string): NameMatch => ({ cid, title, smiles, formula: "C2H6O", charge: 0,
  url: `https://pubchem.ncbi.nlm.nih.gov/compound/${cid}`, attribution: `Structure from PubChem, compound ${cid}` });
const ETHANOL = match(702, "Ethanol", "CCO");
const ETHANOL_D = match(6432036, "Ethanol-d", "[2H]OCC");

function show(onChoose = vi.fn(), onCancel = vi.fn(), matches = [ETHANOL, ETHANOL_D]) {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
    <NameMatches matches={matches} onChoose={onChoose} onCancel={onCancel} /></QueryClientProvider></ApiProvider>);
  return { onChoose, onCancel };
}

describe("the list of PubChem matches", () => {
  it("lists each match with its name, formula and CID, and replaces nothing until one is chosen", async () => {
    const { onChoose } = show();
    const rows = screen.getAllByRole("radio");
    expect(rows.map((r) => r.getAttribute("aria-label"))).toEqual(["Ethanol, C2H6O, CID 702", "Ethanol-d, C2H6O, CID 6432036"]);
    expect(onChoose).not.toHaveBeenCalled();
    const user = userEvent.setup();
    await user.click(screen.getByRole("radio", { name: "Ethanol-d, C2H6O, CID 6432036" }));
    await user.click(screen.getByRole("button", { name: "Use this compound" }));
    expect(onChoose).toHaveBeenCalledWith(ETHANOL_D);
  });

  it("still lists a single match, so the researcher sees what will be used", () => {
    show(vi.fn(), vi.fn(), [ETHANOL]);
    expect(screen.getAllByRole("radio")).toHaveLength(1);
    expect(screen.getByRole("dialog", { name: "PubChem found this compound" })).toBeTruthy();
  });

  it("links each CID to its PubChem page in a new tab", () => {
    show();
    const link = screen.getByRole("link", { name: "CID 702" });
    expect(link.getAttribute("href")).toBe("https://pubchem.ncbi.nlm.nih.gov/compound/702");
    expect(link.getAttribute("target")).toBe("_blank");
  });

  it("states the PubChem attribution once under the list", () => {
    show();
    expect(screen.getAllByText("Structures from PubChem (National Library of Medicine).")).toHaveLength(1);
  });

  it("calls onCancel and not onChoose when the researcher cancels", async () => {
    const { onChoose, onCancel } = show();
    await userEvent.setup().click(screen.getByRole("button", { name: "Cancel" }));
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onChoose).not.toHaveBeenCalled();
  });

  it("does not link an address that is not a PubChem compound page", () => {
    expect(compoundPage("javascript:alert(1)")).toBeNull();
  });
});
