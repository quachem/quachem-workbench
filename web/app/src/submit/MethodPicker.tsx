// The method and basis set, with each method's plain-language caveats beside the choice (spec
// section 4, chemistry defaults: "let them choose with notes about the caveats"). The list and
// its notes come from the service (GET /api/v1/methods), so the interface never keeps its own
// copy. Leaving the choice at "Default" lets the service apply its provisional default.
import { useQuery } from "@tanstack/react-query";
import { useId } from "react";
import { Field, Hint } from "@/components/app/layout";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import type { MethodOut, MethodsOut } from "../api/types";
import { useApi } from "../app/api-context";
import { provisionalLine } from "../format/labels";
import { ErrorNote, Marking } from "../ui/Badges";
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

export function MethodPicker({ method, basis, task, device, onChange }: {
  method: string | null; basis: string | null; task: Task; device: "auto" | "cpu" | "gpu";
  onChange: (v: { method: string | null; basis: string | null }) => void;
}) {
  const api = useApi();
  const ids = { method: useId(), basis: useId(), bases: useId() };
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
      {list.data.default_method_provisional && method === null && (
        <p className="my-1 text-xs text-warning">{provisionalLine(["method", "basis"])} Source of the method: {list.data.default_method_source}</p>
      )}
      {chosen && (chosen.basis_fixed ? (
        <Hint>Basis set: {list.data.bases.find((b) => b.name === chosen.default_basis)?.display ?? chosen.default_basis}, which
          the method defines.</Hint>
      ) : (
        <Field label="Basis set" htmlFor={ids.basis}>
          <Input id={ids.basis} list={ids.bases} className="font-mono" value={basis ?? ""} placeholder={`default: ${chosen.default_basis}`}
            onChange={(e) => onChange({ method, basis: e.target.value.trim() || null })} />
        </Field>
      ))}
      <datalist id={ids.bases}>{list.data.bases.map((b) => <option key={b.name} value={b.name}>{b.display}</option>)}</datalist>
      {caveat && <Marking as="p" tone="warning" role="note">{caveat}</Marking>}
    </div>
  );
}
