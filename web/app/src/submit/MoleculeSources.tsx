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
import { ApiError } from "../api/port";
import type { FragmentOut, NameLookupOut, NameMatch, PrepareIn, PreparedOut } from "../api/types";
import { useApi } from "../app/api-context";
import { ErrorNote, Marking } from "../ui/Badges";
import { ConfirmDialog } from "../ui/Dialog";
import { fromFragments, withArrivingName, type DraftMolecule } from "./draft";
import { FragmentChoice } from "./FragmentChoice";
import { compoundPage, NameMatches } from "./NameMatches";
import { SketchDialog } from "./SketchDialog";

export { compoundPage };

export const FILE_FORMATS: Record<string, PrepareIn["format"]> = {
  xyz: "xyz", mol: "mol", sdf: "sdf", sd: "sdf", pdb: "pdb", ent: "pdb",
};

/** The service reads structure files of up to 1,000,000 characters. */
export const MAX_FILE_BYTES = 1_000_000;

export const LOOKUP_NOTICE = "Looking a name up sends the name you type to PubChem (NCBI, the US National " +
  "Library of Medicine) over HTTPS, to find its structure. SMILES strings, sketches and " +
  "structure files stay on this computer. You can turn name lookup off in Settings.";
export const LOOKUP_OFF_NOTICE = "Name lookup is turned off, so no name is sent to PubChem.";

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

/** The note under a structure that came from a lookup. Every field is shown as text. */
export function LookupOrigin({ found }: { found: NameMatch }) {
  const page = compoundPage(found.url);
  return (
    <Hint>{found.title} ({found.formula}). {found.attribution}
      {page && <>: <a href={page} target="_blank" rel="noreferrer noopener">{page}</a></>}</Hint>
  );
}

/** A prepared structure of several separate molecules, waiting for the researcher's choice. */
interface PendingChoice { prepared: PreparedOut; fragments: FragmentOut[]; canKeepTogether: boolean; name: string | null; from: string; where: string; reopenSketch: boolean }

/** A name the SMILES field asks to have looked up; `n` counts the requests, so the same name can be asked again. */
export interface LookupRequest { name: string; n: number }

/** The compounds a lookup found, waiting for a choice; `chosen` is set once the researcher has chosen one. */
interface PendingMatches { query: string; matches: NameMatch[]; fromField: boolean; chosen: NameMatch | null }

