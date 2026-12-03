// The optional UV-Vis step of the New job form. The methods, defaults with their sources, solvents and the
// methods the step refuses (with reasons) come from the service (GET /api/v1/methods). A setting left at
// its default is written to no key in the job input, so the service applies the default and records it.
import { useQuery } from "@tanstack/react-query";
import { useEffect, useId, useState } from "react";
import { Field, Hint } from "@/components/app/layout";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import type { MethodsOut } from "../api/types";
import { useApi } from "../app/api-context";
import { plainSetting } from "../format/labels";
import { ErrorNote } from "../ui/Badges";
import { BasisPicker } from "./BasisPicker";
import type { DraftMolecule } from "./draft";
import type { UvVisChoice } from "./jobInput";
import { ProvisionalDefaults } from "./ProvisionalDefaults";

const APPROXIMATION = { tddft: "Full linear response (TDDFT)", tda: "Tamm-Dancoff approximation (TDA)" } as const;
/** The wording of a default: its value in words, and "(provisional)" until a chemist has reviewed it. */
const provisionalMark = (d: { provisional: boolean } | undefined) => d?.provisional === false ? "" : " (provisional)";

const SPIN = { singlet: "Singlet states", triplet: "Triplet states", both: "Singlet and triplet states" } as const;

/** Text typed in a number field: empty leaves the setting to the default, a number is kept, and anything
 *  else becomes NaN so that the form names the mistake before it sends anything. */
function parseNumber(text: string): number | null {
  if (text.trim() === "") return null;
  const n = Number(text);
  return Number.isFinite(n) ? n : Number.NaN;
}

type Defaults = MethodsOut["uv_vis_defaults"];

/** The settings of the step left at a provisional default, with their readable names ("UV-Vis method")
 *  and sources. */
export function uvVisDefaultsLeft(defaults: Defaults, v: UvVisChoice, basisFixed: boolean): { name: string; source: string }[] {
  const wanted: [string, boolean][] = [
    ["method", v.method === null], ["basis", v.basis === null && !basisFixed], ["approximation", v.approximation === null],
    ["states", v.states === null], ["spin", v.spin === null], ["solvent", v.solvent === null],
  ];
  return wanted.flatMap(([key, unset]) => unset && defaults[key]?.provisional
    ? [{ name: plainSetting(`uv_vis.${key}`), source: defaults[key]!.source }] : []);
}

/** A checkbox drawn as a switch: the track is the input itself and the knob its ::before. */
const SWITCH = "relative mt-0.5 h-5 w-9 shrink-0 appearance-none rounded-full bg-input transition-colors checked:bg-primary " +
  "before:absolute before:top-0.5 before:left-0.5 before:size-4 before:rounded-full before:bg-surface before:shadow-sm " +
  "before:transition-transform before:content-[''] checked:before:translate-x-4";

const CHOICE_BUTTON = "w-full cursor-pointer border-0 bg-transparent px-2 py-1 text-left hover:bg-brand-tint aria-pressed:bg-brand-tint aria-pressed:font-medium";

