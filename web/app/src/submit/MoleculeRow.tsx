// One molecule of the new-job form: its name, its structure as SMILES or XYZ text, the other
// ways to bring a structure in, and its charge.
import { useId } from "react";
import { Field, Fieldset, Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { withTypedName, type DraftMolecule } from "./draft";
import { MoleculeSources } from "./MoleculeSources";

export function MoleculeRow({ m, index, onChange, onRemove, onReplace }: { m: DraftMolecule; index: number;
  onChange: (m: DraftMolecule) => void; onRemove?: () => void; onReplace: (molecules: DraftMolecule[]) => void }) {
  const noteId = useId();
  return (
    <Fieldset legend={`Molecule ${index + 1}`} className="bg-background/40">
      <Field label="Name">
        <Input value={m.name} onChange={(e) => onChange(withTypedName(m, e.target.value))} maxLength={200}
          data-molecule-name={index}
          aria-describedby={m.nameNote ? noteId : undefined} /></Field>
      {m.nameNote && <Hint id={noteId} role="status" className="-mt-1">{m.nameNote}</Hint>}
      <div className="my-2 inline-flex rounded-md border border-input p-0.5" role="radiogroup" aria-label={`Molecule ${index + 1} input`}>
        <label className="flex h-7 items-center gap-1.5 rounded px-2.5 has-[:checked]:bg-brand-tint has-[:checked]:font-medium has-[:checked]:text-brand"><input type="radio" name={`kind-${index}`} checked={m.kind === "smiles"} onChange={() => onChange({ ...m, kind: "smiles" })} /> SMILES</label>
        <label className="flex h-7 items-center gap-1.5 rounded px-2.5 has-[:checked]:bg-brand-tint has-[:checked]:font-medium has-[:checked]:text-brand"><input type="radio" name={`kind-${index}`} checked={m.kind === "xyz"} onChange={() => onChange({ ...m, kind: "xyz" })} /> XYZ coordinates (ångström)</label>
      </div>
      {m.kind === "smiles" ? (
        <Field label="SMILES">
          <Input className="font-mono" value={m.text} onChange={(e) => onChange({ ...m, text: e.target.value })} placeholder="CC=O" /></Field>
      ) : (
        <>
          <Field label="XYZ structure">
            <Textarea className="font-mono" rows={5} value={m.text} onChange={(e) => onChange({ ...m, text: e.target.value })}
              placeholder={"O 0.0000 0.0000 0.1173\nH 0.0000 0.7572 -0.4692\nH 0.0000 -0.7572 -0.4692"} /></Field>
        </>
      )}
      <MoleculeSources m={m} onChange={onChange} onReplace={onReplace} />
      <Field label="Charge (optional)">
        <Input value={m.charge} onChange={(e) => onChange({ ...m, charge: e.target.value })} inputMode="numeric" className="w-24" /></Field>
      <Hint>Version 1 runs closed-shell molecules only (spin multiplicity 1).</Hint>
      {onRemove && <Button type="button" variant="outline" className="mt-2" onClick={onRemove}>Remove molecule {index + 1}</Button>}
    </Fieldset>
  );
}
