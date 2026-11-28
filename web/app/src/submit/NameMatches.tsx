// The compounds PubChem found for a name, to choose from before anything in the form is replaced.
// Each row shows the compound's 2D drawing (made by RDKit on this computer from its SMILES string,
// so no image is fetched from PubChem), its name, its formula and a link to its PubChem page.
import { useId, useRef, useState } from "react";
import { Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import type { NameMatch } from "../api/types";
import { Depiction } from "../ui/Depiction";
import { Dialog } from "../ui/Dialog";

const PUBCHEM_PAGE = "https://pubchem.ncbi.nlm.nih.gov/compound/";

/** A PubChem page address from the service, or null unless it is one of PubChem's own compound pages. */
export function compoundPage(url: string): string | null {
  return url.startsWith(PUBCHEM_PAGE) && /^[0-9]+$/.test(url.slice(PUBCHEM_PAGE.length)) ? url : null;
}

export const MATCHES_ATTRIBUTION = "Structures from PubChem (National Library of Medicine).";

export function NameMatches({ matches, onChoose, onCancel }: { matches: readonly NameMatch[]; onChoose: (m: NameMatch) => void; onCancel: () => void }) {
  const group = useId();
  const [chosen, setChosen] = useState(0);
  // Escape, Close and Cancel mean "choose nothing"; a choice must not also run onCancel.
  const answered = useRef(false);
  return (
    <Dialog title={matches.length === 1 ? "PubChem found this compound" : `PubChem found ${matches.length} compounds`} size="md"
      onClose={() => { if (!answered.current) onCancel(); }}
      actions={(close) => (<>
        <Button type="button" onClick={() => { answered.current = true; close(); onChoose(matches[chosen]!); }}>Use this compound</Button>
        <Button type="button" variant="ghost" onClick={() => close()}>Cancel</Button>
      </>)}>
      <p className="text-muted-foreground">Nothing in the form changes until you choose a compound.</p>
      <ul className="m-0 mt-2 max-h-[55vh] list-none space-y-1 overflow-y-auto p-0" aria-label="Compounds found">
        {matches.map((m, i) => {
          const page = compoundPage(m.url);
          const id = `${group}-${i}`;
          return (
            <li key={m.cid} className="flex items-center gap-3 rounded-md border border-border px-2 has-[:checked]:border-brand has-[:checked]:bg-brand-tint">
              <input id={id} type="radio" name={group} checked={chosen === i} onChange={() => setChosen(i)}
                aria-label={`${m.title}, ${m.formula}, CID ${m.cid}`} />
              <label htmlFor={id} className="flex flex-1 cursor-pointer items-center gap-3">
                <Depiction source={{ format: "smiles", text: m.smiles }} label={`Drawing of ${m.title}`} size={96} />
                <span><span className="font-medium">{m.title}</span><br /><span className="text-muted-foreground">{m.formula}</span></span>
              </label>
              {page ? <a href={page} target="_blank" rel="noreferrer noopener">CID {m.cid}</a> : <span>CID {m.cid}</span>}
            </li>
          );
        })}
      </ul>
      <Hint>{MATCHES_ATTRIBUTION}</Hint>
    </Dialog>
  );
}
