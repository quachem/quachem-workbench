// The IR spectra of a job set's molecules, overlaid or stacked, and which candidate matches a
// measured spectrum best (spec section 2, job 1, for a set). The curves use the job page's
// broadening (chem/spectrum.ts), and the service scores the match (core/spectrum_match.py); the
// score is provisional (docs/decisions.md, "Spectrum match score (provisional)").
import { useMutation, useQueries } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Field, Fieldset, Hint, Panel } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import type { JobOut, ResultOut, SpectrumMatchIn } from "../api/types";
import { useApi } from "../app/api-context";
import { parseJcamp } from "../chem/jcamp";
import { broadened, DEFAULT_FWHM_CM1, DEFAULT_SCALE_FACTOR, parsePeakList, readSpectrumRows, scaledTrace,
  scaleModes, type TraceKind } from "../chem/spectrum";
import { WavenumberHover } from "../results/SpectrumHover";
import { setHoverLines } from "./setReading";
import { ScaleFactorChoice } from "../results/ScaleFactorChoice";
import { commonFactor, startingFactorFor } from "../chem/startingFactor";
import { ErrorNote, Marking } from "../ui/Badges";
import { downloadText } from "../ui/download";
import { setSpectraCsv } from "../chem/export";
import { niceTicks, niceTop, RangeControls, tickLabel, useMeasuredWidth, ZoomSurface, type Range } from "../ui/chart";

const PAD = { left: 64, right: 16, top: 12, bottom: 40 };
const FULL: Range = { from: 400, to: 4000 };
// Four colours in workbench.css, each with its own dash, used in turn.
const SERIES = ["series-0", "series-1", "series-2", "series-3"] as const;

export interface SetResult { job: JobOut; out: ResultOut }

interface Trace { x: number[]; y: number[]; kind: TraceKind; name: string }

