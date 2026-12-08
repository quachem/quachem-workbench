// The scale factors the service offers for a result (GET /jobs/{job_id}/scale-factors): the
// workbench's fitted factor when its validation fitted one on the result's engine image, and
// published factors with their sources. The researcher can apply any of them or type their own.
// Each view shows one short line about the factor in use; the sources and the explanation open
// on demand, so the field stays easy to find.
import type { ChangeEvent } from "react";
import { Button } from "@/components/ui/button";
import { Hint } from "@/components/app/layout";
import { Input } from "@/components/ui/input";
import type { ScaleFactorOut, ScaleFactorsOut } from "../api/types";

function offered(factor: number, offers: ScaleFactorsOut | undefined): ScaleFactorOut | undefined {
  return [offers?.fitted, ...(offers?.published ?? [])].find((f): f is ScaleFactorOut => !!f && f.factor === factor);
}

/** Where the factor in use comes from, as a short helper line: "Published by … (provisional)." */
export function factorSource(factor: number, offers: ScaleFactorsOut | undefined): string {
  const f = offered(factor, offers);
  const provisional = f?.provisional ? " (provisional)" : "";
  if (f?.kind === "fitted") return `Fitted by the workbench's validation against measured fundamentals${provisional}.`;
  if (f) return `Published by ${f.citation} for ${f.label}${provisional}.`;
  if (factor === 1) return "1 shows the frequencies unscaled.";
  return "Your own value.";
}

/** One sentence that names the factor in use and where it comes from, for a view that shows it away from the field. */
export function factorSentence(factor: number, offers: ScaleFactorsOut | undefined): string {
  if (offered(factor, offers)) {
    const source = factorSource(factor, offers);
    return `Scale factor ${factor}, ${source.charAt(0).toLowerCase()}${source.slice(1)}`;
  }
  if (factor === 1) return "Scale factor 1, so the frequencies are shown unscaled.";
  return `Scale factor ${factor}, your own value.`;
}

function choicesOf(offers: ScaleFactorsOut): ScaleFactorOut[] {
  return [...(offers.fitted ? [offers.fitted] : []), ...offers.published];
}

/** Small buttons that apply an offered factor; each is disabled while its factor is in use. */
function UseButtons({ factor, offers, onChoose }: { factor: number; offers: ScaleFactorsOut; onChoose: (factor: number) => void }) {
  return choicesOf(offers).map((f) => (
    <Button key={`${f.kind}-${f.factor}-${f.label}`} type="button" size="sm" variant="outline" disabled={f.factor === factor}
      title={`${f.label}: ${f.source}`} onClick={() => onChoose(f.factor)}>Use {f.kind === "fitted" ? "fitted" : "published"} {f.factor}</Button>
  ));
}

/** The sources of the offered factors and why frequencies are scaled, behind a disclosure. */
function SourceDetails({ offers }: { offers: ScaleFactorsOut }) {
  return (
    <details className="mt-1 text-xs text-muted-foreground">
      <summary className="w-fit text-text2 underline underline-offset-2">Source and explanation</summary>
      <div className="mt-1 flex flex-col gap-1">
        {offers.fitted_note && <p className="m-0">{offers.fitted_note}</p>}
        {choicesOf(offers).map((f) => <p key={`${f.kind}-${f.factor}-${f.label}`} className="m-0">{f.factor} for {f.label}: {f.source}</p>)}
        <p className="m-0">Calculated harmonic frequencies are usually a few percent higher than measured ones, because real
          vibrations are anharmonic. A factor below 1 corrects for this; published factors are typically 0.96 to 0.98, and 1
          shows the frequencies unscaled.</p>
      </div>
    </details>
  );
}

/** The IR tab's scale factor: the field with the offered factors' buttons beside it, one helper line, and the details on demand. */
export function ScaleFactorField({ id, text, disabled, onText, factor, offers, onChoose }: { id: string; text: string; disabled?: boolean;
  onText: (e: ChangeEvent<HTMLInputElement>) => void; factor: number; offers: ScaleFactorsOut | undefined; onChoose: (factor: number) => void }) {
  return (
    <div className="my-2.5 flex flex-col gap-1.5">
      <label htmlFor={id} className="text-[13px] font-medium text-foreground">Frequency scale factor</label>
      <div className="flex flex-wrap items-center gap-2">
        <Input id={id} className="w-28" inputMode="decimal" value={text} disabled={disabled} onChange={onText} />
        {offers && <UseButtons factor={factor} offers={offers} onChoose={onChoose} />}
      </div>
      {factor > 0 && <Hint className="my-0">{factorSource(factor, offers)}</Hint>}
      {offers && <SourceDetails offers={offers} />}
    </div>
  );
}

/** A job set's scale factor, shown below its row of controls: the sentence, the buttons and the details on demand. */
export function ScaleFactorChoice({ factor, offers, onChoose }: { factor: number; offers: ScaleFactorsOut | undefined;
  onChoose: (factor: number) => void }) {
  if (!offers) return null;
  return (
    <div className="mt-1 mb-2">
      <div className="flex flex-wrap items-center gap-2">
        {factor > 0 && <p className="m-0 text-sm">{factorSentence(factor, offers)}</p>}
        <UseButtons factor={factor} offers={offers} onChoose={onChoose} />
      </div>
      <SourceDetails offers={offers} />
    </div>
  );
}
