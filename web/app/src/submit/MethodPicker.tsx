// The method and basis set, with each method's plain-language caveats beside the choice (spec
// section 4, chemistry defaults: "let them choose with notes about the caveats"). The list and
// its notes come from the service (GET /api/v1/methods), so the interface never keeps its own
// copy. Leaving the choice at "Default" lets the service apply its provisional default.
import { useQuery } from "@tanstack/react-query";
import { useId } from "react";
import { Field, Hint } from "@/components/app/layout";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import type { MethodOut, MethodsOut } from "../api/types";
import { useApi } from "../app/api-context";
import { plainSetting } from "../format/labels";
import { ErrorNote, Marking } from "../ui/Badges";
import { BasisPicker } from "./BasisPicker";
import type { DraftMolecule } from "./draft";
import type { Task } from "./jobInput";
import { ProvisionalDefaults } from "./ProvisionalDefaults";

/** A caveat about running `method` for `task` on `device`, or null. */
export function deviceCaveat(method: MethodOut, task: Task, device: "auto" | "cpu" | "gpu"): string | null {
  const needsGradients = task !== "single-point";
  if (needsGradients && !method.cpu_gradients && device === "cpu") {
    return `${method.display} has no CPU gradients in this engine, so this task needs a usable NVIDIA GPU; ` +
      "choose the automatic device or the GPU, or a method such as ωB97X-3c.";
  }
  if (!method.gpu_enabled && device === "gpu") {
    return `${method.display} runs on the CPU only for now, so the service refuses a GPU request for it.`;
  }
  return null;
}

export function methodLabel(m: MethodOut, list: MethodsOut): string {
  return m.name === list.default_method ? `${m.display} (default, provisional)` : m.display;
}

/** One setting left at its provisional default: its plain name (the basis set also names its value) and its source. */
export interface LeftInPlace { name: string; source: string }

/** The settings of this task that stay at their provisional defaults. A method's density-fitting choice counts
 *  when the workbench made it provisionally, as in the job's own list. */
export function defaultsLeftInPlace(list: MethodsOut, chosen: MethodOut | undefined, method: string | null, basis: string | null,
  task: Task = "single-point"): LeftInPlace[] {
  const labels = Object.fromEntries(list.defaults.map((d) => [d.key, d.label]));
  const found: LeftInPlace[] = method === null ? [{ name: plainSetting("method", labels), source: list.default_method_source }] : [];
  for (const d of list.defaults) {
    if (!d.provisional || !d.tasks.includes(task)) continue;
    if ((d.key === "basis" || d.key === "ecp") && (chosen?.basis_fixed || (d.key === "basis" && basis !== null))) continue;
    if (d.key === "basis") {
      const shown = list.bases.find((b) => b.name === chosen?.default_basis)?.display ?? chosen?.default_basis;
      found.push({ name: shown ? `${d.label} ${shown}` : d.label, source: d.source });
      if (chosen?.density_fitting_provisional) found.push({ name: plainSetting("density_fitting", labels), source: chosen.density_fitting_source });
    } else found.push({ name: d.label, source: d.source });
  }
  if (chosen?.density_fitting_provisional && !found.some((f) => f.name === plainSetting("density_fitting", labels))) {
    found.push({ name: plainSetting("density_fitting", labels), source: chosen.density_fitting_source });
  }
  return found;
}

export function MethodPicker({ method, basis, task, device, molecules = [], onChange, onBasisProblem }: {
  method: string | null; basis: string | null; task: Task; device: "auto" | "cpu" | "gpu";
  molecules?: readonly DraftMolecule[];
  onChange: (v: { method: string | null; basis: string | null }) => void;
  onBasisProblem?: (message: string | null) => void;
}) {
  const api = useApi();
  const ids = { method: useId() };
  const list = useQuery({ queryKey: ["methods"], queryFn: () => api.methods(), staleTime: Infinity });
  if (!list.data) return <ErrorNote error={list.error} />;
  const chosen = list.data.methods.find((m) => m.name === (method ?? list.data.default_method));
  const caveat = chosen ? deviceCaveat(chosen, task, device) : null;
  const left = defaultsLeftInPlace(list.data, chosen, method, basis, task);
  return (
    <div className="mt-4 @container">
      {/* Method and basis set side by side when the section is wide enough. */}
      <div className="grid gap-x-6 @min-[640px]:grid-cols-2">
        <div>
          <Field label="Method" htmlFor={ids.method}>
            <NativeSelect id={ids.method} value={method ?? ""} onChange={(e) => onChange({ method: e.target.value || null, basis: null })}>
              <NativeSelectOption value="">Default: {list.data.methods.find((m) => m.name === list.data.default_method)?.display} (provisional)</NativeSelectOption>
              {list.data.methods.map((m) => <NativeSelectOption key={m.name} value={m.name}>{methodLabel(m, list.data)}</NativeSelectOption>)}
            </NativeSelect></Field>
          {chosen && <Hint>{chosen.notes}</Hint>}
        </div>
        <div>
          {chosen && (chosen.basis_fixed ? (
            <Hint className="text-sm @min-[640px]:mt-9">Basis set: {list.data.bases.find((b) => b.name === chosen.default_basis)?.display ?? chosen.default_basis}, which
              the method defines.</Hint>
          ) : (
            <BasisPicker value={basis} method={chosen} curated={list.data.bases} molecules={molecules}
              onChange={(b) => onChange({ method, basis: b })} onProblem={onBasisProblem} />
          ))}
        </div>
      </div>
      {caveat && <Marking as="p" tone="warning" role="note">{caveat}</Marking>}
      <ProvisionalDefaults id="provisional-calculation" items={left} caption="Calculation settings at provisional defaults, with their sources" />
    </div>
  );
}