export function SetSpectra({ setId, results }: { setId: string; results: readonly SetResult[] }) {
  const api = useApi();
  const ids = { factor: useId(), fwhm: useId(), peaks: useId(), layout: useId(), kind: useId() };
  const [factorText, setFactorText] = useState(String(DEFAULT_SCALE_FACTOR));
  const [fwhmText, setFwhmText] = useState(String(DEFAULT_FWHM_CM1));
  const [hidden, setHidden] = useState<ReadonlySet<string>>(new Set());
  const [stacked, setStacked] = useState(false);
  const [relative, setRelative] = useState(false);
  const [view, setView] = useState<Range>(FULL);
  const [box, W] = useMeasuredWidth();
  const viewValid = view.from >= 0 && view.from < view.to;
  const [peakText, setPeakText] = useState("");
  const [traceKind, setTraceKind] = useState<TraceKind>("transmittance");
  const [trace, setTrace] = useState<Trace | null>(null);
  const [traceError, setTraceError] = useState<string | null>(null);
  const factor = Number(factorText);
  const fwhm = Number(fwhmText);
  const valid = factor > 0 && fwhm > 0;
  const molecules = useMemo(() => results.filter((r) => r.out.result.vibrations), [results]);
  // Each curve is computed over the part of the axis on show, about 1500 points across it, so a
  // zoomed view keeps its detail.
  const curves = useMemo(() => valid && viewValid ? molecules.map((r, i) => {
    const vib = r.out.result.vibrations!;
    const step = Math.max(0.25, (view.to - view.from) / 1500);
    const modes = scaleModes(vib.frequencies_cm1, vib.ir_intensities_km_mol, factor);
    return { id: r.job.job_id, name: r.job.name, series: SERIES[i % SERIES.length]!, modes,
      ...broadened(modes, fwhm, view.from, view.to, step) };
  }) : [], [molecules, factor, fwhm, valid, view, viewValid]);
  // The page draws every curve with one factor, so it offers the factors of a level of theory only
  // when every molecule was computed at that one level; the job page offers each job its own.
  const levels = new Set(molecules.map((r) => r.job.method_display));
  const oneLevel = levels.size === 1;
  // Each job's offers and saved factor, for the rule the IR tab and the download for a paper use
  // (startingFactorFor): the jobs of one level can differ when they ran on different engine images.
  const offerQueries = useQueries({ queries: molecules.map((r) => ({ queryKey: ["scale-factors", r.job.job_id],
    queryFn: () => api.scaleFactors(r.job.job_id), enabled: oneLevel, retry: false })) });
  const savedQueries = useQueries({ queries: molecules.map((r) => ({ queryKey: ["ir-annotations", r.job.job_id],
    queryFn: () => api.irAnnotations(r.job.job_id), enabled: oneLevel, retry: false })) });
  const loaded = oneLevel && molecules.length > 0 && [...offerQueries, ...savedQueries].every((q) => !q.isPending);
  const starts = loaded ? molecules.map((r, i) => ({ name: r.job.name,
    ...startingFactorFor(savedQueries[i]?.data?.scale_factor, offerQueries[i]?.data) })) : null;
  const common = starts ? commonFactor(starts) : null;
  const firstOffers = offerQueries[0]?.data;
  // When the jobs start with different factors, the fitted factor fits some of them only, so the
  // page offers the published factors alone.
  const offers = loaded && firstOffers ? (common === null ? { ...firstOffers, fitted: null, fitted_note: null } : firstOffers) : undefined;
  // The factor starts as the jobs' common starting factor until the researcher sets one, as on the
  // job page, and as 1 when the jobs start with different factors, as spectra.csv in the download for
  // a paper does (storage/paper.py, level_spectra).
  const factorSet = useRef(false);
  useEffect(() => {
    if (loaded && !factorSet.current) setFactorText(String(common ?? DEFAULT_SCALE_FACTOR));
  }, [loaded, common]);
  const chooseFactor = (text: string) => { factorSet.current = true; setFactorText(text); match.reset(); };
  const shown = curves.filter((c) => !hidden.has(c.id));
  const { peaks, problems } = parsePeakList(peakText);
  const match = useMutation({ mutationFn: ({ body }: { body: SpectrumMatchIn; label: string }) => api.spectrumMatch(setId, body) });

  const bandHeight = stacked ? 100 : 300;
  const H = PAD.top + PAD.bottom + (stacked ? Math.max(1, shown.length) * bandHeight : bandHeight);
  const FROM = view.from;
  const TO = view.to;
  const sx = (v: number) => PAD.left + ((TO - v) / (TO - FROM)) * (W - PAD.left - PAD.right);
  // The height fits the strongest band on show. Relative intensities scale each spectrum to its own
  // strongest band on show; absolute ones share one km/mol axis.
  const peakOf = (y: readonly number[]) => y.reduce((m, v) => (v > m ? v : m), 0);
  const overlaidTop = relative ? 1 : niceTop(Math.max(1e-9, ...shown.map((c) => peakOf(c.y))) * 1.04, 5);
  const yTicks = stacked ? [] : niceTicks(0, overlaidTop, 5);
  const band = (index: number) => {
    const bottom = stacked ? PAD.top + (index + 1) * bandHeight : H - PAD.bottom;
    const top = stacked ? bottom - bandHeight + 14 : PAD.top;
    return { top, bottom, y: (fraction: number) => bottom - fraction * (bottom - top) };
  };
  const shownTrace = useMemo(() => trace && { ...trace, y: scaledTrace(trace.y, trace.kind) }, [trace]);
  const ticks = niceTicks(FROM, TO, Math.max(4, Math.round(W / 110)));
  const traceLine = (b: ReturnType<typeof band>) => shownTrace
    ? shownTrace.x.map((x, i) => (x >= FROM && x <= TO ? `${sx(x)},${b.y(shownTrace.y[i]!)}` : "")).filter(Boolean).join(" ") : "";

  const loadTrace = async (file: File) => {
    try {
      const text = await file.text();
      if (/\.(jdx|dx|jcamp)$/i.test(file.name) || text.trimStart().startsWith("##")) {
        const j = parseJcamp(text, "wavenumber"); // JCAMP-DX states its own y units
        setTraceKind(j.kind);
        setTrace({ x: j.x, y: j.y, kind: j.kind, name: j.title ? `${file.name} (${j.title})` : file.name });
      } else {
        setTrace({ ...readSpectrumRows(text), kind: traceKind, name: file.name });
      }
      setTraceError(null);
      match.reset();
    } catch (error) {
      setTraceError(`${file.name}: ${(error as Error).message}`);
    }
  };
  const compare = (body: SpectrumMatchIn, label: string) => match.mutate({ body, label });

  if (molecules.length === 0) return null;
  return (
    <>
    <Panel aria-labelledby={`${ids.layout}-title`} className="spectrum">
      <h2 id={`${ids.layout}-title`} className="mb-2">IR spectra</h2>
      <div className="flex flex-wrap items-end gap-4">
        <Field label="Frequency scale factor" htmlFor={ids.factor}>
          <Input id={ids.factor} className="w-28" inputMode="decimal" value={factorText}
            onChange={(e) => chooseFactor(e.target.value)} /></Field>
        <Field label="Line width (FWHM, cm⁻¹)" htmlFor={ids.fwhm}>
          <Input id={ids.fwhm} className="w-28" inputMode="decimal" value={fwhmText}
            onChange={(e) => { setFwhmText(e.target.value); match.reset(); }} /></Field>
        <fieldset className="mb-1 flex items-center gap-4">
          <legend className="sr-only">Layout</legend>
          <label className="flex items-center gap-2"><input type="radio" name={ids.layout} checked={!stacked} onChange={() => setStacked(false)} /> Overlaid</label>
          <label className="flex items-center gap-2"><input type="radio" name={ids.layout} checked={stacked} onChange={() => setStacked(true)} /> Stacked</label>
        </fieldset>
        {!stacked && (
          <fieldset className="mb-1 flex items-center gap-4">
            <legend className="sr-only">Intensity scale</legend>
            <label className="flex items-center gap-2"><input type="radio" name={ids.kind + "-scale"} checked={!relative} onChange={() => setRelative(false)} /> Intensity in km/mol</label>
            <label className="flex items-center gap-2"><input type="radio" name={ids.kind + "-scale"} checked={relative} onChange={() => setRelative(true)} /> Each scaled to its strongest band</label>
          </fieldset>
        )}
      </div>
      {oneLevel && starts && common === null && (
        <Hint>The jobs start with different scale factors ({starts.map((s) => `${s.name} ${s.factor}`).join(", ")}), because the
          workbench ran them on different engine images or you saved different factors with them. The workbench cannot offer one
          common factor, so it draws every spectrum unscaled until you choose one, and it writes spectra.csv in the download for a
          paper unscaled too. Each job's IR tab uses that job's own factor.</Hint>)}
      {oneLevel
        ? <ScaleFactorChoice factor={factor} offers={offers} onChoose={(f) => chooseFactor(String(f))} />
        : levels.size > 1 && <Hint>The molecules were computed at {levels.size} levels of theory, and the page draws every spectrum with one
            scale factor, so it offers none; each job's IR tab offers the factors for its own level. In the download for a paper, the
            workbench scales each level's spectra by that level's own factor and names it in spectra.csv.</Hint>}
      {!valid && <Marking as="p" tone="error" role="alert">The scale factor and line width must be positive numbers.</Marking>}
      <fieldset className="my-2 flex flex-wrap gap-4">
        <legend className="sr-only">Molecules shown</legend>
        {curves.map((c) => (
          <label key={c.id} className="flex items-center gap-2">
            <input type="checkbox" aria-label={`Show ${c.name}`} checked={!hidden.has(c.id)} onChange={() => setHidden((h) => {
              const next = new Set(h);
              if (next.has(c.id)) next.delete(c.id); else next.add(c.id);
              return next;
            })} />
            <LineSample className={c.series} />{c.name}
          </label>
        ))}
      </fieldset>
      <RangeControls view={view} full={FULL} unit="cm⁻¹" step={100} onChange={setView} />
      {!viewValid && <Marking as="p" tone="error" role="alert">The range must run from a lower to a higher wavenumber.</Marking>}
      <div ref={box}>
      <ZoomSurface view={view} full={FULL} reversed plot={{ left: PAD.left, right: W - PAD.right, width: W }} onZoom={setView} onReset={() => setView(FULL)}>
      <WavenumberHover from={FROM} to={TO} start={(FROM + TO) / 2} plot={{ left: PAD.left, right: W - PAD.right, top: PAD.top, bottom: H - PAD.bottom, width: W, height: H }}
        read={(w) => setHoverLines(w, shown.map((c) => ({ name: c.name, modes: c.modes, curve: { x: c.x, y: c.y } })), stacked || relative)}
        label="IR spectra chart. Move the pointer over the chart, or use the Left and Right arrow keys (hold Shift for larger steps), to read each molecule's intensity at a wavenumber; the Home and End keys go to the ends of the axis.">
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img"
        aria-label={`IR spectra of ${shown.length} molecule${shown.length === 1 ? "" : "s"}, ${stacked ? "stacked" : "overlaid"}, ${FROM} to ${TO} cm⁻¹, scale factor ${factor}`}>
        <line className="axis" x1={PAD.left} y1={H - PAD.bottom} x2={W - PAD.right} y2={H - PAD.bottom} />
        {ticks.map((t) => (
          <g key={t}>
            <line className="axis" x1={sx(t)} x2={sx(t)} y1={H - PAD.bottom} y2={H - PAD.bottom + 4} />
            <text className="tick" x={sx(t)} y={H - PAD.bottom + 16} textAnchor="middle">{t}</text>
          </g>
        ))}
        <text className="tick" x={(W + PAD.left) / 2} y={H - 4} textAnchor="middle">Wavenumber (cm⁻¹)</text>
        {!stacked && <line className="axis" x1={PAD.left} y1={PAD.top} x2={PAD.left} y2={H - PAD.bottom} />}
        {yTicks.map((t) => (
          <g key={`y-${t}`}>
            <line className="grid" x1={PAD.left} x2={W - PAD.right} y1={band(0).y(t / overlaidTop)} y2={band(0).y(t / overlaidTop)} />
            <text className="tick" x={PAD.left - 6} y={band(0).y(t / overlaidTop) + 4} textAnchor="end">{tickLabel(t)}</text>
          </g>
        ))}
        {!stacked && <text className="tick" x={14} y={H / 2} transform={`rotate(-90 14 ${H / 2})`} textAnchor="middle">{relative ? "Relative intensity" : "Intensity (km/mol)"}</text>}
        {shownTrace && (stacked ? shown.map((_, i) => i) : [0]).map((i) => (
          <polyline key={`trace-${i}`} className="trace" points={traceLine(band(i))} />
        ))}
        {peaks.filter((p) => p.wavenumber >= FROM && p.wavenumber <= TO).map((p, i) => (
          <line key={`peak-${i}`} className="measured" x1={sx(p.wavenumber)} x2={sx(p.wavenumber)} y1={PAD.top} y2={H - PAD.bottom} />
        ))}
        {shown.map((c, i) => {
          const b = band(stacked ? i : 0);
          const max = stacked || relative ? Math.max(1e-9, peakOf(c.y)) : overlaidTop;
          return (
            <g key={c.id}>
              <polyline className={`line ${c.series}`} points={c.x.map((x, k) => `${sx(x)},${b.y(c.y[k]! / max)}`).join(" ")} />
              {stacked && <text className="tick" x={PAD.left + 4} y={b.top - 2}>{c.name}</text>}
            </g>
          );
        })}
      </svg>
      </WavenumberHover>
      </ZoomSurface>
      </div>
      <div className="legend">
        <span>Predicted spectra:</span>
        {shown.map((c) => <span key={c.id}><LineSample className={c.series} />{c.name}</span>)}
        {peaks.length > 0 && <span><LineSample className="measured" />Dashed lines: your measured peaks</span>}
        {trace && <span><LineSample className="trace" />Dashed curve: {trace.name}</span>}
      </div>
      <p className="my-2"><Button type="button" variant="outline" disabled={!valid || molecules.length === 0}
        onClick={() => downloadText("spectra.csv", setSpectraCsv(molecules, factor, fwhm), "text/csv")}><Download />Download the spectra (CSV)</Button></p>
      {stacked && <Hint>Each stacked spectrum is scaled to its own strongest band.</Hint>}
    </Panel>

    <Panel aria-labelledby={`${ids.peaks}-title`}>
      <h2 id={`${ids.peaks}-title`} className="mb-1">Which isomer did I make?</h2>
      <Hint className="mb-3">Load the spectrum you measured, or type its peaks, to rank the molecules by how well each predicted spectrum matches it.</Hint>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(300px,1fr))] items-start gap-6">
        <div>
          <Field label="Measured peaks" htmlFor={ids.peaks}>
            <Textarea id={ids.peaks} rows={4} value={peakText} onChange={(e) => { setPeakText(e.target.value); match.reset(); }}
              placeholder={"One peak per line: wavenumber in cm-1, then an optional intensity (vs, s, m, w, vw, br) and label\n1715 s C=O\n2970 m"} /></Field>
          {problems.map((p) => <Hint key={p} className="text-warning">{p}</Hint>)}
          <Button type="button" variant="outline" className="mt-2" disabled={!valid || peaks.length === 0}
            onClick={() => compare({ factor, fwhm, peaks: peaks.map((p) => p.wavenumber) }, `${peaks.length} measured peak${peaks.length === 1 ? "" : "s"}`)}>
            Compare with the peak list</Button>
        </div>
        <div>
          <Fieldset className="mt-2 mb-2" legend="Measured spectrum file (JCAMP-DX, or two columns: wavenumber, value)">
            <div className="my-1 flex flex-wrap items-center gap-4">
              <label className="flex items-center gap-2"><input type="radio" name={ids.kind} checked={traceKind === "transmittance"} onChange={() => setTraceKind("transmittance")} /> Transmittance</label>
              <label className="flex items-center gap-2"><input type="radio" name={ids.kind} checked={traceKind === "absorbance"} onChange={() => setTraceKind("absorbance")} /> Absorbance</label>
            </div>
            <input type="file" accept=".jdx,.dx,.jcamp,.csv,.txt,.tsv,.dat" aria-label="Measured spectrum file for the set" className="max-w-full text-[13px] text-text2 file:mr-3 file:h-8 file:cursor-pointer file:rounded-md file:border file:border-input file:bg-surface file:px-3 file:font-medium file:text-foreground hover:file:bg-head"
              onChange={(e) => { const f = e.target.files?.[0]; if (f) void loadTrace(f); }} />
            {traceError && <Hint className="text-error" role="alert">{traceError}</Hint>}
          </Fieldset>
          <Button type="button" variant="outline" disabled={!valid || trace === null}
            onClick={() => trace && compare({ factor, fwhm, trace: { x: trace.x, y: trace.y, kind: trace.kind } }, trace.name)}>
            Compare with the spectrum file</Button>
        </div>
      </div>
      <ErrorNote error={match.error} />
      {match.data && match.variables && (
        <>
          <table className="rows mt-3" aria-label="Match with the measured spectrum">
            <caption className="py-1 text-left text-xs text-muted-foreground">Compared with {match.variables.label}, scale factor {match.variables.body.factor}, line width {match.variables.body.fwhm} cm⁻¹</caption>
            <thead><tr><th className="num">Rank</th><th>Molecule</th><th className="num" title="Provisional until a chemist reviews how the workbench computes it.">Match score (0 to 1)</th></tr></thead>
            <tbody>
              {match.data.rows.map((r, i) => (
                <tr key={r.job_id}>
                  <td className="num">{r.score === null ? "" : i + 1}{r.job_id === match.data.best_job_id && <> <span className="ml-1 rounded-full bg-ok-bg px-2 py-0.5 font-sans text-xs text-ok">best match</span></>}</td>
                  <td>{r.name}</td>
                  <td className="num">{r.score === null ? r.reason : r.score.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {match.data.best_note && <p className="my-2">{match.data.best_note}</p>}
          <Hint>{match.data.explanation}</Hint>
          <Hint>{match.data.note}</Hint>
        </>
      )}
    </Panel>
    </>
  );
}

/** A short sample of a line of the plot, for its legend entry. */
function LineSample({ className }: { className: string }) {
  return (
    <svg aria-hidden="true" width="24" height="8" viewBox="0 0 24 8"><line className={className} x1="0" y1="4" x2="24" y2="4" /></svg>
  );
}
