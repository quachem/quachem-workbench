// The SMILES field of a molecule. The service checks the string while the researcher types
// (POST /molecules/check answers in milliseconds, because it prepares nothing), and the field
// shows what it found: the formula and a 2D picture for a string RDKit reads, or a plain
// explanation of the mistake with what to type instead. A string with a dot is several molecules,
// not a mistake: the form's "Use these molecules" button deals with it.
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useId, useState } from "react";
import { Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useApi } from "../app/api-context";
import { Marking } from "../ui/Badges";
import { Depiction } from "../ui/Depiction";

/** How long the field waits after the last keystroke before it asks the service. */
export const CHECK_DELAY_MS = 400;
/** A check that runs longer than this shows "Checking...". */
const SLOW_CHECK_MS = 300;

export const SMILES_HINT = "A SMILES string writes a molecule as text, for example O for water, CCO for ethanol and c1ccccc1 for benzene.";

export function useAfterQuietTime(value: string, ms: number): string {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(timer);
  }, [value, ms]);
  return settled;
}

export function SmilesField({ value, onChange, onLookUp, label }: { value: string; onChange: (text: string) => void;
  /** Called with the typed text when the researcher asks to look it up as a name in PubChem. */
  onLookUp: (name: string) => void; label: string }) {
  const api = useApi();
  const ids = { input: useId(), message: useId() };
  const text = value.trim();
  const settled = useAfterQuietTime(text, CHECK_DELAY_MS).trim();
  const check = useQuery({ queryKey: ["smiles-check", settled], queryFn: ({ signal }) => api.checkSmiles(settled, signal),
    enabled: settled !== "", staleTime: Infinity, retry: false, placeholderData: keepPreviousData });
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api.settings() });
  const lookupOn = settings.data?.name_lookup === true;
  const lookupOff = settings.data?.name_lookup === false;
  const [slow, setSlow] = useState(false);
  const waiting = settled !== "" && check.isFetching;
  useEffect(() => {
    if (!waiting) { setSlow(false); return; }
    const timer = setTimeout(() => setSlow(true), SLOW_CHECK_MS);
    return () => clearTimeout(timer);
  }, [waiting]);
  // The previous answer stays on screen, dimmed, while the answer for the new text is on its way,
  // so the form does not jump with every pause in typing.
  const stale = text !== settled || check.isPlaceholderData;
  const answer = text !== "" ? check.data : undefined;
  const failed = text !== "" && !stale && check.isError;
  const problems = answer && !answer.ok ? answer.problems : [];
  const invalid = problems.length > 0;
  return (
    <div className="my-2 flex flex-col gap-1">
      <label htmlFor={ids.input} className="font-medium text-foreground">{label}</label>
      <Input id={ids.input} className="font-mono" value={value} onChange={(e) => onChange(e.target.value)} placeholder="CC=O"
        spellCheck={false} autoComplete="off" aria-invalid={invalid} aria-describedby={ids.message} />
      <Hint>{SMILES_HINT}</Hint>
      <div id={ids.message} aria-live="polite" aria-busy={stale} className={stale ? "opacity-60" : undefined}>
        {problems.map((p) => (
          <Marking key={p.message} as="div" tone="error" className="my-1">
            <p className="font-medium">{p.message}</p>
            {p.fix && <p>{p.fix}</p>}
          </Marking>
        ))}
        {answer?.looks_like_name && lookupOn && (
          <Button type="button" variant="outline" className="my-1" onClick={() => onLookUp(text)}>Look up {text} in PubChem</Button>
        )}
        {answer?.looks_like_name && lookupOff && (
          <Hint>This reads like a name. Name lookup is turned off in <a href="#/settings">Settings</a>, so type the SMILES string, or turn lookup on.</Hint>
        )}
        {answer?.ok && (
          <>
            {answer.formula !== null && (
              <p className="my-1 text-sm">{`${answer.formula}, ${answer.atoms} atoms${answer.fragments > 1 ? `, ${answer.fragments} separate molecules` : ""}`}</p>
            )}
            {answer.fragments > 1 && <Hint>The dot separates molecules. Choose Use these molecules to add each one as its own molecule.</Hint>}
            <Depiction source={{ format: "smiles", text }} label={`2D drawing of the SMILES string ${text}`} />
          </>
        )}
        {failed && <Hint role="status">The workbench could not check this string just now. The service checks it again when you submit the job.</Hint>}
        {text !== "" && slow && answer === undefined && <Hint role="status">Checking...</Hint>}
      </div>
    </div>
  );
}
