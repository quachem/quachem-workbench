import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { Plus } from "lucide-react";
import { lazy, Suspense, useId, useRef, useState, type FormEvent } from "react";
import { Hint, Panel, PanelActions, PanelHead } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import type { ProjectOut } from "../api/types";
import { JOB_PAGE_SIZE, SET_PAGE_SIZE } from "../api/port";
import { useApi } from "../app/api-context";
import { useRememberProject } from "../app/current-project";
import { Breadcrumbs } from "../ui/Breadcrumbs";
import { CopyButton } from "../ui/CopyButton";
import { formatLocal } from "../format/time";
import { ErrorNote, Marking } from "../ui/Badges";
import { Dialog } from "../ui/Dialog";
import { downloadUrl } from "../ui/download";
import { Pager } from "../ui/Pager";
import { RowTable } from "../ui/RowTable";
import { JobList } from "./JobList";

const AssembleReactionDialog = lazy(() => import("../sets/AssembleReactionDialog").then((m) => ({ default: m.AssembleReactionDialog })));

function RenameDialog({ project, onClose }: { project: ProjectOut; onClose: () => void }) {
  const api = useApi();
  const client = useQueryClient();
  const [name, setName] = useState(project.name);
  const field = useRef<HTMLInputElement>(null);
  const rename = useMutation({ mutationFn: () => api.renameProject(project.project_id, { name: name.trim() }),
    onSuccess: (out) => {
      client.setQueryData(["project", project.project_id], out);
      for (const key of ["projects", "jobs", "job", "sets", "set"]) void client.invalidateQueries({ queryKey: [key] });
      onClose();
    } });
  const unchanged = name.trim() === "" || name.trim() === project.name;
  const submit = (e: FormEvent) => { e.preventDefault(); if (!unchanged && !rename.isPending) rename.mutate(); };
  return (
    <Dialog title="Rename the project" size="sm" onClose={onClose} initialFocus={field}
      actions={(close) => (
        <>
          <Button type="submit" form="rename-project" disabled={unchanged || rename.isPending}>Save the name</Button>
          <Button type="button" variant="outline" onClick={close}>Cancel</Button>
        </>
      )}>
      <form id="rename-project" onSubmit={submit}>
        <label className="flex flex-col gap-1">Name
          <Input ref={field} value={name} maxLength={200} onChange={(e) => setName(e.target.value)} /></label>
        <Hint className="mt-2">The project's folder keeps its name: {project.path}</Hint>
        <ErrorNote error={rename.error} />
      </form>
    </Dialog>
  );
}

