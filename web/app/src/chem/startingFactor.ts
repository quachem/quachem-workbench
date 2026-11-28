// The scale factor a job's spectrum starts with before the researcher chooses one, by the rule the
// IR tab, the job set page and the download for a paper share. The service applies the same rule
// (src/qchem_workbench/core/scale_factors.py), and tests check both against
// tests/fixtures/starting-factor.json.
import type { ScaleFactorOut, ScaleFactorsOut } from "../api/types";

export interface StartingFactor { factor: number; kind: "saved" | "fitted" | "published" | "unscaled"; source: string }

export const UNSCALED_SOURCE = "unscaled; no factor is saved with the job or offered for its level of theory";

/**
 * The factor of one job by the rule the IR tab, the job set page and the download for a paper share
 * (docs/decisions.md, "Scale factors on the IR tab (provisional)"): the factor saved with the job, otherwise the
 * fitted factor for the job's engine image, otherwise the first published factor, otherwise 1. The
 * service applies the same rule (core/scale_factors.py, starting_factor), and tests check both
 * against tests/fixtures/starting-factor.json.
 */
export function startingFactorFor(saved: number | null | undefined, offers: ScaleFactorsOut | null | undefined): StartingFactor {
  if (saved != null) return { factor: saved, kind: "saved", source: "saved with the job by the researcher" };
  const provisional = (f: ScaleFactorOut) => (f.provisional ? ", provisional" : "");
  const fitted = offers?.fitted;
  if (fitted) {
    return { factor: fitted.factor, kind: "fitted",
      source: `fitted by the workbench's validation for ${fitted.label} on the engine image that computed this result${provisional(fitted)}` };
  }
  const published = offers?.published[0];
  if (published) {
    return { factor: published.factor, kind: "published", source: `published by ${published.citation} for ${published.label}${provisional(published)}` };
  }
  return { factor: 1, kind: "unscaled", source: UNSCALED_SOURCE };
}

/**
 * The one factor that several jobs drawn together use: their starting factor when every job starts
 * with the same one, and null when they differ (core/scale_factors.py, common_factor).
 */
export function commonFactor(starts: readonly StartingFactor[]): number | null {
  const factors = new Set(starts.map((s) => s.factor));
  return factors.size === 1 ? [...factors][0]! : null;
}
