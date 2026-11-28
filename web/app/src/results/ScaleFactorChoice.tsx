// The scale factors the service offers for a result (GET /jobs/{job_id}/scale-factors): the
// workbench's fitted factor when its validation fitted one on the result's engine image, and
// published factors with their sources. The researcher can apply any of them or type their own.
import { Button } from "@/components/ui/button";
import { Hint } from "@/components/app/layout";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import type { ScaleFactorOut, ScaleFactorsOut } from "../api/types";

/** The factor a result starts with: the fitted one, otherwise the first published one, otherwise none. */
export function startingFactor(offers: ScaleFactorsOut | undefined): ScaleFactorOut | null {
  return offers?.fitted ?? offers?.published[0] ?? null;
}

/** One sentence that says where the factor in use comes from. */
export function factorSentence(factor: number, offers: ScaleFactorsOut | undefined): string {
  const offered = [offers?.fitted, ...(offers?.published ?? [])].find((f) => f && f.factor === factor);
  const provisional = offered?.provisional ? " (provisional)" : "";
  if (offered?.kind === "fitted") {
    return `Scale factor ${factor}, fitted by the workbench's validation against measured fundamentals${provisional}.`;
  }
  if (offered) return `Scale factor ${factor}, published by ${offered.citation} for ${offered.label}${provisional}.`;
  if (factor === 1) return "Scale factor 1, so the frequencies are shown unscaled.";
  return `Scale factor ${factor}, your own value.`;
}

export function ScaleFactorChoice({ factor, offers, onChoose }: { factor: number; offers: ScaleFactorsOut | undefined;
  onChoose: (factor: number) => void }) {
  if (!offers) return null;
  const choices = [...(offers.fitted ? [offers.fitted] : []), ...offers.published];
  return (
    <div className="mt-1 mb-2">
      {factor > 0 && <p className="text-sm">{factorSentence(factor, offers)}</p>}
      {offers.fitted_note && <Hint>{offers.fitted_note}</Hint>}
      {choices.length > 0 && (
        <TooltipProvider>
          <ul className="mt-1 flex flex-col gap-1">
            {choices.map((f) => (
              <li key={`${f.kind}-${f.factor}-${f.label}`}>
                <Tooltip>
                  <TooltipTrigger asChild>
                    <Button type="button" size="sm" variant="outline" disabled={f.factor === factor}
                      onClick={() => onChoose(f.factor)}>Use {f.factor} ({f.citation})</Button>
                  </TooltipTrigger>
                  <TooltipContent>{f.source}</TooltipContent>
                </Tooltip>
                <Hint>{f.label}: {f.source}</Hint>
              </li>
            ))}
          </ul>
        </TooltipProvider>
      )}
    </div>
  );
}
