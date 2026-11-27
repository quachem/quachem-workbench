// How the workbench service starts (spec section 4, Scheduling): on demand, at login, or at
// boot. Each choice comes with its caveats from the service, and the researcher chooses.
//
// Starting at login is set from here. Starting at boot needs administrator rights, which the
// service does not have, so the window shows the command to run in the researcher's own terminal,
// where sudo or the administrator prompt asks for the password. This window never asks for a
// password, and it never sends one.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { Fieldset, Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import type { StartMode as Mode, StartModeOut } from "../api/types";
import { useApi } from "../app/api-context";
import { ErrorNote, Marking } from "../ui/Badges";

const LABEL: Record<Mode, string> = {
  none: "When needed", login: "When I log in", boot: "When the computer starts",
};
const CONFIRMED: Record<Mode, string> = {
  none: "The service now starts when it is needed.", login: "The service now starts when you log in.",
  boot: "The service now starts when the computer starts.",
};

/** The terminal command the researcher runs to change the boot start: set it, or take it away. */
export function bootCommand(out: StartModeOut, leaving: boolean): string {
  return leaving ? out.boot_command.replace("install", "uninstall") : out.boot_command;
}

export function StartMode() {
  const api = useApi();
  const client = useQueryClient();
  const note = useId();
  const current = useQuery({ queryKey: ["start-mode"], queryFn: () => api.startMode() });
  const [mode, setMode] = useState<Mode | null>(null);
  const save = useMutation({ mutationFn: (m: Mode) => api.setStartMode(m),
    onSuccess: () => {
      setMode(null);
      void client.invalidateQueries({ queryKey: ["start-mode"] });
      void client.invalidateQueries({ queryKey: ["settings"] });
    } });
  if (!current.data) return <ErrorNote error={current.error} />;
  const out = current.data;
  const chosen = mode ?? out.mode;
  // A change that touches the boot start (to it or away from it) needs administrator rights.
  const needsTerminal = !out.boot_can_be_set_here && chosen !== out.mode && (chosen === "boot" || out.mode === "boot");
  return (
    <Fieldset legend="Start the workbench service" aria-describedby={needsTerminal ? note : undefined}>
      {(Object.keys(LABEL) as Mode[]).map((m) => (
        <label key={m} className="my-1.5 flex items-start gap-2 rounded-md border border-border p-2.5 has-[:checked]:border-brand has-[:checked]:bg-brand-tint">
          <input type="radio" name="start-mode" className="mt-0.5 shrink-0" checked={chosen === m} onChange={() => { save.reset(); setMode(m); }} />
          <span><strong>{LABEL[m]}</strong><br /><Hint as="span">{out.help[m]}</Hint></span>
        </label>
      ))}
      {needsTerminal && (
        <Marking tone="warning" role="note" id={note} data-testid="boot-command">
          <strong>Changing the start at boot needs administrator rights.</strong>
          <p>The workbench service does not have them, and this window never asks for your password. Run this
            command in your own terminal, where it asks for your password itself:</p>
          <p><code className="mono rounded bg-surface px-1.5 py-0.5">{bootCommand(out, out.mode === "boot")}</code></p>
        </Marking>
      )}
      <div className="mt-2 flex items-center gap-3">
        <Button type="button" variant="outline" disabled={chosen === out.mode || needsTerminal || save.isPending}
          onClick={() => save.mutate(chosen)}>Apply</Button>
        {save.isSuccess && save.variables && <Hint as="span" role="status"> {CONFIRMED[save.variables]}</Hint>}
      </div>
      <ErrorNote error={save.error} />
    </Fieldset>
  );
}
