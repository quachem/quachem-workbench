// The methods paragraph of a whole job set and its references, each with a copy button.
import type { ComparisonOut } from "../api/types";
import { CopyBlock } from "../ui/CopyBlock";

export function SetMethods({ comparison }: { comparison: ComparisonOut | undefined }) {
  if (!comparison?.methods_paragraph) return null;
  return (
    <>
      <h3 className="mt-5 mb-2">Methods paragraph</h3>
      <CopyBlock label="methods paragraph" text={comparison.methods_paragraph} testId="set-methods-paragraph"
        className="methods rounded-md bg-head px-3 py-2 leading-relaxed whitespace-pre-line">{comparison.methods_paragraph}</CopyBlock>
      {!comparison.stand_in && comparison.citations.length > 0 && (
        <>
          <h3 className="mt-5 mb-2">References</h3>
          <CopyBlock as="ol" label="references" text={comparison.citations.map((c, i) => `${i + 1}. ${c.full}`).join("\n")}
            className="list-decimal pl-5">{comparison.citations.map((c) => <li key={c.key}>{c.full}</li>)}</CopyBlock>
        </>
      )}
    </>
  );
}
