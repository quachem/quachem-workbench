// Every component in each of its states, on one page, for checking the design by eye in both
// themes. Development builds only: the router adds #/design when import.meta.env.PROD is false,
// so the shipped bundle leaves this page out.
import { useState, type ReactNode } from "react";
import { Box, PenLine, Plus, Trash2, Upload } from "lucide-react";
import { Facts, Field, Fieldset, Hint, Panel, PanelActions, PanelHead } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { DateTimePicker } from "@/components/ui/date-time-picker";
import { Input } from "@/components/ui/input";
import { Kbd } from "@/components/ui/kbd";
import { SelectBox, SelectBoxItem } from "@/components/ui/select";
import { OptionCard } from "@/components/ui/option-card";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Textarea } from "@/components/ui/textarea";
import { Marking, StatusBadge, type StatusTone } from "../ui/Badges";
import { BellButton } from "../app/NotificationBell";

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid items-center gap-3 border-t border-dashed border-border py-3 first-of-type:border-t-0 md:grid-cols-[9rem_1fr]">
      <p className="eyebrow m-0">{label}</p>
      <div className="flex flex-wrap items-center gap-3">{children}</div>
    </div>
  );
}

const TONES: [StatusTone, string][] = [["ok", "Finished"], ["busy", "Running"], ["idle", "Queued"], ["review", "Waiting for approval"],
  ["warning", "Last known"], ["error", "Failed"], ["standin", "Stand-in data"]];

