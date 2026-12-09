// A script job's script as the job runs it (GET /jobs/{job_id}/script): the whole text with line numbers,
// its SHA-256, the device, the time limit and the input files. The job page's Script tab shows it, and so
// does every approval of a script job, above Approve and Reject, so the researcher reads the whole script
// before it runs.
import { Facts } from "@/components/app/layout";
import { cn } from "@/lib/utils";
import { fileSize } from "../format/size";
import { ErrorNote } from "./Badges";
import { useJobScript } from "./useJobScript";

/** A time limit in words: "1 day", "3 hours" or "90 minutes". */
export function timeLimitText(minutes: number): string {
  const unit = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
  if (minutes % 1440 === 0) return unit(minutes / 1440, "day");
  if (minutes % 60 === 0) return unit(minutes / 60, "hour");
  return unit(minutes, "minute");
}

/** `compact` keeps the text in a shorter scrolling box, for the notification bell's list. */
export function ScriptReview({ jobId, compact = false }: { jobId: string; compact?: boolean }) {
  const script = useJobScript(jobId);
  if (script.error) return <ErrorNote error={script.error} />;
  const s = script.data;
  if (!s) return <p role="status" className="text-muted-foreground">Reading the script...</p>;
  const lines = s.text.replace(/\n$/, "").split("\n");
  const width = `${String(lines.length).length + 1}ch`;
  return (
    <div data-testid="script-review">
      <Facts className={cn(compact && "text-xs")}>
        <dt>Script</dt><dd className="mono">{s.name}</dd>
        <dt>SHA-256</dt><dd className="mono break-all">{s.sha256}</dd>
        <dt>Runs on</dt><dd>{s.device === "gpu" ? "GPU" : "CPU"}, stops after {timeLimitText(s.time_limit_minutes)}</dd>
        <dt>Input files</dt>
        <dd>{s.inputs.length === 0 ? "None" : (
          <ul className="m-0 list-none p-0">{s.inputs.map((i) => (
            <li key={i.name}><span className="mono">{i.name}</span>, {fileSize(i.bytes)}, SHA-256 <span className="mono break-all">{i.sha256}</span></li>
          ))}</ul>
        )}</dd>
      </Facts>
      <pre aria-label={`The script ${s.name}`} tabIndex={0}
        className={cn("mono mt-2 overflow-auto rounded-md border border-border bg-head py-2 text-xs leading-relaxed",
          compact ? "max-h-64" : "max-h-[36rem]")}>
        {lines.map((line, i) => (
          // The line numbers cannot be selected, so a copy of the text is the script alone.
          <span key={i} className="block pr-3 whitespace-pre"><span aria-hidden="true" style={{ width }}
            className="inline-block pr-2 text-right text-muted-foreground select-none">{i + 1}</span>{line}</span>
        ))}
      </pre>
    </div>
  );
}