export function MoleculeSources({ m, position = 1, onChange, onReplace, lookupRequest = null }: { m: DraftMolecule; onChange: (m: DraftMolecule) => void;
  /** The molecule's number in the form, for the question that asks before a structure is replaced. */
  position?: number;
  /** Replaces this molecule by several rows, one for each separate molecule of a structure. */
  onReplace: (molecules: DraftMolecule[]) => void; lookupRequest?: LookupRequest | null }) {
  const api = useApi();
  const ids = { name: useId(), file: useId() };
  const [query, setQuery] = useState("");
  const [sketching, setSketching] = useState(false);
  // The MOL block of the structure already in the field, drawn by the service, for the sketcher to open with.
  const [sketchStart, setSketchStart] = useState<string | undefined>(undefined);
  const [opening, setOpening] = useState(false);
  const [found, setFound] = useState<NameMatch | null>(null);
  const [pending, setPending] = useState<PendingMatches | null>(null);
  const [choice, setChoice] = useState<PendingChoice | null>(null);
  const [fileProblem, setFileProblem] = useState<string | null>(null);
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api.settings() });
  // Lookup is offered only once the settings say it is on, so no name can be sent on a guess.
  const lookupOn = settings.data?.name_lookup === true;
  const lookupOff = settings.data?.name_lookup === false;
  // `name` is the structure's own name (a file's name without its extension), or null for a
  // drawing, which is named by its formula; `from` says where the name came from (draft.ts,
  // withArrivingName, has the rule).
  const prepare = useMutation({
    mutationFn: ({ body }: { body: PrepareIn; source: string; name: string | null; from: string; where: string }) => api.prepareMolecule(body),
    onSuccess: (p, { name, from, where, source }) => {
      if (source !== "PubChem") setFound(null);
      const fragments = p.fragments ?? [];
      if (fragments.length > 1) {
        setChoice({ prepared: p, fragments, canKeepTogether: p.together_geometry === true, name, from, where,
          reopenSketch: source === "The drawing" });
        return;
      }
      keepTogether(p, name, from);
    } });
  const keepTogether = (p: PreparedOut, name: string | null, from: string) => {
    if (p.xyz === null || p.molecule === null) return; // no shared 3D frame: the choice never offers this
    const named = withArrivingName(m, name ?? p.formula, from);
    onChange({ ...named, kind: "xyz", text: p.xyz, charge: String(p.molecule.charge ?? 0),
      origin: `${p.formula}. ${p.warnings.join(" ")}`.trim() });
  };
  // A lookup changes nothing: the matches wait for a choice, and the structure already in the
  // field is replaced only after the researcher also confirms (unless the field held only the name).
  const lookup = useMutation({ mutationFn: ({ q }: { q: string; fromField: boolean }) => api.lookupName(q),
    onSuccess: (r: NameLookupOut, { q, fromField }) => setPending({ query: q, matches: r.matches, fromField, chosen: null }) });
  const applyMatch = (r: NameMatch) => {
    setFound(r);
    onChange({ ...withArrivingName(m, r.title, "PubChem"), kind: "smiles", text: r.smiles, charge: "", origin: undefined });
    // A compound with a dot in its SMILES string (a salt, a hydrate) is several molecules: the
    // service finds them and the researcher chooses, as for a drawing.
    if (r.smiles.includes(".")) {
      prepare.mutate({ source: "PubChem", name: r.title, from: "PubChem", where: `PubChem's answer for ${r.title}`,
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
    const format = formatOf(file.name);
    if (format === null) {
      setFileProblem(`${file.name}: the workbench reads XYZ, MOL, SDF and PDB files.`);
      return;
    }
    if (file.size > MAX_FILE_BYTES) {
      setFileProblem(`${file.name} is larger than 1 MB, more than a structure file needs.`);
      return;
    }
    const stem = file.name.replace(/\.[^.]+$/, "");
    prepare.mutate({ source: file.name, name: stem, from: `the file ${file.name}`, where: `the file ${file.name}`,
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
      <div className="my-2 flex flex-wrap items-center gap-2">
        <label htmlFor={ids.file} className="font-medium">Read a structure file (XYZ, MOL, SDF or PDB)</label>
        <input id={ids.file} type="file" accept=".xyz,.mol,.sdf,.sd,.pdb,.ent" className="max-w-full text-[13px] text-text2 file:mr-3 file:h-8 file:cursor-pointer file:rounded-md file:border file:border-input file:bg-surface file:px-3 file:font-medium file:text-foreground hover:file:bg-head"
          onChange={(e) => { const f = e.target.files?.[0]; if (f) void readFile(f); }} />
        <Button type="button" variant="outline" disabled={opening} onClick={() => void openSketcher()}>Draw it</Button>
      </div>
      <Hint>Structure files and sketches are read on this computer with RDKit; nothing is sent elsewhere.</Hint>
      <div className="my-2 flex flex-wrap items-center gap-2">
        <label htmlFor={ids.name} className="font-medium">Look up a name</label>
        <Input id={ids.name} value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={onKey}
          disabled={!lookupOn} maxLength={200} placeholder="for example, acetaldehyde" className="w-56 flex-1"
          aria-describedby={`${ids.name}-notice`} />
        <Button type="button" variant="outline" disabled={!lookupOn || query.trim() === "" || lookup.isPending} onClick={startLookup}
          aria-busy={lookup.isPending}>{lookup.isPending ? "Looking up..." : "Look up in PubChem"}</Button>
      </div>
      <Hint id={`${ids.name}-notice`} role="note">
        {lookupOff ? <>{LOOKUP_OFF_NOTICE} <a href="#/settings">Turn name lookup on in Settings</a>.</> : LOOKUP_NOTICE}</Hint>
      {found && <LookupOrigin found={found} />}
      {m.origin && <Hint>{m.origin}</Hint>}
      {fileProblem && <Marking as="p" tone="error" role="alert">{fileProblem}</Marking>}
      <ErrorNote error={prepareProblem} />
      {lookup.error && <Marking as="p" tone="error" role="alert">{lookupProblem(lookup.error, query)}</Marking>}
      {choice && (
        <FragmentChoice fragments={choice.fragments} canKeepTogether={choice.canKeepTogether}
          onSeparate={() => { onReplace(fromFragments(m, choice.fragments, choice.where)); setChoice(null); }}
          onTogether={() => { keepTogether(choice.prepared, choice.name, choice.from); setChoice(null); }}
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
      {sketching && (
        <SketchDialog initial={sketchStart} onClose={() => setSketching(false)}
          onUse={(molfile) => { setSketching(false); setSketchStart(molfile); // going back from the choice reopens this drawing
            prepare.mutate({ source: "The drawing", name: null, from: "the drawing's formula", where: "the drawing",
              body: { format: "mol", text: molfile, name: keptName(null) } }); }} />
      )}
    </div>
  );
}
