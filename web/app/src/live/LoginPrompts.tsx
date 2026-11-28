// Every waiting login prompt, shown above whichever screen is open, so the researcher answers a
// Duo prompt or a device-code sign-in without first finding the targets screen. The prompts are
// read only while a target says one waits, and each is keyed by its prompt ID, so a half-typed
// answer stays in its field while the list is read again.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { AuthAnswerIn, AuthPromptOut } from "../api/types";
import { useApi } from "../app/api-context";
import { ErrorNote } from "../ui/Badges";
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

export function LoginPrompts() {
  const api = useApi();
  const client = useQueryClient();
  const claimed = useClaimedTargets();
  const targets = useQuery({ queryKey: ["targets"], queryFn: () => api.targets() });
  const waiting = (targets.data ?? []).some((t) => (t.connection?.waiting_prompts ?? 0) > 0);
  const prompts = useQuery({ queryKey: ["auth-prompts"], queryFn: () => api.authPrompts(),
    enabled: waiting, refetchInterval: waiting ? 2000 : false });
  const done = () => {
    void client.invalidateQueries({ queryKey: ["auth-prompts"] });
    void client.invalidateQueries({ queryKey: ["targets"] });
  };
  const answer = useMutation({ mutationFn: (v: { id: string; body: AuthAnswerIn }) => api.answerPrompt(v.id, v.body),
    onSettled: done });
  const cancel = useMutation({ mutationFn: (id: string) => api.cancelPrompt(id), onSettled: done });
  const shown = (prompts.data ?? []).filter((p) => !claimed.has(p.target));
  if (!waiting || !shown.length) return null;
  return (
    <div role="dialog" aria-modal="false" aria-label="Login prompts"
      className="mb-4 rounded-lg border-2 border-warning bg-warning-bg p-3">
      <p className="mb-2 font-semibold text-warning">A remote target waits for your login</p>
      <PromptList prompts={shown} onAnswer={(id, body) => answer.mutateAsync({ id, body })}
        onCancel={(id) => cancel.mutateAsync(id)} />
      <ErrorNote error={answer.error ?? cancel.error} />
    </div>
  );
}
