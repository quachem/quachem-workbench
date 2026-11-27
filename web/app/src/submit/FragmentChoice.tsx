// Asks what to do with a structure that holds several separate molecules: a sketch of two
// molecules, a SMILES string with a dot or an SDF file with several records. The workbench never
// keeps only one of them without the researcher choosing it.
import { Button } from "@/components/ui/button";
import type { FragmentOut } from "../api/types";
import { Dialog } from "../ui/Dialog";

const list = (names: string[]) => names.length <= 2 ? names.join(" and ")
  : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;

export function FragmentChoice({ fragments, onSeparate, onTogether, onBack }: {
  fragments: readonly FragmentOut[]; onSeparate: () => void; onTogether: () => void; onBack: () => void;
}) {
  return (
    <Dialog title="Several molecules in one structure" size="sm" onClose={onBack} actions={<>
      <Button type="button" onClick={onSeparate}>Add each as its own molecule</Button>
      <Button type="button" variant="outline" onClick={onTogether}>Keep them together as one structure</Button>
      <Button type="button" variant="ghost" onClick={onBack}>Go back</Button>
    </>}>
      <p>The structure holds {fragments.length} separate molecules: {list(fragments.map((f) => f.formula))}.</p>
      <p className="mt-2 text-muted-foreground">Each molecule you add becomes its own job, and the jobs
        form a job set. Keep them together only for a complex that you want to calculate as one structure.</p>
    </Dialog>
  );
}
