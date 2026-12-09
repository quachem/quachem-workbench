// "Your script" in the New job form's Calculation section: a starter template, the code editor, the
// script's file name, upload and save, the input files, the device and the time limit. The service
// checks the script and its inputs again (core/script.py); scriptProblems (draft.ts) gives the same
// limits in words before the form is sent.
import { useQuery } from "@tanstack/react-query";
import { FileUp, Plus, Save, X } from "lucide-react";
import { lazy, Suspense, useId, useRef, useState } from "react";
import { Field, Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { SelectBox, SelectBoxItem } from "@/components/ui/select";
import type { ScriptTemplateOut } from "../api/types";
import { useApi } from "../app/api-context";
import { fileSize } from "../format/size";
import { ConfirmDialog } from "../ui/Dialog";
import { downloadText } from "../ui/download";
import { readFileBase64, utf8Length } from "./base64";
import { INPUTS_MAX_BYTES, SCRIPT_MAX_BYTES } from "./draft";
import type { ScriptDraft, ScriptInputFile } from "./jobInput";

const ScriptEditor = lazy(() => import("./ScriptEditor"));

/** The script as a template gives it: its text, its file name and the device it is written for. */
export function fromTemplate(script: ScriptDraft, t: ScriptTemplateOut): ScriptDraft {
  return { ...script, text: t.text, fileName: t.file_name, device: t.device };
}

/** Input files added to the list; a file with the name of one already there replaces it. */
export function withInputs(inputs: readonly ScriptInputFile[], added: readonly ScriptInputFile[]): ScriptInputFile[] {
  const names = new Set(added.map((a) => a.name));
  return [...inputs.filter((i) => !names.has(i.name)), ...added];
}

/** The hours field's text as minutes: empty is null (the default), and text that is not a number of hours is NaN,
 *  which the form's checks name. */
export function hoursToMinutes(text: string): number | null {
  const t = text.trim();
  if (t === "") return null;
  const hours = Number(t);
  return Number.isFinite(hours) && /^\d*\.?\d+$/.test(t) ? Math.round(hours * 60) : Number.NaN;
}

export function ScriptStep({ value, onChange }: { value: ScriptDraft; onChange: (script: ScriptDraft) => void }) {
  const api = useApi();
  const templates = useQuery({ queryKey: ["script-templates"], queryFn: () => api.scriptTemplates(), staleTime: Infinity });
  const [pending, setPending] = useState<ScriptTemplateOut | null>(null);
  const [chosen, setChosen] = useState<ScriptTemplateOut | null>(null);
  const [hours, setHours] = useState(value.timeLimitMinutes === null ? "" : String(value.timeLimitMinutes / 60));
  const [readProblem, setReadProblem] = useState<string | null>(null);
  const scriptFile = useRef<HTMLInputElement>(null);
  const inputFiles = useRef<HTMLInputElement>(null);
  const ids = { editor: useId(), keys: useId(), size: useId() };
  const apply = (t: ScriptTemplateOut) => { setChosen(t); onChange(fromTemplate(value, t)); };
  const choose = (id: string) => {
    const t = templates.data?.find((x) => x.id === id);
    if (!t) return;
    if (value.text.trim() === "") apply(t);
    else setPending(t);
  };
  const save = () => downloadText(value.fileName, value.text, "text/x-python");
  const readScript = async (file: File) => {
    setReadProblem(null);
    try {
      onChange({ ...value, fileName: file.name, text: await file.text() });
    } catch {
      setReadProblem(`The browser could not read ${file.name}.`);
    }
  };
  const addInputs = async (files: File[]) => {
    setReadProblem(null);
    try {
      const read = await Promise.all(files.map(async (f) => ({ name: f.name, ...(await readFileBase64(f)) })));
      onChange({ ...value, inputs: withInputs(value.inputs, read) });
    } catch {
      setReadProblem("The browser could not read one of the input files.");
    }
  };
  const total = value.inputs.reduce((sum, i) => sum + i.bytes, 0);
  const size = utf8Length(value.text);
  return (
    <div>
      <Field label="Start from a template" hint={chosen ? chosen.description
        : "Each template runs one of the presets as a script. Its method and basis set are examples to change."} className="max-w-md">
        <SelectBox value="" placeholder="Choose a template" onValueChange={choose}>
          {(templates.data ?? []).map((t) => <SelectBoxItem key={t.id} value={t.id}>{t.title}</SelectBoxItem>)}
        </SelectBox></Field>

      <Field label="Script file name" hint="The name the job keeps the script under. It ends in .py." className="max-w-md">
        <Input value={value.fileName} spellCheck={false} onChange={(e) => onChange({ ...value, fileName: e.target.value })} /></Field>

      <div className="my-2.5 flex flex-col gap-1.5">
        <span id={ids.editor} className="text-[13px] font-medium text-foreground">Script</span>
        <Suspense fallback={<p className="my-2 text-muted-foreground">Loading the editor…</p>}>
          <ScriptEditor value={value.text} label="Script" describedBy={`${ids.keys} ${ids.size}`}
            onChange={(text) => onChange({ ...value, text })} onSave={save} />
        </Suspense>
        <Hint id={ids.keys}>Tab indents by four spaces. Press Escape, then Tab, to leave the editor. Ctrl+S saves the script to a file.</Hint>
        <Hint id={ids.size}>{fileSize(size)} of the {fileSize(SCRIPT_MAX_BYTES)} a script can hold.</Hint>
      </div>
      {/* The native file inputs are hidden; the buttons open their dialogs. */}
      <input ref={scriptFile} type="file" accept=".py,text/x-python" className="hidden" tabIndex={-1} aria-label="Read a Python script"
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void readScript(f); }} />
      <div className="flex flex-wrap gap-2">
        <Button type="button" variant="outline" onClick={() => scriptFile.current?.click()}><FileUp aria-hidden="true" /> Upload a .py file</Button>
        <Button type="button" variant="outline" disabled={value.text === ""} onClick={save}><Save aria-hidden="true" /> Save to a file</Button>
      </div>

      <fieldset className="mt-4 mb-0 min-w-0 border-0 p-0">
        <legend className="mb-1.5 font-medium">Input files</legend>
        <Hint className="mb-2">Files the script reads, such as starting structures or tables. The script finds each one under its name with qcw_script.input_path.</Hint>
        {value.inputs.length > 0 && (
          <ul className="my-2 flex list-none flex-col divide-y divide-dashed divide-border p-0">
            {value.inputs.map((input) => (
              <li key={input.name} className="flex items-center gap-3 py-1.5">
                <span className="mono min-w-0 flex-1 truncate">{input.name}</span>
                <span className="text-xs text-muted-foreground">{fileSize(input.bytes)}</span>
                <Button type="button" variant="ghost" size="icon-sm" aria-label={`Remove ${input.name}`}
                  onClick={() => onChange({ ...value, inputs: value.inputs.filter((i) => i.name !== input.name) })}><X aria-hidden="true" /></Button>
              </li>
            ))}
          </ul>
        )}
        <input ref={inputFiles} type="file" multiple className="hidden" tabIndex={-1} aria-label="Read input files"
          onChange={(e) => { const fs = [...(e.target.files ?? [])]; e.target.value = ""; if (fs.length) void addInputs(fs); }} />
        <div className="flex flex-wrap items-center gap-3">
          <Button type="button" variant="outline" onClick={() => inputFiles.current?.click()}><Plus aria-hidden="true" /> Add input files</Button>
          <Hint as="span">{value.inputs.length === 1 ? "1 file" : `${value.inputs.length} files`}, {fileSize(total)} of {fileSize(INPUTS_MAX_BYTES)} in all, at most 20 files.</Hint>
        </div>
        {readProblem && <p role="alert" className="my-2 text-error">{readProblem}</p>}
      </fieldset>

      <div className="mt-4 grid gap-x-6 @min-[640px]:grid-cols-2">
        <div className="my-2.5 flex flex-col gap-1.5">
          <span className="text-[13px] font-medium text-foreground">Run on</span>
          <SegmentedControl label="Run on" name="script-device" value={value.device}
            options={[{ value: "cpu", label: "CPU" }, { value: "gpu", label: "GPU" }]}
            onChange={(device) => onChange({ ...value, device })} />
        </div>
        <div data-provisional-defaults={value.timeLimitMinutes === null ? "" : undefined}>
          <Field label="Stop after (hours)" hint="The workbench stops the script after this time. Left empty, it stops after one day, a provisional default chosen as a safety stop, not a measured figure. At most 168 hours.">
            <Input value={hours} inputMode="decimal" placeholder="24" className="w-24"
              onChange={(e) => { setHours(e.target.value); onChange({ ...value, timeLimitMinutes: hoursToMinutes(e.target.value) }); }} /></Field>
        </div>
      </div>

      {pending && (
        <ConfirmDialog title="Replace your script?" tone="default" confirm="Replace it" cancel="Keep my script"
          body={<>The editor holds a script. Starting from the template {pending.title} replaces its text and its file name.</>}
          onConfirm={() => apply(pending)} onClose={() => setPending(null)} />
      )}
    </div>
  );
}
