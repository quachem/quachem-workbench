// The ways a molecule gets into the new-job form besides typed SMILES and XYZ (spec section 4):
// a structure file read by RDKit in the service on this computer, a 2D sketch, and a name looked
// up in PubChem. The lookup is the only one that sends anything off this computer, and the form
// says so beside the name field. A structure file is never trusted here: the service parses it
// and answers with the structure or the reason it refuses (422).
import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Box, PenLine, Upload } from "lucide-react";
import { ApiError } from "../api/port";
import type { FragmentOut, NameLookupOut, NameMatch, PrepareIn, PreparedOut, StructureRecord } from "../api/types";
import { useApi } from "../app/api-context";
import { ErrorNote, Marking } from "../ui/Badges";
import { ConfirmDialog } from "../ui/Dialog";
import type { EditorSessionIn, StructureIn } from "@qcw/editor";
import { editedOrigin, EditorDialog } from "../editor/EditorDialog";
import { fromFragments, sceneMolecules, withArrivingName, withEditedStructure, type DraftMolecule } from "./draft";
import type { Purpose } from "./handoff";
import { FragmentChoice } from "./FragmentChoice";
import { compoundPage, NameMatches } from "./NameMatches";
import { SketchDialog } from "./SketchDialog";

export { compoundPage };

export const FILE_FORMATS: Record<string, PrepareIn["format"]> = {
  xyz: "xyz", mol: "mol", sdf: "sdf", sd: "sdf", pdb: "pdb", ent: "pdb",
};

/** The service reads structure files of up to 1,000,000 characters. */
export const MAX_FILE_BYTES = 1_000_000;
/** The 3D editor opens files of up to 12,000,000 characters (api/editor_models.py). */
export const MAX_EDITOR_FILE_BYTES = 12_000_000;

/** True for a file the 3D editor opens instead of the preparation route: a crystal (CIF, POSCAR,
 *  CONTCAR, extended XYZ), an mmCIF file, or a PDB file with ATOM records, which has residues. */
export function opensInEditor(filename: string, text: string): boolean {
  const name = filename.split(/[\\/]/).pop() ?? filename;
  const ext = name.toLowerCase().split(".").pop() ?? "";
  if (/^(POSCAR|CONTCAR)([._].*)?$/i.test(name)) return true;
  if (["cif", "mmcif", "vasp", "poscar", "extxyz"].includes(ext)) return true;
  if (ext === "pdb" || ext === "ent") return /^ATOM {2}/m.test(text);
  return false;
}

export const LOOKUP_NOTICE = "Looking a name up sends the name you type to PubChem (NCBI, the US National " +
  "Library of Medicine) over HTTPS, to find its structure. SMILES strings, sketches and " +
  "structure files stay on this computer. You can turn name lookup off in Settings.";
export const LOOKUP_OFF_NOTICE = "Name lookup is turned off, so no name is sent to PubChem.";
export const PDB_FETCH_NOTICE = "Fetching sends the PDB ID you type, and only the ID, to the RCSB Protein Data Bank " +
  "(files.rcsb.org) over HTTPS, and the entry opens in the 3D editor.";
export const PDB_FETCH_OFF_NOTICE = "Lookups are turned off in Settings, so no PDB ID is sent to the RCSB.";
/** The service's rule for a PDB ID (structio/rcsb.py, PDB_ID): four characters starting with a digit, or pdb_ and eight. */
export const PDB_ID = /^([0-9][A-Za-z0-9]{3}|pdb_[0-9][A-Za-z0-9]{7})$/i;

/** What the researcher reads when a fetch fails, in plain words for each answer the service gives. */
export function fetchProblem(error: unknown): string {
  if (!(error instanceof ApiError)) {
    return `The workbench service did not answer, so the entry was not fetched: ${(error as Error).message}`;
  }
  if (error.status === 409) return `${PDB_FETCH_OFF_NOTICE} Turn lookups on in Settings to fetch entries.`;
  const detail = error.detail.charAt(0).toUpperCase() + error.detail.slice(1);
  return detail.endsWith(".") ? detail : `${detail}.`;
}

