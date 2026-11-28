// Adds a remote target from the New job form, in a dialog over the job being written. The first
// step describes the target; the second connects it and answers its login prompts in the dialog,
// so the job behind the dialog stays as it was.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Facts } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import type { AuthAnswerIn } from "../api/types";
import { useApi } from "../app/api-context";
import { PromptList } from "../live/LoginPrompts";
import { useClaimPrompts } from "../live/prompt-host";
import { ErrorNote, Marking } from "../ui/Badges";
import { Dialog } from "../ui/Dialog";
import { AddRemoteTarget, AutomationSection } from "./RemoteTargets";

export function AddTargetDialog({ onClose, onAdded }: { onClose: () => void; onAdded: (name: string) => void }) {
  const [added, setAdded] = useState<string | null>(null);
  return (
    <Dialog title="Add a target" onClose={onClose} size="lg"
      actions={added ? (close) => <Button type="button" onClick={close}>Done</Button> : undefined}>
      {added === null
        ? <AddRemoteTarget framed onSaved={(t) => { setAdded(t.name); onAdded(t.name); }} />
        : <ConnectStep name={added} />}
    </Dialog>
  );
}

function ConnectStep({ name }: { name: string }) {
  const api = useApi();
  const client = useQueryClient();
  useClaimPrompts(name);
  const targets = useQuery({ queryKey: ["targets"], queryFn: () => api.targets() });
  const t = targets.data?.find((x) => x.name === name);
  const c = t?.connection ?? null;
  const waiting = (c?.waiting_prompts ?? 0) > 0;
  const prompts = useQuery({ queryKey: ["auth-prompts"], queryFn: () => api.authPrompts(),
    enabled: waiting, refetchInterval: waiting ? 2000 : false });
  const done = () => {
    void client.invalidateQueries({ queryKey: ["auth-prompts"] });
    void client.invalidateQueries({ queryKey: ["targets"] });
  };
  const connect = useMutation({ mutationFn: () => api.connectTarget(name), onSettled: done });
  const answer = useMutation({ mutationFn: (v: { id: string; body: AuthAnswerIn }) => api.answerPrompt(v.id, v.body), onSettled: done });
  const cancel = useMutation({ mutationFn: (id: string) => api.cancelPrompt(id), onSettled: done });
  const mine = (prompts.data ?? []).filter((p) => p.target === name);
  const busy = c?.interactive === "connecting" || c?.interactive === "waiting_for_answer";
  return (
    <section aria-label={`Connect ${name}`}>
      <p>The workbench added the target <strong>{name}</strong>. It is selected in the job you are writing.</p>
      {c && <Facts><dt>Connection</dt><dd>{c.message}</dd></Facts>}
      {c?.last_error && <Marking as="p" tone="error" role="note">Last error: {c.last_error}</Marking>}
      <div className="my-3 flex flex-wrap items-center gap-2">
        {c?.interactive === "open"
          ? <Marking as="p" tone="ok" role="status">Connected.</Marking>
          : <Button type="button" disabled={busy || connect.isPending} onClick={() => connect.mutate()}>Connect</Button>}
        <span className="text-sm text-muted-foreground">You can also connect later from the Targets screen.</span>
      </div>
      {mine.length > 0 && (
        <PromptList prompts={mine} onAnswer={(id, body) => answer.mutateAsync({ id, body })} onCancel={(id) => cancel.mutateAsync(id)} />
      )}
      <ErrorNote error={connect.error ?? answer.error ?? cancel.error} />
      {t?.config.kind === "slurm" && <AutomationSection t={t} />}
    </section>
  );
}
