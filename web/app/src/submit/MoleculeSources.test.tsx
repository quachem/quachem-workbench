import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiError } from "../api/port";
import type { NameLookupOut } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { emptyMolecule, type DraftMolecule } from "./draft";
import { compoundPage, LOOKUP_NOTICE, LOOKUP_OFF_NOTICE, lookupProblem, fetchProblem, MoleculeSources, opensInEditor } from "./MoleculeSources";

const ACETALDEHYDE_MATCH = { cid: 177, title: "Acetaldehyde", smiles: "CC=O", formula: "C2H4O", charge: 0,
  url: "https://pubchem.ncbi.nlm.nih.gov/compound/177",
  attribution: "Structure from PubChem (National Library of Medicine), compound 177" };
const ACETALDEHYDE: NameLookupOut = { query: "acetaldehyde", ...ACETALDEHYDE_MATCH, matches: [ACETALDEHYDE_MATCH] };
/** A lookup answer whose only match is `match`. */
const answerWith = (match: typeof ACETALDEHYDE_MATCH): NameLookupOut => ({ query: match.title, ...match, matches: [match] });
const useThisCompound = async () => userEvent.setup().click(await screen.findByRole("button", { name: "Use this compound" }));

function setup(options: { lookupOn?: boolean } = {}) {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  if (options.lookupOn === false) void api.patchSettings({ name_lookup: false });
  const changes: DraftMolecule[] = [];
  const replaced: DraftMolecule[][] = [];
  const submitted = vi.fn((e: Event) => e.preventDefault());
  // The molecule is kept here, as the form keeps it, so what the sources show under it appears.
  function Host() {
    const [m, setM] = useState(emptyMolecule());
    return <MoleculeSources m={m} onChange={(x) => { changes.push(x); setM(x); }} onReplace={(ms) => replaced.push(ms)} />;
  }
  const view = () => (
    <ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <form onSubmit={(e) => submitted(e.nativeEvent)}><Host /></form></QueryClientProvider></ApiProvider>);
  render(view());
  return { api, changes, submitted, replaced };
}

/** The lookup field once the settings have said that lookup is on. */
async function enabled(): Promise<HTMLInputElement> {
  const input = (await screen.findByLabelText("Look up a name")) as HTMLInputElement;
  await waitFor(() => expect(input.disabled).toBe(false));
  return input;
}

