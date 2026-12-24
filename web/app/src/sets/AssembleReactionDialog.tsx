// Makes a reaction set from jobs that have already finished: the researcher chooses the jobs and
// says which part each plays, and the service checks that a barrier can be computed from them
// before it makes the set. Nothing runs again.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { X } from "lucide-react";
import { useState } from "react";
import { Field, Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SelectBox, SelectBoxItem } from "@/components/ui/select";
import type { JobOut, ReactionRole } from "../api/types";
import { useApi } from "../app/api-context";
import { jobCalculation } from "../format/labels";
import { ErrorNote } from "../ui/Badges";
import { Dialog } from "../ui/Dialog";
import { TableScroll } from "../ui/TableScroll";
import { ROLE_LABEL, ROLES } from "./reaction";

interface Member { job: JobOut; role: ReactionRole; count: number }
const PAGE = 100;

/** The part a newly chosen job most likely plays; the researcher can change it. */
export function likelyRole(job: Pick<JobOut, "task">, chosen: readonly Pick<Member, "role">[]): ReactionRole {
  if (job.task === "ts" && !chosen.some((m) => m.role === "ts")) return "ts";
  return chosen.some((m) => m.role === "reactant") ? "product" : "reactant";
}

/** What the set still needs before it can be made, or null. */
export function missing(members: readonly Pick<Member, "role" | "count">[]): string | null {
  const count = (role: ReactionRole) => members.filter((m) => m.role === role).length;
  if (count("ts") !== 1) return count("ts") === 0 ? "Choose the job that found the transition state." : "Give only one job the transition state role.";
  if (count("reactant") === 0) return "Choose at least one reactant.";
  if (count("reactant-complex") > 1 || count("product-complex") > 1) return "Give each complex role to one job at most.";
  if (members.some((m) => !Number.isInteger(m.count) || m.count < 1)) return "Each count is a whole number, 1 or more.";
  return null;
}

export function AssembleReactionDialog({ project, first, onClose }: { project: string; first?: JobOut; onClose: () => void }) {
  const api = useApi();
  const client = useQueryClient();
  const navigate = useNavigate();
  const [members, setMembers] = useState<Member[]>(first ? [{ job: first, role: likelyRole(first, []), count: 1 }] : []);
  const [filter, setFilter] = useState("");
  const [typedName, setTypedName] = useState<string | null>(null);
  const q = filter.trim() || undefined;
  const jobs = useQuery({ queryKey: ["jobs", { project, reaction: true, q }],
    queryFn: () => api.jobs({ project, state: ["finished"], q, limit: PAGE }) });
  const ts = members.find((m) => m.role === "ts");
  const name = typedName ?? (ts ? `Barrier: ${ts.job.name}` : "");
  const make = useMutation({
    mutationFn: () => api.reactionSetFromJobs({ project, name: name.trim(), members: members.map((m) => ({ job_id: m.job.job_id, role: m.role, count: m.count })) }),
    onSuccess: (set) => {
      for (const key of ["sets", "jobs", "result"]) void client.invalidateQueries({ queryKey: [key] });
      void navigate({ to: "/sets/$setId", params: { setId: set.set_id } });
    },
  });
  const offered = (jobs.data?.items ?? []).filter((j) => j.kind === "calculation" && j.task !== "scan" && j.outcome !== "failed"
    && !members.some((m) => m.job.job_id === j.job_id));
  const change = (id: string, patch: Partial<Member>) => setMembers((ms) => ms.map((m) => (m.job.job_id === id ? { ...m, ...patch } : m)));
  const needs = missing(members) ?? (name.trim() === "" ? "Give the set a name." : null);
  return (
    <Dialog title="Compute a barrier from finished jobs" size="lg" onClose={onClose} className="max-h-[92vh] overflow-y-auto" actions={(close) => (<>
      <Button type="button" disabled={needs !== null || make.isPending} onClick={() => make.mutate()}>Make the reaction set</Button>
      <Button type="button" variant="outline" onClick={close}>Cancel</Button>
    </>)}>
      <p>Choose the transition state, its reactants and its products. The workbench computes the barrier from their results and runs nothing again.
        All of them need the same method, basis set and settings.</p>
      {members.length > 0 && (
        <TableScroll>
          <table className="rows mt-2" aria-label="Chosen jobs">
            <thead><tr><th>Job</th><th>Role</th><th>Count</th><th><span className="sr-only">Remove</span></th></tr></thead>
            <tbody>
              {members.map((m) => (
                <tr key={m.job.job_id}>
                  <td className="min-w-40">{m.job.name}<Hint>{jobCalculation(m.job)}</Hint></td>
                  <td><div className="w-44"><SelectBox aria-label={`Role of ${m.job.name}`} value={m.role} onValueChange={(v) => change(m.job.job_id, { role: v as ReactionRole })}>
                    {ROLES.map((r) => <SelectBoxItem key={r} value={r}>{ROLE_LABEL[r]}</SelectBoxItem>)}
                  </SelectBox></div></td>
                  <td>{m.role === "reactant" || m.role === "product"
                    ? <Input type="number" min={1} step={1} className="w-20" aria-label={`Count of ${m.job.name}`} value={Number.isNaN(m.count) ? "" : m.count}
                      onChange={(e) => change(m.job.job_id, { count: e.target.value === "" ? Number.NaN : Number(e.target.value) })} />
                    : "1"}</td>
                  <td><Button type="button" variant="ghost" size="icon" aria-label={`Remove ${m.job.name}`} title="Remove"
                    onClick={() => setMembers(members.filter((x) => x !== m))}><X aria-hidden="true" /></Button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableScroll>
      )}
      <Hint>The count is the number of that molecule in the balanced reaction, such as 2 for 2 H₂O.</Hint>
      <Field label="Find a finished job in this project"><Input type="search" value={filter} onChange={(e) => setFilter(e.target.value)} /></Field>
      <ul aria-label="Finished jobs" className="my-1 max-h-56 list-none overflow-y-auto rounded-lg border border-border p-1">
        {offered.map((j) => (
          <li key={j.job_id}><button type="button" className="w-full cursor-pointer rounded px-2 py-1 text-left hover:bg-accent"
            aria-label={`Add ${j.name}`} onClick={() => setMembers([...members, { job: j, role: likelyRole(j, members), count: 1 }])}>
            {j.name}<span className="text-muted-foreground">, {jobCalculation(j)}</span></button></li>
        ))}
        {jobs.data && offered.length === 0 && <li className="px-2 py-1 text-muted-foreground">No other finished job matches.</li>}
      </ul>
      {(jobs.data?.total ?? 0) > PAGE && <Hint>The list shows the newest {PAGE} jobs. Type a name to find an older one.</Hint>}
      <Field label="Name of the set"><Input value={name} maxLength={200} onChange={(e) => setTypedName(e.target.value)} /></Field>
      {needs && <Hint role="status">{needs}</Hint>}
      <ErrorNote error={jobs.error ?? make.error} />
    </Dialog>
  );
}
