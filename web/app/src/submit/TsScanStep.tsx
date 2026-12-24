// The New job form's settings for a transition-state search (whether to follow the IRC) and for a
// relaxed scan (one or two coordinates with their atoms and ranges). Atom numbers count from 1, as
// in the 3D editor.
import { Plus, X } from "lucide-react";
import { Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SelectBox, SelectBoxItem } from "@/components/ui/select";
import { Marking } from "../ui/Badges";
import { scanAtomProblems, type DraftMolecule } from "./draft";
import type { ScanChoice, ScanCoordinateChoice, TsChoice } from "./jobInput";

const UNIT = { distance: "Å", angle: "°", dihedral: "°" } as const;
const ATOMS = { distance: 2, angle: 3, dihedral: 4 } as const;

export function TsStep({ value, onChange }: { value: TsChoice; onChange: (v: TsChoice) => void }) {
  return (
    <div className="mt-3">
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={value.irc} onChange={(e) => onChange({ ...value, irc: e.target.checked })} />
        Follow the reaction path (IRC) to both ends and optimise them
      </label>
      <label className="mt-1 flex items-center gap-2">
        <input type="checkbox" checked={value.restart ?? false} onChange={(e) => onChange({ ...value, restart: e.target.checked })} />
        Search once more with a new Hessian if the search does not converge
      </label>
      <Hint>The search starts from the analytic Hessian at your structure. Build the guess with the forming and breaking bonds at
        intermediate lengths, or run a relaxed scan and start from its highest point.</Hint>
    </div>
  );
}

function parseAtoms(text: string): number[] {
  return text.split(/[\s,]+/).filter((t) => t !== "").map(Number);
}

function CoordinateRow({ value, index, onChange, onRemove }: { value: ScanCoordinateChoice; index: number;
  onChange: (c: ScanCoordinateChoice) => void; onRemove?: () => void }) {
  const num = (text: string) => (text.trim() === "" ? Number.NaN : Number(text));
  return (
    <fieldset className="mt-2 flex flex-wrap items-end gap-2 border-0 p-0" aria-label={`Scan coordinate ${index + 1}`}>
      <label className="grid gap-1 text-sm">Coordinate
        <span className="w-32"><SelectBox value={value.kind} onValueChange={(kind) => {
          const k = kind as ScanCoordinateChoice["kind"];
          onChange({ ...value, kind: k, atoms: value.atoms.slice(0, ATOMS[k]) });
        }}>
          <SelectBoxItem value="distance">Distance</SelectBoxItem>
          <SelectBoxItem value="angle">Angle</SelectBoxItem>
          <SelectBoxItem value="dihedral">Dihedral</SelectBoxItem>
        </SelectBox></span>
      </label>
      <label className="grid gap-1 text-sm">Atoms ({ATOMS[value.kind]})
        <Input className="w-28" defaultValue={value.atoms.join(" ")} aria-label={`Atoms of scan coordinate ${index + 1}`}
          onChange={(e) => onChange({ ...value, atoms: parseAtoms(e.target.value) })} />
      </label>
      <label className="grid gap-1 text-sm">From ({UNIT[value.kind]})
        <Input className="w-24" type="number" step="any" defaultValue={value.start} aria-label={`Start of scan coordinate ${index + 1}`}
          onChange={(e) => onChange({ ...value, start: num(e.target.value) })} />
      </label>
      <label className="grid gap-1 text-sm">To ({UNIT[value.kind]})
        <Input className="w-24" type="number" step="any" defaultValue={value.stop} aria-label={`End of scan coordinate ${index + 1}`}
          onChange={(e) => onChange({ ...value, stop: num(e.target.value) })} />
      </label>
      <label className="grid gap-1 text-sm">Points
        <Input className="w-20" type="number" min={2} max={51} defaultValue={value.points} aria-label={`Points of scan coordinate ${index + 1}`}
          onChange={(e) => onChange({ ...value, points: num(e.target.value) })} />
      </label>
      {onRemove && <Button type="button" variant="outline" onClick={onRemove} aria-label={`Remove scan coordinate ${index + 1}`}><X /></Button>}
    </fieldset>
  );
}

export function ScanStep({ value, molecules = [], onChange }: { value: ScanChoice; molecules?: readonly DraftMolecule[]; onChange: (v: ScanChoice) => void }) {
  const total = value.coordinates.reduce((n, c) => n * c.points, 1);
  const set = (i: number, c: ScanCoordinateChoice) => onChange({ coordinates: value.coordinates.map((x, j) => (j === i ? c : x)) });
  return (
    <div className="mt-3">
      {value.coordinates.map((c, i) => (
        <CoordinateRow key={i} index={i} value={c} onChange={(x) => set(i, x)}
          onRemove={value.coordinates.length > 1 ? () => onChange({ coordinates: value.coordinates.filter((_, j) => j !== i) }) : undefined} />
      ))}
      {value.coordinates.length < 2 && (
        <Button type="button" variant="outline" className="mt-2" onClick={() => onChange({ coordinates: [...value.coordinates,
          { kind: "angle", atoms: [1, 2, 3], start: 90, stop: 150, points: 7 }] })}><Plus />Add a second coordinate</Button>
      )}
      {scanAtomProblems(value, molecules).map((p) => <Marking key={p} as="p" tone="error" role="alert">{p}</Marking>)}
      {Number.isInteger(total) && <p className="my-2">{total} points, each one an optimisation.</p>}
      <Hint>Each point is optimised with the coordinate held at its value, starting from the point before it. The scan's highest
        point is a guess for a transition-state search, which the Scan tab starts.</Hint>
    </div>
  );
}