export function UvVisStep({ value: v, molecules, onChange, onBasisProblem }: {
  value: UvVisChoice; molecules: readonly DraftMolecule[]; onChange: (v: UvVisChoice) => void;
  onBasisProblem?: (message: string | null) => void;
}) {
  const api = useApi();
  const ids = { box: useId(), title: useId(), description: useId(), method: useId(), approximation: useId(), states: useId(), nm: useId(), spin: useId(), search: useId() };
  const list = useQuery({ queryKey: ["methods"], queryFn: () => api.methods(), staleTime: Infinity });
  const [statesText, setStatesText] = useState(v.states === null ? "" : String(v.states));
  const [nmText, setNmText] = useState(v.minWavelengthNm === null ? "" : String(v.minWavelengthNm));
  const [solventSearch, setSolventSearch] = useState("");
  // The typed text follows the draft when something else changes it, such as a reset of the form.
  useEffect(() => { setStatesText((t) => Object.is(parseNumber(t), v.states) ? t : v.states === null ? "" : String(v.states)); }, [v.states]);
  useEffect(() => { setNmText((t) => Object.is(parseNumber(t), v.minWavelengthNm) ? t : v.minWavelengthNm === null ? "" : String(v.minWavelengthNm)); }, [v.minWavelengthNm]);
  const set = (fields: Partial<UvVisChoice>) => onChange({ ...v, ...fields });
  const data = list.data;
  const defaultMethod = data ? String(data.uv_vis_defaults.method?.value ?? "") : "";
  const chosen = data?.uv_vis_methods.find((m) => m.name === (v.method ?? defaultMethod));
  const left = data ? uvVisDefaultsLeft(data.uv_vis_defaults, v, chosen?.basis_fixed ?? false) : [];
  const dv = data?.uv_vis_defaults ?? {};
  const defaultStates = dv.states?.value === undefined ? "" : String(dv.states.value);
  const maxStates = dv.max_states?.value === undefined ? "" : String(dv.max_states.value);
  const defaultSpin = String(dv.spin?.value ?? "") as keyof typeof SPIN;
  const defaultApproximation = String(dv.approximation?.value ?? "") as keyof typeof APPROXIMATION;
  const solventModel = String(dv.solvent_model?.value ?? "");
  const matches = (data?.solvents ?? []).filter((s) => s.name.toLowerCase().includes(solventSearch.trim().toLowerCase()));
  return (
    <div className="@container">
      <div className="grid gap-2 @min-[640px]:grid-cols-2">
        <label className="flex cursor-pointer items-start gap-3 rounded-md border border-border p-2.5 has-[:checked]:border-brand has-[:checked]:bg-brand-tint">
          <span className="flex-1"><strong id={ids.title}>UV-Vis spectrum</strong><br />
            <Hint as="span" id={ids.description}>Excited states and the predicted UV-Vis spectrum, computed after the structure is ready.</Hint></span>
          <input id={ids.box} type="checkbox" role="switch" className={SWITCH} checked={v.enabled} aria-labelledby={ids.title}
            aria-describedby={ids.description} onChange={(e) => set({ enabled: e.target.checked })} />
        </label>
      </div>
      {v.enabled && !data && <ErrorNote error={list.error} />}
      {v.enabled && data && (
        <div role="group" aria-label="UV-Vis settings" className="mt-3 grid gap-x-5 border-l-2 border-brand pl-4 @min-[640px]:grid-cols-2">
          <div>
            <Field label="UV-Vis method" htmlFor={ids.method}>
              <NativeSelect id={ids.method} value={v.method ?? ""} onChange={(e) => set({ method: e.target.value || null, basis: null })}>
                <NativeSelectOption value="">Default: {data.uv_vis_methods.find((m) => m.name === defaultMethod)?.display ?? defaultMethod}{provisionalMark(dv.method)}</NativeSelectOption>
                {data.uv_vis_methods.filter((m) => m.name !== defaultMethod).map((m) => <NativeSelectOption key={m.name} value={m.name}>{m.display}</NativeSelectOption>)}
              </NativeSelect></Field>
            {chosen && <Hint>{chosen.notes}</Hint>}
            {data.uv_vis_refused.length > 0 && (
              <details className="my-1 text-xs text-muted-foreground">
                <summary className="w-fit">Methods the UV-Vis step does not offer</summary>
                <ul className="my-1 list-disc pl-5">
                  {data.uv_vis_refused.map((r) => <li key={r.name}><strong>{r.display}:</strong> {r.reason}</li>)}
                </ul>
              </details>
            )}
          </div>
          <div>
            {chosen && (chosen.basis_fixed ? (
              <Hint className="text-sm @min-[640px]:mt-9">Basis set: {data.bases.find((b) => b.name === chosen.default_basis)?.display ?? chosen.default_basis}, which the method defines.</Hint>
            ) : (
              <BasisPicker value={v.basis} method={chosen} curated={data.bases} molecules={molecules}
                onChange={(basis) => set({ basis })} onProblem={onBasisProblem} problemLabel="UV-Vis basis set" />
            ))}
          </div>
          <Field label="Number of states" htmlFor={ids.states} hint={`How many excited states the step reports. The default is ${defaultStates}; the most is ${maxStates}.`}>
            <Input id={ids.states} className="w-24" inputMode="numeric" value={statesText} placeholder={defaultStates}
              onChange={(e) => { setStatesText(e.target.value); set({ states: parseNumber(e.target.value) }); }} /></Field>
          <Field label="Compute states down to … nm" htmlFor={ids.nm}
            hint={`The app computes more states until the last one reaches this wavelength, up to ${maxStates}. The number of states above is the minimum it reports.`}>
            <Input id={ids.nm} className="w-24" inputMode="decimal" value={nmText}
              onChange={(e) => { setNmText(e.target.value); set({ minWavelengthNm: parseNumber(e.target.value) }); }} /></Field>
          <Field label="Spin" htmlFor={ids.spin}>
            <NativeSelect id={ids.spin} value={v.spin ?? ""} onChange={(e) => set({ spin: (e.target.value || null) as UvVisChoice["spin"] })}>
              <NativeSelectOption value="">Default: {SPIN[defaultSpin] ?? defaultSpin}{provisionalMark(dv.spin)}</NativeSelectOption>
              <NativeSelectOption value="triplet">{SPIN.triplet}</NativeSelectOption>
              <NativeSelectOption value="both">{SPIN.both}</NativeSelectOption>
            </NativeSelect></Field>
          <Field label="Approximation" htmlFor={ids.approximation}>
            <NativeSelect id={ids.approximation} value={v.approximation ?? ""}
              onChange={(e) => set({ approximation: (e.target.value || null) as UvVisChoice["approximation"] })}>
              <NativeSelectOption value="">Default: {APPROXIMATION[defaultApproximation] ?? defaultApproximation}{provisionalMark(dv.approximation)}</NativeSelectOption>
              <NativeSelectOption value="tda">{APPROXIMATION.tda}</NativeSelectOption>
            </NativeSelect></Field>
          <div className="@min-[640px]:col-span-2">
            <Field label="Solvent of your measurement" htmlFor={ids.search}
              hint={v.solvent === null ? "None (gas phase) is chosen. Pick the solvent of your measurement to compare the spectrum with it." : `Chosen: ${v.solvent}, with the ${solventModel} solvent model.`}>
              <Input id={ids.search} value={solventSearch} placeholder="Search solvents" autoComplete="off" onChange={(e) => setSolventSearch(e.target.value)} /></Field>
            <ul aria-label="Solvents" className="m-0 mb-1 max-h-48 list-none overflow-auto rounded-md border border-border p-0 [&>li]:max-w-none">
              <li><button type="button" aria-pressed={v.solvent === null} onClick={() => set({ solvent: null })} className={CHOICE_BUTTON}>None (gas phase)</button></li>
              {matches.map((s) => (
                <li key={s.name}><button type="button" aria-pressed={v.solvent === s.name} onClick={() => set({ solvent: s.name })} className={CHOICE_BUTTON}>{s.name}</button></li>
              ))}
            </ul>
            {matches.length === 0 && <Hint>No solvent name contains {solventSearch.trim()}.</Hint>}
            <ProvisionalDefaults id="provisional-uv-vis" items={left} caption="UV-Vis settings at provisional defaults, with their sources" />
          </div>
        </div>
      )}
    </div>
  );
}
