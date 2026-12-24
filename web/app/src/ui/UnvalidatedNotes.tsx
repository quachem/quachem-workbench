// The notes a job carries for capabilities that the validation suite has not yet shown correct
// (docs/validation-status.md), in the service's words: "<Feature> is unvalidated. Please check your work."
import type { UnvalidatedCapability } from "../api/types";
import { Marking } from "./Badges";

export function UnvalidatedNotes({ notes, compact = false }: { notes: readonly UnvalidatedCapability[]; compact?: boolean }) {
  if (notes.length === 0) return null;
  return (
    <Marking tone="warning" role="note" aria-label="Unvalidated" data-unvalidated
      className={compact ? "mb-0 px-2 py-1 text-xs" : undefined}>
      {notes.map((n) => <span key={n.key} className="block">{n.note}</span>)}
    </Marking>
  );
}
