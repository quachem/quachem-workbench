// The UV-Vis spectrum of the excited states (spec section 2, job 1b). The workbench broadens each
// vertical excitation into a Gaussian on the energy axis and draws the molar absorption coefficient
// ε against wavelength, energy or wavenumber, with a stick per singlet state at a height set by its
// oscillator strength f. Measured bands are dashed lines and an imported measured trace is a dashed
// curve, both in the measured colour (workbench.css). A result whose excited states did not converge
// gets the table of converged states and no chart.
import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { Field, Fieldset, Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Marking } from "../ui/Badges";
import type { ExcitedState, JobOut, ResultOut, UvVisAnnotations } from "../api/types";
import { useApi } from "../app/api-context";
import { parseJcamp } from "../chem/jcamp";
import { isStub } from "../chem/stub";
import { curveOn, epsilonAt, EV_TO_CM1, evToCm1, evToNm, matchBands, MIN_MATCH_F, nmToEv, parseBandList,
  parseUvVisTrace, type MeasuredBand } from "../chem/uvvis";
import { phaseSentence, sticksOf, uvVisCsv, uvVisJcamp, uvVisLevel, uvVisStatesCsv } from "../chem/uvvisExport";
import { downloadText } from "../ui/download";
import { LABEL_ROW, LineSample } from "./SpectrumView";
import { UvVisHover, type UvVisReading } from "./UvVisHover";
import { saveText, useSavedUvVis } from "./useSavedIr";

type Axis = "nm" | "ev" | "cm-1";
type TraceKind = "absorbance" | "epsilon" | "log-epsilon";
type SavedTrace = { name: string; kind: TraceKind; x_nm: number[]; y: number[] };

const W = 760;
const H = 320;
const PAD = { left: 64, right: 56, top: 12, bottom: 56 };
/** The longest trace and the most bands the service saves with a job (storage/annotations.py). */
const MAX_SAVED_TRACE_POINTS = 20000;
const MAX_SAVED_BANDS = 2000;
export const DEFAULT_FWHM_EV = 0.3;
const MAX_FWHM_EV = 2;
const MIN_FWHM_EV = 0.01;
const MAX_SHIFT_EV = 3;
/** How near, in viewBox units, the crosshair must be to a stick to count as on it. */
const STICK_REACH = 8;

const AXES: Record<Axis, { label: string; unit: string; title: string; defaults: { from: number; to: number }; step: number; digits: number }> = {
  nm: { label: "Wavelength (nm)", unit: "nm", title: "Wavelength (nm)", defaults: { from: 190, to: 800 }, step: 1, digits: 0 },
  ev: { label: "Energy (eV)", unit: "eV", title: "Energy (eV)", defaults: { from: 1.55, to: 6.5 }, step: 0.01, digits: 2 },
  "cm-1": { label: "Wavenumber (cm⁻¹)", unit: "cm⁻¹", title: "Wavenumber (cm⁻¹)", defaults: { from: 12500, to: 52600 }, step: 100, digits: 0 },
};

/** The energy in eV at a value on the axis, or null when the value has no energy (zero or below on the nm axis). */
function evAt(axis: Axis, v: number): number | null {
  if (axis === "ev") return v;
  if (axis === "cm-1") return v / EV_TO_CM1;
  return v > 0 ? nmToEv(v) : null;
}

/** The value on the axis of an energy in eV; NaN for an energy that has no wavelength, so nothing is drawn for it. */
function posOf(axis: Axis, ev: number): number {
  if (axis === "ev") return ev;
  if (axis === "cm-1") return evToCm1(ev);
  return ev > 0 ? evToNm(ev) : NaN;
}

/** The same range on another axis, rounded to the digits the researcher types there. */
function convertRange(from: Axis, to: Axis, range: { from: number; to: number }): { from: number; to: number } {
  const a = evAt(from, range.from);
  const b = evAt(from, range.to);
  if (a === null || b === null || !(a > 0) || !(b > 0)) return AXES[to].defaults;
  const [p, q] = [posOf(to, a), posOf(to, b)].sort((x, y) => x - y);
  const round = (v: number) => to === "cm-1" ? Math.round(v / 100) * 100 : Number(v.toFixed(AXES[to].digits));
  return { from: round(p!), to: round(q!) };
}

