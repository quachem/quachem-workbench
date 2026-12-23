// The Export tab's "PySCF script": the plain PySCF script that runs the same calculation as the job
// (GET /jobs/{job_id}/script), to read, to download or to open in New job's script editor. When a script
// would not give the job's numbers, the service says why and the section shows that reason.
import { useMutation } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { Download } from "lucide-react";
import { useState } from "react";
import { Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import type { JobOut } from "../api/types";
import { useApi } from "../app/api-context";
import { handScriptToNewJob } from "../submit/scriptHandoff";
import { ErrorNote } from "../ui/Badges";
import { CopyBlock } from "../ui/CopyBlock";
import { downloadText } from "../ui/download";
import { useJobScript } from "../ui/useJobScript";

function ScriptText({ jobId }: { jobId: string }) {
  const [open, setOpen] = useState(false);
  const script = useJobScript(jobId, open);
  return (
    <details className="mt-2" onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary className="w-fit cursor-pointer font-medium">Read the script</summary>
      {script.data && (
        <CopyBlock as="pre" label="script" text={script.data.text}
          className="mono mt-1 max-h-[36rem] overflow-auto rounded-md bg-head p-3 text-xs">{script.data.text}</CopyBlock>
      )}
      {!script.data && open && !script.error && <p role="status">Reading the script...</p>}
      <ErrorNote error={script.error} />
    </details>
  );
}

function ScriptActions({ job }: { job: JobOut }) {
  const api = useApi();
  const navigate = useNavigate();
  const save = useMutation({ mutationFn: () => api.jobScript(job.job_id),
    onSuccess: (script) => downloadText(script.name, script.text, "text/x-python") });
  const open = useMutation({ mutationFn: () => api.jobScript(job.job_id), onSuccess: (script) => {
    handScriptToNewJob(script);
    void navigate({ to: "/submit", search: { project: job.project_id } });
  } });
  return (
    <>
      <Hint>The plain PySCF script that runs the same calculation as this job. You can run it wherever the packages its
        header names are installed, or change it and run it as your own script job.</Hint>
      <div className="mt-2 flex flex-wrap gap-2">
        <Button type="button" variant="outline" disabled={save.isPending} onClick={() => save.mutate()}><Download />Download the script (.py)</Button>
        <Button type="button" variant="outline" disabled={open.isPending} onClick={() => open.mutate()}>Open as a script job</Button>
      </div>
      <ErrorNote error={save.error ?? open.error} />
      <ScriptText jobId={job.job_id} />
    </>
  );
}

export function SavedScript({ job, refusal }: { job: JobOut; refusal: string | null }) {
  return (
    <>
      <h2>PySCF script</h2>
      {refusal === null ? <ScriptActions job={job} />
        : <Hint role="note">The workbench cannot save this job as a script: {refusal}.</Hint>}
    </>
  );
}
