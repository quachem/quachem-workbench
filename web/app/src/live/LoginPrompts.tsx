// The waiting login prompts of remote targets, so the researcher answers a Duo prompt or a
// device-code sign-in without first finding the targets screen. A new prompt opens as a dialog
// over whichever screen is open; a prompt the researcher puts off waits in the notification bell
// (app/NotificationBell.tsx) until it is answered or expires. The prompts are read only while a
// target says one waits, and each is keyed by its prompt ID, so a half-typed answer stays in its
// field while the list is read again.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import type { AuthAnswerIn, AuthPromptOut } from "../api/types";
import { useApi } from "../app/api-context";
import { ErrorNote } from "../ui/Badges";
import { Dialog } from "../ui/Dialog";
import { LoginPrompt } from "../ui/LoginPrompt";
import { useClaimedTargets } from "./prompt-host";

export function PromptList({ prompts, onAnswer, onCancel }: {
  prompts: AuthPromptOut[];
  onAnswer: (promptId: string, body: AuthAnswerIn) => Promise<void>;
  onCancel: (promptId: string) => Promise<void>;
}) {
  return (
    <div className="flex flex-col gap-3">
      {prompts.map((p) => <LoginPrompt key={p.prompt_id} prompt={p} onAnswer={onAnswer} onCancel={onCancel} />)}
    </div>
  );
}

/** The login prompts that wait for the researcher, leaving out those a dialog of its own shows, with the ways to answer them. */
export function useWaitingPrompts(enabled = true) {
  const api = useApi();
  const client = useQueryClient();
  const claimed = useClaimedTargets();
  const targets = useQuery({ queryKey: ["targets"], queryFn: () => api.targets(), enabled });
  const setups = useQuery({ queryKey: ["cluster-setups"], queryFn: () => api.clusterSetups(), enabled });
  const waiting = enabled && [...(targets.data ?? []), ...(setups.data ?? [])].some((t) => (t.connection?.waiting_prompts ?? 0) > 0);
  const prompts = useQuery({ queryKey: ["auth-prompts"], queryFn: () => api.authPrompts(),
    enabled: waiting, refetchInterval: waiting ? 2000 : false });
  const done = () => {
    void client.invalidateQueries({ queryKey: ["auth-prompts"] });
    void client.invalidateQueries({ queryKey: ["targets"] });
    void client.invalidateQueries({ queryKey: ["cluster-setups"] });
  };
  const answer = useMutation({ mutationFn: (v: { id: string; body: AuthAnswerIn }) => api.answerPrompt(v.id, v.body),
    onSettled: done });
  const cancel = useMutation({ mutationFn: (id: string) => api.cancelPrompt(id), onSettled: done });
  const shown = waiting ? (prompts.data ?? []).filter((p) => !claimed.has(p.target)) : [];
  return {
    prompts: shown,
    onAnswer: (id: string, body: AuthAnswerIn) => answer.mutateAsync({ id, body }),
    onCancel: (id: string) => cancel.mutateAsync(id),
    error: answer.error ?? cancel.error,
  };
}

/** A dialog over the open screen for each new login prompt. "Later" leaves the prompt in the bell; the
 *  dialog closes by itself once its prompts are answered, cancelled or expired. */
export function LoginPromptDialog() {
  const { prompts, onAnswer, onCancel, error } = useWaitingPrompts();
  const [putOff, setPutOff] = useState<ReadonlySet<string>>(new Set());
  const shown = prompts.filter((p) => !putOff.has(p.prompt_id));
  if (shown.length === 0) return null;
  const later = () => setPutOff((s) => new Set([...s, ...shown.map((p) => p.prompt_id)]));
  return (
    <Dialog title="Login needed" onClose={later}
      actions={(close) => <Button type="button" variant="outline" onClick={close}>Later</Button>}>
      <p className="mt-0 mb-3 text-sm text-muted-foreground">A remote target waits for your login. If you answer later, the prompt waits in the bell at the top until it expires.</p>
      <PromptList prompts={shown} onAnswer={onAnswer} onCancel={onCancel} />
      <ErrorNote error={error} />
    </Dialog>
  );
}
