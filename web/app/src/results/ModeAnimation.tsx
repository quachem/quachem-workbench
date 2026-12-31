// A normal mode as a looping animation of the structure. The researcher pauses it and sets how far
// the atoms move; the motion is drawn larger than the real vibration so that it can be seen.
import { useQuery } from "@tanstack/react-query";
import { Download, Pause, Play } from "lucide-react";
import { useEffect, useId, useMemo, useState } from "react";
import { Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import type { Molecule } from "../api/types";
import { useApi } from "../app/api-context";
import { MODE_MAX_DISPLACEMENT_ANGSTROM, modeFrame } from "../chem/reaction";
import { guessBonds, type Vec3 } from "../structure/geometry";
import { StructureSlot } from "../structure/StructureSlot";
import { ErrorNote } from "../ui/Badges";
import { downloadBlob } from "../ui/download";

const FRAMES = 20;
const FRAME_MS = 75; // one cycle in 1.5 s

const reducedMotion = () => typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export function ModeAnimation({ jobId, jobName, molecule, mode, index, label }: {
  jobId: string; jobName: string; molecule: Molecule; mode: readonly Vec3[];
  /** The mode's 0-based place in the result's list of frequencies. */
  index: number; label: string;
}) {
  const api = useApi();
  const [still] = useState(reducedMotion);
  const [frame, setFrame] = useState(0);
  const [playing, setPlaying] = useState(!still);
  const [amplitude, setAmplitude] = useState(MODE_MAX_DISPLACEMENT_ANGSTROM);
  const slider = useId();
  useEffect(() => {
    if (!playing) return;
    const id = setInterval(() => setFrame((f) => (f + 1) % FRAMES), FRAME_MS);
    return () => clearInterval(id);
  }, [playing]);
  const xyz = molecule.coordinates_angstrom as unknown as Vec3[];
  // The bonds and the view's scale stay those of the resting structure and its largest displacements, so only the atoms move.
  const bonds = useMemo(() => molecule.bonds ?? guessBonds(molecule.elements, xyz).map(([a, b]) => [a, b, 1] as [number, number, number]), [molecule, xyz]);
  const fit = useMemo(() => [FRAMES / 4, (3 * FRAMES) / 4].flatMap((k) => modeFrame(xyz, mode, k, FRAMES, amplitude)), [xyz, mode, amplitude]);
  const shown = useMemo(() => ({ ...molecule, bonds,
    coordinates_angstrom: modeFrame(xyz, mode, frame, FRAMES, amplitude) as unknown as Molecule["coordinates_angstrom"] }),
  [molecule, bonds, xyz, mode, frame, amplitude]);
  const file = useQuery({ queryKey: ["mode-file", jobId, index], enabled: false, retry: false, queryFn: () => api.modeFile(jobId, index) });
  const download = async () => {
    const { data } = await file.refetch();
    if (data) downloadBlob(`${jobName}-mode-${index + 1}.xyz`, data);
  };
  return (
    <div>
      <StructureSlot molecule={shown} label={label} fit={fit} />
      {still && !playing && <Hint role="status">Animation is paused because your system asks for reduced motion. Press Play to start it.</Hint>}
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <Button type="button" variant="outline" onClick={() => setPlaying((p) => !p)}>
          {playing ? <><Pause aria-hidden="true" />Pause</> : <><Play aria-hidden="true" />Play</>}</Button>
        <label htmlFor={slider} className="flex items-center gap-2 text-sm">Largest movement
          <input id={slider} type="range" min={0.1} max={0.6} step={0.05} value={amplitude} aria-valuetext={`${amplitude.toFixed(2)} Å`}
            onChange={(e) => setAmplitude(Number(e.target.value))} />
          <span className="tabular-nums">{amplitude.toFixed(2)} Å</span></label>
        <Button type="button" variant="outline" disabled={file.isFetching} onClick={() => void download()}><Download aria-hidden="true" />Download the animation (XYZ)</Button>
      </div>
      <Hint>The movement is drawn at a size you can see and is not the size of the real vibration. The file has {FRAMES} frames with a largest movement of {MODE_MAX_DISPLACEMENT_ANGSTROM} Å.</Hint>
      <ErrorNote error={file.error} />
    </div>
  );
}
