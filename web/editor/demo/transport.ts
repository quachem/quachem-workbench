// The demo's Transport: same-origin requests with the browser session's cookie and session key.
// The key is read by the interface's http.ts, which is the only code that reads it (Plan 4a,
// "The session key is read in one place"); the Vite development server forwards /api, /auth and
// /static to the running service (vite.config.ts).
import { readSessionKey, SESSION_KEY_HEADER } from "../../app/src/api/http";
import type { Transport } from "../src/api/client";

export const signedIn = (): boolean => readSessionKey() !== null;

export const demoTransport: Transport = (path, init) => {
  const headers = new Headers(init.headers);
  const key = readSessionKey();
  if (key !== null) headers.set(SESSION_KEY_HEADER, key);
  return fetch(path, { ...init, headers, credentials: "same-origin" });
};