/** Round tick positions that cover 0 or `from` to `to`, about `count` of them. */
function niceStep(span: number, count: number): number {
  const raw = span / count;
  const power = 10 ** Math.floor(Math.log10(raw));
  const unit = [1, 2, 5, 10].find((m) => m * power >= raw)!;
  return unit * power;
}

function niceTicks(from: number, to: number, count: number): number[] {
  const step = niceStep(to - from, count);
  const out: number[] = [];
  for (let v = Math.ceil(from / step - 1e-9) * step; v <= to + 1e-9; v += step) out.push(Number(v.toPrecision(12)));
  return out;
}

/** The top of a 0-based axis: the first round value from the ticks at or above `max`. */
function niceTop(max: number, count: number): number {
  const step = niceStep(max, count);
  return Math.ceil(max / step - 1e-9) * step;
}

const group = (n: number) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, " ");

/** ε to three significant figures, with a no-break space between thousands: "11 800". */
export function epsilonText(v: number): string {
  if (v >= 1000) return group(Math.round(Number(v.toPrecision(3))));
  if (v >= 1) return String(Number(v.toPrecision(3)));
  return v > 0 ? String(Number(v.toPrecision(2))) : "0";
}

function tickText(axis: Axis, v: number): string {
  return axis === "ev" ? v.toFixed(1) : group(v);
}

/** "+0.10", "−0.20": the shift as the legend and the exports state it. */
export function shiftText(shift: number): string {
  return `${shift < 0 ? "−" : "+"}${Math.abs(shift).toFixed(2)}`;
}

/** A band as a line of the band list: "244 12000 label". */
function bandLine(b: { wavelength_nm: number; epsilon?: number | null; label?: string }): string {
  return [String(b.wavelength_nm), b.epsilon == null ? "" : String(b.epsilon), b.label].filter(Boolean).join(" ");
}

function pairsText(state: ExcitedState, limit = 3): string {
  return state.pairs.slice(0, limit).map((p) => `${p.label} ${p.weight.toFixed(2)}`).join(", ");
}

