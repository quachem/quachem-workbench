// The Reaction barrier part of the New job form: which part each molecule of section 1 plays, and how
// many of it react. The workbench runs the guess as a transition-state search and every other
// molecule as an optimisation with frequencies, at one level of theory, and computes the barrier.
import { Hint } from "@/components/app/layout";
import { Input } from "@/components/ui/input";
import { SelectBox, SelectBoxItem } from "@/components/ui/select";
import type { ReactionRole } from "../api/types";
import { ROLE_LABEL, ROLES } from "../sets/reaction";
import { Marking } from "../ui/Badges";
import { TableScroll } from "../ui/TableScroll";
import { rolesOf, type DraftMolecule } from "./draft";

export function ReactionStep({ molecules, onChange }: { molecules: readonly DraftMolecule[]; onChange: (molecules: DraftMolecule[]) => void }) {
  const roles = rolesOf(molecules);
  // Every shown role is kept with its molecule at the first change, so changing one never moves another.
  const change = (i: number, patch: Partial<DraftMolecule>) => onChange(molecules.map((m, j) => ({ ...m, role: roles[j]!, ...(j === i ? patch : {}) })));
  const guess = molecules[roles.indexOf("ts")];
  return (
    <div className="mb-4">
      <p className="mt-0">The workbench optimises the reactants and products, searches for the transition state from your guess, and computes the barrier when all of them have finished.</p>
      <TableScroll>
        <table className="rows" aria-label="Roles in the reaction">
          <thead><tr><th>Molecule</th><th>Role</th><th>Count</th></tr></thead>
          <tbody>
            {molecules.map((m, i) => {
              const name = m.name.trim() || `Molecule ${i + 1}`;
              const role = roles[i]!;
              return (
                <tr key={i}>
                  <td>{name}</td>
                  <td><div className="w-56 max-sm:w-44"><SelectBox aria-label={`Role of ${name}`} value={role} onValueChange={(v) => change(i, { role: v as ReactionRole })}>
                    {ROLES.map((r) => <SelectBoxItem key={r} value={r}>{r === "ts" ? "Transition-state guess" : ROLE_LABEL[r]}</SelectBoxItem>)}
                  </SelectBox></div></td>
                  <td>{role === "reactant" || role === "product"
                    ? <Input className="w-20" type="number" min={1} step={1} aria-label={`Count of ${name}`} value={m.count ?? "1"} onChange={(e) => change(i, { count: e.target.value })} />
                    : "1"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </TableScroll>
      <Hint>Add the molecules in section 1: at least one reactant and the guess. The count is the number of that molecule in the balanced reaction, such as 2 for 2 H₂O.</Hint>
      {guess?.kind === "smiles" && guess.text.trim() !== "" && (
        <Marking as="p" tone="warning" role="note">The transition-state guess is a SMILES string, which gives the structure of a stable molecule. Give a 3D structure between the reactant and the product, from the 3D editor or a relaxed scan.</Marking>
      )}
    </div>
  );
}
