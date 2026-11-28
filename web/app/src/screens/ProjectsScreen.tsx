import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { Field, Hint, Panel, PanelForm } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { ProjectOut } from "../api/types";
import { useApi } from "../app/api-context";
import { formatLocal } from "../format/time";
import { ErrorNote } from "../ui/Badges";
import { RowTable } from "../ui/RowTable";

export function ProjectsScreen() {
  const api = useApi();
  const client = useQueryClient();
  const navigate = useNavigate();
  const projects = useQuery({ queryKey: ["projects"], queryFn: () => api.projects() });
  const service = useQuery({ queryKey: ["service"], queryFn: () => api.service() });
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api.settings() });
  // Where the service puts a new project's folder when this field is empty.
  const placeholder = settings.data && service.data
    ? `${settings.data.projects_root ?? service.data.default_projects_folder}${settings.data.projects_root ? "" : " (the default)"}`
    : "";
  const [name, setName] = useState("");
  const [path, setPath] = useState("");
  const [existing, setExisting] = useState("");
  const done = (p: ProjectOut) => {
    void client.invalidateQueries({ queryKey: ["projects"] });
    void navigate({ to: "/projects/$projectId", params: { projectId: p.project_id } });
  };
  const create = useMutation({ mutationFn: () => api.createProject({ name: name.trim(),
    path: path.trim() === "" ? null : path.trim() }), onSuccess: done });
  const register = useMutation({ mutationFn: () => api.registerProject({ path: existing.trim() }), onSuccess: done });
  const submitCreate = (e: FormEvent) => { e.preventDefault(); create.mutate(); };
  const submitRegister = (e: FormEvent) => { e.preventDefault(); register.mutate(); };
  return (
    <>
      <Panel aria-labelledby="projects-title">
        <h1 id="projects-title">Projects</h1>
        <Hint className="mb-3">Each project is a folder on this computer that holds its molecules, jobs and results.</Hint>
        <ErrorNote error={projects.error} />
        <RowTable rows={projects.data ?? []} rowKey={(p) => p.project_id} label="Projects"
          empty="No projects yet. Create one below."
          rowHref={(p) => `#/projects/${p.project_id}`}
          onOpen={(p) => void navigate({ to: "/projects/$projectId", params: { projectId: p.project_id } })}
          columns={[
            { header: "Name", cell: (p) => p.name, fullText: (p) => p.name, className: "w-1/4" },
            { header: "Folder", cell: (p) => <span className="font-mono text-xs">{p.path}</span>, fullText: (p) => p.path, className: "w-2/5" },
            { header: "Jobs", cell: (p) => p.job_count, className: "num" },
            { header: "Job sets", cell: (p) => p.set_count, className: "num" },
            { header: "Created", cell: (p) => formatLocal(p.created_at) },
            { header: "Available", cell: (p) => p.available ? "yes" : "the folder cannot be found" },
          ]} />
      </Panel>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(340px,1fr))] gap-4">
        <PanelForm onSubmit={submitCreate} aria-labelledby="new-project">
          <h2 id="new-project">New project</h2>
          <Field label="Name">
            <Input value={name} onChange={(e) => setName(e.target.value)} required maxLength={200} /></Field>
          <Field label="Folder (optional)">
            <Input className="font-mono placeholder:font-sans" value={path} onChange={(e) => setPath(e.target.value)} placeholder={placeholder} /></Field>
          <Button className="mt-2" disabled={name.trim() === "" || create.isPending}>Create the project</Button>
          <ErrorNote error={create.error} />
        </PanelForm>
        <PanelForm onSubmit={submitRegister} aria-labelledby="add-project">
          <h2 id="add-project">Add an existing project folder</h2>
          <Hint>For a project folder copied from another computer or restored from a backup.</Hint>
          <Field label="Folder">
            <Input className="font-mono" value={existing} onChange={(e) => setExisting(e.target.value)} required /></Field>
          <Button variant="outline" className="mt-2" disabled={existing.trim() === "" || register.isPending}>Add the folder</Button>
          <ErrorNote error={register.error} />
        </PanelForm>
      </div>
    </>
  );
}