/** The format of a structure file from its name, or null when RDKit cannot read it. */
export function formatOf(filename: string): PrepareIn["format"] | null {
  const ext = filename.toLowerCase().split(".").pop() ?? "";
  return FILE_FORMATS[ext] ?? null;
}

/** What the researcher reads when a lookup fails, in plain words for each answer the service gives. */
export function lookupProblem(error: unknown, name: string): string {
  if (!(error instanceof ApiError)) return (error as Error).message;
  const typed = JSON.stringify(name.trim());
  if (error.status === 404) {
    return `PubChem has no compound named ${typed}. Check the spelling, try another name, or type the SMILES string yourself.`;
  }
  if (error.status === 422) return `This name cannot be looked up: ${error.detail}`;
  if (error.status === 503) {
    return `PubChem could not answer just now: ${error.detail}. Try again in a moment, or type the SMILES string yourself; ` +
      "nothing else in the workbench needs PubChem.";
  }
  if (error.status === 409) return "Name lookup is turned off in Settings, so no name was sent to PubChem.";
  return error.message;
}

/** The credit under a structure that came from PubChem: the attribution and a link to the compound's page. Every field is shown as text. */
export function OriginCredit({ credit }: { credit: NonNullable<DraftMolecule["credit"]> }) {
  const page = compoundPage(credit.url);
  return (
    <Hint>{credit.text}{page && <>: <a href={page} target="_blank" rel="noreferrer noopener">{page}</a></>}</Hint>
  );
}

/** The line that says where a prepared structure came from, for example "From the file methanol.xyz: CH4O". */
export function originOf(where: string, formula: string, warnings: readonly string[]): string {
  const base = `From ${where}: ${formula}`;
  return warnings.length > 0 ? `${base}. ${warnings.join(" ")}` : base;
}

/** A prepared structure of several separate molecules, waiting for the researcher's choice. */
interface PendingChoice { prepared: PreparedOut; fragments: FragmentOut[]; canKeepTogether: boolean; name: string | null; from: string; where: string; reopenSketch: boolean;
  fromFile: boolean; credit?: DraftMolecule["credit"] }

/** A name the SMILES field asks to have looked up; `n` counts the requests, so the same name can be asked again. */
export interface LookupRequest { name: string; n: number }

/** What a name lookup sends to PubChem, or that lookup is off. The form shows it once above its molecules. */
export function LookupNotice({ id }: { id: string }) {
  const api = useApi();
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api.settings() });
  const lookupOff = settings.data?.name_lookup === false;
  return (
    <Hint id={id} role="note">
      {lookupOff ? <>{LOOKUP_OFF_NOTICE} <a href="#/settings">Turn name lookup on in Settings</a>.</> : LOOKUP_NOTICE}</Hint>
  );
}

/** The compounds a lookup found, waiting for a choice; `chosen` is set once the researcher has chosen one. */
interface PendingMatches { query: string; matches: NameMatch[]; fromField: boolean; chosen: NameMatch | null }