export function UvVisView({ job, out }: { job: JobOut; out: ResultOut }) {
  const block = out.result.excited_states!;
  const api = useApi();
  const ids = { fwhm: useId(), shift: useId(), bands: useId(), from: useId(), to: useId() };
  const failed = out.summary.status === "failed";
  const states = useMemo(() => block.states.filter((s) => s.converged), [block]);
  const sticks = useMemo(() => sticksOf(block), [block]);

  const methods = useQuery({ queryKey: ["methods"], queryFn: () => api.methods(), staleTime: Infinity }).data;
  // The curated list holds the display names the service writes in its files (BASIS_DISPLAY); a basis
  // set outside it keeps its own name there too. Until both lists are read there is no level to write.
  const curated = useQuery({ queryKey: ["basis-sets", "curated"], queryFn: () => api.basisSets(""), staleTime: Infinity }).data?.curated;
  const level = useMemo(() => {
    const m = methods?.uv_vis_methods.find((x) => x.name === block.method);
    if (!m || !curated) return null;
    return uvVisLevel(m, curated.find((b) => b.name === block.basis)?.display ?? block.basis);
  }, [methods, curated, block]);

  // A change by the researcher, as opposed to a value the workbench filled in, is saved with the job.
  const changed = useRef(false);
  const [axis, setAxisState] = useState<Axis>("nm");
  const [range, setRange] = useState(AXES.nm.defaults);
  const [fwhmText, setFwhmText] = useState(String(DEFAULT_FWHM_EV));
  const [shiftInput, setShiftInput] = useState("0");
  const [bandText, setBandText] = useState("");
  const [trace, setTrace] = useState<SavedTrace | null>(null);
  // The trace saved with the job, kept when the researcher loads one too long to save.
  const savedTrace = useRef<SavedTrace | null>(null);
  const [traceKind, setTraceKind] = useState<TraceKind>("absorbance");
  const [traceError, setTraceError] = useState<string | null>(null);
  const [rowActive, setRowActive] = useState<number | null>(null);
  const [chartActive, setChartActive] = useState<number | null>(null);
  const active = rowActive ?? chartActive;

  const changeAxis = (next: Axis) => {
    changed.current = true;
    setRange((r) => convertRange(axis, next, r));
    setAxisState(next);
  };
  const apply = useCallback((record: UvVisAnnotations) => {
    changed.current = false;
    setBandText((record.bands ?? []).map(bandLine).join("\n"));
    setTrace(record.trace ?? null);
    savedTrace.current = record.trace ?? null;
    setFwhmText(String(record.fwhm_ev));
    setShiftInput(String(record.shift_ev));
    setAxisState(record.axis);
    setRange(AXES[record.axis].defaults);
  }, []);
  const saved = useSavedUvVis(job.job_id, apply);
  const locked = !saved.ready; // nothing is typed over before the saved record is shown

  const fwhm = Number(fwhmText);
  const shift = Number(shiftInput);
  const valid = fwhm >= MIN_FWHM_EV && fwhm <= MAX_FWHM_EV && Number.isFinite(shift) && Math.abs(shift) <= MAX_SHIFT_EV
    && range.from > 0 && range.from < range.to && Number.isFinite(range.to);
  const { bands, problems } = useMemo(() => parseBandList(bandText), [bandText]);
  const traceTooLong = trace !== null && trace.x_nm.length > MAX_SAVED_TRACE_POINTS;
  const tooManyBands = bands.length > MAX_SAVED_BANDS;

  useEffect(() => {
    if (!changed.current || !saved.ready || !valid || tooManyBands) return;
    if (trace && !traceTooLong) savedTrace.current = trace;
    saved.schedule({ bands: bands.map((b) => ({ wavelength_nm: b.wavelengthNm, epsilon: b.epsilon, label: b.label })),
      trace: savedTrace.current, fwhm_ev: fwhm, shift_ev: shift, axis });
    // saved.schedule is a new function each render; the effect runs when the saved values change.
  }, [bandText, trace, fwhmText, shiftInput, axis, saved.ready, traceTooLong, valid, tooManyBands]);

  const curve = useMemo(() => valid ? curveOn(axis, sticks, fwhm, shift, range.from, range.to) : { x: [], y: [] },
    [axis, sticks, fwhm, shift, range, valid]);
  const matches = useMemo(() => failed || !valid ? [] : matchBands(bands.map((b) => b.wavelengthNm), sticks, MIN_MATCH_F, shift),
    [bands, sticks, shift, failed, valid]);

  // The measured trace on the plot: an ε trace as it is, an absorbance trace scaled to the predicted maximum.
  const shownTrace = useMemo(() => {
    if (!trace) return null;
    const y = trace.kind === "log-epsilon" ? trace.y.map((v) => 10 ** v) : trace.y;
    return { x: trace.x_nm, y, scaled: trace.kind === "absorbance" };
  }, [trace]);
  const inRange = (v: number) => v >= range.from && v <= range.to;
  const traceAt = (nm: number) => { const e = evAt("nm", nm); return e === null ? NaN : posOf(axis, e); };
  const predictedMax = Math.max(0, ...curve.y);
  const traceValues = shownTrace ? shownTrace.x.map((nm, i) => ({ v: traceAt(nm), y: shownTrace.y[i]! })).filter((p) => inRange(p.v)) : [];
  const traceMax = Math.max(0, ...traceValues.map((p) => p.y));
  const traceScale = shownTrace?.scaled ? (traceMax > 0 && predictedMax > 0 ? predictedMax / traceMax : 0) : 1;
  const epsTop = niceTop(Math.max(1, predictedMax, shownTrace?.scaled ? 0 : traceMax) * 1.04, 5);
  const singlets = states.filter((s) => s.spin === "singlet");
  const fTop = niceTop(Math.max(0.01, ...singlets.map((s) => s.oscillator_strength)) * 1.04, 5);

  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;
  const sx = (v: number) => PAD.left + ((v - range.from) / (range.to - range.from)) * plotW;
  const sEps = (v: number) => H - PAD.bottom - (v / epsTop) * plotH;
  const sF = (v: number) => H - PAD.bottom - (v / fTop) * plotH;
  const xTicks = valid ? niceTicks(range.from, range.to, 7) : [];
  const epsTicks = niceTicks(0, epsTop, 4);
  const fTicks = niceTicks(0, fTop, 4);
  const stateX = (s: ExcitedState) => sx(posOf(axis, s.energy_ev + shift));
  const bandX = (b: MeasuredBand) => sx(posOf(axis, nmToEv(b.wavelengthNm)));
  const bandsInRange = bands.filter((b) => inRange(posOf(axis, nmToEv(b.wavelengthNm))));
  const labels = placeBandLabels(bandsInRange.map((b) => ({ x: bandX(b), text: b.label })), PAD.left, W - PAD.right);
  const labelRows = labels.length > 0 ? 1 : 0;
  const stateWavelength = (s: ExcitedState) => s.energy_ev + shift > 0 ? evToNm(s.energy_ev + shift) : null;

  const read = useCallback((value: number): UvVisReading => {
    const ev = evAt(axis, value);
    const eps = ev === null ? 0 : epsilonAt(ev, sticks, fwhm, shift);
    const nm = ev === null || ev <= 0 ? null : evToNm(ev);
    const head = axis === "nm" ? `${Math.round(value)} nm (${(ev ?? 0).toFixed(2)} eV), ε ${epsilonText(eps)}`
      : axis === "ev" ? `${value.toFixed(2)} eV (${nm === null ? "—" : Math.round(nm)} nm), ε ${epsilonText(eps)}`
        : `${group(Math.round(value))} cm⁻¹ (${nm === null ? "—" : Math.round(nm)} nm), ε ${epsilonText(eps)}`;
    let nearest: ExcitedState | null = null;
    let nearestPx = Infinity;
    for (const s of states) {
      const px = Math.abs(((posOf(axis, s.energy_ev + shift) - value) / (range.to - range.from)) * plotW);
      if (px < nearestPx) { nearest = s; nearestPx = px; }
    }
    const lines = [head];
    if (nearest) {
      const wl = stateWavelength(nearest);
      const pair = nearest.pairs[0];
      lines.push(`State ${nearest.index}${nearest.spin === "triplet" ? " (triplet)" : ""}: ${wl === null ? "—" : `${wl.toFixed(1)} nm`}` +
        `${nearest.spin === "singlet" ? `, f ${nearest.oscillator_strength.toFixed(3)}` : ""}${pair ? `, ${pair.label} ${pair.weight.toFixed(2)}` : ""}`);
    }
    return { lines, state: nearest && nearestPx <= STICK_REACH ? nearest.index : null };
    // stateWavelength reads the shift, which is in the dependencies.
  }, [axis, sticks, fwhm, shift, states, range, plotW]);
  const strongest = singlets.filter((s) => inRange(posOf(axis, s.energy_ev + shift)))
    .reduce<ExcitedState | null>((best, s) => best === null || s.oscillator_strength > best.oscillator_strength ? s : best, null);
  const start = strongest ? posOf(axis, strongest.energy_ev + shift) : (range.from + range.to) / 2;

  const loadTrace = async (file: File) => {
    try {
      const text = await file.text();
      changed.current = true;
      if (/\.(jdx|dx|jcamp)$/i.test(file.name) || text.trimStart().startsWith("##")) {
        // JCAMP-DX states its own units.
        const j = parseJcamp(text, "wavelength");
        setTraceKind(j.kind);
        setTrace({ x_nm: j.x, y: j.y, kind: j.kind, name: (j.title ? `${file.name} (${j.title})` : file.name).slice(0, 200) });
      } else {
        const t = parseUvVisTrace(text, traceKind);
        // A log ε column is converted when it is read, so the saved trace holds ε.
        setTrace({ x_nm: t.xNm, y: t.y, kind: traceKind === "log-epsilon" ? "epsilon" : traceKind, name: file.name.slice(0, 200) });
      }
      setTraceError(null);
    } catch (error) {
      setTraceError(`${file.name}: ${(error as Error).message}`);
    }
  };

  const solventNote = phaseSentence(block);
  const otherWarnings = out.summary.warnings.filter((w) => w !== solventNote);
  const stub = isStub(out);
  const legendWidth = `Gaussian width ${Number.isFinite(fwhm) ? fwhm : fwhmText} eV${shift ? `, shifted by ${shiftText(shift)} eV` : ""}`;
  const chartLabel = `UV-Vis spectrum of ${job.name}, ${states.length} states, ${range.from} to ${range.to} ${AXES[axis].unit}` +
    (bands.length ? `; measured bands: ${bands.map((b) => `${b.wavelengthNm} nm${b.label ? ` ${b.label}` : ""}`).join(", ")}` : "");
  const failure = out.summary.failure;

  const stateRows = (
    <>
      <h2>States</h2>
      <table className="rows" aria-label="Computed excited states">
        <thead><tr><th className="num">State</th><th>Spin</th><th className="num">Wavelength (nm)</th><th className="num">Energy (eV)</th>
          <th className="num">f</th><th>Strongest orbital pairs</th>{states.some((s) => s.overlap_lambda != null) && <th className="num">Λ</th>}</tr></thead>
        <tbody>
          {states.map((s) => (
            <tr key={s.index} tabIndex={0} data-highlighted={active === s.index || undefined}
              onMouseEnter={() => setRowActive(s.index)} onMouseLeave={() => setRowActive(null)}
              onFocus={() => setRowActive(s.index)} onBlur={() => setRowActive(null)}>
              <td className="num">{s.index}</td><td>{s.spin}</td><td className="num">{s.wavelength_nm.toFixed(1)}</td>
              <td className="num">{s.energy_ev.toFixed(2)}</td><td className="num">{s.spin === "triplet" ? "" : s.oscillator_strength.toFixed(3)}</td>
              <td>{pairsText(s)}</td>
              {states.some((x) => x.overlap_lambda != null) && <td className="num">{s.overlap_lambda == null ? "" : s.overlap_lambda.toFixed(2)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
      <Hint>The table gives the computed values{shift ? `, without the energy shift of ${shiftText(shift)} eV that the chart and the pairing apply` : ""}.
        Λ is the overlap of the orbitals an electron moves between; a low value suggests charge-transfer character.</Hint>
    </>
  );

  if (failed) {
    return (
      <div className="spectrum">
        <Marking as="p" tone="error" role="alert">The excited states did not converge, so the workbench draws no spectrum.
          {failure ? ` ${failure.message}.` : ""}{failure?.suggestions.length ? ` ${failure.suggestions.join(" ")}` : ""}</Marking>
        {states.length > 0 ? stateRows : <Hint>No excited state converged.</Hint>}
      </div>
    );
  }

  return (
    <div className="spectrum">
      <div className="grid grid-cols-[repeat(auto-fit,minmax(340px,1fr))] gap-4">
        <div>
          <Fieldset legend="Axis">
            <div className="my-1 flex flex-wrap items-center gap-4">
              {(Object.keys(AXES) as Axis[]).map((a) => (
                <label key={a} className="flex items-center gap-2"><input type="radio" name="uv-axis" checked={axis === a} disabled={locked}
                  onChange={() => changeAxis(a)} /> {AXES[a].label}</label>
              ))}
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <label htmlFor={ids.from} className="flex items-center gap-2">From <Input id={ids.from} type="number" className="w-28" disabled={locked} value={range.from} step={AXES[axis].step}
                onChange={(e) => setRange({ ...range, from: Number(e.target.value) })} /></label>
              <label htmlFor={ids.to} className="flex items-center gap-2">to <Input id={ids.to} type="number" className="w-28" disabled={locked} value={range.to} step={AXES[axis].step}
                onChange={(e) => setRange({ ...range, to: Number(e.target.value) })} /> {AXES[axis].unit}</label>
            </div>
          </Fieldset>
          <Field label="Band width (FWHM, eV)" htmlFor={ids.fwhm}>
            <Input id={ids.fwhm} inputMode="decimal" value={fwhmText} disabled={locked} onChange={(e) => { changed.current = true; setFwhmText(e.target.value); }} /></Field>
          <Hint>The width of each predicted band. {DEFAULT_FWHM_EV} eV is the workbench&apos;s starting value (provisional).</Hint>
          <Field label="Energy shift (eV)" htmlFor={ids.shift}>
            <Input id={ids.shift} inputMode="decimal" value={shiftInput} disabled={locked} onChange={(e) => { changed.current = true; setShiftInput(e.target.value); }} /></Field>
          <Hint>An empirical adjustment applied to every state. Any shift you use is stated in the export and the methods paragraph.</Hint>
          {!valid && <Marking as="p" tone="error" role="alert">The band width must be between {MIN_FWHM_EV} and {MAX_FWHM_EV} eV, the
            shift between −{MAX_SHIFT_EV} and {MAX_SHIFT_EV} eV, and the range must run from a lower to a higher positive value.</Marking>}
        </div>
        <div>
          <Field label="Measured bands" htmlFor={ids.bands}>
            <Textarea id={ids.bands} rows={6} value={bandText} disabled={locked} onChange={(e) => { changed.current = true; setBandText(e.target.value); }}
              placeholder={"One band per line: wavelength in nm, then an optional ε (or log ε followed by its value) and a label\n254 11800 B band\n280"} /></Field>
          {problems.map((p) => <Hint key={p} className="text-warning">{p}</Hint>)}
          {tooManyBands && <Hint className="text-warning">The workbench saves at most {MAX_SAVED_BANDS} bands with a job, so it does not save this list.</Hint>}
          <Hint>The workbench saves the bands, the spectrum file, the width, the shift and the axis with the job a second after each change.</Hint>
          <p role="status" className="my-0.5 min-h-4 text-xs text-muted-foreground">{locked ? "Reading the UV-Vis data saved with the job…" : saveText(saved.state, "UV-Vis data")}</p>
          {saved.readError && <Hint className="text-error" role="alert">The workbench could not read the UV-Vis data saved with
            the job: {saved.readError}</Hint>}
          <Fieldset legend="Measured spectrum file (JCAMP-DX, or two columns: wavelength in nm, value)">
            <div className="my-1 flex flex-wrap items-center gap-4">
              <label className="flex items-center gap-2"><input type="radio" name="uv-trace-kind" checked={traceKind === "absorbance"} disabled={locked} onChange={() => setTraceKind("absorbance")} /> Absorbance</label>
              <label className="flex items-center gap-2"><input type="radio" name="uv-trace-kind" checked={traceKind === "epsilon"} disabled={locked} onChange={() => setTraceKind("epsilon")} /> ε (L mol⁻¹ cm⁻¹)</label>
              <label className="flex items-center gap-2"><input type="radio" name="uv-trace-kind" checked={traceKind === "log-epsilon"} disabled={locked} onChange={() => setTraceKind("log-epsilon")} /> log ε</label>
            </div>
            <input type="file" disabled={locked} accept=".jdx,.dx,.jcamp,.csv,.txt,.tsv,.dat" aria-label="Measured spectrum file" className="max-w-full text-[13px] text-text2 file:mr-3 file:h-8 file:cursor-pointer file:rounded-md file:border file:border-input file:bg-surface file:px-3 file:font-medium file:text-foreground hover:file:bg-head"
              onChange={(e) => { const f = e.target.files?.[0]; if (f) void loadTrace(f); }} />
            {traceError && <Hint className="text-error" role="alert">{traceError}</Hint>}
            {trace && <Hint>Showing {trace.name}{trace.kind === "absorbance" ? ", scaled to the height of the predicted curve" : ""}.</Hint>}
            {traceTooLong && <Hint className="text-warning">This spectrum has {trace.x_nm.length} points, so the workbench shows it
              but does not save it with the job; it saves a spectrum of at most {MAX_SAVED_TRACE_POINTS} points. {savedTrace.current
                ? `The job keeps the spectrum saved before, ${savedTrace.current.name}.` : "The job keeps no spectrum."} Cut
              the file to 190–800 nm or thin it to save it.</Hint>}
          </Fieldset>
        </div>
      </div>
      {valid && (
        <>
          <UvVisHover from={range.from} to={range.to} step={AXES[axis].step} read={read} start={start} onState={setChartActive}
            plot={{ left: PAD.left, right: W - PAD.right, top: PAD.top, bottom: H - PAD.bottom, width: W, height: H }}
            tooltipTop={PAD.top + LABEL_ROW * (labelRows + 1)}>
            <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={chartLabel}>
              <line className="axis" x1={PAD.left} y1={H - PAD.bottom} x2={W - PAD.right} y2={H - PAD.bottom} />
              <line className="axis" x1={PAD.left} y1={PAD.top} x2={PAD.left} y2={H - PAD.bottom} />
              <line className="axis" x1={W - PAD.right} y1={PAD.top} x2={W - PAD.right} y2={H - PAD.bottom} />
              {xTicks.map((t) => (
                <g key={t}>
                  <line className="axis" x1={sx(t)} x2={sx(t)} y1={H - PAD.bottom} y2={H - PAD.bottom + 4} />
                  <text className="tick" x={sx(t)} y={H - PAD.bottom + 16} textAnchor="middle">{tickText(axis, t)}</text>
                </g>
              ))}
              {epsTicks.map((t) => (
                <g key={t}>
                  <line className="axis" x1={PAD.left - 4} x2={PAD.left} y1={sEps(t)} y2={sEps(t)} />
                  <text className="tick" x={PAD.left - 7} y={sEps(t) + 4} textAnchor="end">{group(t)}</text>
                </g>
              ))}
              {fTicks.map((t) => (
                <g key={t}>
                  <line className="axis" x1={W - PAD.right} x2={W - PAD.right + 4} y1={sF(t)} y2={sF(t)} />
                  <text className="tick" x={W - PAD.right + 7} y={sF(t) + 4}>{String(Number(t.toPrecision(3)))}</text>
                </g>
              ))}
              <text className="tick" x={(PAD.left + W - PAD.right) / 2} y={H - 22} textAnchor="middle">{AXES[axis].title}</text>
              {shownTrace?.scaled && <text className="tick" x={(PAD.left + W - PAD.right) / 2} y={H - 6} textAnchor="middle">Dashed curve: measured absorbance, scaled to the predicted maximum</text>}
              <text className="tick" x={12} y={PAD.top + plotH / 2} transform={`rotate(-90 12 ${PAD.top + plotH / 2})`} textAnchor="middle">ε (L mol⁻¹ cm⁻¹)</text>
              <text className="tick" x={W - 10} y={PAD.top + plotH / 2} transform={`rotate(90 ${W - 10} ${PAD.top + plotH / 2})`} textAnchor="middle">Oscillator strength</text>
              {shownTrace && (
                <polyline className="trace" points={traceValues.map((p) => `${sx(p.v)},${sEps(p.y * traceScale)}`).join(" ")} />
              )}
              <polyline className="curve" points={curve.x.map((x, i) => `${sx(x)},${sEps(curve.y[i]!)}`).join(" ")} />
              {singlets.filter((s) => inRange(posOf(axis, s.energy_ev + shift))).map((s) => (
                <line key={s.index} className={active === s.index ? "stick active" : "stick"} x1={stateX(s)} x2={stateX(s)} y1={sF(0)} y2={sF(s.oscillator_strength)}>
                  <title>{`State ${s.index}: ${stateWavelength(s)?.toFixed(1)} nm, f ${s.oscillator_strength.toFixed(3)}`}</title>
                </line>
              ))}
              {states.filter((s) => s.spin === "triplet" && inRange(posOf(axis, s.energy_ev + shift))).map((s) => (
                <line key={s.index} className={active === s.index ? "triplet-mark active" : "triplet-mark"} x1={stateX(s)} x2={stateX(s)} y1={sF(0)} y2={sF(0) - 8}>
                  <title>{`State ${s.index} (triplet): ${stateWavelength(s)?.toFixed(1)} nm`}</title>
                </line>
              ))}
              {bandsInRange.map((b, i) => (
                <line key={`${b.wavelengthNm}-${i}`} className="measured" x1={bandX(b)} x2={bandX(b)} y1={PAD.top} y2={sF(0)}>
                  <title>{`Measured band ${b.wavelengthNm} nm${b.epsilon != null ? `, ε ${epsilonText(b.epsilon)}` : ""}${b.label ? `, ${b.label}` : ""}`}</title>
                </line>
              ))}
              {labels.map((l, i) => (
                <text key={i} className="measured-label" x={l.x} y={PAD.top + LABEL_ROW - 2} textAnchor={l.anchor}>{l.text}</text>
              ))}
            </svg>
          </UvVisHover>
          {/* Each entry shows a sample of its line; the words carry the meaning without the sample. */}
          <div className="legend">
            <span><LineSample className="curve" />Solid line: predicted spectrum, {legendWidth}</span>
            <span><LineSample className="stick" />Vertical lines: oscillator strength of each singlet state (right axis)</span>
            {singlets.length < states.length && <span><LineSample className="triplet-mark" />Short marks on the axis: triplet states</span>}
            {bands.length > 0 && <span><LineSample className="measured" />Dashed lines: your measured bands</span>}
            {trace && <span><LineSample className="trace" />Dashed curve: {trace.name}</span>}
          </div>
        </>
      )}
      <Hint>The solid line is the spectrum the calculation predicts: each state is a vertical excitation, drawn as a
        Gaussian band of the width above. The calculation gives band positions and strengths only, and the dashed
        lines are the bands you measured.</Hint>
      <Marking as="p" tone="warning" role="note">{solventNote}</Marking>
      {otherWarnings.map((w) => <Marking as="p" key={w} tone="warning" role="note">{w}</Marking>)}
      {stateRows}
      {matches.length > 0 && (
        <>
          <h2>Measured bands and the computed states they pair with</h2>
          <Hint>Each band is paired with the nearest computed state that is strong enough to see (f of {MIN_MATCH_F} or more,
            provisional). A pairing is a reading aid, not an assignment. A difference is the computed value minus the measured
            one, with any energy shift applied.</Hint>
          <table className="rows" aria-label="Measured bands and the nearest computed state">
            <thead><tr><th className="num">Measured (nm)</th><th className="num">Measured ε</th><th>Nearest state</th><th className="num">Its wavelength (nm)</th>
              <th className="num">Difference (eV)</th><th className="num">Difference (nm)</th></tr></thead>
            <tbody>
              {matches.map((m, i) => {
                const state = m.stateIndex === null ? null : states[m.stateIndex]!;
                const wl = state ? stateWavelength(state) : null;
                const signed = (v: number | null, d: number) => v === null ? "" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(d)}`;
                return (
                  <tr key={i}><td className="num">{m.measuredNm}</td><td className="num">{bands[i]!.epsilon == null ? "" : epsilonText(bands[i]!.epsilon!)}</td>
                    <td>{state ? `State ${state.index}` : `No state with f of ${MIN_MATCH_F} or more`}</td>
                    <td className="num">{wl === null ? "" : wl.toFixed(1)}</td><td className="num">{signed(m.differenceEv, 2)}</td>
                    <td className="num">{signed(m.differenceNm, 1)}</td></tr>
                );
              })}
            </tbody>
          </table>
        </>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        <Button type="button" variant="outline" disabled={!valid || level === null} onClick={() => downloadText(`${job.name}-uv-vis.csv`,
          uvVisCsv(job.name, block, level!, fwhm, shift, stub), "text/csv")}><Download />Download the spectrum (CSV)</Button>
        <Button type="button" variant="outline" disabled={!valid || level === null} onClick={() => downloadText(`${job.name}-uv-vis.jdx`,
          uvVisJcamp(job.name, block, level!, fwhm, shift, stub), "chemical/x-jcamp-dx")}><Download />Download the spectrum (JCAMP-DX)</Button>
        <Button type="button" variant="outline" disabled={level === null} onClick={() => downloadText(`${job.name}-excited-states.csv`,
          uvVisStatesCsv(job.name, block, level!, stub), "text/csv")}><Download />Download the states (CSV)</Button>
      </div>
    </div>
  );
}

const LABEL_CHAR = 5.5; // viewBox units per character of a measured-band label (10px text)
const LABEL_GAP = 3;

/**
 * Where each measured band's label goes. A dashed line runs the full height of the chart, so a label
 * that crosses another band's line cannot be moved to another row. The label starts at its own line when
 * the space up to the next line holds it, ends at its own line when only the space before it does, and is
 * cut short with an ellipsis when neither does, on the side ahead of the line if that holds one character and the side behind it otherwise. A label with no room for one character
 * and the ellipsis is left out; the band keeps its description for the tooltip and the screen reader.
 * Every other band counts as a neighbour, even one within a pixel, so two labels never overlap.
 */
export function placeBandLabels(bands: { x: number; text: string }[], left: number, right: number):
    { x: number; text: string; anchor: "start" | "end" }[] {
  const sorted = [...bands].sort((a, b) => a.x - b.x);
  const out: { x: number; text: string; anchor: "start" | "end" }[] = [];
  let taken = left; // the label before this one ends here
  sorted.forEach((band, i) => {
    if (!band.text) return;
    const after = sorted[i + 1]?.x ?? right;
    const before = Math.max(taken, sorted[i - 1]?.x ?? left);
    const width = band.text.length * LABEL_CHAR;
    const ahead = after - band.x - 2 * LABEL_GAP;
    const behind = band.x - before - 2 * LABEL_GAP;
    if (width <= ahead) {
      out.push({ x: band.x + LABEL_GAP, text: band.text, anchor: "start" });
      taken = band.x + LABEL_GAP + width;
    } else if (width <= behind) {
      out.push({ x: band.x - LABEL_GAP, text: band.text, anchor: "end" });
      taken = band.x;
    } else {
      // The ellipsis goes on the ahead side when one character fits there, otherwise on the side behind.
      const room = (space: number) => Math.floor(space / LABEL_CHAR) - 1;
      const forward = room(ahead) >= 1;
      const chars = forward ? room(ahead) : room(behind);
      if (chars < 1) return;
      const text = `${band.text.slice(0, chars).trimEnd()}…`;
      if (forward) {
        out.push({ x: band.x + LABEL_GAP, text, anchor: "start" });
        taken = band.x + LABEL_GAP + (chars + 1) * LABEL_CHAR;
      } else {
        out.push({ x: band.x - LABEL_GAP, text, anchor: "end" });
        taken = band.x;
      }
    }
  });
  return out;
}