export function ProjectScreen({ projectId }: { projectId: string }) {
  const api = useApi();
  const navigate = useNavigate();
  const project = useQuery({ queryKey: ["project", projectId], queryFn: () => api.project(projectId) });
  const [renaming, setRenaming] = useState(false);
  const [assembling, setAssembling] = useState(false);
  const [jobOffset, setJobOffset] = useState(0);
  const [setOffset, setSetOffset] = useState(0);
  const jobs = useQuery({ queryKey: ["jobs", "entries", { project: projectId, offset: jobOffset }], placeholderData: keepPreviousData,
    queryFn: () => api.jobEntries({ project: projectId, limit: JOB_PAGE_SIZE, offset: jobOffset }) });
  const sets = useQuery({ queryKey: ["sets", projectId, { offset: setOffset }], placeholderData: keepPreviousData,
    queryFn: () => api.sets(projectId, { limit: SET_PAGE_SIZE, offset: setOffset }) });
  const archiveHelpId = useId();
  const archive = useMutation({ mutationFn: () => api.projectArchive(projectId),
    onSuccess: (link) => downloadUrl(link.filename, link.url) });
  if (project.error) return <ErrorNote error={project.error} />;
  const p = project.data;
  useRememberProject(projectId);
  const archiveHelp = "A ZIP of the project folder (inputs, results, provenance and raw engine output) with each result's methods paragraph, "
    + "for sharing with a group." + (api.kind === "mock" ? " In this demonstration the archive holds only a note, no job files." : "");
  return (
    <>
      <Breadcrumbs items={[{ label: "Projects", to: "#/projects" }, { label: p?.name ?? "Project" }]} />
      <Panel aria-labelledby="project-title">
        <PanelHead>
          <h1 id="project-title">{p?.name ?? "Project"}</h1>
          <PanelActions>
            {p && <Button type="button" variant="outline" onClick={() => setRenaming(true)}>Rename</Button>}
            <Button asChild variant="outline"><Link to="/submit" search={{ project: projectId }}><Plus />New job in this project</Link></Button>
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button type="button" variant="outline" aria-describedby={archiveHelpId} onClick={() => archive.mutate()}
                    disabled={archive.isPending}>Export the project (ZIP)</Button>
                </TooltipTrigger>
                <TooltipContent>{archiveHelp}</TooltipContent>
              </Tooltip>
            </TooltipProvider>
            <span id={archiveHelpId} className="sr-only">{archiveHelp}</span>
          </PanelActions>
        </PanelHead>
        {p && (
          <div className="-mt-1 flex flex-wrap items-center gap-2">
            <code title="The project's folder on the computer that runs the workbench service"
              className="rounded-md border border-border bg-field px-2 py-1 font-mono text-xs break-all text-text2 shadow-field">{p.path}</code>
            <CopyButton text={p.path} label="folder path" display="icon" />
          </div>
        )}
        {archive.data && archive.data.skipped > 0 && (
          <Marking as="p" tone="warning" role="status">
            {archive.data.skipped} {archive.data.skipped === 1 ? "file was" : "files were"} left out of the archive because{" "}
            {archive.data.skipped === 1 ? "it is" : "they are"} not plain files, are hard-linked under a second name, or were
            swapped for another file while the archive was planned. METHODS.md in the archive lists {archive.data.skipped === 1 ? "it" : "them"}.
            A file that changes while the archive is being written stops the download with an error.
          </Marking>
        )}
        <ErrorNote error={archive.error} />
      </Panel>
      {renaming && p && <RenameDialog project={p} onClose={() => setRenaming(false)} />}
      <Panel aria-labelledby="sets-title">
        <PanelHead className="mb-0">
          <h2 id="sets-title">Job sets</h2>
          <PanelActions><Button type="button" variant="outline" size="sm" onClick={() => setAssembling(true)}>Compute a barrier from finished jobs</Button></PanelActions>
        </PanelHead>
        {assembling && <Suspense fallback={null}><AssembleReactionDialog project={projectId} onClose={() => setAssembling(false)} /></Suspense>}
        <Hint className="mb-3">A job set groups related jobs, such as isomers to rank by energy.</Hint>
        <ErrorNote error={sets.error} />
        <RowTable rows={sets.data?.items ?? []} rowKey={(s) => s.set_id} label="Job sets" empty="No job sets in this project."
          rowHref={(s) => `#/sets/${s.set_id}`}
          onOpen={(s) => void navigate({ to: "/sets/$setId", params: { setId: s.set_id } })}
          columns={[
            { header: "Name", cell: (s) => s.name, fullText: (s) => s.name, className: "w-1/2" },
            { header: "Jobs", cell: (s) => `${s.jobs.length} (${s.jobs.filter((j) => j.state === "finished").length} finished)` },
            { header: "Created", cell: (s) => formatLocal(s.created_at) },
          ]} />
        <Pager page={sets.data} noun="job sets" label="Pages of job sets" onOffset={setSetOffset} />
      </Panel>
      <Panel aria-labelledby="project-jobs">
        <h2 id="project-jobs">Jobs</h2>
        <ErrorNote error={jobs.error} />
        <JobList entries={jobs.data?.items ?? []} label="Jobs in this project"
          empty="No jobs in this project yet. Choose New job in this project to start one." />
        <Pager page={jobs.data} noun="jobs and job sets" label="Pages of jobs in this project" onOffset={setJobOffset} />
      </Panel>
    </>
  );
}