describe("the name lookup", () => {
  it("says beside the name field that the typed name goes to PubChem (NCBI) over HTTPS", async () => {
    setup();
    expect((await screen.findByRole("note", { name: "" })).textContent).toContain(LOOKUP_NOTICE);
    expect(LOOKUP_NOTICE).toContain("sends the name you type to PubChem (NCBI");
    expect(LOOKUP_NOTICE).toContain("over HTTPS");
    expect(LOOKUP_NOTICE).toContain("SMILES strings, sketches and structure files stay on this computer");
  });

  it("is disabled with a pointer to Settings while lookup is off, and sends nothing", async () => {
    const { api } = setup({ lookupOn: false });
    const spy = vi.spyOn(api, "lookupName");
    const note = await screen.findByText(new RegExp(LOOKUP_OFF_NOTICE));
    expect(note.textContent).toContain("Turn name lookup on in Settings");
    expect(screen.getByRole("link", { name: "Turn name lookup on in Settings" }).getAttribute("href")).toBe("#/settings");
    expect((screen.getByLabelText("Look up a name") as HTMLInputElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Look up in PubChem" }) as HTMLButtonElement).disabled).toBe(true);
    expect(spy).not.toHaveBeenCalled();
  });

  it("looks the name up with the keyboard alone, once, without sending the new-job form", async () => {
    const { api, changes, submitted } = setup();
    let finish!: (r: NameLookupOut) => void;
    const spy = vi.spyOn(api, "lookupName").mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    const user = userEvent.setup();
    await enabled();
    await user.tab(); // Upload a file
    await user.tab(); // Draw it
    await user.tab(); // Open in the 3D editor
    await user.tab(); // the name field
    expect(document.activeElement).toBe(screen.getByLabelText("Look up a name"));
    await user.keyboard("acetaldehyde{Enter}{Enter}{Enter}");
    await user.tab(); // the button, now busy
    await user.keyboard("{Enter} ");
    await user.click(screen.getByRole("button", { name: "Looking up..." }));
    expect(spy).toHaveBeenCalledTimes(1);
    expect(spy).toHaveBeenCalledWith("acetaldehyde");
    expect(submitted).not.toHaveBeenCalled();
    finish(ACETALDEHYDE);
    await useThisCompound();
    await waitFor(() => expect(changes.at(-1)).toMatchObject({ kind: "smiles", text: "CC=O", name: "Acetaldehyde" }));
    expect(await screen.findByText(/Structure from PubChem \(National Library of Medicine\), compound 177/)).toBeTruthy();
  });

  it("a click while a lookup is running does nothing", async () => {
    const { api } = setup();
    const spy = vi.spyOn(api, "lookupName").mockReturnValue(new Promise(() => {}));
    const user = userEvent.setup();
    await user.type(await enabled(), "benzene");
    const button = screen.getByRole("button", { name: "Look up in PubChem" });
    await user.click(button);
    await user.click(screen.getByRole("button", { name: "Looking up..." }));
    await user.click(screen.getByRole("button", { name: "Looking up..." }));
    expect(spy).toHaveBeenCalledTimes(1);
  });

  it.each([
    [404, "PubChem has no compound named \"zzz\"", "PubChem has no compound named \"zzz\". Check the spelling, try another name, or type the SMILES string yourself."],
    [422, "PubChem cannot use this name ('zzz'); check how it is spelled", "This name cannot be looked up: PubChem cannot use this name ('zzz'); check how it is spelled"],
    [503, "PubChem answered with HTTP 500; try again later", "PubChem could not answer just now: PubChem answered with HTTP 500; try again later. Try again in a moment, or type the SMILES string yourself; nothing else in the workbench needs PubChem."],
  ])("explains a %i answer in plain words", async (status, detail, expected) => {
    const { api } = setup();
    vi.spyOn(api, "lookupName").mockRejectedValue(new ApiError(status, detail));
    const user = userEvent.setup();
    await user.type(await enabled(), "zzz");
    await user.click(screen.getByRole("button", { name: "Look up in PubChem" }));
    expect((await screen.findByRole("alert")).textContent).toBe(expected);
  });

  it("shows every PubChem field as text, never as HTML, and links only PubChem's own compound pages", async () => {
    const { api } = setup();
    const hostile = { ...ACETALDEHYDE_MATCH, title: "<img src=x onerror=alert(1)>", formula: "<b>C2H4O</b>",
      attribution: "<script>alert(2)</script>", url: "javascript:alert(3)" };
    vi.spyOn(api, "lookupName").mockResolvedValue(answerWith(hostile));
    const user = userEvent.setup();
    await user.type(await enabled(), "x");
    await user.click(screen.getByRole("button", { name: "Look up in PubChem" }));
    await useThisCompound();
    const shown = await screen.findByText(/^From PubChem: <img src=x onerror=alert\(1\)> \(<b>C2H4O<\/b>\)$/);
    expect(shown.textContent).toBe("From PubChem: <img src=x onerror=alert(1)> (<b>C2H4O</b>)");
    expect(screen.getByText("<script>alert(2)</script>")).toBeTruthy();
    expect(document.querySelector("img, script, b")).toBeNull();
    expect(document.querySelector("a[href^='javascript']")).toBeNull();
    expect(screen.queryByRole("link", { name: /javascript/ })).toBeNull();
  });

  it("links a compound page only when it is a PubChem compound page", () => {
    expect(compoundPage("https://pubchem.ncbi.nlm.nih.gov/compound/177")).toBe("https://pubchem.ncbi.nlm.nih.gov/compound/177");
    for (const bad of ["javascript:alert(1)", "https://evil.example/compound/177", "http://pubchem.ncbi.nlm.nih.gov/compound/177",
      "https://pubchem.ncbi.nlm.nih.gov/compound/177/../x", "https://pubchem.ncbi.nlm.nih.gov/compound/"]) {
      expect(compoundPage(bad), bad).toBeNull();
    }
  });

  it("says the same for a 409 as the service does", () => {
    expect(lookupProblem(new ApiError(409, "name lookup is turned off in the settings"), "x"))
      .toBe("Name lookup is turned off in Settings, so no name was sent to PubChem.");
  });
});

describe("structure files", () => {
  const file = (name: string, text: string, type = "chemical/x-mdl-molfile") => new File([text], name, { type });

  it("reads a file through the service and puts its XYZ in the form", async () => {
    const { api, changes } = setup();
    const water = await api.prepareMolecule({ format: "smiles", text: "O" });
    const spy = vi.spyOn(api, "prepareMolecule").mockResolvedValue(water);
    const user = userEvent.setup();
    await user.upload(await screen.findByLabelText(/Read a structure file/), file("w.xyz", "3\nw\nO 0 0 0\nH 0 0 1\nH 0 1 0\n"));
    await waitFor(() => expect(changes.length).toBeGreaterThan(0));
    expect(changes.at(-1)).toMatchObject({ kind: "xyz", text: water.xyz, name: "w" });
    expect(spy).toHaveBeenCalledWith({ format: "xyz", text: "3\nw\nO 0 0 0\nH 0 0 1\nH 0 1 0\n", name: "w" });
  });

  it("shows the service's own reason when it refuses a file with 422", async () => {
    const { api } = setup();
    vi.spyOn(api, "prepareMolecule").mockRejectedValue(new ApiError(422, "RDKit could not read the structure in this MOL or SDF file"));
    const user = userEvent.setup();
    await user.upload(await screen.findByLabelText(/Read a structure file/), file("broken.mol", "nonsense"));
    expect((await screen.findByRole("alert")).textContent).toBe(
      "broken.mol: RDKit could not read the structure in this MOL or SDF file");
  });

  it("does not send a file the workbench cannot read, or one larger than a megabyte", async () => {
    const { api } = setup();
    const spy = vi.spyOn(api, "prepareMolecule");
    const user = userEvent.setup({ applyAccept: false });
    const input = await screen.findByLabelText(/Read a structure file/);
    await user.upload(input, file("a.mol2", "data_x"));
    expect((await screen.findByRole("alert")).textContent).toBe("a.mol2: the workbench reads XYZ, MOL, SDF, PDB, mmCIF, CIF, POSCAR and extended XYZ files.");
    await user.upload(input, file("1L2Y.system.json", "{}"));
    expect((await screen.findByRole("alert")).textContent).toBe("1L2Y.system.json belongs to a QM/MM job. Choose Protein (QM/MM) at the top of the form, then QM/MM, and add it there.");
    await user.upload(input, file("big.sdf", "x".repeat(1_000_001)));
    expect((await screen.findByRole("alert")).textContent).toBe("big.sdf is larger than 1 MB, more than a structure file needs.");
    expect(spy).not.toHaveBeenCalled();
  });
});

describe("proteins and crystals", () => {
  const file = (name: string, text: string) => new File([text], name, { type: "text/plain" });
  it("opens a .cif file chosen in the form in the 3D editor dialog", async () => {
    const { api } = setup();
    const prepare = vi.spyOn(api, "prepareMolecule");
    const open = vi.spyOn(api, "openEditorSession");
    const user = userEvent.setup({ applyAccept: false });
    await user.upload(await screen.findByLabelText(/Read a structure file/), file("nacl.cif", "data_NaCl\n_atom_site_fract_x\n"));
    expect(await screen.findByTitle("3D editor")).toBeTruthy();
    await waitFor(() => expect(open).toHaveBeenCalledWith({ file: { name: "nacl.cif", text: "data_NaCl\n_atom_site_fract_x\n" } }));
    expect(prepare).not.toHaveBeenCalled();
  });

  it("sends a PDB file with ATOM records to the editor and one without to the preparation route", () => {
    expect(opensInEditor("1l2y.pdb", "ATOM      1  N   ASN A   1")).toBe(true);
    expect(opensInEditor("ligand.pdb", "HETATM    1  C1  LIG A   1")).toBe(false);
    expect(opensInEditor("POSCAR", "")).toBe(true);
    expect(opensInEditor("CONTCAR_relaxed", "")).toBe(true);
    expect(opensInEditor("w.xyz", "")).toBe(false);
  });
});

describe("fetching a PDB entry", () => {
  const field = async () => {
    const input = await screen.findByLabelText("Fetch a PDB entry") as HTMLInputElement;
    await waitFor(() => expect(input.disabled).toBe(false));
    return input;
  };

  it("opens the fetched entry in the 3D editor, sending only the ID", async () => {
    const { api } = setup();
    const fetch = vi.spyOn(api, "fetchPdbEntry");
    const open = vi.spyOn(api, "openEditorSession");
    const user = userEvent.setup();
    await user.type(await field(), "1l2y");
    await user.click(screen.getByRole("button", { name: "Fetch from the RCSB" }));
    await waitFor(() => expect(open).toHaveBeenCalledWith({ file: { name: "1L2Y.cif", text: "data_1L2Y\n#\n" } }));
    expect(fetch).toHaveBeenCalledWith("1l2y");
    expect(await screen.findByTitle("3D editor")).toBeTruthy();
  });

  it("refuses an ID of the wrong form without sending it", async () => {
    const { api } = setup();
    const fetch = vi.spyOn(api, "fetchPdbEntry");
    const user = userEvent.setup();
    await user.type(await field(), "L2Y1{Enter}");
    expect((await screen.findByRole("alert")).textContent).toBe('"L2Y1" is not a PDB ID. A PDB ID has four characters and starts with a digit, such as 1L2Y.');
    expect(fetch).not.toHaveBeenCalled();
  });

  it("says plainly when the RCSB has no such entry", async () => {
    setup();
    const user = userEvent.setup();
    await user.type(await field(), "9zzz{Enter}");
    expect((await screen.findByRole("alert")).textContent).toBe("The RCSB has no entry 9ZZZ.");
  });

  it("says plainly when the network does not answer", async () => {
    const { api } = setup();
    vi.spyOn(api, "fetchPdbEntry").mockRejectedValue(
      new ApiError(422, "the RCSB did not answer (ConnectError); check the network connection and try again"));
    const user = userEvent.setup();
    await user.type(await field(), "1l2y{Enter}");
    expect((await screen.findByRole("alert")).textContent).toBe(
      "The RCSB did not answer (ConnectError); check the network connection and try again.");
  });

  it("sends nothing while lookups are off, and says where to turn them on", async () => {
    const { api } = setup({ lookupOn: false });
    const fetch = vi.spyOn(api, "fetchPdbEntry");
    const input = await screen.findByLabelText("Fetch a PDB entry") as HTMLInputElement;
    await waitFor(() => expect(screen.getByText(/no PDB ID is sent to the RCSB/)).toBeTruthy());
    expect(input.disabled).toBe(true);
    expect(screen.getByRole("link", { name: "Turn lookups on in Settings" }).getAttribute("href")).toBe("#/settings");
    expect(fetch).not.toHaveBeenCalled();
  });

  it("turns the service's 409 into the settings note", () => {
    expect(fetchProblem(new ApiError(409, "lookups are turned off"))).toBe(
      "Lookups are turned off in Settings, so no PDB ID is sent to the RCSB. Turn lookups on in Settings to fetch entries.");
  });
});

describe("a name whose structure has several molecules", () => {
  it("opens the choice by itself when PubChem's SMILES string has a dot", async () => {
    const { api, replaced } = setup();
    vi.spyOn(api, "lookupName").mockResolvedValue(answerWith({ ...ACETALDEHYDE_MATCH, title: "water methane", smiles: "O.C" }));
    const user = userEvent.setup();
    await user.type(await enabled(), "water methane");
    await user.click(screen.getByRole("button", { name: "Look up in PubChem" }));
    await user.click(await screen.findByRole("button", { name: "Use this compound" }));
    expect((await screen.findByRole("dialog")).textContent).toContain("The structure holds 2 separate molecules: H2O and CH4.");
    expect(screen.queryByRole("button", { name: "Keep them together as one structure" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Add each as its own molecule" }));
    expect(replaced[0]!.map((r) => r.name)).toEqual(["H2O", "CH4"]);
  });
});

describe("choosing among the matches", () => {
  function withStructure(text: string) {
    const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
    const changes: DraftMolecule[] = [];
    render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MoleculeSources m={{ ...emptyMolecule(), text }} onChange={(m) => changes.push(m)} onReplace={() => {}} /></QueryClientProvider></ApiProvider>);
    return { changes };
  }

  it("asks before a lookup replaces a structure already in the field", async () => {
    const { changes } = withStructure("CCO");
    const user = userEvent.setup();
    await user.type(await enabled(), "acetaldehyde");
    await user.click(screen.getByRole("button", { name: "Look up in PubChem" }));
    await user.click(await screen.findByRole("button", { name: "Use this compound" }));
    expect((await screen.findByRole("dialog", { name: "Replace the structure in molecule 1?" })).textContent).toContain("already holds a structure");
    expect(changes).toEqual([]);
    await user.click(screen.getByRole("button", { name: "Replace it" }));
    await waitFor(() => expect(changes.at(-1)).toMatchObject({ kind: "smiles", text: "CC=O", name: "Acetaldehyde" }));
  });

  it("keeps the structure in the field when the researcher answers Keep it", async () => {
    const { changes } = withStructure("CCO");
    const user = userEvent.setup();
    await user.type(await enabled(), "acetaldehyde");
    await user.click(screen.getByRole("button", { name: "Look up in PubChem" }));
    await user.click(await screen.findByRole("button", { name: "Use this compound" }));
    await user.click(await screen.findByRole("button", { name: "Keep it" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(changes).toEqual([]);
  });

  it("replaces an empty field without asking", async () => {
    const { changes } = withStructure("");
    const user = userEvent.setup();
    await user.type(await enabled(), "acetaldehyde");
    await user.click(screen.getByRole("button", { name: "Look up in PubChem" }));
    await user.click(await screen.findByRole("button", { name: "Use this compound" }));
    await waitFor(() => expect(changes.at(-1)).toMatchObject({ text: "CC=O" }));
    expect(screen.queryByRole("button", { name: "Replace it" })).toBeNull();
  });

  it("changes nothing when the researcher cancels the choice of compounds", async () => {
    const { changes } = withStructure("");
    const user = userEvent.setup();
    await user.type(await enabled(), "ethanol");
    await user.click(screen.getByRole("button", { name: "Look up in PubChem" }));
    expect((await screen.findAllByRole("radio")).map((r) => r.getAttribute("aria-label"))).toEqual([
      "Ethanol, C2H6O, CID 702", "Ethanol-d, C2H6O, CID 6432036"]);
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(changes).toEqual([]);
  });
});

describe("drawing from the structure already in the field", () => {
  // jsdom has no modal dialogs; a browser's showModal opens the dialog.
  HTMLDialogElement.prototype.showModal ??= function showModal(this: HTMLDialogElement) { this.setAttribute("open", ""); };
  HTMLDialogElement.prototype.close ??= function close(this: HTMLDialogElement) { this.removeAttribute("open"); };

  it("opens the sketcher with the 2D MOL block of the SMILES string in the field", async () => {
    const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
    const depict = vi.spyOn(api, "depictMolblock");
    render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
      <MoleculeSources m={{ ...emptyMolecule(), text: "CCO" }} onChange={() => {}} onReplace={() => {}} /></QueryClientProvider></ApiProvider>);
    await userEvent.setup().click(screen.getByRole("button", { name: "Draw it" }));
    const frame = (await screen.findByTitle("2D sketcher")) as HTMLIFrameElement;
    expect(depict).toHaveBeenCalledWith({ format: "smiles", text: "CCO", theme: "light" });
    const post = vi.spyOn(frame.contentWindow!, "postMessage");
    window.dispatchEvent(new MessageEvent("message", { data: { type: "qcw:ready" }, source: frame.contentWindow }));
    await waitFor(() => expect(post).toHaveBeenCalledWith(expect.objectContaining({ type: "qcw:load" }), "*"));
  });

  it("opens an empty sketcher when the field is empty, without asking the service to draw", async () => {
    const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
    const depict = vi.spyOn(api, "depictMolblock");
    render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
      <MoleculeSources m={emptyMolecule()} onChange={() => {}} onReplace={() => {}} /></QueryClientProvider></ApiProvider>);
    await userEvent.setup().click(screen.getByRole("button", { name: "Draw it" }));
    await screen.findByTitle("2D sketcher");
    expect(depict).not.toHaveBeenCalled();
  });
});

describe("editing the structure in the 3D editor", () => {
  HTMLDialogElement.prototype.showModal ??= function showModal(this: HTMLDialogElement) { this.setAttribute("open", ""); };
  HTMLDialogElement.prototype.close ??= function close(this: HTMLDialogElement) { this.removeAttribute("open"); };
  const WATER = { schema_version: 1 as const, name: "water", elements: ["O", "H", "H"],
    coordinates_angstrom: [[0, 0, 0.1173], [0, 0.7572, -0.4692], [0, -0.7572, -0.4692]] as [number, number, number][],
    charge: 0, multiplicity: 1, bonds: null, parent_hash: null };
  const PREPARED = { molecule: WATER, formula: "H2O", xyz: "3\nwater\nO 0 0 0.1173\n", warnings: [], fragments: null, together_geometry: null };

  function open(m: DraftMolecule) {
    const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
    const prepare = vi.spyOn(api, "prepareMolecule").mockResolvedValue(PREPARED as never);
    const opened = vi.spyOn(api, "openEditorSession");
    const changes: DraftMolecule[] = [];
    render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
      <MoleculeSources m={m} onChange={(x) => changes.push(x)} onReplace={() => {}} /></QueryClientProvider></ApiProvider>);
    return { prepare, opened, changes };
  }
  const message = (frame: HTMLIFrameElement, data: unknown) =>
    window.dispatchEvent(new MessageEvent("message", { data, origin: location.origin, source: frame.contentWindow }));

  it("opens the structure the service builds from the SMILES string, with the charge typed in the form", async () => {
    const { prepare, opened } = open({ ...emptyMolecule(), name: "water", text: "O", charge: "1" });
    await userEvent.setup().click(screen.getByRole("button", { name: "Open in the 3D editor" }));
    await screen.findByTitle("3D editor");
    expect(prepare).toHaveBeenCalledWith({ format: "smiles", text: "O", name: "water" });
    expect(opened).toHaveBeenCalledWith({ structures: [{ ...WATER, charge: 1, name_chosen: false }] });
  });

  it("marks a name the researcher typed as chosen, so the editor keeps it", async () => {
    const { opened } = open({ ...emptyMolecule(), name: "my water", nameTyped: true, text: "O" });
    await userEvent.setup().click(screen.getByRole("button", { name: "Open in the 3D editor" }));
    await screen.findByTitle("3D editor");
    expect(opened).toHaveBeenCalledWith({ structures: [{ ...WATER, charge: 0, name_chosen: true }] });
  });

  it("asks for a whole-number charge before it opens the editor", async () => {
    const { prepare } = open({ ...emptyMolecule(), name: "water", text: "O", charge: "one" });
    await userEvent.setup().click(screen.getByRole("button", { name: "Open in the 3D editor" }));
    expect(screen.getByRole("alert").textContent).toBe("The charge must be a whole number before the 3D editor can open this structure.");
    expect(prepare).not.toHaveBeenCalled();
    expect(screen.queryByTitle("3D editor")).toBeNull();
  });

  it("opens an empty structure when the field is empty, without asking the service", async () => {
    const { prepare } = open(emptyMolecule());
    await userEvent.setup().click(screen.getByRole("button", { name: "Open in the 3D editor" }));
    await screen.findByTitle("3D editor");
    expect(prepare).not.toHaveBeenCalled();
  });

  it("puts the edited structure in the XYZ field, says it was edited, and keeps its history", async () => {
    const { changes } = open({ ...emptyMolecule(), name: "water", nameTyped: true, text: "O" });
    await userEvent.setup().click(screen.getByRole("button", { name: "Open in the 3D editor" }));
    const frame = (await screen.findByTitle("3D editor")) as HTMLIFrameElement;
    const log = "# qcw editor log 1\ndistance 1, 2, 1.0  # typed\n";
    message(frame, { type: "qcw:editor-session", session_id: "editor-session-1" });
    await userEvent.setup().click(screen.getByRole("button", { name: "Use this structure" }));
    message(frame, { type: "qcw:editor-use", molecule: { ...WATER, charge: 0 }, xyz: "3\nwater\nO 0 0 0\n", log, name: "water",
      start: WATER, start_charge: 0 });
    await waitFor(() => expect(changes).toHaveLength(1));
    expect(changes[0]).toMatchObject({ name: "water", kind: "xyz", text: "3\nwater\nO 0 0 0\n", charge: "0",
      origin: "Edited in the 3D editor (1 command).",
      edit: { log, start: WATER, startCharge: 0, endCharge: 0 } });
    expect(screen.queryByTitle("3D editor")).toBeNull();
  });
});

describe("where the structure came from", () => {
  const file = (name: string, text: string) => new File([text], name, { type: "chemical/x-xyz" });

  it("says which file a structure came from, with its formula", async () => {
    const { api } = setup();
    const water = await api.prepareMolecule({ format: "smiles", text: "O" });
    vi.spyOn(api, "prepareMolecule").mockResolvedValue(water);
    await userEvent.setup().upload(await screen.findByLabelText(/Read a structure file/), file("w.xyz", "3\nw\nO 0 0 0\nH 0 0 1\nH 0 1 0\n"));
    // The service's own warnings follow the formula in the same line.
    expect((await screen.findByText(/^From the file w\.xyz: H2O/)).textContent).toMatch(/^From the file w\.xyz: H2O(\. .+)?$/);
  });

  it("clears the chosen file's name when a lookup replaces the structure", async () => {
    const { api } = setup();
    const water = await api.prepareMolecule({ format: "smiles", text: "O" });
    vi.spyOn(api, "prepareMolecule").mockResolvedValue(water);
    const user = userEvent.setup();
    const input = (await screen.findByLabelText(/Read a structure file/)) as HTMLInputElement;
    await user.upload(input, file("w.xyz", "3\nw\nO 0 0 0\nH 0 0 1\nH 0 1 0\n"));
    await screen.findByText(/^From the file w\.xyz/);
    expect(input.files?.length).toBe(1);
    await user.type(await enabled(), "acetaldehyde");
    await user.click(screen.getByRole("button", { name: "Look up in PubChem" }));
    await user.click(await screen.findByRole("button", { name: "Use this compound" }));
    await user.click(await screen.findByRole("button", { name: "Replace it" }));
    expect((await screen.findByText(/^From PubChem: /)).textContent).toBe("From PubChem: Acetaldehyde (C2H4O)");
    expect([input.value, input.files?.length]).toEqual(["", 0]);
    expect(screen.queryByText(/^From the file/)).toBeNull();
  });

  it("links the PubChem compound page under a structure that came from a lookup", async () => {
    setup();
    const user = userEvent.setup();
    await user.type(await enabled(), "acetaldehyde");
    await user.click(screen.getByRole("button", { name: "Look up in PubChem" }));
    await useThisCompound();
    expect((await screen.findByRole("link", { name: "https://pubchem.ncbi.nlm.nih.gov/compound/177" })).getAttribute("href"))
      .toBe("https://pubchem.ncbi.nlm.nih.gov/compound/177");
    expect(screen.getByText(/Structure from PubChem \(National Library of Medicine\), compound 177/)).toBeTruthy();
  });
});
