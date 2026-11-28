// Asks what to do with a structure that holds several separate molecules: a sketch of two
// molecules, a SMILES string with a dot or an SDF file with several records. The workbench never
// keeps only one of them without the researcher choosing it.
import { useRef } from "react";
import { Button } from "@/components/ui/button";
import type { FragmentOut } from "../api/types";
import { Dialog } from "../ui/Dialog";

const list = (names: string[]) => names.length <= 2 ? names.join(" and ")
  : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;

export function FragmentChoice({ fragments, canKeepTogether, onSeparate, onTogether, onBack }: {
  fragments: readonly FragmentOut[];
  /** True only when the service says the molecules share a real 3D frame (together_geometry). */
  canKeepTogether: boolean;
  onSeparate: () => void; onTogether: () => void; onBack: () => void;
}) {
  // Escape, Close and Go back all mean "go back"; an answer must not also run onBack.
  const answered = useRef(false);
  const answer = (close: () => void, then: () => void) => () => { answered.current = true; close(); then(); };
  return (
    <Dialog title="Several molecules in one structure" size="sm" describeBody
      onClose={() => { if (!answered.current) onBack(); }}
      actions={(close) => (<>
        <Button type="button" onClick={answer(close, onSeparate)}>Add each as its own molecule</Button>
        {canKeepTogether && (
          <Button type="button" variant="outline" onClick={answer(close, onTogether)}>Keep them together as one structure</Button>
        )}
        <Button type="button" variant="ghost" onClick={() => close()}>Go back</Button>
      </>)}>
      <p>The structure holds {fragments.length} separate molecules: {list(fragments.map((f) => f.formula))}.</p>
      <p className="mt-2 text-muted-foreground">Each molecule you add becomes its own job, and the jobs
        form a job set.</p>
      {!canKeepTogether && (
        <p className="mt-2 text-muted-foreground">These molecules cannot be kept together as one structure, because
          this input gives no 3D positions for them relative to each other. To calculate them as a complex, read a
          structure file with 3D coordinates for all of them (XYZ or PDB), or build the complex in the 3D editor.</p>
      )}
    </Dialog>
  );
}
