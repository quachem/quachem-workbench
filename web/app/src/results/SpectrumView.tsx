// The IR spectrum against measured peaks (spec section 2, job 1). The wavenumber axis runs
// from high to low, as in measured IR spectra. The predicted spectrum is drawn as sticks and a
// broadened curve in the accent colour; measured peaks are dashed lines, and an imported measured
// trace is a dashed curve scaled to the same height, both in the measured colour (workbench.css).
import { SegmentedControl } from "@/components/ui/segmented-control";
import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { lazy, Suspense, useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { Field, Fieldset, Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Marking } from "../ui/Badges";
import { broadened, DEFAULT_FWHM_CM1, DEFAULT_SCALE_FACTOR, matchPeaks, NO_MODE_NEARBY,
  parsePeakList, readSpectrumRows, scaledTrace, scaleModes, type MeasuredPeak, type TraceKind } from "../chem/spectrum";
import { frequenciesCsv, frequenciesJcamp } from "../chem/export";
import { parseJcamp } from "../chem/jcamp";
import { isStub } from "../chem/stub";
import { downloadText } from "../ui/download";
import type { IrAnnotations, JobOut, ResultOut } from "../api/types";
import { useApi } from "../app/api-context";
import { ScaleFactorField } from "./ScaleFactorChoice";
import { startingFactorFor } from "../chem/startingFactor";
import { SpectrumHover } from "./SpectrumHover";
import { niceTicks, niceTop, RangeControls, tickLabel, useMeasuredWidth, ZoomSurface, type Range } from "../ui/chart";
import { saveText, useSavedIr } from "./useSavedIr";
import { TableScroll } from "../ui/TableScroll";
import type { Vec3 } from "../structure/geometry";

// The animation loads when the researcher first shows a mode.
const ModeAnimation = lazy(() => import("./ModeAnimation").then((m) => ({ default: m.ModeAnimation })));

const H = 320;
const PAD = { left: 64, right: 16, top: 12, bottom: 40 };
const FULL: Range = { from: 400, to: 4000 };
/** The longest trace the service saves with a job (storage/annotations.py). */
const MAX_SAVED_TRACE_POINTS = 20000;

type SavedTrace = { name: string; kind: TraceKind; x: number[]; y: number[] };

/** A saved peak as a line of the peak list: "1715 s C=O". */
function peakLine(p: { wavenumber: number; intensity?: string | null; label?: string }): string {
  return [String(p.wavenumber), p.intensity, p.label].filter(Boolean).join(" ");
}

/** `highlightModes` marks those modes' rows in the table and scrolls the first into view. */
export function SpectrumView({ job, out, highlightModes = [] }: { job: JobOut; out: ResultOut; highlightModes?: readonly number[] }) {
  const vib = out.result.vibrations!;
  const modesStored = vib.normal_modes && out.result.final_molecule ? vib.normal_modes as unknown as Vec3[][] : null;
  const [animated, setAnimated] = useState<number | null>(null);
  const highlighted = useRef<HTMLTableRowElement | null>(null);
  useEffect(() => { highlighted.current?.scrollIntoView?.({ block: "center" }); }, []);
  const api = useApi();
  const ids = { factor: useId(), fwhm: useId(), peaks: useId() };
  const [box, W] = useMeasuredWidth();
  const [factorText, setFactorText] = useState(String(DEFAULT_SCALE_FACTOR));
  // The factor starts as the service's offer until the researcher sets one.
  const factorSet = useRef(false);
  const offers = useQuery({ queryKey: ["scale-factors", job.job_id], queryFn: () => api.scaleFactors(job.job_id) }).data;
  useEffect(() => {
    if (offers && !factorSet.current) setFactorText(String(startingFactorFor(null, offers).factor));
  }, [offers]);
  // A change by the researcher, as opposed to a value the workbench filled in, is saved with the job.
  // The factor is saved only once the researcher chooses one, so an untouched starting factor can
  // still give way to a fitted factor the workbench offers later.
  const changed = useRef(false);
  const chooseFactor = (text: string) => { factorSet.current = true; changed.current = true; setFactorText(text); };
  const [fwhmText, setFwhmText] = useState(String(DEFAULT_FWHM_CM1));
  const [range, setRange] = useState<Range>(FULL);
  const [peakText, setPeakText] = useState("");
  // The measured trace as the file gives it; the plot scales it to 0..1.
  const [trace, setTrace] = useState<SavedTrace | null>(null);
  // The trace saved with the job, kept when the researcher loads one too long to save.
  const savedTrace = useRef<SavedTrace | null>(null);
  const [traceKind, setTraceKind] = useState<TraceKind>("transmittance");
  const [traceError, setTraceError] = useState<string | null>(null);
  const factor = Number(factorText);
  const fwhm = Number(fwhmText);
  const shownTrace = useMemo(() => trace && { x: trace.x, y: scaledTrace(trace.y, trace.kind) }, [trace]);
  const apply = useCallback((record: IrAnnotations) => {
    changed.current = false;
    setPeakText((record.peaks ?? []).map(peakLine).join("\n"));
    setTrace(record.trace ?? null);
    savedTrace.current = record.trace ?? null;
    if (record.scale_factor != null) { factorSet.current = true; setFactorText(String(record.scale_factor)); }
    if (record.fwhm != null) setFwhmText(String(record.fwhm));
  }, []);
  const saved = useSavedIr(job.job_id, apply);
  const traceTooLong = trace !== null && trace.x.length > MAX_SAVED_TRACE_POINTS;
  useEffect(() => {
    if (!changed.current || !saved.ready) return;
    const f = Number(factorText);
    const w = Number(fwhmText);
    if (trace && !traceTooLong) savedTrace.current = trace;
    saved.schedule({ peaks: parsePeakList(peakText).peaks.map((p) => ({ wavenumber: p.wavenumber, label: p.label, intensity: p.intensity ?? null })),
      trace: savedTrace.current, scale_factor: factorSet.current && f > 0 && f <= 2 ? f : null, fwhm: w > 0 && w <= 500 ? w : null });
    // saved.schedule is a new function each render; the effect runs when the saved values change.
  }, [peakText, trace, factorText, fwhmText, saved.ready, traceTooLong]);
  const locked = !saved.ready; // nothing is typed over before the saved record is shown
  const valid = factor > 0 && fwhm > 0 && range.from < range.to;
  const modes = useMemo(() => valid ? scaleModes(vib.frequencies_cm1, vib.ir_intensities_km_mol, factor) : [],
    [vib, factor, valid]);
  const curve = useMemo(() => valid ? broadened(modes, fwhm, range.from, range.to, Math.max(0.25, (range.to - range.from) / 1500)) : { x: [], y: [] },
    [modes, fwhm, range, valid]);
  const { peaks, problems } = parsePeakList(peakText);
  const matches = matchPeaks(peaks, modes);
  const inRange = (v: number) => v >= range.from && v <= range.to;
  // The height fits the strongest band on show, so a zoomed view of weak bands fills the chart.
  const maxY = niceTop(Math.max(1e-6, ...curve.y, ...modes.filter((m) => !m.imaginary && inRange(m.scaled)).map((m) => m.intensity)) * 1.04, 5);
  const yTicks = niceTicks(0, maxY, 5);
  const sx = (v: number) => PAD.left + ((range.to - v) / (range.to - range.from)) * (W - PAD.left - PAD.right);
  const sy = (v: number) => H - PAD.bottom - (v / maxY) * (H - PAD.top - PAD.bottom);
  const labels = placeLabels(peaks.filter((p) => p.label && inRange(p.wavenumber)).map((p) => ({ x: sx(p.wavenumber), text: p.label })));
  const labelRows = Math.max(0, ...labels.map((l) => l.row + 1));
  const ticks = valid ? niceTicks(range.from, range.to, Math.max(4, Math.round(W / 110))) : [];
  const imaginary = modes.filter((m) => m.imaginary);

  const loadTrace = async (file: File) => {
    try {
      const text = await file.text();
      changed.current = true;
      if (/\.(jdx|dx|jcamp)$/i.test(file.name) || text.trimStart().startsWith("##")) {
        // JCAMP-DX states its own units; the plot scales it to 0..1 the same way as a two-column file.
        const j = parseJcamp(text, "wavenumber");
        const rows = j.x.map((x, i) => `${x} ${j.y[i]}`).join("\n");
        setTraceKind(j.kind);
        setTrace({ ...readSpectrumRows(rows), kind: j.kind, name: (j.title ? `${file.name} (${j.title})` : file.name).slice(0, 200) });
      } else {
        setTrace({ ...readSpectrumRows(text), kind: traceKind, name: file.name.slice(0, 200) });
      }
      setTraceError(null);
    } catch (error) {
      setTraceError(`${file.name}: ${(error as Error).message}`);
    }
  };

  return (
    <div className="spectrum">
      <div className="grid grid-cols-[repeat(auto-fit,minmax(340px,1fr))] gap-4">
        <div>
          <ScaleFactorField id={ids.factor} text={factorText} disabled={locked} onText={(e) => chooseFactor(e.target.value)}
            factor={factor} offers={offers} onChoose={(f) => chooseFactor(String(f))} />
          <div className="my-2.5 flex flex-col gap-1.5">
            <label htmlFor={ids.fwhm} className="text-[13px] font-medium text-foreground">Line width (FWHM, cm⁻¹)</label>
            <div className="flex flex-wrap items-center gap-2">
              <Input id={ids.fwhm} className="w-28" inputMode="decimal" value={fwhmText} disabled={locked}
                onChange={(e) => { changed.current = true; setFwhmText(e.target.value); }} />
              <Button type="button" size="sm" variant="outline" disabled={locked || fwhm === DEFAULT_FWHM_CM1}
                onClick={() => { changed.current = true; setFwhmText(String(DEFAULT_FWHM_CM1)); }}>Reset to {DEFAULT_FWHM_CM1}</Button>
            </div>
            <Hint className="my-0">The width of each predicted band; {DEFAULT_FWHM_CM1} cm⁻¹ is a provisional default.</Hint>
          </div>
          {!valid && <Marking as="p" tone="error" role="alert">The scale factor and line width must be
            positive numbers, and the range must run from a lower to a higher wavenumber.</Marking>}
        </div>
        <div>
          <Field label="Measured peaks" htmlFor={ids.peaks}>
            <Textarea id={ids.peaks} rows={6} value={peakText} disabled={locked} onChange={(e) => { changed.current = true; setPeakText(e.target.value); }}
              placeholder={"One peak per line: wavenumber in cm-1, then an optional intensity (vs, s, m, w, vw, br) and label\n1715 s C=O\n2970 m"} /></Field>
          {problems.map((p) => <Hint key={p} className="text-warning">{p}</Hint>)}
          <Hint>The workbench saves the peaks, the spectrum file, the scale factor and the line width with
            the job a second after each change.</Hint>
          <p role="status" className="my-0.5 min-h-4 text-xs text-muted-foreground">{locked ? "Reading the IR data saved with the job…" : saveText(saved.state)}</p>
          {saved.readError && <Hint className="text-error" role="alert">The workbench could not read the IR data saved with
            the job: {saved.readError}</Hint>}
          <Fieldset legend="Measured spectrum file (JCAMP-DX, or two columns: wavenumber, value)">
            <SegmentedControl label="Measured quantity" name="trace-kind" size="sm" className="my-1" value={traceKind}
              options={[{ value: "transmittance", label: "Transmittance" }, { value: "absorbance", label: "Absorbance" }]} onChange={setTraceKind} />
            <input type="file" disabled={locked} accept=".jdx,.dx,.jcamp,.csv,.txt,.tsv,.dat" aria-label="Measured spectrum file" className="max-w-full text-[13px] text-text2"
              onChange={(e) => { const f = e.target.files?.[0]; if (f) void loadTrace(f); }} />
            {traceError && <Hint className="text-error" role="alert">{traceError}</Hint>}
            {trace && <Hint>Showing {trace.name}, scaled to the height of the plot.</Hint>}
            {traceTooLong && <Hint className="text-warning">This spectrum has {trace.x.length} points, so the workbench shows it
              but does not save it with the job; it saves a spectrum of at most {MAX_SAVED_TRACE_POINTS} points. {savedTrace.current
                ? `The job keeps the spectrum saved before, ${savedTrace.current.name}.` : "The job keeps no spectrum."} Cut
              the file to 400–4000 cm⁻¹ or thin it to save it.</Hint>}
          </Fieldset>
        </div>
      </div>
      <RangeControls view={range} full={FULL} unit="cm⁻¹" step={100} onChange={setRange} />
      <div ref={box}>
      <ZoomSurface view={range} full={FULL} reversed plot={{ left: PAD.left, right: W - PAD.right, width: W }} onZoom={setRange} onReset={() => setRange(FULL)}>
      <SpectrumHover from={range.from} to={range.to} modes={modes} peaks={peaks} curve={curve}
        plot={{ left: PAD.left, right: W - PAD.right, top: PAD.top, bottom: H - PAD.bottom, width: W, height: H }}
        tooltipTop={PAD.top + LABEL_ROW * (labelRows + 1)}>
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img"
        aria-label={`Predicted IR spectrum of ${job.name}, ${modes.length} modes, scale factor ${factor}${measuredText(peaks)}`}>
        <line className="axis" x1={PAD.left} y1={H - PAD.bottom} x2={W - PAD.right} y2={H - PAD.bottom} />
        <line className="axis" x1={PAD.left} y1={PAD.top} x2={PAD.left} y2={H - PAD.bottom} />
        {ticks.map((t) => (
          <g key={t}>
            <line className="axis" x1={sx(t)} x2={sx(t)} y1={H - PAD.bottom} y2={H - PAD.bottom + 4} />
            <text className="tick" x={sx(t)} y={H - PAD.bottom + 16} textAnchor="middle">{t}</text>
          </g>
        ))}
        <text className="tick" x={(W + PAD.left) / 2} y={H - 4} textAnchor="middle">Wavenumber (cm⁻¹)</text>
        {yTicks.map((t) => (
          <g key={`y-${t}`}>
            <line className="grid" x1={PAD.left} x2={W - PAD.right} y1={sy(t)} y2={sy(t)} />
            <text className="tick" x={PAD.left - 6} y={sy(t) + 4} textAnchor="end">{tickLabel(t)}</text>
          </g>
        ))}
        <text className="tick" x={14} y={H / 2} transform={`rotate(-90 14 ${H / 2})`} textAnchor="middle">Intensity (km/mol)</text>
        {shownTrace && (
          <polyline className="trace" points={shownTrace.x.map((x, i) => inRange(x) ? `${sx(x)},${sy(shownTrace.y[i]! * maxY)}` : "")
            .filter(Boolean).join(" ")} />
        )}
        <polyline className="curve" points={curve.x.map((x, i) => `${sx(x)},${sy(curve.y[i]!)}`).join(" ")} />
        {modes.filter((m) => !m.imaginary && inRange(m.scaled)).map((m) => (
          <line key={m.number} className="stick" x1={sx(m.scaled)} x2={sx(m.scaled)} y1={sy(0)} y2={sy(m.intensity)} />
        ))}
        {peaks.filter((p) => inRange(p.wavenumber)).map((p, i) => (
          <line key={`${p.wavenumber}-${i}`} className="measured" x1={sx(p.wavenumber)} x2={sx(p.wavenumber)} y1={PAD.top} y2={sy(0)}>
            <title>{describePeak(p)}</title>
          </line>
        ))}
        {labels.map((l, i) => (
          <text key={i} className="measured-label" x={l.x + 3} y={PAD.top + LABEL_ROW * (l.row + 1) - 2}>{l.text}</text>
        ))}
      </svg>
      </SpectrumHover>
      </ZoomSurface>
      </div>
      {/* Each entry shows a sample of its line; the words carry the meaning without the sample. */}
      <div className="legend">
        <span><LineSample className="curve" />Solid line: predicted spectrum ({factor === 1 ? "unscaled" : `scaled by ${factor}`})</span>
        <span><LineSample className="measured" />Dashed lines: your measured peaks</span>
        {trace && <span><LineSample className="trace" />Dashed curve: {trace.name}</span>}
      </div>
      <Hint>The solid line is the spectrum the calculation predicts, and the dashed lines are the peaks you
        measured. The calculation treats each vibration as harmonic, which overestimates the frequency, so
        unscaled predicted bands appear at higher wavenumbers than the measured ones; the scale factor
        corrects most of that difference.</Hint>
      {imaginary.length > 0 && (
        <Marking as="p" tone="error">The spectrum leaves out {imaginary.length} imaginary
          mode{imaginary.length > 1 ? "s" : ""} ({imaginary.map((m) => `${Math.abs(m.harmonic).toFixed(1)}i cm⁻¹`).join(", ")}),
          which a minimum would not have.</Marking>
      )}
      <h2>Modes</h2>
      <TableScroll>
        <table className="rows">
          <thead><tr><th className="num">Mode</th><th className="num">Harmonic (cm⁻¹)</th><th className="num">Scaled (cm⁻¹)</th><th className="num">Intensity (km/mol)</th>{modesStored && <th>Motion</th>}</tr></thead>
          <tbody>
            {modes.map((m) => {
              const marked = highlightModes.includes(m.number);
              return (
              <tr key={m.number} ref={marked && m.number === highlightModes[0] ? highlighted : undefined}
                data-highlighted={marked || undefined} className={marked ? "bg-error-bg font-semibold" : undefined}><td className="num">{m.number}</td>
                <td className="num">{m.imaginary ? `${Math.abs(m.harmonic).toFixed(2)}i` : m.harmonic.toFixed(2)}</td>
                <td className="num">{m.imaginary ? "" : m.scaled.toFixed(1)}</td><td className="num">{m.intensity.toFixed(1)}</td>
                {modesStored && <td><Button type="button" size="sm" variant="outline" aria-pressed={animated === m.number} aria-label={`${animated === m.number ? "Hide" : "Show"} the motion of mode ${m.number}`}
                  onClick={() => setAnimated(animated === m.number ? null : m.number)}>{animated === m.number ? "Hide" : "Show"}</Button></td>}</tr>
              );
            })}
          </tbody>
        </table>
      </TableScroll>
      {animated !== null && modesStored?.[animated - 1] && (
        <section aria-label={`Motion of mode ${animated}`} className="mt-3">
          <h2>Motion of mode {animated}</h2>
          <Suspense fallback={<p>Loading the animation...</p>}>
            <ModeAnimation key={animated} jobId={job.job_id} jobName={job.name} molecule={out.result.final_molecule!} mode={modesStored[animated - 1]!}
              index={animated - 1} label={`Mode ${animated}, animated`} />
          </Suspense>
        </section>
      )}
      {matches.length > 0 && (
        <>
          <h2>Measured peaks and the predicted modes they pair with</h2>
          <Hint>Each predicted mode pairs with at most one measured peak: the workbench pairs the closest peak and
            strong band first (a strong band has at least 5% of the intensity of the strongest band between 400 and
            4000 cm⁻¹), within 60 cm⁻¹, as the job set&apos;s spectrum match does. A peak left unpaired names the nearest
            mode within 15 cm⁻¹, marked weak. The pairing helps you read the chart; you assign the bands yourself.
            These rules are provisional.</Hint>
          <TableScroll>
            <table className="rows">
              <thead><tr><th className="num">Measured (cm⁻¹)</th><th>Intensity</th><th>Label</th><th className="num">Mode</th><th className="num">Predicted (cm⁻¹)</th><th className="num">Difference (cm⁻¹)</th></tr></thead>
              <tbody>
                {matches.map((m, i) => (
                  <tr key={i}><td className="num">{m.measured.wavenumber}</td><td>{m.measured.intensity ?? ""}</td><td>{m.measured.label}</td>
                    <td className="num">{m.mode ? `${m.mode.number}${m.kind === "weak" ? " (weak)" : ""}` : NO_MODE_NEARBY}</td><td className="num">{m.mode ? m.mode.scaled.toFixed(1) : ""}</td>
                    <td className="num">{m.difference === null ? "" : `${m.difference > 0 ? "+" : ""}${m.difference.toFixed(1)}`}</td></tr>
                ))}
              </tbody>
            </table>
          </TableScroll>
        </>
      )}
      <div className="mt-3 flex flex-wrap gap-2"><Button type="button" variant="outline" disabled={!valid} onClick={() => downloadText(`${job.name}-frequencies.csv`,
        frequenciesCsv(modes, factor, fwhm, isStub(out), factorSet.current ? undefined : startingFactorFor(null, offers).source), "text/csv")}><Download />Download the frequencies (CSV)</Button>
        <Button type="button" variant="outline" disabled={!valid} onClick={() => downloadText(`${job.name}-frequencies.jdx`,
          frequenciesJcamp(job.name, modes, factor, isStub(out)), "chemical/x-jcamp-dx")}><Download />Download the frequencies (JCAMP-DX)</Button></div>
    </div>
  );
}

export const LABEL_ROW = 11; // viewBox units per row of measured-peak labels
const LABEL_ROWS = 3;

/**
 * Put each measured peak's label in the first of three rows at the top of the chart where it does not
 * run into the label before it, so the labels of close peaks stay apart; a fourth label that close
 * shares the last row.
 */
export function placeLabels(items: { x: number; text: string }[]): { x: number; text: string; row: number }[] {
  const ends: number[] = Array(LABEL_ROWS).fill(-Infinity);
  return [...items].sort((a, b) => a.x - b.x).map((item) => {
    const width = item.text.length * 5.5 + 8;
    const free = ends.findIndex((end) => end < item.x);
    const row = free === -1 ? LABEL_ROWS - 1 : free;
    ends[row] = item.x + width;
    return { ...item, row };
  });
}

/** One measured peak in words: "Measured peak 1715 cm⁻¹ (s), C=O". */
function describePeak(p: MeasuredPeak): string {
  return `Measured peak ${p.wavenumber} cm⁻¹${p.intensity ? ` (${p.intensity})` : ""}${p.label ? `, ${p.label}` : ""}`;
}

/** The measured peaks for the chart's text alternative, or nothing when there are none. */
function measuredText(peaks: readonly MeasuredPeak[]): string {
  if (peaks.length === 0) return "";
  return `; measured peaks: ${peaks.map((p) => `${p.wavenumber} cm⁻¹${p.intensity ? ` (${p.intensity})` : ""}${p.label ? ` ${p.label}` : ""}`).join(", ")}`;
}

/** A short sample of a line of the plot, for its legend entry. */
export function LineSample({ className }: { className: string }) {
  return (
    <svg aria-hidden="true" width="24" height="8" viewBox="0 0 24 8"><line className={className} x1="0" y1="4" x2="24" y2="4" /></svg>
  );
}
