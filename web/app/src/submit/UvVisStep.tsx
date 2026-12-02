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
import { provisionalSentence } from "../format/labels";
import { ErrorNote } from "../ui/Badges";
import { BasisPicker } from "./BasisPicker";
import type { DraftMolecule } from "./draft";
import type { UvVisChoice } from "./jobInput";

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

/** The settings of the step left at a provisional default, with their sources. */
export function uvVisDefaultsLeft(defaults: Defaults, v: UvVisChoice, basisFixed: boolean): { name: string; source: string }[] {
  const wanted: [string, string, boolean][] = [
    ["method", "the method", v.method === null], ["basis", "the basis set", v.basis === null && !basisFixed],
    ["approximation", "the approximation", v.approximation === null], ["states", "the number of states", v.states === null],
    ["spin", "the spin", v.spin === null], ["solvent", "the gas phase when no solvent is chosen", v.solvent === null],
  ];
  return wanted.flatMap(([key, name, unset]) => unset && defaults[key]?.provisional ? [{ name, source: defaults[key]!.source }] : []);
}

const CHOICE_BUTTON = "w-full cursor-pointer border-0 bg-transparent px-2 py-1 text-left hover:bg-brand-tint aria-pressed:bg-brand-tint aria-pressed:font-medium";

export function UvVisStep({ value: v, molecules, onChange, onBasisProblem }: {
  value: UvVisChoice; molecules: readonly DraftMolecule[]; onChange: (v: UvVisChoice) => void;
  onBasisProblem?: (message: string | null) => void;
}) {
  const api = useApi();
  const ids = { box: useId(), method: useId(), approximation: useId(), states: useId(), nm: useId(), spin: useId(), search: useId() };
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
    <div className="mt-3 border-t border-border pt-3">
      <label className="flex items-center gap-2 font-medium" htmlFor={ids.box}>
        <input id={ids.box} type="checkbox" checked={v.enabled} onChange={(e) => set({ enabled: e.target.checked })} />
        Also compute a UV-Vis spectrum</label>
      {v.enabled && !data && <ErrorNote error={list.error} />}
      {v.enabled && data && (
        <div className="mt-2">
          <Field label="UV-Vis method" htmlFor={ids.method}>
            <NativeSelect id={ids.method} value={v.method ?? ""} onChange={(e) => set({ method: e.target.value || null, basis: null })}>
              <NativeSelectOption value="">Default: {data.uv_vis_methods.find((m) => m.name === defaultMethod)?.display ?? defaultMethod}{provisionalMark(dv.method)}</NativeSelectOption>
              {data.uv_vis_methods.filter((m) => m.name !== defaultMethod).map((m) => <NativeSelectOption key={m.name} value={m.name}>{m.display}</NativeSelectOption>)}
            </NativeSelect></Field>
          {chosen && <Hint>{chosen.notes}</Hint>}
          {data.uv_vis_refused.length > 0 && (
            <details className="my-1 text-xs text-muted-foreground">
              <summary className="cursor-pointer">Methods the UV-Vis step does not offer</summary>
              <ul className="my-1 list-disc pl-5">
                {data.uv_vis_refused.map((r) => <li key={r.name}><strong>{r.display}:</strong> {r.reason}</li>)}
              </ul>
            </details>
          )}
          {chosen && (chosen.basis_fixed ? (
            <Hint>Basis set: {data.bases.find((b) => b.name === chosen.default_basis)?.display ?? chosen.default_basis}, which the method defines.</Hint>
          ) : (
            <BasisPicker value={v.basis} method={chosen} curated={data.bases} molecules={molecules}
              onChange={(basis) => set({ basis })} onProblem={onBasisProblem} problemLabel="UV-Vis basis set" />
          ))}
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
          <Field label="Solvent of your measurement" htmlFor={ids.search}
            hint={v.solvent === null ? "None (gas phase) is chosen. Pick the solvent of your measurement to compare the spectrum with it." : `Chosen: ${v.solvent}, with the ${solventModel} solvent model.`}>
            <Input id={ids.search} value={solventSearch} placeholder="Search solvents" autoComplete="off" onChange={(e) => setSolventSearch(e.target.value)} /></Field>
          <ul aria-label="Solvents" className="m-0 mb-1 max-h-48 list-none overflow-auto rounded-md border border-border p-0">
            <li><button type="button" aria-pressed={v.solvent === null} onClick={() => set({ solvent: null })} className={CHOICE_BUTTON}>None (gas phase)</button></li>
            {matches.map((s) => (
              <li key={s.name}><button type="button" aria-pressed={v.solvent === s.name} onClick={() => set({ solvent: s.name })} className={CHOICE_BUTTON}>{s.name}</button></li>
            ))}
          </ul>
          {matches.length === 0 && <Hint>No solvent name contains {solventSearch.trim()}.</Hint>}
          {left.length > 0 && <p className="my-1 text-xs text-warning">{provisionalSentence(left.map((l) => l.name))}</p>}
          {left.length > 0 && (
            <details className="my-1 text-xs text-muted-foreground">
              <summary className="cursor-pointer">Sources of the UV-Vis defaults</summary>
              <ul className="my-1 list-disc pl-5">{left.map((l) => <li key={l.name}><strong>{l.name}:</strong> {l.source}</li>)}</ul>
            </details>
          )}
        </div>
      )}
    </div>
  );
}