export function MoleculeSources({ m, position = 1, onChange, onReplace, onCrystal, lookupRequest = null, noticeId }: { m: DraftMolecule; onChange: (m: DraftMolecule, purpose?: Purpose) => void;
  /** The id of the PubChem notice when the form shows it once above its molecules; without it each molecule shows its own. */
  noticeId?: string;
  /** The molecule's number in the form, for the question that asks before a structure is replaced. */
  position?: number;
  /** Replaces this molecule by several rows, one for each separate molecule of a structure. */
  onReplace: (molecules: DraftMolecule[]) => void; lookupRequest?: LookupRequest | null;
  /** Takes a crystal from the 3D editor, which the form for crystals computes. */
  onCrystal?: (record: StructureRecord, name: string | null) => void }) {
  const api = useApi();
  const ids = { name: useId(), file: useId(), pdb: useId() };
  const [query, setQuery] = useState("");
  const [sketching, setSketching] = useState(false);
  // What the 3D editor opens, while it is open: the structure in the field, or an empty one.
  const [editing, setEditing] = useState<EditorSessionIn | null>(null);
  const [editorProblem, setEditorProblem] = useState<string | null>(null);
  // The MOL block of the structure already in the field, drawn by the service, for the sketcher to open with.
  const [sketchStart, setSketchStart] = useState<string | undefined>(undefined);
  const [opening, setOpening] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const [pending, setPending] = useState<PendingMatches | null>(null);
  const [choice, setChoice] = useState<PendingChoice | null>(null);
  const [fileProblem, setFileProblem] = useState<string | null>(null);
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api.settings() });
  // Lookup is offered only once the settings say it is on, so no name can be sent on a guess.
  const lookupOn = settings.data?.name_lookup === true;
  const [pdbId, setPdbId] = useState("");
  const [pdbProblem, setPdbProblem] = useState<string | null>(null);
  const [fetching, setFetching] = useState(false);
  // A PDB entry opens in the 3D editor, as a protein file does; nothing is sent for an ID of the wrong form.
  const fetchEntry = async () => {
    const id = pdbId.trim();
    setPdbProblem(null);
    if (!PDB_ID.test(id)) {
      setPdbProblem(`"${id}" is not a PDB ID. A PDB ID has four characters and starts with a digit, such as 1L2Y.`);
      return;
    }
    setFetching(true);
    try {
      const entry = await api.fetchPdbEntry(id);
      clearFile();
      setEditing({ file: { name: entry.file_name, text: entry.text } });
    } catch (error) {
      setPdbProblem(fetchProblem(error));
    } finally {
      setFetching(false);
    }
  };
  // `name` is the structure's own name (a file's name without its extension), or null for a
  // drawing, which is named by its formula; `from` says where the name came from (draft.ts,
  // withArrivingName, has the rule).
  const prepare = useMutation({
    mutationFn: ({ body }: { body: PrepareIn; source: string; name: string | null; from: string; where: string; fromFile?: boolean;
      credit?: DraftMolecule["credit"] }) => api.prepareMolecule(body),
    onSuccess: (p, { name, from, where, source, fromFile = false, credit }) => {
      const fragments = p.fragments ?? [];
      if (fragments.length > 1) {
        setChoice({ prepared: p, fragments, canKeepTogether: p.together_geometry === true, name, from, where,
          reopenSketch: source === "The drawing", fromFile, credit });
        return;
      }
      keepTogether(p, name, from, where, fromFile, credit);
    } });
  // A structure that does not come from the chosen file replaces it, so the file input no longer names a file.
  const clearFile = () => { if (fileInput.current) fileInput.current.value = ""; setFileName(null); };
  const keepTogether = (p: PreparedOut, name: string | null, from: string, where: string, fromFile: boolean,
    credit?: DraftMolecule["credit"]) => {
    if (p.xyz === null || p.molecule === null) return; // no shared 3D frame: the choice never offers this
    if (!fromFile) clearFile();
    const named = withArrivingName(m, name ?? p.formula, from);
    onChange({ ...named, kind: "xyz", text: p.xyz, charge: String(p.molecule.charge ?? 0),
      origin: originOf(where, p.formula, p.warnings), credit, edit: undefined });
  };
  // A lookup changes nothing: the matches wait for a choice, and the structure already in the
  // field is replaced only after the researcher also confirms (unless the field held only the name).
  const lookup = useMutation({ mutationFn: ({ q }: { q: string; fromField: boolean }) => api.lookupName(q),
    onSuccess: (r: NameLookupOut, { q, fromField }) => setPending({ query: q, matches: r.matches, fromField, chosen: null }) });
  const applyMatch = (r: NameMatch) => {
    clearFile();
    const credit = { text: r.attribution, url: r.url };
    onChange({ ...withArrivingName(m, r.title, "PubChem"), kind: "smiles", text: r.smiles, charge: "",
      origin: `From PubChem: ${r.title} (${r.formula})`, credit, edit: undefined });
    // A compound with a dot in its SMILES string (a salt, a hydrate) is several molecules: the
    // service finds them and the researcher chooses, as for a drawing.
    if (r.smiles.includes(".")) {
      prepare.mutate({ source: "PubChem", name: r.title, from: "PubChem", where: `PubChem's answer for ${r.title}`, credit,
        body: { format: "smiles", text: r.smiles, name: r.title } });
    }
  };
  const holdsStructure = m.text.trim() !== "";
  // The SMILES field offers a lookup when its text reads as a name; each request runs once.
  const handled = useRef(0);
  useEffect(() => {
    if (lookupRequest === null || lookupRequest.n === handled.current || !lookupOn) return;
    handled.current = lookupRequest.n;
    setQuery(lookupRequest.name);
    lookup.mutate({ q: lookupRequest.name, fromField: true });
  }, [lookupRequest, lookupOn, lookup]);
  // The name the service writes into a prepared structure: the one the job will use.
  const keptName = (incoming: string | null) => (m.nameTyped && m.name.trim() !== "" ? m.name.trim() : incoming);
  const readFile = async (file: File) => {
    setFileProblem(null);
    prepare.reset();
    if (file.size <= MAX_EDITOR_FILE_BYTES) {
      const text = await file.text();
      if (opensInEditor(file.name, text)) {
        // Proteins and crystals keep their residues or lattice in the 3D editor, which writes
        // the structure back to the form.
        setEditing({ file: { name: file.name, text } });
        return;
      }
    }
    if (/\.(system|qmmm)\.json$/i.test(file.name)) {
      setFileProblem(`${file.name} belongs to a QM/MM job. Choose Protein (QM/MM) at the top of the form, then QM/MM, and add it there.`);
      return;
    }
    const format = formatOf(file.name);
    if (format === null) {
      setFileProblem(`${file.name}: the workbench reads XYZ, MOL, SDF, PDB, mmCIF, CIF, POSCAR and extended XYZ files.`);
      return;
    }
    if (file.size > MAX_FILE_BYTES) {
      setFileProblem(`${file.name} is larger than 1 MB, more than a structure file needs.`);
      return;
    }
    const stem = file.name.replace(/\.[^.]+$/, "");
    prepare.mutate({ source: file.name, name: stem, from: `the file ${file.name}`, where: `the file ${file.name}`, fromFile: true,
      body: { format, text: await file.text(), name: keptName(stem) } });
  };
  // The sketcher opens with the structure in the field: the service turns SMILES or XYZ text into a
  // 2D MOL block (RDKit); an empty field, or text the service cannot read, opens an empty sketcher.
  const openSketcher = async () => {
    setOpening(true);
    let start: string | undefined;
    const text = m.text.trim();
    if (text !== "") {
      try { start = (await api.depictMolblock({ format: m.kind, text, theme: "light" })).molblock; } catch { start = undefined; }
    }
    setSketchStart(start);
    setOpening(false);
    setSketching(true);
  };
  // The 3D editor opens the structure in the field as the service builds it for a job (RDKit adds
  // the hydrogens of a SMILES string and gives it 3D coordinates), with the charge typed in the
  // form; an empty field opens an empty structure. A name the researcher typed is marked as
  // chosen, so an edit that changes the formula keeps it.
  const openEditor = async () => {
    setEditorProblem(null);
    const typedCharge = m.charge.trim();
    if (typedCharge !== "" && !/^[+-]?\d+$/.test(typedCharge)) {
      setEditorProblem("The charge must be a whole number before the 3D editor can open this structure.");
      return;
    }
    const text = m.text.trim();
    if (text === "") {
      setEditing({ structures: [] });
      return;
    }
    setOpening(true);
    try {
      const p = await api.prepareMolecule({ format: m.kind, text, name: m.name.trim() === "" ? null : m.name.trim() });
      if (p.molecule === null) {
        setEditorProblem("This structure holds several molecules with no shared 3D frame. Give each its own row, then open one in the 3D editor.");
        return;
      }
      const charge = typedCharge === "" ? p.molecule.charge : Number(typedCharge);
      setEditing({ structures: [{ ...p.molecule, charge, name_chosen: m.nameTyped === true && m.name.trim() !== "" } as StructureIn] });
    } catch (error) {
      setEditorProblem(`The 3D editor could not open this structure: ${error instanceof ApiError ? error.detail : (error as Error).message}`);
    } finally {
      setOpening(false);
    }
  };
  // A click or an Enter while a lookup is running does nothing, so one name is sent once.
  const startLookup = () => {
    if (!lookupOn || lookup.isPending || query.trim() === "") return;
    lookup.mutate({ q: query, fromField: false });
  };
  // A typed SMILES string with a dot is text until it is prepared, so the researcher asks for it.
  const smilesWithDot = m.kind === "smiles" && m.text.includes(".") && m.text.trim() !== "";
  const useTyped = () => prepare.mutate({ source: "The SMILES string", name: keptName(null), from: "the SMILES string's formula",
    where: "the SMILES string", body: { format: "smiles", text: m.text.trim(), name: keptName(null) } });
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key !== "Enter") return;
    e.preventDefault(); // Enter must not send the whole new-job form
    startLookup();
  };
  const prepareProblem = prepare.error instanceof ApiError
    ? new Error(`${prepare.variables?.source ?? "The structure"}: ${prepare.error.detail}`) : prepare.error;
  return (
    <div className="my-2">
      {smilesWithDot && (
        <div className="my-2 flex flex-wrap items-center gap-2">
          <Button type="button" variant="outline" disabled={prepare.isPending} onClick={useTyped}>Use these molecules</Button>
          <Hint>The dot in this SMILES string separates molecules. The workbench finds them and asks what to do with each.</Hint>
        </div>
      )}
      <div className="mt-3 mb-1.5">
        <p className="mb-1.5 text-[13px] font-medium text-foreground">Or start from</p>
        {/* The native file input is hidden; the Upload a file button opens its dialog. */}
        <input id={ids.file} ref={fileInput} type="file" accept=".xyz,.mol,.sdf,.sd,.pdb,.ent,.cif,.mmcif,.vasp,.poscar,.extxyz,POSCAR,CONTCAR" className="hidden" tabIndex={-1}
          aria-label="Read a structure file (XYZ, MOL, SDF, PDB, mmCIF, CIF, POSCAR or extended XYZ)"
          onChange={(e) => { const f = e.target.files?.[0]; setFileName(f?.name ?? null); if (f) void readFile(f); }} />
        <div className="grid grid-cols-[repeat(auto-fit,minmax(10.5rem,1fr))] gap-2">
          <Button type="button" variant="source" aria-describedby={`${ids.file}-formats`} onClick={() => fileInput.current?.click()}>
            <Upload aria-hidden="true" /> Upload a file</Button>
          <Button type="button" variant="source" disabled={opening} onClick={() => void openSketcher()}>
            <PenLine aria-hidden="true" /> Draw it</Button>
          <Button type="button" variant="source" disabled={opening} onClick={() => void openEditor()}>
            <Box aria-hidden="true" /> Open in the 3D editor</Button>
        </div>
      </div>
      {fileName && <Hint>Chosen file: <span className="font-mono">{fileName}</span></Hint>}
      <Hint id={`${ids.file}-formats`}>Files: XYZ, MOL, SDF or PDB; proteins (PDB, mmCIF) and crystals (CIF, POSCAR, extended XYZ) open in the 3D editor.</Hint>
      <Hint>Structure files and sketches are read on this computer with RDKit; nothing is sent elsewhere.</Hint>
      <div className="my-2 flex flex-wrap items-center gap-2">
        <label htmlFor={ids.name} className="font-medium">Look up a name</label>
        <Input id={ids.name} value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={onKey}
          disabled={!lookupOn} maxLength={200} placeholder="acetaldehyde" className="w-56 flex-1"
          aria-describedby={noticeId ?? `${ids.name}-notice`} />
        <Button type="button" variant="outline" disabled={!lookupOn || query.trim() === "" || lookup.isPending} onClick={startLookup}
          aria-busy={lookup.isPending}>{lookup.isPending ? "Looking up..." : "Look up in PubChem"}</Button>
      </div>
      {noticeId === undefined && <LookupNotice id={`${ids.name}-notice`} />}
      <div className="my-2 flex flex-wrap items-center gap-2">
        <label htmlFor={ids.pdb} className="font-medium">Fetch a PDB entry</label>
        <Input id={ids.pdb} value={pdbId} onChange={(e) => setPdbId(e.target.value)} maxLength={12} placeholder="1L2Y" className="w-28"
          disabled={!lookupOn} aria-describedby={`${ids.pdb}-notice`}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); if (lookupOn && !fetching) void fetchEntry(); } }} />
        <Button type="button" variant="outline" disabled={!lookupOn || pdbId.trim() === "" || fetching} onClick={() => void fetchEntry()}
          aria-busy={fetching}>{fetching ? "Fetching..." : "Fetch from the RCSB"}</Button>
      </div>
      <Hint id={`${ids.pdb}-notice`}>
        {lookupOn ? PDB_FETCH_NOTICE : <>{PDB_FETCH_OFF_NOTICE} <a href="#/settings">Turn lookups on in Settings</a>.</>}</Hint>
      {pdbProblem && <Marking as="p" tone="error" role="alert">{pdbProblem}</Marking>}
      {m.origin && <Hint>{m.origin}</Hint>}
      {m.credit && <OriginCredit credit={m.credit} />}
      {fileProblem && <Marking as="p" tone="error" role="alert">{fileProblem}</Marking>}
      {editorProblem && <Marking as="p" tone="error" role="alert">{editorProblem}</Marking>}
      <ErrorNote error={prepareProblem} />
      {lookup.error && <Marking as="p" tone="error" role="alert">{lookupProblem(lookup.error, query)}</Marking>}
      {choice && (
        <FragmentChoice fragments={choice.fragments} canKeepTogether={choice.canKeepTogether}
          onSeparate={() => { if (!choice.fromFile) clearFile(); onReplace(fromFragments(m, choice.fragments, choice.where, choice.credit)); setChoice(null); }}
          onTogether={() => { keepTogether(choice.prepared, choice.name, choice.from, choice.where, choice.fromFile, choice.credit); setChoice(null); }}
          onBack={() => { if (choice.reopenSketch) setSketching(true); setChoice(null); }} />
      )}
      {pending && pending.chosen === null && (
        <NameMatches matches={pending.matches}
          onChoose={(chosen) => {
            // When the SMILES field itself held the name, there is no structure to replace.
            if (pending.fromField || !holdsStructure) { setPending(null); applyMatch(chosen); } else setPending({ ...pending, chosen });
          }}
          onCancel={() => setPending(null)} />
      )}
      {pending && pending.chosen !== null && (
        <ConfirmDialog title={`Replace the structure in molecule ${position}?`} tone="default" confirm="Replace it" cancel="Keep it"
          body={<>Molecule {position} already holds a structure. Using {pending.chosen.title} ({pending.chosen.formula}) from PubChem replaces it.</>}
          onConfirm={() => applyMatch(pending.chosen!)} onClose={() => setPending(null)} />
      )}
      {editing && (
        <EditorDialog open={editing} onClose={() => setEditing(null)}
          onUse={(edited) => { setEditing(null); clearFile(); onChange(withEditedStructure(m, edited, editedOrigin(edited.log)), edited.purpose); }}
          onUseCrystal={onCrystal && ((record, name) => { setEditing(null); clearFile(); onCrystal(record, name); })}
          onUseAll={(structures) => { setEditing(null); clearFile(); onReplace(sceneMolecules(structures)); }} />
      )}
      {sketching && (
        <SketchDialog initial={sketchStart} onClose={() => setSketching(false)}
          onUse={(molfile) => { setSketching(false); setSketchStart(molfile); // going back from the choice reopens this drawing
            prepare.mutate({ source: "The drawing", name: null, from: "the drawing's formula", where: "the drawing",
              body: { format: "mol", text: molfile, name: keptName(null) } }); }} />
      )}
    </div>
  );
}
