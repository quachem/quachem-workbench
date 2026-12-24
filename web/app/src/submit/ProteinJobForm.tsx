// New job for proteins: prepare a protein from a PDB or mmCIF file, or run QM/MM on a prepared
// system with one or more setups (several make a job set). Each setup is checked as the job would
// check it (POST /qmmm/check) as soon as its files are read, every problem is listed, and Submit
// waits until none remains. A quantum region with a metal shows the metal note. A setup comes from
// the 3D editor, which opens the system and hands back the region chosen with qmregion, or as a file.
import { useMutation, useQueries, useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useState, type FormEvent, type ReactNode } from "react";
import { Field, Hint, Panel } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { SelectBox, SelectBoxItem } from "@/components/ui/select";
import type { ProteinSystem, QmmmSetup } from "../api/types";
import { useApi } from "../app/api-context";
import { EditorDialog } from "../editor/EditorDialog";
import { ErrorNote, Marking } from "../ui/Badges";
import { bytesToBase64 } from "./base64";
import { targetLabel } from "./summary";

export const METAL_NOTE = "Metals are unvalidated. Please check your work.";
export const QMMM_NOTE = "QM/MM is unvalidated. Please check your work.";
const PROVISIONAL = "provisional default";

interface NamedFile { name: string; bytes: Uint8Array }

async function readFiles(list: FileList | null): Promise<NamedFile[]> {
  return Promise.all([...(list ?? [])].map(async (f) => ({ name: f.name, bytes: new Uint8Array(await f.arrayBuffer()) })));
}

function parseJson<T>(file: NamedFile): T | null {
  try {
    return JSON.parse(new TextDecoder().decode(file.bytes)) as T;
  } catch {
    return null;
  }
}

/** A name for a setup from the 3D editor that no other setup of the form has. */
export function setupName(systemName: string, taken: readonly string[]): string {
  const stem = systemName.replace(/(\.system)?\.json$/i, "");
  for (let n = 1; ; n++) {
    const name = `${stem}-region-${n}.qmmm.json`;
    if (!taken.includes(name)) return name;
  }
}

