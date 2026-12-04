// One login prompt of a remote target, answered in the browser (spec section 4: password and Duo
// prompts appear in the workbench window). Secret fields are masked, and an answer leaves the
// form as soon as it is sent; nothing keeps it. A device-code sign-in (the university cluster's CILogon) has no
// field: the researcher opens the sign-in page, then says it is done.
import { useRef, type FormEvent, type ReactNode } from "react";
import { Facts, Field, Hint, Panel, PanelHead } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { AuthAnswerIn, AuthPromptOut } from "../api/types";
import { Marking } from "./Badges";

/** The domains a device-code sign-in may send the researcher to (remote/loginflow.py). */
const DEVICE_LOGIN_DOMAINS = ["cilogon.org"];

/**
 * The prompt's device-code URL as a link target, or null. The service sends only an https URL
 * on cilogon.org that it parsed and rebuilt; this checks it again, so no other text of a prompt
 * ever becomes a link.
 */
export function safeDeviceUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    return null;
  }
  const host = parsed.hostname.toLowerCase();
  const allowed = DEVICE_LOGIN_DOMAINS.some((d) => host === d || host.endsWith(`.${d}`));
  if (parsed.protocol !== "https:" || !allowed || parsed.username || parsed.password || parsed.port || parsed.hash) {
    return null;
  }
  return parsed.href;
}

export interface LoginPromptProps {
  prompt: AuthPromptOut;
  onAnswer: (promptId: string, body: AuthAnswerIn) => Promise<void>;
  onCancel: (promptId: string) => Promise<void>;
}

function Actions({ children, onCancel }: { children: ReactNode; onCancel: () => void }) {
  return (
    <div className="mt-3 flex flex-wrap items-center gap-2">
      {children}
      <Button type="button" variant="ghost" onClick={onCancel}>Cancel login</Button>
    </div>
  );
}

export function LoginPrompt({ prompt, onAnswer, onCancel }: LoginPromptProps) {
  const inputs = useRef<HTMLInputElement[]>([]);
  const cancel = () => void onCancel(prompt.prompt_id);
  if (prompt.kind === "host_key" && prompt.host_key) {
    const k = prompt.host_key;
    return (
      <Panel aria-label={`Host key of ${k.host}`} className="mb-0">
        <h2>Check the host key of {k.host}</h2>
        <Facts>
          <dt>Host</dt><dd>{k.host}, port {k.port}</dd>
          <dt>Key type</dt><dd>{k.algorithm}</dd>
          <dt>Fingerprint</dt><dd><code className="break-all">{k.fingerprint}</code></dd>
        </Facts>
        <Hint>Trust it only if it matches the fingerprint your site publishes. The workbench keeps a trusted key and refuses a changed one.</Hint>
        <Actions onCancel={cancel}>
          <Button type="button" onClick={() => void onAnswer(prompt.prompt_id, { accept_host_key: true })}>Trust this key</Button>
          <Button type="button" variant="outline" onClick={() => void onAnswer(prompt.prompt_id, { accept_host_key: false })}>Refuse</Button>
        </Actions>
      </Panel>
    );
  }
  if (prompt.device_url) {
    const link = safeDeviceUrl(prompt.device_url);
    return (
      <Panel aria-label={`Sign-in for ${prompt.target}`} className="mb-0">
        <h2>Sign in for {prompt.target}</h2>
        <p>Open the sign-in page, sign in there, then come back and choose <strong>I have signed in</strong>. There is no password to type here.</p>
        <p className="my-2"><code className="break-all">{prompt.device_url}</code></p>
        {link
          ? <p><a href={link} target="_blank" rel="noopener noreferrer">Open the sign-in page</a></p>
          : <Marking as="p" tone="warning" role="note">This address is not a cilogon.org address the workbench trusts, so it is shown as text only.</Marking>}
        {prompt.instructions && <pre className="my-2 overflow-x-auto rounded-md bg-head p-2 text-xs whitespace-pre-wrap">{prompt.instructions}</pre>}
        <Actions onCancel={cancel}>
          <Button type="button" onClick={() => void onAnswer(prompt.prompt_id, { responses: prompt.fields.map(() => "") })}>I have signed in</Button>
        </Actions>
      </Panel>
    );
  }
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const responses = prompt.fields.map((_, i) => inputs.current[i]?.value ?? "");
    for (const input of inputs.current) if (input) input.value = "";
    void onAnswer(prompt.prompt_id, { responses });
  };
  return (
    <form onSubmit={submit} aria-label={`Login for ${prompt.target}`}
      className="rounded-xl border border-border bg-surface p-5 shadow-card">
      <PanelHead className="mb-1"><h2 className="m-0">Login for {prompt.target}</h2></PanelHead>
      {prompt.name && <p>{prompt.name}</p>}
      {prompt.instructions && <pre className="my-2 overflow-x-auto rounded-md bg-head p-2 text-xs whitespace-pre-wrap">{prompt.instructions}</pre>}
      {prompt.fields.map((field, i) => (
        <Field key={i} label={field.text.trim()}>
          <Input ref={(node) => { if (node) inputs.current[i] = node; }} className="max-w-sm"
            type={field.echo ? "text" : "password"} autoComplete="off" autoFocus={i === 0} />
        </Field>
      ))}
      <Actions onCancel={cancel}>
        <Button type="submit">Send</Button>
      </Actions>
    </form>
  );
}
