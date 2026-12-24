// The optional NMR step of the New job form (NMR plan, Task 22). The methods, the defaults with their sources and the
// methods the step refuses come from the service (GET /api/v1/methods). With a conformer search, the form submits an
// NMR set (POST /api/v1/sets/nmr): the service searches each molecule's conformers with RDKit and submits one job per
// conformer, and the set page averages their shifts.
import { useQuery } from "@tanstack/react-query";
import { useId } from "react";
import { Field, Hint } from "@/components/app/layout";
import { SelectBox, SelectBoxItem } from "@/components/ui/select";
import { useApi } from "../app/api-context";
import type { MethodsOut } from "../api/types";
import { ErrorNote } from "../ui/Badges";
import type { NmrChoice } from "./jobInput";
import { ProvisionalDefaults } from "./ProvisionalDefaults";

const provisionalMark = (d: { provisional: boolean } | undefined) => d?.provisional === false ? "" : " (provisional)";

/** The step's basis set as basis-set-exchange spells it (pcSseg-2), since it is not in the curated list. */
export function nmrBasisName(methods: MethodsOut): string {
  return String(methods.nmr_defaults.basis?.value ?? "").replace(/^pcsseg/, "pcSseg");
}

/** The step's settings left at provisional defaults; the form offers a choice of the method only. */
export function nmrDefaultsLeft(defaults: MethodsOut["nmr_defaults"], v: NmrChoice): { name: string; source: string }[] {
  return Object.entries(defaults).flatMap(([key, d]) => d.provisional && !(key === "method" && v.method !== null)
    ? [{ name: d.label, source: d.source }] : []);
}

export function NmrStep({ value: v, onChange }: { value: NmrChoice; onChange: (v: NmrChoice) => void }) {
  const api = useApi();
  const ids = { title: useId(), description: useId(), method: useId(), search: useId(), searchDescription: useId(), provisional: useId() };
  const list = useQuery({ queryKey: ["methods"], queryFn: () => api.methods(), staleTime: Infinity });
  const set = (fields: Partial<NmrChoice>) => onChange({ ...v, ...fields });
  const data = list.data;
  const defaults = data?.nmr_defaults ?? {};
  const defaultMethod = String(defaults.method?.value ?? "");
  const defaultBasis = data ? nmrBasisName(data) : "";
  const chosen = data?.nmr_methods.find((m) => m.name === (v.method ?? defaultMethod));
  return (
    <div className="@container mt-3">
      <div className="grid gap-2 @min-[640px]:grid-cols-2">
        <label className="option-card">
          <span className="flex-1"><strong id={ids.title}>NMR shifts</strong><br />
            <Hint as="span" id={ids.description}>1H and 13C chemical shifts from shieldings computed after the structure is ready, in the gas phase.</Hint></span>
          <input type="checkbox" role="switch" className="mt-0.5" checked={v.enabled} aria-labelledby={ids.title}
            aria-describedby={ids.description} onChange={(e) => set({ enabled: e.target.checked })} />
        </label>
      </div>
      {v.enabled && !data && <ErrorNote error={list.error} />}
      {v.enabled && data && (
        <div role="group" aria-label="NMR settings" className="mt-3 grid gap-x-5 border-l-2 border-brand pl-4 @min-[640px]:grid-cols-2">
          <div>
            <Field label="NMR method" htmlFor={ids.method}>
              <SelectBox id={ids.method} value={v.method ?? ""} onValueChange={(value) => set({ method: value || null })}>
                <SelectBoxItem value="">Default: {data.nmr_methods.find((m) => m.name === defaultMethod)?.display ?? defaultMethod}{provisionalMark(defaults.method)}</SelectBoxItem>
                {data.nmr_methods.filter((m) => m.name !== defaultMethod).map((m) => <SelectBoxItem key={m.name} value={m.name}>{m.display}</SelectBoxItem>)}
              </SelectBox></Field>
            {chosen && <Hint>{chosen.notes}</Hint>}
            <Hint>Basis set: {defaultBasis}{provisionalMark(defaults.basis)}. A job file can name another in [calculation.nmr].</Hint>
            {data.nmr_refused.length > 0 && (
              <details className="my-1 text-xs text-muted-foreground">
                <summary className="w-fit">Methods the NMR step does not offer</summary>
                <ul className="my-1 list-disc pl-5">{data.nmr_refused.map((r) => <li key={r.name}><strong>{r.display}:</strong> {r.reason}</li>)}</ul>
              </details>
            )}
          </div>
          <div>
            <label className="option-card">
              <span className="flex-1"><strong id={ids.search}>Search conformers and average them</strong><br />
                <Hint as="span" id={ids.searchDescription}>Submits an NMR set: RDKit finds each molecule&apos;s conformers, the workbench
                  runs one job per conformer, and the set page averages their shifts with Boltzmann weights. Each molecule is
                  one candidate structure.</Hint></span>
              <input type="checkbox" className="mt-0.5" checked={v.conformerSearch} aria-labelledby={ids.search}
                aria-describedby={ids.searchDescription} onChange={(e) => set({ conformerSearch: e.target.checked })} />
            </label>
          </div>
          <div className="@min-[640px]:col-span-2">
            <ProvisionalDefaults id={ids.provisional} items={nmrDefaultsLeft(defaults, v)} caption="NMR settings at provisional defaults" />
          </div>
        </div>
      )}
    </div>
  );
}