export function DesignGallery() {
  const [kind, setKind] = useState<"smiles" | "xyz">("smiles");
  const [axis, setAxis] = useState("nm");
  const [task, setTask] = useState("opt-freq");
  const [on, setOn] = useState(true);
  const [ring, setRing] = useState(0);
  const [method, setMethod] = useState("r2scan");
  const [device, setDevice] = useState("auto");
  const [start, setStart] = useState("");
  return (
    <section aria-labelledby="design-title">
      <h1 id="design-title" className="mb-1">Components</h1>
      <Hint className="mb-4">Every component in each state. Switch the theme in the header to check the other.</Hint>

      <Panel aria-label="Buttons">
        <h2>Buttons</h2>
        <Row label="Primary">
          <Button>Submit</Button><Button><Plus aria-hidden="true" /> New job</Button><Button size="sm">Small</Button><Button disabled>Disabled</Button>
        </Row>
        <Row label="Secondary">
          <Button variant="outline"><Plus aria-hidden="true" /> Add another molecule</Button><Button variant="outline"><Upload aria-hidden="true" /> With an icon</Button>
          <Button variant="outline" size="sm">Small</Button><Button variant="outline" disabled>Disabled</Button>
        </Row>
        <Row label="Ghost">
          <Button variant="ghost">Cancel</Button><Button variant="ghost" size="sm">Small</Button><Button variant="ghost" disabled>Disabled</Button>
        </Row>
        <Row label="Destructive">
          <Button variant="destructive"><Trash2 aria-hidden="true" /> Remove target</Button><Button variant="destructive" size="sm">Reject</Button>
        </Row>
        <Row label="Source">
          <div className="grid min-w-0 flex-1 grid-cols-[repeat(auto-fit,minmax(10.5rem,1fr))] gap-2">
            <Button variant="source"><Upload aria-hidden="true" /> Upload a file</Button>
            <Button variant="source"><PenLine aria-hidden="true" /> Draw it</Button>
            <Button variant="source" disabled><Box aria-hidden="true" /> Open in the 3D editor</Button>
          </div>
        </Row>
        <Row label="Link and keys"><Button variant="link">A link button</Button><Kbd>?</Kbd><Kbd>g j</Kbd></Row>
      </Panel>

      <Panel aria-label="Fields">
        <h2>Fields</h2>
        <div className="grid gap-x-6 md:grid-cols-2">
          <Field label="Name"><Input defaultValue="acetaldehyde" /></Field>
          <Field label="Placeholder" hint="A hint under the field."><Input placeholder="for example, C2H4O isomers" /></Field>
          <Field label="Invalid"><Input defaultValue="1.2.3" aria-invalid /></Field>
          <Field label="Disabled"><Input defaultValue="Name lookup is off" disabled /></Field>
          <Field label="Select">
            <SelectBox value={method} onValueChange={setMethod}>
              <SelectBoxItem value="r2scan">r2SCAN-3c</SelectBoxItem><SelectBoxItem value="b3lyp">B3LYP-D3(BJ)</SelectBoxItem>
            </SelectBox></Field>
          <Field label="Small select"><SelectBox size="sm" value={device} onValueChange={setDevice}><SelectBoxItem value="auto">Automatic</SelectBoxItem><SelectBoxItem value="cpu">CPU</SelectBoxItem><SelectBoxItem value="gpu">GPU</SelectBoxItem></SelectBox></Field>
          <Field label="Date and time"><DateTimePicker value={start} onChange={setStart} placeholder="As soon as possible" noneLabel="As soon as possible" /></Field>
          <Field label="Textarea" className="md:col-span-2"><Textarea className="font-mono" rows={3} defaultValue={"O 0.0000 0.0000 0.1173\nH 0.0000 0.7572 -0.4692"} /></Field>
        </div>
      </Panel>

      <Panel aria-label="Choices">
        <h2>Choices</h2>
        <Row label="Segmented">
          <SegmentedControl label="Molecule input" value={kind} onChange={setKind}
            options={[{ value: "smiles", label: "SMILES" }, { value: "xyz", label: "XYZ coordinates (ångström)" }]} />
          <SegmentedControl label="Axis" size="sm" value={axis} onChange={setAxis}
            options={[{ value: "nm", label: "Wavelength (nm)" }, { value: "ev", label: "Energy (eV)" }, { value: "cm", label: "Wavenumber (cm⁻¹)" }]} />
          <SegmentedControl label="Disabled" disabled value="a" onChange={() => {}} options={[{ value: "a", label: "Overlaid" }, { value: "b", label: "Stacked" }]} />
        </Row>
        <Row label="Checkbox">
          <label className="flex items-center gap-2"><input type="checkbox" /> Off</label>
          <label className="flex items-center gap-2"><input type="checkbox" defaultChecked /> On</label>
          <label className="flex items-center gap-2"><input type="checkbox" ref={(e) => { if (e) e.indeterminate = true; }} /> Mixed</label>
          <label className="flex items-center gap-2"><input type="checkbox" disabled /> Disabled</label>
        </Row>
        <Row label="Radio">
          <label className="flex items-center gap-2"><input type="radio" name="g-radio" /> Gibbs energy G</label>
          <label className="flex items-center gap-2"><input type="radio" name="g-radio" defaultChecked /> Electronic energy E</label>
          <label className="flex items-center gap-2"><input type="radio" name="g-radio-d" disabled /> Disabled</label>
        </Row>
        <Row label="Switch">
          <label className="flex items-center gap-2"><input type="checkbox" role="switch" checked={on} onChange={(e) => setOn(e.target.checked)} /> UV-Vis spectrum</label>
          <label className="flex items-center gap-2"><input type="checkbox" role="switch" /> Off</label>
        </Row>
        <div className="grid gap-2 pt-2 md:grid-cols-2">
          {[["opt-freq", "Optimise, then frequencies", "Finds the structure, then checks it is a minimum and predicts the IR spectrum."],
            ["sp", "Single-point energy", "The energy of the structure as given."],
            ["opt", "Geometry optimisation", "Finds the nearest stable structure."]].map(([v, t, d]) => (
            <OptionCard key={v} name="g-task" title={t} description={d} checked={task === v} onChange={() => setTask(v!)} />
          ))}
          <OptionCard name="g-task-off" title="Disabled" description="Not offered on this target." disabled />
        </div>
      </Panel>

      <div className="grid gap-x-5 lg:grid-cols-2">
        <Panel aria-label="Panel">
          <PanelHead><h2 className="m-0">Panel</h2><PanelActions><Button variant="outline" size="sm">Re-run</Button><Button size="sm">Open</Button></PanelActions></PanelHead>
          <Facts>
            <dt>Calculation</dt><dd>Optimise, then frequencies; r2SCAN-3c</dd>
            <dt>Target</dt><dd>local</dd>
            <dt>Submitted</dt><dd>2026-12-03 10:42</dd>
            <dt>Job folder</dt><dd className="mono break-all">~/qcw/jobs/job-water</dd>
          </Facts>
          <Fieldset legend="Molecule 1"><Hint>A fieldset groups the parts of one molecule.</Hint></Fieldset>
        </Panel>
        <Panel aria-label="Table">
          <h2>Table</h2>
          <table className="rows">
            <thead><tr><th>Structure</th><th className="num">ΔG (kJ/mol)</th><th>State</th></tr></thead>
            <tbody>
              <tr><td>acetaldehyde</td><td className="num">0.0</td><td><StatusBadge tone="ok">Finished</StatusBadge></td></tr>
              <tr><td>vinyl alcohol</td><td className="num">42.7</td><td><StatusBadge tone="busy">Running</StatusBadge></td></tr>
              <tr><td>ethylene oxide</td><td className="num">113.9</td><td><StatusBadge tone="review">Waiting for approval</StatusBadge></td></tr>
            </tbody>
          </table>
        </Panel>
      </div>

      <Panel aria-label="Status">
        <h2>Status</h2>
        <Row label="Badges">{TONES.map(([t, l]) => <StatusBadge key={t} tone={t}>{l}</StatusBadge>)}</Row>
        <Row label="Bell">
          <BellButton count={0} /><BellButton count={3} ring={ring} />
          <Button variant="outline" size="sm" onClick={() => setRing(ring + 1)}>Ring it</Button>
          <span className="text-xs text-muted-foreground">Shakes once on a new item, then about every 30 s while items wait; still under reduced motion.</span>
        </Row>
        <Row label="Markings">
          <div className="grid w-full gap-2 md:grid-cols-3">
            <Marking tone="warning" role="note">Provisional default: a chemist has not reviewed it yet.</Marking>
            <Marking tone="error" role="note">NOT A MINIMUM: one imaginary frequency.</Marking>
            <Marking tone="standin" role="note">Stand-in data from the mock service.</Marking>
          </div>
        </Row>
        <Row label="Chart series">
          {[0, 1, 2, 3].map((i) => (
            <svg key={i} width="64" height="12" aria-hidden="true" className="spectrum"><line x1="0" y1="6" x2="64" y2="6" className={`series-${i}`} /></svg>
          ))}
        </Row>
      </Panel>
    </section>
  );
}
