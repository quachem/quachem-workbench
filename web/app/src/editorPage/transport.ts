// The 3D editor's Transport: same-origin requests with the browser session's cookie and session
// key. The key is read by the interface's http.ts, which is the only code that reads it (Plan 4a,
// "The session key is read in one place"). The editor page (editor.html) and the editor's
// development demo (web/editor/demo) both send their requests with it; the demo's Vite server
// forwards /api, /auth and /static to the running service.
import type { Transport } from "@qcw/editor";
import { readSessionKey, SESSION_KEY_HEADER } from "../api/http";

export const signedIn = (): boolean => readSessionKey() !== null;

export const editorTransport: Transport = (path, init) => {
  const headers = new Headers(init.headers);
  const key = readSessionKey();
  if (key !== null) headers.set(SESSION_KEY_HEADER, key);
  return fetch(path, { ...init, headers, credentials: "same-origin" });
};
