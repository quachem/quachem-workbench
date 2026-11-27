// Results from the workbench's stub engine hold stand-in values: the engine wrote them to show
// how the app works, and no calculation was run (core/result.py, is_stub). The interface labels
// every such result and never shows citations for it.
import type { ResultOut } from "../api/types";

/** The key the stub engine writes into a result's engine versions (core/result.py). */
export const STUB_ENGINE_KEY = "stub-engine";

export const STUB_NOTICE = "Stand-in data: no calculation was run. The workbench's stub engine " +
  "wrote these values to show how the app works; they must not be reported as results.";

/**
 * True when the service marks the result as stand-in data (`summary.stand_in`) or the result's own
 * provenance names the stub engine. The two agree for every result the service writes; the banner
 * shows when either says so, so a disagreement never hides it.
 */
export function isStub(out: Pick<ResultOut, "result" | "summary">): boolean {
  return out.summary.stand_in || STUB_ENGINE_KEY in out.result.provenance.engine_versions;
}
