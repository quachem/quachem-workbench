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
import { plainSetting, provisionalSentence } from "../format/labels";
import { ErrorNote, Marking } from "../ui/Badges";
import { BasisPicker } from "./BasisPicker";
import type { DraftMolecule } from "./draft";
import type { Task } from "./jobInput";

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

/** The settings that stay at their provisional defaults, by plain name; the basis set also names its value. */
export function defaultsLeftInPlace(list: MethodsOut, chosen: MethodOut | undefined, method: string | null, basis: string | null): string[] {
  const labels = Object.fromEntries(list.defaults.map((d) => [d.key, d.label]));
  const names = method === null ? [plainSetting("method", labels)] : [];
  for (const d of list.defaults) {
    if (!d.provisional) continue;
    if ((d.key === "basis" || d.key === "ecp") && (chosen?.basis_fixed || (d.key === "basis" && basis !== null))) continue;
    if (d.key === "basis") {
      const shown = list.bases.find((b) => b.name === chosen?.default_basis)?.display ?? chosen?.default_basis;
      names.push(shown ? `${d.label} ${shown}` : d.label);
    } else names.push(d.label);
  }
  return names;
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
  return (
    <div className="mt-3">
      <Field label="Method" htmlFor={ids.method}>
        <NativeSelect id={ids.method} value={method ?? ""} onChange={(e) => onChange({ method: e.target.value || null, basis: null })}>
          <NativeSelectOption value="">Default: {list.data.methods.find((m) => m.name === list.data.default_method)?.display} (provisional)</NativeSelectOption>
          {list.data.methods.map((m) => <NativeSelectOption key={m.name} value={m.name}>{methodLabel(m, list.data)}</NativeSelectOption>)}
        </NativeSelect></Field>
      {chosen && <Hint>{chosen.notes}</Hint>}
      <p className="my-1 text-xs text-warning">{provisionalSentence(defaultsLeftInPlace(list.data, chosen, method, basis))}
        {list.data.default_method_provisional && method === null && <> Source of the method: {list.data.default_method_source}</>}</p>
      {chosen && (chosen.basis_fixed ? (
        <Hint>Basis set: {list.data.bases.find((b) => b.name === chosen.default_basis)?.display ?? chosen.default_basis}, which
          the method defines.</Hint>
      ) : (
        <BasisPicker value={basis} method={chosen} curated={list.data.bases} molecules={molecules}
          onChange={(b) => onChange({ method, basis: b })} onProblem={onBasisProblem} />
      ))}
      {caveat && <Marking as="p" tone="warning" role="note">{caveat}</Marking>}
    </div>
  );
}