export function ProteinJobForm({ project, projectField, handed }: { project: string;
  /** The New job form's Project list, so the researcher sees and chooses where the job is filed. */
  projectField?: ReactNode; handed?: ProteinSystem | null }) {
  const api = useApi();
  const navigate = useNavigate();
  const targets = useQuery({ queryKey: ["targets"], queryFn: () => api.targets() });
  const methods = useQuery({ queryKey: ["methods"], queryFn: () => api.methods(), staleTime: Infinity });
  const [kind, setKind] = useState<"prepare" | "qmmm">(handed ? "qmmm" : "prepare");
  const [structure, setStructure] = useState<NamedFile | null>(null);
  const [ph, setPh] = useState("7.0");
  const [removeWaters, setRemoveWaters] = useState(false);
  const [forceField, setForceField] = useState("amber-ff14sb-tip3p");
  const handedFile = handed ? { name: "prepared.system.json", bytes: new TextEncoder().encode(JSON.stringify(handed)) } : null;
  const [systemFile, setSystemFile] = useState<NamedFile | null>(handedFile);
  const [setupFiles, setSetupFiles] = useState<NamedFile[]>([]);
  const [choosing, setChoosing] = useState(false);
  const [task, setTask] = useState<"single-point" | "opt">("single-point");
  const [method, setMethod] = useState("wb97x-3c");
  const [boundary, setBoundary] = useState<"rcd" | "z1">("rcd");
  const [radius, setRadius] = useState("5.0");
  const [target, setTarget] = useState("");
  const system = systemFile ? parseJson<ProteinSystem>(systemFile) : null;
  const setups = setupFiles.map((f) => ({ name: f.name, setup: parseJson<QmmmSetup>(f) }));
  const radiusValue = Number(radius);
  const checks = useQueries({ queries: kind === "qmmm" && system ? setups.map(({ name, setup }) => ({
    queryKey: ["qmmm-check", systemFile?.name, name, setup, radiusValue],
    queryFn: () => api.checkQmmm({ system, setup: setup!, movable_radius_angstrom: radiusValue }),
    enabled: setup !== null && Number.isFinite(radiusValue), retry: false,
  })) : [] });
  const problems: string[] = [];
  if (kind === "prepare") {
    if (!structure) problems.push("Choose a PDB or mmCIF file to prepare.");
    const value = Number(ph);
    if (!(value >= 0 && value <= 14)) problems.push("The pH must be a number from 0 to 14.");
  } else {
    if (!systemFile) problems.push("Choose the protein system file (ProteinSystem JSON).");
    else if (!system) problems.push(`${systemFile.name} is not JSON.`);
    if (setupFiles.length === 0) problems.push("Choose at least one setup file (QmmmSetup JSON).");
    setups.forEach(({ name, setup }, i) => {
      if (!setup) problems.push(`${name} is not JSON.`);
      for (const p of checks[i]?.data?.problems ?? []) problems.push(`${name}: ${p}`);
      if (checks[i]?.error) problems.push(`${name}: ${(checks[i]!.error as Error).message}`);
    });
    if (!(radiusValue >= 0 && radiusValue <= 20)) problems.push("The movable radius must be a number from 0 to 20 Å.");
  }
  const metal = checks.some((c) => c.data?.metal_note);
  const openShell = [...new Set(checks.flatMap((c) => c.data?.open_shell_note ? [c.data.open_shell_note] : []))];
  const chosenTarget = target || targets.data?.find((t) => t.config.kind !== "stub")?.name || "local";
  const submit = useMutation({
    mutationFn: () => {
      const files: Record<string, string> = {};
      let toml: string;
      if (kind === "prepare") {
        files[structure!.name] = bytesToBase64(structure!.bytes);
        toml = `[prepare]\nstructure = ${JSON.stringify(structure!.name)}\nph = ${Number(ph)}\n` +
          `remove_waters = ${removeWaters}\nforce_field = ${JSON.stringify(forceField)}\n`;
      } else {
        files[systemFile!.name] = bytesToBase64(systemFile!.bytes);
        for (const f of setupFiles) files[f.name] = bytesToBase64(f.bytes);
        toml = `[qmmm]\nsetup = [${setupFiles.map((f) => JSON.stringify(f.name)).join(", ")}]\n` +
          `system = ${JSON.stringify(systemFile!.name)}\n` +
          `task = "${task}"\nmethod = ${JSON.stringify(method)}\nboundary_charges = "${boundary}"\n` +
          `movable_radius_angstrom = ${radiusValue}\n`;
      }
      return api.submit({ project, input_toml: toml, script_files: files, target: chosenTarget, priority: 0 });
    },
    onSuccess: (out) => void navigate(out.set_id
      ? { to: "/sets/$setId", params: { setId: out.set_id } }
      : { to: "/jobs/$jobId", params: { jobId: out.jobs[0]!.job_id } }),
  });
  const [tried, setTried] = useState(false);
  const send = (e: FormEvent) => {
    e.preventDefault();
    setTried(true);
    if (problems.length === 0) submit.mutate();
  };
  return (<>
    <form onSubmit={send} aria-labelledby="protein-title" noValidate>
      <Panel aria-labelledby="protein-title">
        <h2 id="protein-title" className="mb-3">Protein job</h2>
        {projectField}
        <SegmentedControl label="What the job does" name="protein-kind" className="mb-3" value={kind}
          options={[{ value: "prepare", label: "Prepare a protein" }, { value: "qmmm", label: "QM/MM" }]}
          onChange={setKind} />
        {kind === "prepare" ? (<>
          <Field label="Structure file (PDB or mmCIF)">
            <input type="file" accept=".pdb,.cif" aria-label="Structure file"
              onChange={async (e) => setStructure((await readFiles(e.target.files))[0] ?? null)} /></Field>
          <Field label="pH" hint={`7.0 is a ${PROVISIONAL}. PROPKA's pKa values decide each residue's state at this pH.`}>
            <Input value={ph} onChange={(e) => setPh(e.target.value)} inputMode="decimal" className="w-24" aria-label="pH" /></Field>
          <label className="mb-2 flex items-center gap-2"><input type="checkbox" checked={removeWaters}
            onChange={(e) => setRemoveWaters(e.target.checked)} />Remove the crystal waters</label>
          <Field label="Force field" hint={`Amber ff14SB with TIP3P is the ${PROVISIONAL}.`}>
            <SelectBox value={forceField} onValueChange={setForceField}>
              <SelectBoxItem value="amber-ff14sb-tip3p">Amber ff14SB with TIP3P</SelectBoxItem>
              <SelectBoxItem value="amber-ff19sb-tip3p">Amber ff19SB with TIP3P</SelectBoxItem>
            </SelectBox></Field>
          <Hint>The preparation removes ligands and cofactors, and keeps water and ions.</Hint>
        </>) : (<>
          {handed && systemFile === handedFile
            ? <p>System: the prepared structure from the preparation job ({handed.atoms.length} atoms).</p>
            : <Field label="Protein system (ProteinSystem JSON)">
                <input type="file" accept=".json" aria-label="Protein system file"
                  onChange={async (e) => setSystemFile((await readFiles(e.target.files))[0] ?? null)} /></Field>}
          <Field label="Setups (QmmmSetup JSON)" hint="Each setup names the quantum atoms, their charge and multiplicity. Several setups make a job set.">
            <input type="file" accept=".json" multiple aria-label="Setup files"
              onChange={async (e) => setSetupFiles(await readFiles(e.target.files))} /></Field>
          <Button type="button" variant="outline" className="my-2" disabled={!system} onClick={() => setChoosing(true)}>Choose the quantum region in the 3D editor</Button>
          {setupFiles.length > 0 && <ul className="my-1 list-none p-0 text-sm">{setupFiles.map((f) => (
            <li key={f.name} className="flex items-center gap-2"><span className="font-mono">{f.name}</span>
              <Button type="button" size="sm" variant="ghost" onClick={() => setSetupFiles((all) => all.filter((x) => x !== f))}>Remove</Button></li>))}</ul>}
          <SegmentedControl label="Task" name="qmmm-task" className="my-2" value={task}
            options={[{ value: "single-point", label: "Single point" }, { value: "opt", label: "Optimisation" }]} onChange={setTask} />
          <Field label="Method" hint={`ωB97X-3c is the ${PROVISIONAL} for the quantum region.`}>
            <SelectBox value={method} onValueChange={setMethod}>
              {(methods.data?.methods ?? [{ name: "wb97x-3c", display: "ωB97X-3c" }]).map((m) =>
                <SelectBoxItem key={m.name} value={m.name}>{m.display}</SelectBoxItem>)}
            </SelectBox></Field>
          <Field label="Boundary charges" hint={`RCD is the ${PROVISIONAL}; Z1 removes the charge of each classical atom bonded to the quantum region.`}>
            <SelectBox value={boundary} onValueChange={(v) => setBoundary(v as "rcd" | "z1")}>
              <SelectBoxItem value="rcd">RCD (redistributed charge and dipole)</SelectBoxItem>
              <SelectBoxItem value="z1">Z1</SelectBoxItem>
            </SelectBox></Field>
          <Field label="Movable radius (Å)" hint={`5.0 Å is the ${PROVISIONAL}: whole residues and waters within it move in an optimisation.`}>
            <Input value={radius} onChange={(e) => setRadius(e.target.value)} inputMode="decimal" className="w-24" aria-label="Movable radius" /></Field>
          {checks.map((c, i) => c.data && (
            <p key={setupFiles[i]!.name} className="my-1">{setupFiles[i]!.name}: {c.data.problems.length === 0
              ? `the setup can run (${c.data.boundary_bonds.length} cut bonds, ${c.data.movable_atoms.length} movable atoms).`
              : `${c.data.problems.length} problem${c.data.problems.length === 1 ? "" : "s"}.`}</p>))}
        </>)}
        <Field label="Target">
          <SelectBox value={chosenTarget} onValueChange={setTarget}>
            {(targets.data ?? []).filter((t) => t.config.kind !== "stub").map((t) =>
              <SelectBoxItem key={t.name} value={t.name}>{targetLabel(t)}</SelectBoxItem>)}
          </SelectBox></Field>
        <Hint>The target needs an engine image with the QM/MM layer (cpu-full or gpu-full).</Hint>
        <Marking as="p" tone="warning" role="note">{QMMM_NOTE}</Marking>
        {metal && <Marking as="p" tone="warning" role="note" data-testid="metal-note">{METAL_NOTE}</Marking>}
        {openShell.map((n) => <Marking key={n} as="p" tone="warning" role="note" data-testid="open-shell-note">{n}</Marking>)}
        {(tried || kind === "qmmm") && problems.length > 0 && (
          <Marking as="ul" tone="error" role="alert" className="list-disc pl-8">{problems.map((p) => <li key={p}>{p}</li>)}</Marking>)}
        <ErrorNote error={submit.error} />
        <Button className="mt-3" disabled={submit.isPending || (kind === "qmmm" && problems.length > 0)}>Submit</Button>
      </Panel>
    </form>
    {choosing && systemFile && (
      <EditorDialog open={{ file: { name: systemFile.name, text: new TextDecoder().decode(systemFile.bytes) } }} onClose={() => setChoosing(false)}
        onUseSetup={(setup) => {
          setChoosing(false);
          setSetupFiles((all) => [...all, { name: setupName(systemFile.name, all.map((f) => f.name)), bytes: new TextEncoder().encode(setup) }]);
        }} />)}
  </>);
}
