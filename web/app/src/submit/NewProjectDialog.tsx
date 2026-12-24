// A small dialog that names and creates a project in the default projects folder, opened from the
// New job form's Project list so the researcher need not leave the form.
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import { Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { ProjectOut } from "../api/types";
import { useApi } from "../app/api-context";
import { ErrorNote } from "../ui/Badges";
import { Dialog } from "../ui/Dialog";

export function NewProjectDialog({ onCreated, onClose }: { onCreated: (project: ProjectOut) => void; onClose: () => void }) {
  const api = useApi();
  const client = useQueryClient();
  const [name, setName] = useState("");
  const field = useRef<HTMLInputElement>(null);
  const create = useMutation({ mutationFn: () => api.createProject({ name: name.trim(), path: null }),
    onSuccess: async (p) => {
      await client.invalidateQueries({ queryKey: ["projects"] });
      onCreated(p);
    } });
  const empty = name.trim() === "";
  const submit = (e: FormEvent) => { e.preventDefault(); if (!empty && !create.isPending) create.mutate(); };
  return (
    <Dialog title="New project" size="sm" onClose={onClose} initialFocus={field}
      actions={(close) => (
        <>
          <Button type="submit" form="new-project" disabled={empty || create.isPending}>Create the project</Button>
          <Button type="button" variant="outline" onClick={close}>Cancel</Button>
        </>
      )}>
      <form id="new-project" onSubmit={submit}>
        <label className="flex flex-col gap-1">Name
          <Input ref={field} value={name} maxLength={200} onChange={(e) => setName(e.target.value)} /></label>
        <Hint className="mt-2">The workbench makes its folder in the default projects folder. To choose another folder, use the Projects page.</Hint>
        <ErrorNote error={create.error} />
      </form>
    </Dialog>
  );
}
