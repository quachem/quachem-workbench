// The editor's client for the workbench service's editor routes (src/qchem_workbench/api/
// editor.py). The browser keeps no command language of its own: every typed line, hotkey and
// committed mouse edit goes to the service, which parses and applies it and answers with the
// new state. Previews while dragging stay in the browser (ui/preview.ts).
//
// The host supplies the Transport, so this package never handles the browser session's
// credentials: the interface (Plan 4) passes its own authenticated fetch, and the demo builds
// one from the interface's http.ts.
import type {
  CommandOut,
  CompleteOut,
  EditorSessionIn,
  EditorStateOut,
  ExportOut,
  InputOut,
  ReplayOut,
  Source,
  StructureIn,
  StructureOut,
  VocabularyOut,
} from "./types";

/** A structure from the service's state as a record to open again, without the fields the
 * service computes. */
export function structureRecord(s: StructureOut): StructureIn {
  const {
    content_hash: _hash, electrons: _electrons, v1_issues: _issues,
    chemistry_problems: _problems, chemistry_checked: _checked, ...record
  } = s;
  return record;
}

/** Sends one request to the service. path starts with /api/v1/. */
export type Transport = (path: string, init: RequestInit) => Promise<Response>;

export class EditorApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

/** One request's round trip, which the demo exposes for measuring latency in the browser. */
export interface Timing {
  readonly route: string;
  readonly ms: number;
  /** For a whole command line (/commands): the kind the service answered, such as "edit". */
  readonly kind?: string | null;
}

const BASE = "/api/v1/editor";

export class EditorClient {
  /** The round trips of committed commands and command-line input, newest last. */
  readonly timings: Timing[] = [];
  private queue: Promise<unknown> = Promise.resolve();

  constructor(private readonly transport: Transport) {}

  /**
   * Sends requests one at a time in the order they are made, so a hotkey pressed while a typed
   * command is on its way reaches the service after it.
   */
  private send<T>(method: string, path: string, body?: unknown): Promise<T> {
    const run = async (): Promise<T> => {
      const started = performance.now();
      const response = await this.transport(BASE + path, {
        method,
        headers: body === undefined ? {} : { "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      const text = await response.text();
      const data = text === "" ? undefined : JSON.parse(text);
      if (!response.ok) {
        const detail = (data as { detail?: unknown } | undefined)?.detail;
        throw new EditorApiError(response.status, typeof detail === "string" ? detail : `the service answered with HTTP ${response.status}`);
      }
      const route = path.replace(/^\/sessions\/[0-9a-f]{32}/, "");
      const ms = performance.now() - started;
      if (route === "/commands") this.timings.push({ route, ms, kind: (data as { kind?: string | null }).kind });
      else if (route === "/input") this.timings.push({ route, ms });
      return data as T;
    };
    const result = this.queue.then(run, run);
    this.queue = result.catch(() => undefined);
    return result;
  }

  vocabulary(): Promise<VocabularyOut> {
    return this.send("GET", "/vocabulary");
  }

  open(body: EditorSessionIn): Promise<EditorStateOut> {
    return this.send("POST", "/sessions", body);
  }

  state(session: string): Promise<EditorStateOut> {
    return this.send("GET", `/sessions/${session}`);
  }

  close(session: string): Promise<void> {
    return this.send("DELETE", `/sessions/${session}`);
  }

  /** Runs one whole command line, as a hotkey or the mouse sends it. */
  command(session: string, line: string, source: Source): Promise<CommandOut> {
    return this.send("POST", `/sessions/${session}/commands`, { line, source });
  }

  /** One line entered on the command line: a new command or the answer to the prompt. */
  input(session: string, text: string, source: Source = "typed"): Promise<InputOut> {
    return this.send("POST", `/sessions/${session}/input`, { text, source });
  }

  cancel(session: string): Promise<InputOut> {
    return this.send("POST", `/sessions/${session}/cancel`);
  }

  complete(session: string, text: string): Promise<CompleteOut> {
    return this.send("POST", `/sessions/${session}/complete`, { text });
  }

  replay(session: string, log: string): Promise<ReplayOut> {
    return this.send("POST", `/sessions/${session}/replay`, { log });
  }

  exportSession(session: string): Promise<ExportOut> {
    return this.send("GET", `/sessions/${session}/export`);
  }
}
