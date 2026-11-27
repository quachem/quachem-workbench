# Plan 4a: Interface foundation implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A browser interface that the project lead can show scientists after Task 5: projects, molecule input, job submission with scheduling, the job list with live status, and a result view with the energy, the structure, the IR spectrum, the thermochemistry and the methods paragraph, followed by the targets and queues, approvals and settings. It is built against the published API contract and runs against a mock of that contract whose results come from the workbench's stub engine.

**Architecture:** `web/` is the npm workspace that the interface (`web/app`) shares with the 3D editor (`web/editor`, Plan 5), with one lockfile and one licence check. The interface is a Vite, React and TypeScript single-page application whose types are generated from `docs/api/openapi.json`. Every screen reaches the workbench through one `WorkbenchApi` interface with two adapters: `MockWorkbench`, an in-memory simulation of the contract that returns stub-engine results, and `HttpWorkbench`, which talks to the service with the browser session's cookie and session key. A contract test validates every mock answer against the contract, so the interface moves to the real service, and its `stub` target, as soon as Plan 2b's handlers exist. TanStack Query caches server state, and the event stream keeps it current.

**Tech Stack:** Node 24 or later (verified with Node 26.12.1 and npm 11.20.0), React 19.3.1, TypeScript 5.9.3, Vite 8.3.8, TanStack Query 5.108.4 and Router 1.170.46, openapi-fetch 0.17.0, openapi-typescript 7.13.0, Vitest 5.1.1 with jsdom and Testing Library, Ajv 8.20.0, Playwright 1.65.1.

**Roadmap position:** the first half of roadmap plan 4. Plan 4a needs only the API contract that Plan 2b commits (`docs/api/openapi.json`, 32 operations, branch `plan-2b` as of 2026-11-24 or later) and the stub engine on main (2026-11-24), so it runs while Plan 2b is implemented. Plan 4b ([2026-11-24-plan-4b-interface-services.md](2026-11-24-plan-4b-interface-services.md)) follows after Plan 2b merges.

**Demonstration milestones:** after Task 3, `npm run dev` in `web/app` serves a navigable app with the live job list and job details. After Task 5 it holds the whole demonstration path: create a project, enter a molecule, submit it to the stub target, watch it finish, and read its energy, structure, IR spectrum, thermochemistry and methods paragraph, each stub result labelled as stand-in data.

**Verification of this plan:** every file and command below was run on 2026-11-25 in a scratch copy of this layout, task by task in order, on Windows 11 with Node 26.12.1, against the contract on branch `plan-2b` as of 2026-11-24 and the stub engine as of 2026-11-24. Each task's tests failed before and passed after its code, and the final state passed the typecheck, the unit, contract and invariant tests, the Playwright path, the build, the bundle check and the shared licence check.

## Global Constraints

- The interface is built with Vite, React and TypeScript and shipped as a static bundle inside the Python package (spec section 4, "Server and interface").
- `docs/api/openapi.json` is the API contract. TypeScript types are generated from it into `web/app/src/api/schema.d.ts`, which is never edited by hand; `schema.test.ts` fails when the two differ, and `contract.test.ts` validates the mock's answers, results and events against it.
- A browser session sends the HttpOnly `qcw_session` cookie and the `X-QCW-Session-Key` header on every request. The key comes from `sessionStorage` under `qcwSessionKey`, where the service's sign-in page stores it after `qcw open` opens the private sign-in file that redeems the one-time code; only `web/app/src/api/http.ts` reads it, and it never goes into a URL or any other storage.
- The service's Content-Security-Policy is `default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'`: no inline scripts or styles in `index.html`, and no code creates `<style>` elements (`scripts/check-bundle.mjs`).
- Every result from the stub engine (`stub-engine` in its engine versions, as `core/result.py`'s `is_stub` reads it) shows the banner "Stand-in data: no calculation was run" and no citations, in every view and export.
- Independent identity: the working name `qchem-workbench` (spec section 1), its own mark and colours, and no imitation of a commercial product's look. Commercial packages are mentioned only for file-format interoperability.
- Where the command line prints a chemistry marking, the interface prints the same words: "Provisional defaults (pending expert review): ...", "NOT A MINIMUM: imaginary frequencies present" and "All results are gas-phase values." Thermochemistry is shown only for a minimum.
- Every display default that touches chemistry (the frequency scale factor and the line width) is marked provisional and records its source (CLAUDE.md).
- The connection-state display always shows each compute target's state with colour, icon, text label and a tooltip that says what happens next; a dropped connection never marks a job as failed, and a job whose state is not confirmed shows when it was last confirmed (spec sections 3 and 7).
- Every screen works from the keyboard, and text reaches WCAG 2.2 contrast of 4.5:1 and control borders 3:1 in both themes (`tokens.test.ts`).
- The interface and the 3D editor share `web/`, `web/package-lock.json` and the licence check of `web/scripts/licences.ts` (Plan 5a); no shipped npm package carries GPL, LGPL or AGPL code.
- Testing is kept light (the project lead, 2026-11-25): simple unit tests with literal values, the invariants, the contract test, and one Playwright path. Layout and wording are checked by eye (CLAUDE.md).
- Interface text follows the voice rules in `~/.claude/CLAUDE.md`. Commits carry the project lead's identity only, with no co-author trailer and no generated-by footer.

## Decisions this plan makes

| Decision | Reason | Task |
|---|---|---|
| The interface uses Plan 5a's workspace files and licence check word for word (`web/scripts/licences.ts`, `check-licences.ts`, `web/licence-exceptions.json`) and adds only a manifest writer. isbot 5.2.4 (Unlicense, through TanStack Router) is a reviewed exception, because the shared policy does not list the Unlicense. | The project lead asked for one web root and one licence checker; whichever plan runs first creates the files. | 1 |
| The interface pins TypeScript 5.9.3 while the editor uses TypeScript 7; npm installs both in the workspace (checked). | openapi-typescript 7.13.0 declares a peer dependency on TypeScript 5. | 1 |
| The mock is an in-memory simulation of the contract (holds, approvals, run windows, dependencies, late starts, unreachable targets, a dropped link), and its results are written by the stub engine's own `stub_result`. | Screens and flows work before Plan 2b's handlers exist, and the demo data carries the same stand-in labels as the service's `stub` target. | 2 |
| The mock has two targets: `stub` for finished demonstration jobs and `local` for the jobs that show the scheduler's states. The new-job form preselects `stub` whenever the service has it, and labels it "stub (stand-in values, no calculation)". | A demonstration shows results within seconds without Docker, and the label keeps the choice visible. Controller to check: whether the service will name its stub target `stub`. | 2, 4 |
| The live event stream is read with `fetch` and parsed in `sse.ts`, reconnecting with `Last-Event-ID`. | A browser session needs the `X-QCW-Session-Key` header, which `EventSource` cannot send. | 2 |
| Pages are addressed in the URL's `#fragment`, and Vite builds with relative asset paths. | The service serves one `index.html` at any path prefix, such as a later Open OnDemand path, with no fallback route. | 3 |
| The layout follows desktop scientific software: a header with the connection state, a section list on the left, dense tables and panels, and keyboard shortcuts (`g` then a letter, `n`, `/`, `?`, arrow keys in tables). | Researchers know this arrangement, and it keeps many jobs visible at once. | 3 |
| The structure view is a light ball-and-stick SVG in `web/app/src/structure/StructureSlot.tsx`, which the researcher turns by dragging or with the arrow keys. It is the editor's slot: Plan 5's viewer replaces its body, and no other file changes. | The project lead asked for a clean slot for the editor, and the demonstration needs a structure before the editor exists. | 5 |
| The IR spectrum is drawn as SVG by the interface's own code; the scale factor defaults to 1 (unscaled) and the line width to a 10 cm⁻¹ Lorentzian, both provisional. | The plot needs sticks, a curve, measured peaks and a trace on a reversed axis, and the workbench's fitted factors come from validation tier C. | 5 |
| Isomer energies are compared only within one method and basis set, between structures of the same formula, and Gibbs energies only between minima at the same conditions. Conversions use CODATA 2022 (1 hartree = 2625.499639479 kJ/mol). | Energies outside those conditions are not comparable. | 4 |
| Changing how the service starts needs a route that the contract lacks, so Plan 4b adds the route and the control; Task 8 shows the current mode and the sleep state. Remote-target settings also need routes and come in Plan 4b. | The interface calls only operations the contract declares. | 8 |

## Coordination with other plans

- **Plan 2b (service and API):** this plan reads only `docs/api/openapi.json`. When the contract changes, run `npm run gen:api`, then `npm test`; the contract test fails until the mock follows. The service's demonstration target must report itself in `GET /api/v1/targets` (the mock calls it `stub`).
- **Plan 5 (3D editor):** the editor lives in `web/editor` in the same workspace. The interface shows every structure through `StructureSlot`, which Plan 5 fills with its viewer; with the editor's command language running on the service, the browser renders, picks and previews, and the slot is where it does so.

## File structure

```
web/
  package.json  package-lock.json  licence-exceptions.json        shared with Plan 5
  scripts/licences.ts  check-licences.ts                          Plan 5a's licence check
  scripts/write-licence-manifest.ts                               the bundle's third-party manifest
  app/
    package.json  tsconfig.json  vite.config.ts  index.html  playwright.config.ts
    scripts/make_mock_results.py    stub-engine results for the mock
    scripts/write-tokens-css.mjs    tokens.ts -> src/styles/tokens.css
    scripts/check-bundle.mjs        no inline scripts or styles, no mock in the shipped bundle
    e2e/demo-path.spec.ts           the one Playwright path
    src/
      main.tsx
      api/        schema.d.ts (generated), types.ts, port.ts, http.ts, sse.ts, mock/{seed.ts, mockApi.ts, results.json}
      app/        api-context.tsx, select-api.ts, Layout.tsx, DemoControls.tsx, router.tsx
      live/       connection.ts, LiveProvider.tsx
      format/     labels.ts, time.ts
      chem/       stub.ts, units.ts, isomers.ts, spectrum.ts, export.ts
      schedule/   windows.ts
      submit/     jobInput.ts, draft.ts
      structure/  geometry.ts, StructureSlot.tsx    the editor's slot
      results/    ResultPanels.tsx, SpectrumView.tsx
      screens/    JobsScreen, JobScreen, ProjectsScreen, ProjectScreen, SubmitScreen, SetScreen, TargetsScreen, ApprovalsScreen, SettingsScreen
      ui/         tokens.ts, Icon.tsx, ConnectionBar.tsx, Badges.tsx, RowTable.tsx, shortcuts.ts, useNow.ts, download.ts
      styles/     app.css, tokens.css (generated)
      invariants/invariants.test.tsx
      test/setup.ts
```

---
### Task 1: The shared web workspace, the generated API types and the licence check

Add the interface package `web/app` (Vite, React and TypeScript) to the web workspace that it shares with the 3D editor, generate its TypeScript types from `docs/api/openapi.json`, and run the shared licence check over every npm package.

**Files:**
- Create, unless Plan 5a has: `web/package.json`, `web/licence-exceptions.json`, `web/scripts/licences.ts`, `web/scripts/check-licences.ts`
- Create: `web/scripts/write-licence-manifest.ts`, `web/app/package.json`, `web/app/tsconfig.json`, `web/app/vite.config.ts`, `web/app/src/test/setup.ts`, `web/app/src/api/types.ts`, `web/app/src/api/schema.d.ts` (generated)
- Modify: `web/package-lock.json` (npm), `.gitignore`, `docs/decisions.md`

**Interfaces:**
- Consumes: `docs/api/openapi.json` from Plan 2b (32 operations; branch `plan-2b` as of 2026-11-24 or later); `checkLockfile`, `Lockfile` from `web/scripts/licences.ts` (Plan 5a).
- Produces: `web/app/src/api/schema.d.ts` (`paths`, `components`) and the names in `web/app/src/api/types.ts` (`JobOut`, `JobState`, `HoldOut`, `HoldCode`, `Task`, `ProjectOut`, `SubmissionIn`, `SubmissionOut`, `SetOut`, `ResultOut`, `ResultSummary`, `Result`, `Molecule`, `TargetOut`, `TargetConfig`, `TargetPatch`, `Settings`, `SettingsPatch`, `ApprovalLimits`, `NotificationSettings`, `ServiceOut`, `HealthOut`, `RebuildOut`, `MoveIn`, `Thermochemistry`, `Citation`, `REQUIRED_SCHEMAS`).
- Produces: `npm run check-licences` and `npm run build` in `web/`; `npm run gen:api`, `npm run typecheck`, `npm test`, `npm run dev`, `npm run e2e` in `web/app`.

- [ ] **Step 1: Read each new direct dependency's licence from its repository.** Open each licence file linked in the table that Step 7 adds to `docs/decisions.md` and confirm the licence. If any differs, stop and report it before adding the package.

- [ ] **Step 2: Set up the shared workspace.** The interface and the 3D editor share one workspace, one lockfile and one licence check. If Plan 5a's Task 1 has run, `web/package.json`, `web/licence-exceptions.json`, `web/scripts/licences.ts` and `web/scripts/check-licences.ts` exist: keep them, add `"app"` to `workspaces`, add the `build` script below, and add the isbot entry below to `web/licence-exceptions.json`. Otherwise create the four files as follows; the two scripts are Plan 5a's, word for word, so that both plans keep one check.

Create `web/package.json`: Plan 5a adds `"editor"` to `workspaces`.

```json
{
  "name": "qcw-web",
  "private": true,
  "type": "module",
  "license": "Apache-2.0",
  "workspaces": ["app"],
  "scripts": {
    "check-licences": "node scripts/check-licences.ts",
    "build": "npm run check-licences && node scripts/write-licence-manifest.ts && npm run build --workspace @qcw/app"
  }
}
```

Create `web/licence-exceptions.json`:

```json
{
  "isbot@5.2.4": "Unlicense, a public-domain dedication (https://github.com/omrilotan/isbot/blob/main/LICENSE, read 2026-11-24); TanStack Router uses it to recognise crawlers"
}
```

Create `web/scripts/licences.ts`:

```ts
// The licence policy for npm packages, applied to every package in web/package-lock.json,
// including transitive ones. npm records each package's declared licence in the lockfile.
// Shipped packages (those not marked "dev") must have a permissive licence; development tools
// may also be MPL-2.0, which places no obligation on unmodified use. GPL, AGPL, LGPL and any
// licence not listed fail, unless licence-exceptions.json records a reviewed exception.

export const SHIPPED_ALLOWED: ReadonlySet<string> = new Set([
  "MIT", "ISC", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "0BSD", "CC0-1.0", "Zlib", "BlueOak-1.0.0",
]);
export const DEV_ALLOWED: ReadonlySet<string> = new Set([...SHIPPED_ALLOWED, "MPL-2.0", "CC-BY-4.0", "Python-2.0"]);

export interface LockPackage {
  readonly version?: string;
  readonly license?: string;
  readonly dev?: boolean;
  readonly link?: boolean;
}

export interface Lockfile {
  readonly lockfileVersion: number;
  readonly packages: Readonly<Record<string, LockPackage>>;
}

export interface Finding {
  readonly name: string;
  readonly version: string;
  readonly licence: string;
  readonly shipped: boolean;
  readonly ok: boolean;
  readonly reason?: string;
}

/** True when an SPDX expression is satisfied by the allowed identifiers. */
export function satisfies(expression: string, allowed: ReadonlySet<string>): boolean {
  const text = expression.trim().replace(/^\((.*)\)$/, "$1");
  if (/\bWITH\b/.test(text)) return false;
  return text
    .split(/\s+OR\s+/)
    .some((branch) => branch.replace(/[()]/g, "").split(/\s+AND\s+/).every((id) => allowed.has(id.trim())));
}

export function checkLockfile(lock: Lockfile, exceptions: Readonly<Record<string, string>> = {}): Finding[] {
  if (lock.lockfileVersion < 2) throw new Error("the lockfile must be version 2 or later, which records licences");
  const findings: Finding[] = [];
  for (const [path, entry] of Object.entries(lock.packages)) {
    // The root and the workspace folders are this project, and links point at them.
    if (!path.includes("node_modules/") || entry.link) continue;
    const name = path.slice(path.lastIndexOf("node_modules/") + "node_modules/".length);
    const version = entry.version ?? "?";
    const licence = entry.license ?? "UNKNOWN";
    const shipped = entry.dev !== true;
    const exception = exceptions[`${name}@${version}`];
    const ok = exception !== undefined || satisfies(licence, shipped ? SHIPPED_ALLOWED : DEV_ALLOWED);
    findings.push({ name, version, licence, shipped, ok, reason: exception });
  }
  return findings.sort((a, b) => a.name.localeCompare(b.name));
}
```

Create `web/scripts/check-licences.ts`:

```ts
// Checks every npm package in web/package-lock.json against the licence policy in licences.ts.
// Run from web/: `npm run check-licences` (Node 23.6 or later runs TypeScript directly).
import { readFileSync } from "node:fs";
import { checkLockfile, type Lockfile } from "./licences.ts";

const web = new URL("../", import.meta.url);
const lock = JSON.parse(readFileSync(new URL("package-lock.json", web), "utf-8")) as Lockfile;
const exceptions = JSON.parse(readFileSync(new URL("licence-exceptions.json", web), "utf-8")) as Record<string, string>;
const findings = checkLockfile(lock, exceptions);
const failures = findings.filter((f) => !f.ok);
const shipped = findings.filter((f) => f.shipped);
console.log(`${findings.length} packages checked; ${shipped.length} shipped, ${findings.length - shipped.length} development only.`);
for (const f of shipped) console.log(`  shipped: ${f.name}@${f.version} ${f.licence}`);
for (const f of findings.filter((x) => x.reason)) console.log(`  exception: ${f.name}@${f.version} ${f.licence}: ${f.reason}`);
if (failures.length > 0) {
  console.error("Licences outside the policy:");
  for (const f of failures) console.error(`  ${f.name}@${f.version}: ${f.licence} (${f.shipped ? "shipped" : "development only"})`);
  process.exit(1);
}
console.log("Every licence is within the policy.");
```

Create `web/scripts/write-licence-manifest.ts`:

```ts
// Writes the manifest of every shipped npm package with its licence to
// app/public/third-party-licences.json, which the interface's build copies into the bundle
// (spec section 8). Run from web/ after the licence check: `node scripts/write-licence-manifest.ts`.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { checkLockfile, type Lockfile } from "./licences.ts";

const web = new URL("../", import.meta.url);
const lock = JSON.parse(readFileSync(new URL("package-lock.json", web), "utf-8")) as Lockfile;
const exceptions = JSON.parse(readFileSync(new URL("licence-exceptions.json", web), "utf-8")) as Record<string, string>;
const shipped = checkLockfile(lock, exceptions).filter((f) => f.shipped)
  .map(({ name, version, licence, reason }) => ({ name, version, licence, ...(reason ? { note: reason } : {}) }));
mkdirSync(new URL("app/public/", web), { recursive: true });
writeFileSync(new URL("app/public/third-party-licences.json", web), JSON.stringify({ packages: shipped }, null, 2) + "\n");
console.log(`wrote ${shipped.length} shipped packages to app/public/third-party-licences.json`);
```

Append these lines to `.gitignore` (skip any already there):

```
node_modules/
web/app/dist/
web/app/test-results/
web/app/playwright-report/
web/app/public/third-party-licences.json
```

- [ ] **Step 3: Write the interface package and its configuration.** The versions are exact, so every installation resolves the same tree.

Create `web/app/package.json`:

```json
{
  "name": "@qcw/app",
  "private": true,
  "version": "0.1.0-dev.0",
  "type": "module",
  "scripts": {
    "gen:api": "openapi-typescript ../../docs/api/openapi.json -o src/api/schema.d.ts",
    "dev": "vite",
    "build": "tsc -p . && vite build",
    "typecheck": "tsc -p .",
    "test": "vitest run",
    "e2e": "playwright test"
  },
  "dependencies": {
    "@tanstack/react-query": "5.108.4",
    "@tanstack/react-router": "1.170.46",
    "openapi-fetch": "0.17.0",
    "react": "19.3.1",
    "react-dom": "19.3.1"
  },
  "devDependencies": {
    "@playwright/test": "1.65.1",
    "@testing-library/dom": "10.4.2",
    "@testing-library/react": "16.3.3",
    "@testing-library/user-event": "14.6.13",
    "@types/node": "26.6.7",
    "@types/react": "19.3.1",
    "@types/react-dom": "19.3.0",
    "@vitejs/plugin-react": "6.3.0",
    "ajv": "8.20.0",
    "ajv-formats": "3.0.1",
    "jsdom": "31.0.1",
    "openapi-typescript": "7.13.0",
    "typescript": "5.9.3",
    "vite": "8.3.8",
    "vitest": "5.1.1"
  }
}
```

Create `web/app/tsconfig.json`:

```json
{
  "compilerOptions": {
    "target": "ES2023",
    "lib": ["ES2023", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "moduleResolution": "Bundler",
    "jsx": "react-jsx",
    "strict": true,
    "noUncheckedIndexedAccess": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "noFallthroughCasesInSwitch": true,
    "isolatedModules": true,
    "resolveJsonModule": true,
    "skipLibCheck": true,
    "noEmit": true,
    "types": ["vite/client", "node"]
  },
  "include": ["src", "e2e", "vite.config.ts", "playwright.config.ts"]
}
```

Create `web/app/vite.config.ts`:

```ts
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The service serves the built bundle (Plan 4b). During development, `npm run dev` serves the
// interface against the mock API. With VITE_QCW_API=real it talks to the running service at
// QCW_SERVICE_URL through this server's proxy; the browser tab then needs a session key for
// this server's own origin, which Plan 4b's dev sign-in script provides.
const service = process.env.QCW_SERVICE_URL ?? "http://127.0.0.1:8765";

export default defineConfig({
  base: "./",
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": {
        target: service,
        changeOrigin: true,
        configure: (proxy) => {
          // The service refuses a change whose Origin is not its own address.
          proxy.on("proxyReq", (req) => req.setHeader("origin", service));
        },
      },
      "/auth": { target: service, changeOrigin: true },
      "/static": { target: service, changeOrigin: true },
    },
  },
  build: { outDir: "dist", sourcemap: true },
  test: {
    environment: "jsdom",
    setupFiles: ["src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    restoreMocks: true,
  },
});
```

Create `web/app/src/test/setup.ts`:

```ts
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(() => cleanup());
```

Run (in `web`): `npm install`
Expected: npm installs the workspace and updates `web/package-lock.json`.

- [ ] **Step 4: Generate the API types from the contract.** `schema.d.ts` is generated and never edited by hand; Task 2 adds a test that fails when it falls behind `docs/api/openapi.json`.

Run (in `web/app`): `npm run gen:api`
Expected: `openapi-typescript` writes `src/api/schema.d.ts`.

Create `web/app/src/api/types.ts`:

```ts
// Names for the schemas of docs/api/openapi.json. schema.d.ts is generated from that file
// (npm run gen:api) and never edited by hand.
import type { components } from "./schema";

type Schemas = components["schemas"];

export type JobOut = Schemas["JobOut"];
export type JobState = Schemas["JobState"];
export type HoldOut = Schemas["HoldOut"];
export type HoldCode = HoldOut["code"];
export type Task = Schemas["Task"];
export type Thermochemistry = Schemas["Thermochemistry"];
export type Citation = Schemas["Citation"];
export type ProjectOut = Schemas["ProjectOut"];
export type ProjectIn = Schemas["ProjectIn"];
export type RegisterIn = Schemas["RegisterIn"];
export type SubmissionIn = Schemas["SubmissionIn"];
export type SubmissionOut = Schemas["SubmissionOut"];
export type SetOut = Schemas["SetOut"];
export type ResultOut = Schemas["ResultOut"];
export type ResultSummary = Schemas["ResultSummary"];
export type Result = Schemas["Result"];
export type Molecule = Schemas["Molecule"];
export type Provenance = Schemas["Provenance"];
export type ResolvedSetting = Schemas["ResolvedSetting"];
export type MoveIn = Schemas["MoveIn"];
export type TargetOut = Schemas["TargetOut"];
export type TargetConfig = Schemas["TargetConfig"];
export type TargetPatch = Schemas["TargetPatch"];
export type Settings = Schemas["Settings"];
export type SettingsPatch = Schemas["SettingsPatch"];
export type ApprovalLimits = Schemas["ApprovalLimits"];
export type NotificationSettings = Schemas["NotificationSettings"];
export type ServiceOut = Schemas["ServiceOut"];
export type HealthOut = Schemas["HealthOut"];
export type RebuildOut = Schemas["RebuildOut"];

/** The schemas the interface relies on; contract.test.ts checks that the document has each. */
export const REQUIRED_SCHEMAS = [
  "JobOut", "JobState", "HoldOut", "Task", "Thermochemistry", "Citation", "PasswordIn", "ProjectOut", "ProjectIn", "RegisterIn", "SubmissionIn",
  "SubmissionOut", "SetOut", "ResultOut", "ResultSummary", "Result", "Molecule", "Provenance",
  "ResolvedSetting", "MoveIn", "TargetOut", "TargetConfig", "TargetPatch", "Settings",
  "SettingsPatch", "ApprovalLimits", "NotificationSettings", "ServiceOut", "HealthOut",
  "RebuildOut",
] as const;
```

Run (in `web/app`): `npm run typecheck`
Expected: No output, exit code 0.

- [ ] **Step 5: Run the shared licence check and write the manifest.**

Run (in `web`): `npm run check-licences`
Expected: The shipped packages are listed, isbot appears as a reviewed exception, and the last line is `Every licence is within the policy.`

Run (in `web`): `node scripts/write-licence-manifest.ts`
Expected: `wrote 19 shipped packages to app/public/third-party-licences.json` (the count may differ by a package if npm resolves a newer patch release).

- [ ] **Step 6: The isbot exception names one exact version.** If npm resolved another isbot version, read its licence again at the link in Step 7 and change the key in `web/licence-exceptions.json` to that version.

- [ ] **Step 7: Record the dependencies in `docs/decisions.md`.** Append this section:

```markdown
## Interface dependencies (Plan 4a)

Decided 2026-11-24 by Claude for the project lead. Each licence below was read from the project's own repository on 2026-11-24. The interface shares the web workspace and its licence check (`web/scripts/licences.ts`, `npm run check-licences`) with the 3D editor (Plan 5a).

| Package (version) | Shipped | Licence | Source | Notes |
|---|---|---|---|---|
| react, react-dom (19.3.1) | yes | MIT | [LICENSE](https://github.com/facebook/react/blob/main/LICENSE) | Already recorded. |
| @tanstack/react-query (5.108.4), @tanstack/react-router (1.170.46) | yes | MIT | [Query](https://github.com/TanStack/query/blob/main/LICENSE), [Router](https://github.com/TanStack/router/blob/main/LICENSE) | Already recorded. The router brings isbot 5.2.4, released under the Unlicense ([LICENSE](https://github.com/omrilotan/isbot/blob/main/LICENSE)), a public-domain dedication; `web/licence-exceptions.json` records it, because the shared policy does not list the Unlicense. |
| openapi-fetch (0.17.0) | yes | MIT | [LICENSE](https://github.com/openapi-ts/openapi-typescript/blob/main/packages/openapi-fetch/LICENSE) | Typed requests from the generated API types. |
| openapi-typescript (7.13.0) | no | MIT | [LICENSE](https://github.com/openapi-ts/openapi-typescript/blob/main/packages/openapi-typescript/LICENSE) | Generates `web/app/src/api/schema.d.ts` from `docs/api/openapi.json`. Its peer dependency is TypeScript 5, so the interface pins TypeScript 5.9.3; npm installs the editor's TypeScript 7 beside it in the workspace (checked). |
| typescript (5.9.3) | no | Apache-2.0 | [LICENSE.txt](https://github.com/microsoft/TypeScript/blob/main/LICENSE.txt) | |
| vite (8.3.8), @vitejs/plugin-react (6.3.0), vitest (5.1.1), @playwright/test (1.65.1) | no | MIT, MIT, MIT, Apache-2.0 | Recorded with Plan 5a | |
| jsdom (31.0.1) | no | MIT | [LICENSE.txt](https://github.com/jsdom/jsdom/blob/main/LICENSE.txt) | Its licence file also carries the W3C and Unicode licences for material derived from those standards. |
| @testing-library/react (16.3.3), @testing-library/dom (10.4.2), @testing-library/user-event (14.6.13) | no | MIT | [react](https://github.com/testing-library/react-testing-library/blob/main/LICENSE), [dom](https://github.com/testing-library/dom-testing-library/blob/main/LICENSE), [user-event](https://github.com/testing-library/user-event/blob/main/LICENSE) | |
| ajv (8.20.0), ajv-formats (3.0.1) | no | MIT | [ajv](https://github.com/ajv-validator/ajv/blob/master/LICENSE), [ajv-formats](https://github.com/ajv-validator/ajv-formats/blob/master/LICENSE) | Validate the mock API's answers against the contract. |
| @types/react, @types/react-dom, @types/node | no | MIT | [DefinitelyTyped LICENSE](https://github.com/DefinitelyTyped/DefinitelyTyped/blob/master/LICENSE) | |

`node scripts/write-licence-manifest.ts` in `web/` writes the shipped packages and their licences to `web/app/public/third-party-licences.json`, which the bundle carries (spec section 8).
```

- [ ] **Commit**

```bash
git add .gitignore web/package.json web/package-lock.json web/licence-exceptions.json web/scripts web/app/package.json web/app/tsconfig.json web/app/vite.config.ts web/app/src/test/setup.ts web/app/src/api/types.ts web/app/src/api/schema.d.ts docs/decisions.md
git commit -m "Add the interface package to the web workspace, with types generated from the API contract and the shared licence check"
```

---

### Task 2: The API client: one interface, a mock of the contract with stub-engine results, the service adapter and the contract test

Give every screen one `WorkbenchApi` interface with two adapters: a mock that simulates the service and returns results written by the stub engine, and an adapter for the service that sends the session key with every request and reads the event stream with `fetch`. A contract test validates every mock answer against `docs/api/openapi.json`, so the interface switches to the real service when Plan 2b's handlers exist.

**Files:**
- Create: `web/app/src/api/port.ts`, `web/app/src/api/sse.ts`, `web/app/src/api/http.ts`, `web/app/src/api/mock/seed.ts`, `web/app/src/api/mock/mockApi.ts`, `web/app/src/api/mock/results.json` (generated), `web/app/scripts/make_mock_results.py`, `web/app/src/schedule/windows.ts`
- Test: `web/app/src/api/contract.test.ts`, `schema.test.ts`, `mock/mockApi.test.ts`, `http.test.ts`, `sse.test.ts` (in `web/app/src/api/`), `web/app/src/schedule/windows.test.ts`

**Interfaces:**
- Consumes: the types of Task 1; `stub_result`, `STUB_IMAGE` and `_DIGEST` from `src/qchem_workbench/executors/stub.py` (main as of 2026-11-24).
- Produces: `WorkbenchApi` with `kind`, `health()`, `service()`, `projects()`, `createProject(body)`, `registerProject(body)`, `project(project)`, `submit(body)`, `jobs(query?)`, `job(jobId)`, `result(jobId)`, `cancel(jobId)`, `setPriority(jobId, priority)`, `move(jobId, body)`, `reschedule(jobId, notBefore)`, `rerun(jobId, target?)`, `sets(project)`, `set(setId)`, `cancelSet(setId)`, `rescheduleSet(setId, notBefore)`, `targets()`, `patchTarget(name, body)`, `settings()`, `patchSettings(body)`, `setApprovalLimits(body)`, `approvals()`, `approve(jobId)`, `reject(jobId)`, `rebuildIndex()`, `setEmailPassword(password)`, `subscribe(listener) -> stop`; `LiveEvent`, `LinkState`, `ApiError(status, detail)`, `ServiceUnreachable`, `JobQuery`, `OPERATIONS`, `NOT_USED`, `Operation`.
- Produces: `MockWorkbench({clock?, seed?})` with the targets `local` and `stub` and the controls `tick()`, `submitFromCommandLine(actor, molecules, project?)`, `setTargetAvailable(name, available, reason?)`, `setLink(state)`; `readSubmittedInput(text)`.
- Produces: `HttpWorkbench({baseUrl?, fetch?, sessionKey?, retryMs?})`, `readSessionKey(storage?)`, `pageBaseUrl(href)`, `SESSION_KEY_STORAGE = "qcwSessionKey"`, `SESSION_KEY_HEADER = "X-QCW-Session-Key"`; `parseSse(buffer)`, `readSse(body, onMessage, signal)`; `parseWindow`, `windowProblem`, `windowOpen`, `nextOpening`, `WINDOW_FORM`.

- [ ] **Step 1: Write the failing tests for run windows.** The mock holds jobs outside a target's run windows as the service does, and the targets page checks window text while the researcher types, so the interface reads windows in the service's form (Plan 2a, `jobs/windows.py`).

Create `web/app/src/schedule/windows.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { nextOpening, parseWindow, windowOpen, windowProblem } from "./windows";

// Local wall-clock times: new Date(year, monthIndex, day, hours, minutes). 2026-11-23 is a Monday.
const monday = (h: number, m = 0) => new Date(2026, 10, 23, h, m);

describe("run windows", () => {
  it("a window within one day is open from its start until just before its end", () => {
    const w = [parseWindow("mon-fri 09:00-17:00")];
    expect(windowOpen(w, monday(9))).toBe(true);
    expect(windowOpen(w, monday(16, 59))).toBe(true);
    expect(windowOpen(w, monday(17))).toBe(false);
  });

  it("a window across midnight stays open until its end the next morning", () => {
    const w = [parseWindow("mon 20:00-07:00")];
    expect(windowOpen(w, monday(21))).toBe(true);
    expect(windowOpen(w, new Date(2026, 10, 24, 6, 59))).toBe(true);
    expect(windowOpen(w, new Date(2026, 10, 24, 7, 0))).toBe(false);
    expect(windowOpen(w, monday(6))).toBe(false);
  });

  it("no run windows means the target may always start jobs", () => {
    expect(windowOpen([], monday(3))).toBe(true);
  });

  it("the next opening of a closed window is its next start", () => {
    const w = [parseWindow("daily 20:00-07:00")];
    expect(nextOpening(w, monday(12))).toEqual(monday(20));
  });

  it("a range of days that wraps past Sunday covers the weekend", () => {
    expect([...parseWindow("fri-mon 10:00-12:00").days].sort()).toEqual([0, 4, 5, 6]);
  });

  it("window text that cannot be read names the expected form", () => {
    expect(windowProblem("weeknights")).toBe(
      "run window 'weeknights' is not of the form '<days> HH:MM-HH:MM', for example " +
      "'mon-fri 20:00-07:00', 'daily 22:00-06:00' or 'sat,sun 00:00-24:00'");
  });

  it("a window that opens and closes at the same time is rejected", () => {
    expect(windowProblem("daily 08:00-08:00")).toBe(
      "run window 'daily 08:00-08:00' opens and closes at the same time");
  });

  it("24:00 is accepted only as a closing time", () => {
    expect(windowProblem("sat,sun 00:00-24:00")).toBeNull();
    expect(windowProblem("sat 24:00-06:00")).toBe("24:00 is not a time of day");
  });
});
```

Run (in `web/app`): `npx vitest run src/schedule`
Expected: FAIL: `Failed to resolve import "./windows"`.

Create `web/app/src/schedule/windows.ts`:

```ts
// Run windows of a compute target, in the same form the service reads (Plan 2a,
// jobs/windows.py): "<days> HH:MM-HH:MM", where the listed days are the days a window opens.
// The service checks every window again; this copy gives the researcher feedback while typing
// and lets the mock API hold jobs the way the service does.

export const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;
export const WINDOW_FORM =
  "'<days> HH:MM-HH:MM', for example 'mon-fri 20:00-07:00', 'daily 22:00-06:00' or " +
  "'sat,sun 00:00-24:00'";
const PATTERN = /^\s*([a-z,-]+)\s+(\d{2}:\d{2})-(\d{2}:\d{2})\s*$/;

export interface RunWindow {
  text: string;
  days: ReadonlySet<number>; // Monday is 0
  start: number; // minutes after midnight, 0 to 1439
  end: number; // minutes after midnight, 1 to 1440
}

export class WindowError extends Error {}

function minutes(text: string, allow24: boolean): number {
  const hours = Number(text.slice(0, 2));
  const mins = Number(text.slice(3));
  if (mins > 59 || hours > 24 || (hours === 24 && (mins !== 0 || !allow24))) {
    throw new WindowError(`${text} is not a time of day`);
  }
  return hours * 60 + mins;
}

function days(text: string): Set<number> {
  if (text === "daily") {
    return new Set([0, 1, 2, 3, 4, 5, 6]);
  }
  const out = new Set<number>();
  for (const part of text.split(",")) {
    const [first, last] = part.split("-");
    const a = DAYS.indexOf(first as (typeof DAYS)[number]);
    const b = last === undefined ? a : DAYS.indexOf(last as (typeof DAYS)[number]);
    if (a < 0 || b < 0) {
      throw new WindowError(`'${part}' is not a day or a range of days such as mon-fri`);
    }
    if (a <= b) {
      for (let d = a; d <= b; d++) out.add(d);
    } else {
      for (let d = a; d < 7; d++) out.add(d);
      for (let d = 0; d <= b; d++) out.add(d);
    }
  }
  return out;
}

export function parseWindow(text: string): RunWindow {
  const match = PATTERN.exec(text.toLowerCase());
  if (!match) {
    throw new WindowError(`run window '${text}' is not of the form ${WINDOW_FORM}`);
  }
  const start = minutes(match[2]!, false);
  const end = minutes(match[3]!, true);
  if (start === end) {
    throw new WindowError(`run window '${text}' opens and closes at the same time`);
  }
  return { text: text.trim(), days: days(match[1]!), start, end };
}

/** The problem with a window's text, or null when the service will accept it. */
export function windowProblem(text: string): string | null {
  try {
    parseWindow(text);
    return null;
  } catch (error) {
    return (error as Error).message;
  }
}

function weekday(date: Date): number {
  return (date.getDay() + 6) % 7; // JavaScript's Sunday is 0; the service's Monday is 0
}

/** Whether a target with these windows may start a job at `moment`, in local time. */
export function windowOpen(windows: readonly RunWindow[], moment: Date): boolean {
  if (windows.length === 0) {
    return true;
  }
  const minute = moment.getHours() * 60 + moment.getMinutes();
  const day = weekday(moment);
  return windows.some((w) => {
    if (w.start < w.end) {
      return w.days.has(day) && w.start <= minute && minute < w.end;
    }
    return (w.days.has(day) && minute >= w.start) || (w.days.has((day + 6) % 7) && minute < w.end);
  });
}

/** The next time after `moment` at which a window opens; null when one is open or none is set. */
export function nextOpening(windows: readonly RunWindow[], moment: Date): Date | null {
  if (windows.length === 0 || windowOpen(windows, moment)) {
    return null;
  }
  let best: Date | null = null;
  for (let offset = 0; offset < 8; offset++) {
    const day = new Date(moment.getFullYear(), moment.getMonth(), moment.getDate() + offset);
    for (const w of windows) {
      if (!w.days.has(weekday(day))) continue;
      const opens = new Date(day.getFullYear(), day.getMonth(), day.getDate(),
        Math.floor(w.start / 60), w.start % 60);
      if (opens > moment && (best === null || opens < best)) best = opens;
    }
  }
  return best;
}
```

Run (in `web/app`): `npx vitest run src/schedule`
Expected: PASS. (`Tests  8 passed`)

- [ ] **Step 2: Write the port.** `OPERATIONS` maps each method to its route and success status in the contract; `NOT_USED` names, with a reason, each contract operation the interface does not call.

Create `web/app/src/api/port.ts`:

```ts
// The one interface every screen uses to reach the workbench. Two adapters implement it:
// http.ts talks to the service, and mock/mockApi.ts simulates it for development and tests.
import type {
  ApprovalLimits, HealthOut, JobOut, JobState, MoveIn, ProjectIn, ProjectOut, RebuildOut,
  RegisterIn, ResultOut, ServiceOut, SetOut, Settings, SettingsPatch, SubmissionIn,
  SubmissionOut, TargetOut, TargetPatch,
} from "./types";

export interface JobQuery {
  project?: string;
  state?: JobState[];
  set_id?: string;
  target?: string;
  limit?: number;
  offset?: number;
}

/** The browser's link to the service's event stream. */
export type LinkState = "open" | "retrying" | "signed-out";

export type LiveEvent =
  | { kind: "job"; id: string; job: JobOut }
  | { kind: "resync" }
  | { kind: "link"; state: LinkState };

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

/** A request that never reached the service, for example because the service is stopped. */
export class ServiceUnreachable extends Error {
  constructor(detail: string) {
    super(detail);
    this.name = "ServiceUnreachable";
  }
}

export interface WorkbenchApi {
  readonly kind: "mock" | "service";
  health(): Promise<HealthOut>;
  service(): Promise<ServiceOut>;
  projects(): Promise<ProjectOut[]>;
  createProject(body: ProjectIn): Promise<ProjectOut>;
  registerProject(body: RegisterIn): Promise<ProjectOut>;
  project(project: string): Promise<ProjectOut>;
  submit(body: SubmissionIn): Promise<SubmissionOut>;
  jobs(query?: JobQuery): Promise<JobOut[]>;
  job(jobId: string): Promise<JobOut>;
  result(jobId: string): Promise<ResultOut>;
  cancel(jobId: string): Promise<JobOut>;
  setPriority(jobId: string, priority: number): Promise<JobOut>;
  move(jobId: string, body: MoveIn): Promise<JobOut>;
  reschedule(jobId: string, notBefore: string | null): Promise<JobOut>;
  rerun(jobId: string, target?: string): Promise<SubmissionOut>;
  sets(project: string): Promise<SetOut[]>;
  set(setId: string): Promise<SetOut>;
  cancelSet(setId: string): Promise<SetOut>;
  rescheduleSet(setId: string, notBefore: string | null): Promise<SetOut>;
  targets(): Promise<TargetOut[]>;
  patchTarget(name: string, body: TargetPatch): Promise<TargetOut>;
  settings(): Promise<Settings>;
  patchSettings(body: SettingsPatch): Promise<Settings>;
  setApprovalLimits(body: ApprovalLimits): Promise<Settings>;
  approvals(): Promise<JobOut[]>;
  approve(jobId: string): Promise<JobOut>;
  reject(jobId: string): Promise<JobOut>;
  rebuildIndex(): Promise<RebuildOut>;
  /** Keep the SMTP password in the system keyring through the service; it is never stored here. */
  setEmailPassword(password: string): Promise<void>;
  /** Receive job changes, resync requests and link changes until the returned function runs. */
  subscribe(listener: (event: LiveEvent) => void): () => void;
}

export type Operation = Exclude<keyof WorkbenchApi, "kind" | "subscribe">;
type Method = "get" | "post" | "patch" | "put";

/** Each operation's route and success status in docs/api/openapi.json. */
export const OPERATIONS: Record<Operation, { method: Method; path: string; status: number }> = {
  health: { method: "get", path: "/api/v1/health", status: 200 },
  service: { method: "get", path: "/api/v1/service", status: 200 },
  projects: { method: "get", path: "/api/v1/projects", status: 200 },
  createProject: { method: "post", path: "/api/v1/projects", status: 201 },
  registerProject: { method: "post", path: "/api/v1/projects/register", status: 200 },
  project: { method: "get", path: "/api/v1/projects/{project}", status: 200 },
  submit: { method: "post", path: "/api/v1/submissions", status: 201 },
  jobs: { method: "get", path: "/api/v1/jobs", status: 200 },
  job: { method: "get", path: "/api/v1/jobs/{job_id}", status: 200 },
  result: { method: "get", path: "/api/v1/jobs/{job_id}/result", status: 200 },
  cancel: { method: "post", path: "/api/v1/jobs/{job_id}/cancel", status: 200 },
  setPriority: { method: "post", path: "/api/v1/jobs/{job_id}/priority", status: 200 },
  move: { method: "post", path: "/api/v1/jobs/{job_id}/move", status: 200 },
  reschedule: { method: "post", path: "/api/v1/jobs/{job_id}/reschedule", status: 200 },
  rerun: { method: "post", path: "/api/v1/jobs/{job_id}/rerun", status: 201 },
  sets: { method: "get", path: "/api/v1/sets", status: 200 },
  set: { method: "get", path: "/api/v1/sets/{set_id}", status: 200 },
  cancelSet: { method: "post", path: "/api/v1/sets/{set_id}/cancel", status: 200 },
  rescheduleSet: { method: "post", path: "/api/v1/sets/{set_id}/reschedule", status: 200 },
  targets: { method: "get", path: "/api/v1/targets", status: 200 },
  patchTarget: { method: "patch", path: "/api/v1/targets/{name}", status: 200 },
  settings: { method: "get", path: "/api/v1/settings", status: 200 },
  patchSettings: { method: "patch", path: "/api/v1/settings", status: 200 },
  setApprovalLimits: { method: "put", path: "/api/v1/settings/approval", status: 200 },
  approvals: { method: "get", path: "/api/v1/approvals", status: 200 },
  approve: { method: "post", path: "/api/v1/approvals/{job_id}/approve", status: 200 },
  reject: { method: "post", path: "/api/v1/approvals/{job_id}/reject", status: 200 },
  rebuildIndex: { method: "post", path: "/api/v1/index/rebuild", status: 200 },
  setEmailPassword: { method: "put", path: "/api/v1/settings/email-password", status: 204 },
};

/** Operations in the document that the interface does not call, with the reason. */
export const NOT_USED: Record<string, string> = {
  "post /api/v1/service/stop": "stopping the service is a command-line action (qcw service stop)",
  "post /api/v1/auth/browser-code": "qcw open requests sign-in codes with the command-line token",
  "get /api/v1/events": "subscribe() reads it as Server-Sent Events; its data is a JobOut",
};
```

- [ ] **Step 3: Generate the mock's results with the stub engine.** The service's `stub` target writes its results with `stub_result`; the mock stores results made the same way, so a demonstration against the mock shows exactly what one against the service shows, stand-in labels included. Run from the repository root:

Create `web/app/scripts/make_mock_results.py`:

```python
"""Write the mock API's results: web/app/src/api/mock/results.json.

Run from the repository root:
    python -m uv run --extra app python web/app/scripts/make_mock_results.py

Every result comes from the workbench's stub engine (executors/stub.py), exactly as the
service's "stub" target writes them, so the mock shows what a demonstration against the service
shows: stand-in values, labelled as such, with no citations. Two cases the stub engine does not
produce on its own, a structure that is not a minimum and a failed calculation, are made from
stub results and keep the stub engine's provenance, so they are labelled too. Result IDs and
finishing times are fixed, so the file only changes when the models do.
"""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from qchem_workbench.chem.smiles import molecule_from_smiles
from qchem_workbench.core.bundle import EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.methods_text import citations_for, methods_paragraph
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import Failure, Result, Vibrations
from qchem_workbench.executors.stub import _DIGEST, STUB_IMAGE, stub_result

OUT = Path(__file__).resolve().parents[1] / "src" / "api" / "mock" / "results.json"
STARTED = datetime(2026, 11, 24, 2, 0, 0, tzinfo=UTC)
FINISHED = datetime(2026, 11, 24, 2, 0, 5, tzinfo=UTC)
WATER = Molecule.from_xyz("O 0.0000 0.0000 0.1173\nH 0.0000 0.7572 -0.4692\n"
                          "H 0.0000 -0.7572 -0.4692", name="water")


def stub(job_id: str, molecule: Molecule, task: Task) -> Result:
    bundle = JobBundle(job_id=job_id, created_at=STARTED, molecule=molecule,
                       calculation=resolve(CalculationRequest(task=task)),
                       image=EngineImage(reference=STUB_IMAGE, digest=_DIGEST), target="stub",
                       route="interface")
    result = stub_result(bundle, STARTED)
    provenance = result.provenance.model_copy(update={"finished_at": FINISHED})
    return result.model_copy(update={"result_id": f"r-{job_id}", "provenance": provenance})


def summary(result: Result) -> dict:
    """The same keys as the service's result_summary() (Plan 2b, api/summary.py)."""
    done = result.status == "completed"
    vib = result.vibrations
    warnings = [w for w in (vib.residual_gradient.warning if vib else None,
                            result.thermochemistry_warning) if w]
    return {
        "status": result.status, "phase": result.phase, "energy_hartree": result.energy_hartree,
        "is_minimum": vib.is_minimum if vib else None,
        "imaginary_count": vib.imaginary_count if vib else None, "warnings": warnings,
        "device": result.provenance.device,
        "thermochemistry": result.thermochemistry.model_dump() if result.thermochemistry else None,
        "failure": result.failure.model_dump() if result.failure else None,
        "methods_paragraph": methods_paragraph(result) if done else None,
        "citations": [c.__dict__ for c in citations_for(result)] if done else [],
    }


def build() -> dict[str, dict]:
    results = {
        "job-water": stub("job-water", WATER, Task.OPT_FREQ),
        "job-acetaldehyde": stub("job-acetaldehyde", molecule_from_smiles("CC=O", name="acetaldehyde"), Task.OPT_FREQ),
        "job-vinyl-alcohol": stub("job-vinyl-alcohol", molecule_from_smiles("C=CO", name="vinyl alcohol"), Task.OPT_FREQ),
        "job-oxirane": stub("job-oxirane", molecule_from_smiles("C1CO1", name="oxirane"), Task.OPT_FREQ),
    }
    # A structure that is not a minimum: one imaginary mode, so no thermochemistry.
    base = stub("job-not-minimum", WATER.model_copy(update={"name": "water, constrained"}), Task.FREQ)
    vib = base.vibrations
    results["job-not-minimum"] = base.model_copy(update={
        "vibrations": Vibrations(frequencies_cm1=(-412.3, *vib.frequencies_cm1[1:]),
                                 ir_intensities_km_mol=vib.ir_intensities_km_mol,
                                 residual_gradient=vib.residual_gradient),
        "thermochemistry": None})
    # A failed calculation, with the engine's reason and suggestions.
    failed = stub("job-scf-failed", WATER, Task.SINGLE_POINT)
    results["job-scf-failed"] = Result(
        result_id="r-job-scf-failed", job_id="job-scf-failed", status="failed",
        failure=Failure(reason="scf_not_converged", message="the SCF did not converge in 100 cycles",
                        suggestions=("Check the charge and the structure.",
                                     "Start from a cleaned-up geometry."),
                        last_energy_hartree=-76.2),
        provenance=failed.provenance.model_copy(update={"route": "cli", "actor": "claude-code"}))
    # Validate every result as the service would read it.
    results = {k: Result.model_validate_json(v.model_dump_json()) for k, v in results.items()}
    return {job_id: {"job_id": job_id, "summary": summary(r), "result": r.model_dump(mode="json")}
            for job_id, r in results.items()}


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    data = build()
    OUT.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {len(data)} stub-engine results to {OUT}", file=sys.stderr)
```

Run (in the repository root): `python -m uv run --extra app python web/app/scripts/make_mock_results.py`
Expected: `wrote 6 stub-engine results to .../web/app/src/api/mock/results.json` on standard error.

- [ ] **Step 4: Write the failing mock tests, then the seed data and the mock.** The mock follows the service's rules where screens depend on them: states only move forward, holds use the service's codes and words, and every change reaches subscribers as a job event.

Create `web/app/src/api/mock/mockApi.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import type { LiveEvent } from "../port";
import { MockWorkbench, readSubmittedInput } from "./mockApi";

const NINE = Date.parse("2026-11-24T09:00:00Z");

function setup(seed: "demo" | "empty" = "demo") {
  const clock = { t: NINE, now() { return this.t; } };
  const api = new MockWorkbench({ clock, seed });
  const events: LiveEvent[] = [];
  api.subscribe((e) => events.push(e));
  const advance = (seconds: number) => {
    clock.t += seconds * 1000;
    api.tick();
  };
  return { api, clock, events, advance };
}

const WATER = '[calculation]\ntask = "single-point"\n\n[[molecule]]\nname = "w"\nsmiles = "O"\n';
const submission = (fields: Record<string, unknown> = {}) => ({ project: "prj-thesis",
  input_toml: WATER, files: {}, target: "local", device: null, not_before: null, after: [],
  priority: 0, set_name: null, ...fields });

describe("the mock API", () => {
  it("reads the molecules and task of an input built by the interface", () => {
    expect(readSubmittedInput('[calculation]\ntask = "opt"\nmethod = "hf"\n\n[[molecule]]\n' +
      'name = "a"\nsmiles = "CC=O"\n\n[[molecule]]\nname = "b"\nxyz = "O 0 0 0\\nH 0 0 1"\n'))
      .toEqual({ task: "opt", method: "hf", basis: null, molecules: [
        { name: "a", smiles: "CC=O", atoms: 1 }, { name: "b", smiles: null, atoms: 2 }] });
  });

  it("runs a submitted job through submitted and running to finished", async () => {
    const { api, advance } = setup("empty");
    const [job] = (await api.submit(submission({ project: "Thesis chapter 3" }))).jobs;
    expect(job!.state).toBe("submitted");
    advance(3);
    expect((await api.job(job!.job_id)).state).toBe("running");
    advance(20);
    const done = await api.job(job!.job_id);
    expect([done.state, done.outcome, done.result_available]).toEqual(["finished", "completed", true]);
    expect(done.history.map((h) => h.state)).toEqual(["queued", "submitted", "running", "finished"]);
  });

  it("holds a job until its start time, with the service's start_time reason", async () => {
    const { api, advance } = setup("empty");
    const [job] = (await api.submit(submission({ project: "Thesis chapter 3",
      not_before: "2026-11-24T10:00:00Z" }))).jobs;
    expect(job!.holds.map((h) => h.code)).toEqual(["start_time"]);
    advance(3599);
    expect((await api.job(job!.job_id)).state).toBe("queued");
    advance(1);
    expect((await api.job(job!.job_id)).state).toBe("submitted");
  });

  it("records why a job started more than two minutes late", async () => {
    const { api, clock } = setup("empty");
    const [job] = (await api.submit(submission({ project: "Thesis chapter 3",
      not_before: "2026-11-24T09:10:00Z" }))).jobs;
    clock.t = Date.parse("2026-11-24T09:30:00Z");
    api.tick();
    expect((await api.job(job!.job_id)).late_start).toEqual({ scheduled_for: "2026-11-24T09:10:00Z",
      reason: "the workbench service was not running at the scheduled start time, so the job " +
        "started when it resumed" });
  });

  it("fails a job whose dependency was cancelled, naming the dependency", async () => {
    const { api } = setup();
    await api.cancel("job-tonight");
    const dependent = await api.job("job-after-tonight");
    expect(dependent.state).toBe("failed");
    expect(dependent.failure).toEqual({ reason: "dependency_failed",
      message: "job job-tonight, which this job depends on, did not complete",
      dependency_id: "job-tonight" });
  });

  it("starts a held command-line job only after it is approved", async () => {
    const { api } = setup();
    expect((await api.job("job-awaiting")).holds[0]!.code).toBe("awaiting_approval");
    await api.cancel("job-running"); // frees the target's only slot
    expect((await api.approve("job-awaiting")).state).toBe("submitted");
  });

  it("cancels a rejected job", async () => {
    const { api } = setup();
    const rejected = await api.reject("job-awaiting");
    expect([rejected.state, rejected.approval]).toEqual(["cancelled", "rejected"]);
  });

  it("holds a command-line submission above the approval limits with each reason", () => {
    const { api } = setup();
    const out = api.submitFromCommandLine("claude-code", [{ name: "big", atoms: 64 }]);
    expect(out.approval_reasons).toEqual(["a molecule with 64 atoms is above the limit of 50 atoms"]);
    expect(out.jobs[0]!.approval).toBe("pending");
  });

  it("waits for a free slot when the target already runs its limit", async () => {
    const { api } = setup();
    const [job] = (await api.submit(submission())).jobs;
    expect(job!.holds.map((h) => h.code)).toEqual(["target_full"]);
  });

  it("keeps a running job's last known state when its target cannot be reached", async () => {
    const { api } = setup();
    api.setTargetAvailable("local", false);
    const running = await api.job("job-running");
    expect([running.state, running.confirmed_current]).toEqual(["running", false]);
    api.setTargetAvailable("local", true);
    expect((await api.job("job-running")).confirmed_current).toBe(true);
  });

  it("moves a queued job to the top of its queue", async () => {
    const { api } = setup();
    const moved = await api.move("job-after-tonight", { to: "top" });
    const queued = await api.jobs({ state: ["queued"] });
    expect(Math.min(...queued.map((j) => j.position))).toBe(moved.position);
  });

  it("pushes every change to subscribers as a job event", async () => {
    const { api, events } = setup();
    await api.setPriority("job-tonight", 3);
    const last = events.filter((e) => e.kind === "job").pop();
    expect(last?.kind === "job" && [last.job.job_id, last.job.priority]).toEqual(["job-tonight", 3]);
  });

  it("refuses the result of a job that has not finished", async () => {
    const { api } = setup();
    await expect(api.result("job-tonight")).rejects.toMatchObject({ status: 409,
      detail: "job job-tonight has no result (it is queued)" });
  });

  it("answers as signed out, and then as unreachable, when told to", async () => {
    const { api } = setup();
    api.setLink("signed-out");
    await expect(api.projects()).rejects.toMatchObject({ status: 401 });
    api.setLink("down");
    await expect(api.health()).rejects.toThrow("the workbench service is not answering");
  });
});
```

Run (in `web/app`): `npx vitest run src/api/mock`
Expected: FAIL: `Failed to resolve import "./mockApi"`.

Create `web/app/src/api/mock/seed.ts`:

```ts
// The mock API's starting state: two projects, a finished IR job, a finished isomer set, a
// structure that is not a minimum, a failed job, a running job, a job scheduled for tonight,
// a job that depends on it, and a command-line job waiting for approval. Finished jobs ran on
// the "stub" target, whose results come from the stub engine (results.json, written by
// scripts/make_mock_results.py) and are labelled as stand-in values; the jobs that show the
// scheduler's states use the "local" target.
import type { ProjectOut, Task } from "../types";

export const START = Date.parse("2026-11-24T09:00:00Z");
const at = (minutes: number) => new Date(START + minutes * 60_000).toISOString();

export const SEED_PROJECTS: ProjectOut[] = [
  { project_id: "prj-thesis", name: "Thesis chapter 3", path: "~/qchem-workbench/thesis-chapter-3",
    created_at: at(-3000), route: "interface", actor: null, available: true },
  { project_id: "prj-teaching", name: "Teaching examples",
    path: "~/qchem-workbench/teaching-examples", created_at: at(-9000), route: "cli",
    actor: null, available: true },
];

export interface SeedJob {
  job_id: string;
  project_id: string;
  set_id: string | null;
  name: string;
  task: Task;
  /** "stub" for stand-in results; "local" for the jobs that show the local target's states. */
  target: "stub" | "local";
  route: "cli" | "interface";
  actor: string | null;
  created: number; // minutes from START
  /** The demonstration result this job finishes with, a key of results.json. */
  result: string;
  state: "queued" | "running" | "finished";
  not_before?: number; // minutes from START
  depends_on?: string[];
  approval_reasons?: string[];
  atoms: number;
}

export const SEED_SETS = [
  { set_id: "set-c2h4o", project_id: "prj-thesis", name: "C2H4O isomers", created: -600,
    route: "interface" as const, actor: null },
];

export const SEED_JOBS: SeedJob[] = [
  { job_id: "job-water", project_id: "prj-thesis", target: "stub", set_id: null, name: "water", task: "opt-freq",
    route: "interface", actor: null, created: -720, result: "job-water", state: "finished",
    atoms: 3 },
  { job_id: "job-acetaldehyde", project_id: "prj-thesis", target: "stub", set_id: "set-c2h4o",
    name: "acetaldehyde", task: "opt-freq", route: "interface", actor: null, created: -600,
    result: "job-acetaldehyde", state: "finished", atoms: 7 },
  { job_id: "job-vinyl-alcohol", project_id: "prj-thesis", target: "stub", set_id: "set-c2h4o",
    name: "vinyl alcohol", task: "opt-freq", route: "interface", actor: null, created: -600,
    result: "job-vinyl-alcohol", state: "finished", atoms: 7 },
  { job_id: "job-oxirane", project_id: "prj-thesis", target: "stub", set_id: "set-c2h4o", name: "oxirane",
    task: "opt-freq", route: "interface", actor: null, created: -600, result: "job-oxirane",
    state: "finished", atoms: 7 },
  { job_id: "job-not-minimum", project_id: "prj-thesis", target: "stub", set_id: null,
    name: "water, constrained", task: "freq", route: "interface", actor: null, created: -500,
    result: "job-not-minimum", state: "finished", atoms: 3 },
  { job_id: "job-scf-failed", project_id: "prj-teaching", target: "stub", set_id: null, name: "difficult case",
    task: "single-point", route: "cli", actor: "claude-code", created: -400,
    result: "job-scf-failed", state: "finished", atoms: 3 },
  { job_id: "job-running", project_id: "prj-thesis", target: "local", set_id: null,
    name: "water, tight convergence", task: "opt-freq", route: "interface", actor: null,
    created: -1, result: "job-water", state: "running", atoms: 3 },
  { job_id: "job-tonight", project_id: "prj-thesis", target: "local", set_id: null, name: "water, overnight",
    task: "opt-freq", route: "interface", actor: null, created: -60, result: "job-water",
    state: "queued", not_before: 660, atoms: 3 },
  { job_id: "job-after-tonight", project_id: "prj-thesis", target: "local", set_id: null,
    name: "water, after the overnight run", task: "freq", route: "interface", actor: null,
    created: -59, result: "job-water", state: "queued", depends_on: ["job-tonight"], atoms: 3 },
  { job_id: "job-awaiting", project_id: "prj-teaching", target: "local", set_id: null, name: "large ester",
    task: "opt", route: "cli", actor: "claude-code", created: -30, result: "job-water",
    state: "queued", approval_reasons: ["a molecule with 64 atoms is above the limit of 50 atoms"],
    atoms: 64 },
];
```

Create `web/app/src/api/mock/mockApi.ts`:

```ts
// An in-memory stand-in for the workbench service, for development and tests. It follows the
// service's rules where the interface depends on them: a job's state only moves forward,
// scheduled jobs wait for their start time, run window, dependencies, approval and a free slot
// on their target, and every change is pushed to subscribers as a job event. It computes
// nothing: a finished job returns one of the stored demonstration results in results.json.
import { ApiError, ServiceUnreachable } from "../port";
import type { JobQuery, LinkState, LiveEvent, WorkbenchApi } from "../port";
import type {
  ApprovalLimits, HealthOut, HoldOut, JobOut, JobState, MoveIn, ProjectIn, ProjectOut,
  RebuildOut, RegisterIn, ResultOut, ServiceOut, SetOut, Settings, SettingsPatch, SubmissionIn,
  SubmissionOut, TargetConfig, TargetOut, TargetPatch, Task,
} from "../types";
import { nextOpening, parseWindow, windowOpen } from "../../schedule/windows";
import resultsJson from "./results.json";
import { SEED_JOBS, SEED_PROJECTS, SEED_SETS, START } from "./seed";

const RESULTS = resultsJson as unknown as Record<string, ResultOut>;
const VERSION = "0.1.0.dev0";
/** Seconds a job spends in each phase, by task. */
const RUN_SECONDS: Record<Task, number> = { "single-point": 20, opt: 45, freq: 60, "opt-freq": 90 };
const SUBMIT_SECONDS = 3;
const LATE_SECONDS = 120;
const PROVISIONAL = ["device", "grid_level", "method", "opt_convergence", "opt_max_steps",
  "optimizer", "pressure_pa", "scf_conv_tol", "scf_max_cycle", "symmetry_tolerance_bohr",
  "temperature_k"];
const TERMINAL: JobState[] = ["finished", "failed", "cancelled"];
const ACTIVE: JobState[] = ["submitted", "running"];

export interface Clock {
  now(): number;
}

interface MockJob {
  out: JobOut;
  result: string;
  atoms: number;
  phaseSince: number;
}

interface MockSet {
  set_id: string;
  project_id: string;
  name: string;
  created_at: string;
  route: "cli" | "interface";
  actor: string | null;
  job_ids: string[];
}

export interface MockOptions {
  clock?: Clock;
  /** "demo" starts with the jobs in seed.ts; "empty" starts with one empty project. */
  seed?: "demo" | "empty";
}

const iso = (ms: number) => new Date(ms).toISOString().replace(".000Z", "Z");

function slug(text: string): string {
  return text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "project";
}

/** The names and task of an input built by submit/jobInput.ts. */
export function readSubmittedInput(text: string): { task: Task; method: string | null;
  basis: string | null; molecules: { name: string; smiles: string | null; atoms: number }[] } {
  const value = (line: string) => JSON.parse(line.slice(line.indexOf("=") + 1).trim()) as unknown;
  let task: Task = "single-point";
  let method: string | null = null;
  let basis: string | null = null;
  const molecules: { name: string; smiles: string | null; atoms: number }[] = [];
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (line === "[[molecule]]") molecules.push({ name: "", smiles: null, atoms: 1 });
    const current = molecules[molecules.length - 1];
    if (line.startsWith("task =")) task = value(line) as Task;
    else if (line.startsWith("method =")) method = value(line) as string;
    else if (line.startsWith("basis =")) basis = value(line) as string;
    else if (current && line.startsWith("name =")) current.name = value(line) as string;
    else if (current && line.startsWith("smiles =")) current.smiles = value(line) as string;
    else if (current && line.startsWith("xyz =")) {
      current.atoms = (value(line) as string).split("\n").filter((l) => l.trim().split(/\s+/).length >= 4).length;
    }
  }
  if (molecules.length === 0) {
    throw new ApiError(422, "submitted input: the input needs at least one [[molecule]] entry");
  }
  return { task, method, basis, molecules };
}

/** Which stored result a submitted molecule finishes with. */
function resultFor(smiles: string | null): string {
  const known: Record<string, string> = { O: "job-water", "CC=O": "job-acetaldehyde",
    "C=CO": "job-vinyl-alcohol", C1CO1: "job-oxirane" };
  return (smiles !== null && known[smiles]) || "job-water";
}

export class MockWorkbench implements WorkbenchApi {
  readonly kind = "mock" as const;
  private readonly clock: Clock;
  private projectList: ProjectOut[] = [];
  private jobsById = new Map<string, MockJob>();
  private setsById = new Map<string, MockSet>();
  private targetConfigs = new Map<string, TargetConfig>();
  private unavailable = new Map<string, string>();
  private currentSettings: Settings;
  private listeners = new Set<(event: LiveEvent) => void>();
  private seq = 0;
  private counter = 0;
  private link: LinkState | "down" = "open";
  private startedAt: number;

  constructor(options: MockOptions = {}) {
    this.clock = options.clock ?? { now: () => Date.now() };
    this.startedAt = this.clock.now();
    this.targetConfigs.set("local", { name: "local", kind: "local-docker", max_concurrent: 1,
      cpus_per_job: null, gpu_devices: null, run_windows: [], min_free_disk_mb: 1024 });
    // The service's demonstration target: the stub engine, which writes stand-in results.
    this.targetConfigs.set("stub", { name: "stub", kind: "local-docker", max_concurrent: 4,
      cpus_per_job: null, gpu_devices: null, run_windows: [], min_free_disk_mb: 0 });
    this.currentSettings = {
      schema_version: 1, port: 8765, engine_image: `qcw-engine:${VERSION}`, projects_root: null,
      start_mode: "login",
      approval: { max_jobs_per_submission: 20, max_atoms: 50, targets_requiring_approval: [] },
      notifications: { desktop: true, email: null,
        kinds: ["job_finished", "job_failed", "job_cancelled", "set_ended", "approval_needed"] },
    };
    if ((options.seed ?? "demo") === "demo") this.seedDemo();
    else this.projectList.push({ ...SEED_PROJECTS[0]!, created_at: iso(this.clock.now()) });
  }

  // Controls for development and tests ----------------------------------------------------

  /** Run the scheduler once: start, advance and finish jobs whose time has come. */
  tick(): void {
    const now = this.clock.now();
    for (const job of this.sortedQueue()) {
      this.decide(job, now);
    }
    for (const job of this.jobsById.values()) {
      const o = job.out;
      if (this.unavailable.has(o.target) && ACTIVE.includes(o.state)) {
        if (o.confirmed_current) this.update(job, { confirmed_current: false });
        continue;
      }
      if (!o.confirmed_current && !TERMINAL.includes(o.state)) {
        this.update(job, { confirmed_current: true, last_confirmed_at: iso(now) });
      }
      if (o.state === "submitted" && now - job.phaseSince >= SUBMIT_SECONDS * 1000) {
        this.moveTo(job, "running", now);
      } else if (o.state === "running" &&
                 now - job.phaseSince >= RUN_SECONDS[o.task] * 1000) {
        const result = RESULTS[job.result]!;
        this.moveTo(job, "finished", now, { outcome: result.result.status,
          result_available: true });
      }
    }
  }

  /** Simulate the command line (an agent) submitting jobs, held when they exceed the limits. */
  submitFromCommandLine(actor: string, molecules: { name: string; atoms: number }[],
                        project = "prj-teaching"): SubmissionOut {
    const limits = this.currentSettings.approval;
    const reasons: string[] = [];
    if (molecules.length > limits.max_jobs_per_submission) {
      reasons.push(`${molecules.length} jobs in one submission is above the limit of ` +
        `${limits.max_jobs_per_submission}`);
    }
    const largest = Math.max(...molecules.map((m) => m.atoms));
    if (largest > limits.max_atoms) {
      reasons.push(`a molecule with ${largest} atoms is above the limit of ${limits.max_atoms} atoms`);
    }
    const out = this.create({ project_id: project, molecules: molecules.map((m) => ({
      name: m.name, result: "job-water", atoms: m.atoms })), task: "opt", route: "cli", actor,
      approval_reasons: reasons, target: "local", not_before: null, after: [], priority: 0,
      set_name: null });
    this.tick();
    return out;
  }

  /** Mark a target unreachable (for example, Docker Desktop stopped) or reachable again. */
  setTargetAvailable(name: string, available: boolean, reason = "Docker Desktop is not running"): void {
    if (available) this.unavailable.delete(name);
    else this.unavailable.set(name, reason);
    this.tick();
    for (const job of this.jobsById.values()) {
      if (job.out.target === name) this.emitJob(job.out);
    }
  }

  /** Simulate the browser's link to the service: open, retrying, signed out or down. */
  setLink(state: LinkState | "down"): void {
    this.link = state;
    this.emit({ kind: "link", state: state === "down" ? "retrying" : state });
    if (state === "open") this.emit({ kind: "resync" });
  }

  // WorkbenchApi --------------------------------------------------------------------------

  async health(): Promise<HealthOut> {
    this.reachable();
    return { status: "ok", version: VERSION };
  }

  async service(): Promise<ServiceOut> {
    this.ready();
    const busy = [...this.jobsById.values()].some((j) =>
      j.out.state === "queued" || ACTIVE.includes(j.out.state));
    return { version: VERSION, pid: 4242, port: 8765, url: "http://127.0.0.1:8765",
      started_at: iso(this.startedAt), reconciled: true,
      sleep: busy ? "sleep is prevented while jobs are queued or running"
        : "sleep is allowed: no job is queued or running",
      notifications: "desktop notifications are on", storage_problem: null,
      unavailable_targets: Object.fromEntries(this.unavailable) };
  }

  async projects(): Promise<ProjectOut[]> {
    this.ready();
    return structuredClone(this.projectList);
  }

  async createProject(body: ProjectIn): Promise<ProjectOut> {
    this.ready();
    if (this.projectList.some((p) => p.name === body.name)) {
      throw new ApiError(409, `a project named ${body.name} already exists`);
    }
    const project: ProjectOut = { project_id: this.id("prj"), name: body.name,
      path: body.path ?? `~/qchem-workbench/${slug(body.name)}`, created_at: iso(this.clock.now()),
      route: "interface", actor: null, available: true };
    this.projectList.push(project);
    return structuredClone(project);
  }

  async registerProject(body: RegisterIn): Promise<ProjectOut> {
    this.ready();
    const name = body.path.split(/[\\/]/).filter(Boolean).pop() ?? "project";
    return this.createProject({ name, path: body.path });
  }

  async project(project: string): Promise<ProjectOut> {
    this.ready();
    return structuredClone(this.findProject(project));
  }

  async submit(body: SubmissionIn): Promise<SubmissionOut> {
    this.ready();
    const project = this.findProject(body.project);
    const input = readSubmittedInput(body.input_toml);
    if (!this.targetConfigs.has(body.target ?? "local")) {
      throw new ApiError(404, `there is no compute target named '${body.target}'`);
    }
    for (const dep of body.after ?? []) {
      if (!this.jobsById.has(dep) && !this.setsById.has(dep)) {
        throw new ApiError(404, `there is no job or job set ${dep} in this project`);
      }
    }
    const out = this.create({ project_id: project.project_id, task: input.task,
      molecules: input.molecules.map((m) => ({ name: m.name, result: resultFor(m.smiles),
        atoms: m.atoms })),
      route: "interface", actor: null, approval_reasons: [], target: body.target ?? "local",
      not_before: body.not_before ?? null, after: body.after ?? [],
      priority: body.priority ?? 0, set_name: body.set_name ?? null,
      method: input.method, basis: input.basis });
    this.tick();
    return { ...out, jobs: out.jobs.map((j) => structuredClone(this.jobsById.get(j.job_id)!.out)) };
  }

  async jobs(query: JobQuery = {}): Promise<JobOut[]> {
    this.ready();
    const projectId = query.project ? this.findProject(query.project).project_id : null;
    const rows = [...this.jobsById.values()].map((j) => j.out).filter((j) =>
      (projectId === null || j.project_id === projectId) &&
      (!query.state || query.state.includes(j.state)) &&
      (!query.set_id || j.set_id === query.set_id) &&
      (!query.target || j.target === query.target));
    rows.sort((a, b) => b.created_at.localeCompare(a.created_at) || a.job_id.localeCompare(b.job_id));
    const offset = query.offset ?? 0;
    return structuredClone(rows.slice(offset, offset + (query.limit ?? 200)));
  }

  async job(jobId: string): Promise<JobOut> {
    this.ready();
    return structuredClone(this.findJob(jobId).out);
  }

  async result(jobId: string): Promise<ResultOut> {
    this.ready();
    const job = this.findJob(jobId);
    if (job.out.state !== "finished") {
      throw new ApiError(409, `job ${jobId} has no result (it is ${job.out.state})`);
    }
    const stored = structuredClone(RESULTS[job.result]!);
    stored.job_id = jobId;
    stored.result.job_id = jobId;
    stored.result.result_id = `r-${jobId}`;
    return stored;
  }

  async cancel(jobId: string): Promise<JobOut> {
    this.ready();
    const job = this.findJob(jobId);
    if (TERMINAL.includes(job.out.state)) {
      throw new ApiError(409, `job ${jobId} has already ended (it is ${job.out.state})`);
    }
    this.update(job, { cancel_requested: true });
    this.moveTo(job, "cancelled", this.clock.now());
    this.tick(); // a job that depends on this one now fails, and the slot is free
    return structuredClone(job.out);
  }

  async setPriority(jobId: string, priority: number): Promise<JobOut> {
    this.ready();
    const job = this.queued(jobId);
    this.update(job, { priority });
    this.tick();
    return structuredClone(job.out);
  }

  async move(jobId: string, body: MoveIn): Promise<JobOut> {
    this.ready();
    const job = this.queued(jobId);
    const queue = this.sortedQueue().filter((j) => j.out.target === job.out.target && j !== job);
    const positions = queue.map((j) => j.out.position);
    let position: number;
    if (body.to === "top") position = Math.min(job.out.position, ...positions) - 1;
    else if (body.to === "bottom") position = Math.max(job.out.position, ...positions) + 1;
    else {
      const anchorId = body.before ?? body.after;
      const index = queue.findIndex((j) => j.out.job_id === anchorId);
      if (index < 0) throw new ApiError(409, `job ${anchorId} is not queued on target ${job.out.target}`);
      const anchor = queue[index]!.out.position;
      const neighbour = body.before ? queue[index - 1]?.out.position ?? anchor - 2
        : queue[index + 1]?.out.position ?? anchor + 2;
      position = (anchor + neighbour) / 2;
      if (queue[index]!.out.priority !== job.out.priority) {
        this.update(job, { priority: queue[index]!.out.priority });
      }
    }
    this.update(job, { position });
    this.tick();
    return structuredClone(job.out);
  }

  async reschedule(jobId: string, notBefore: string | null): Promise<JobOut> {
    this.ready();
    const job = this.queued(jobId);
    this.update(job, { not_before: notBefore });
    this.tick();
    return structuredClone(job.out);
  }

  async rerun(jobId: string, target?: string): Promise<SubmissionOut> {
    this.ready();
    const old = this.findJob(jobId);
    const out = this.create({ project_id: old.out.project_id, task: old.out.task,
      molecules: [{ name: old.out.name, result: old.result, atoms: old.atoms }],
      route: "interface", actor: null, approval_reasons: [], target: target ?? old.out.target,
      not_before: null, after: [], priority: 0, set_name: null, rerun_of: jobId,
      method: old.out.method, basis: old.out.basis });
    this.tick();
    return out;
  }

  async sets(project: string): Promise<SetOut[]> {
    this.ready();
    const id = this.findProject(project).project_id;
    return [...this.setsById.values()].filter((s) => s.project_id === id).map((s) => this.setOut(s));
  }

  async set(setId: string): Promise<SetOut> {
    this.ready();
    return this.setOut(this.findSet(setId));
  }

  async cancelSet(setId: string): Promise<SetOut> {
    this.ready();
    const set = this.findSet(setId);
    for (const id of set.job_ids) {
      const job = this.jobsById.get(id)!;
      if (!TERMINAL.includes(job.out.state)) this.moveTo(job, "cancelled", this.clock.now());
    }
    this.tick();
    return this.setOut(set);
  }

  async rescheduleSet(setId: string, notBefore: string | null): Promise<SetOut> {
    this.ready();
    const set = this.findSet(setId);
    for (const id of set.job_ids) {
      const job = this.jobsById.get(id)!;
      if (job.out.state === "queued") this.update(job, { not_before: notBefore });
    }
    this.tick();
    return this.setOut(set);
  }

  async targets(): Promise<TargetOut[]> {
    this.ready();
    return [...this.targetConfigs.keys()].sort().map((name) => this.targetOut(name));
  }

  async patchTarget(name: string, body: TargetPatch): Promise<TargetOut> {
    this.ready();
    const current = this.targetConfigs.get(name);
    if (!current) throw new ApiError(404, `there is no compute target named '${name}'`);
    for (const text of body.run_windows ?? []) {
      try {
        parseWindow(text);
      } catch (error) {
        throw new ApiError(422, `run_windows: Value error, ${(error as Error).message}`);
      }
    }
    const next: TargetConfig = { ...current };
    if (body.max_concurrent != null) next.max_concurrent = body.max_concurrent;
    if (body.cpus_per_job != null) next.cpus_per_job = body.cpus_per_job;
    if (body.gpu_devices != null) next.gpu_devices = body.gpu_devices;
    if (body.run_windows != null) next.run_windows = body.run_windows;
    if (body.min_free_disk_mb != null) next.min_free_disk_mb = body.min_free_disk_mb;
    for (const key of body.clear ?? []) next[key] = null;
    this.targetConfigs.set(name, next);
    this.tick();
    return this.targetOut(name);
  }

  async settings(): Promise<Settings> {
    this.ready();
    return structuredClone(this.currentSettings);
  }

  async patchSettings(body: SettingsPatch): Promise<Settings> {
    this.ready();
    const s = this.currentSettings;
    this.currentSettings = { ...s, port: body.port ?? s.port,
      engine_image: body.engine_image ?? s.engine_image,
      projects_root: body.projects_root !== undefined ? body.projects_root : s.projects_root,
      notifications: body.notifications ?? s.notifications };
    return structuredClone(this.currentSettings);
  }

  async setApprovalLimits(body: ApprovalLimits): Promise<Settings> {
    this.ready();
    this.currentSettings = { ...this.currentSettings, approval: structuredClone(body) };
    return structuredClone(this.currentSettings);
  }

  async approvals(): Promise<JobOut[]> {
    this.ready();
    return [...this.jobsById.values()].map((j) => j.out)
      .filter((j) => j.state === "queued" && j.approval === "pending")
      .map((j) => structuredClone(j));
  }

  async approve(jobId: string): Promise<JobOut> {
    this.ready();
    const job = this.pending(jobId);
    this.update(job, { approval: "approved" });
    this.tick();
    return structuredClone(job.out);
  }

  async reject(jobId: string): Promise<JobOut> {
    this.ready();
    const job = this.pending(jobId);
    this.update(job, { approval: "rejected" });
    this.moveTo(job, "cancelled", this.clock.now());
    this.tick();
    return structuredClone(job.out);
  }

  async rebuildIndex(): Promise<RebuildOut> {
    this.ready();
    return { projects: this.projectList.length, jobs: this.jobsById.size,
      sets: this.setsById.size, problems: [] };
  }

  async setEmailPassword(password: string): Promise<void> {
    this.ready();
    if (this.currentSettings.notifications.email === null) {
      throw new ApiError(409, "set up email notifications before their password");
    }
    if (password.length === 0) throw new ApiError(422, "password: the password cannot be empty");
  }

  subscribe(listener: (event: LiveEvent) => void): () => void {
    this.listeners.add(listener);
    queueMicrotask(() => listener({ kind: "link", state: this.link === "down" ? "retrying" : this.link }));
    return () => this.listeners.delete(listener);
  }

  // Internals ------------------------------------------------------------------------------

  private reachable(): void {
    if (this.link === "down") {
      throw new ServiceUnreachable("the workbench service is not answering at http://127.0.0.1:8765");
    }
  }

  private ready(): void {
    this.reachable();
    if (this.link === "signed-out") {
      throw new ApiError(401, "this request carries no valid credential; the command line reads " +
        "the token from the workbench's data folder, and the browser signs in through qcw open");
    }
  }

  private id(prefix: string): string {
    this.counter += 1;
    return `${prefix}-${this.counter.toString().padStart(4, "0")}`;
  }

  private emit(event: LiveEvent): void {
    for (const listener of this.listeners) listener(event);
  }

  private emitJob(out: JobOut): void {
    this.seq += 1;
    this.emit({ kind: "job", id: `mock:${this.seq}`, job: structuredClone(out) });
  }

  private update(job: MockJob, changes: Partial<JobOut>): void {
    job.out = { ...job.out, ...changes };
    this.emitJob(job.out);
  }

  private moveTo(job: MockJob, state: JobState, now: number, extra: Partial<JobOut> = {}): void {
    const order: JobState[] = ["queued", "submitted", "running", "finished"];
    const from = order.indexOf(job.out.state);
    if (TERMINAL.includes(job.out.state) || (order.includes(state) && order.indexOf(state) <= from)) {
      throw new Error(`a job's state only moves forward: ${job.out.state} to ${state}`);
    }
    job.phaseSince = now;
    this.update(job, { ...extra, state, holds: [],
      history: [...job.out.history, { state, at: iso(now) }],
      last_confirmed_at: iso(now), confirmed_current: true });
  }

  private sortedQueue(): MockJob[] {
    return [...this.jobsById.values()].filter((j) => j.out.state === "queued")
      .sort((a, b) => b.out.priority - a.out.priority || a.out.position - b.out.position);
  }

  private holdsFor(job: MockJob, now: number, running: Map<string, number>): HoldOut[] {
    const o = job.out;
    const config = this.targetConfigs.get(o.target)!;
    const holds: HoldOut[] = [];
    if (o.approval === "pending") {
      holds.push({ code: "awaiting_approval",
        message: "waiting for the researcher's approval in the workbench window" });
    }
    const pending = o.depends_on.filter((d) => {
      const deps = this.setsById.get(d)?.job_ids ?? [d];
      return !deps.every((id) => this.jobsById.get(id)?.out.outcome === "completed");
    });
    if (pending.length > 0) {
      holds.push({ code: "dependency", message: `waiting for ${pending.length} job(s) it depends ` +
        `on to finish: ${pending.join(", ")}` });
    }
    if (o.not_before !== null && now < Date.parse(o.not_before)) {
      holds.push({ code: "start_time", message: `scheduled to start at ${formatLocal(Date.parse(o.not_before))}` });
    }
    const windows = config.run_windows.map(parseWindow);
    if (!windowOpen(windows, new Date(now))) {
      const opening = nextOpening(windows, new Date(now));
      holds.push({ code: "run_window", message: `outside the run windows of target ${o.target} ` +
        `(${config.run_windows.join(", ")})` +
        (opening ? `; the next window opens at ${formatLocal(opening.getTime())}` : "") });
    }
    if (this.unavailable.has(o.target)) {
      holds.push({ code: "target_unavailable", message: this.unavailable.get(o.target)! });
    }
    if (holds.length === 0 && (running.get(o.target) ?? 0) >= config.max_concurrent) {
      holds.push({ code: "target_full", message: `target ${o.target} runs at most ` +
        `${config.max_concurrent} job(s) at once, and that many are running` });
    }
    return holds;
  }

  private decide(job: MockJob, now: number): void {
    const failedDep = job.out.depends_on.flatMap((d) => this.setsById.get(d)?.job_ids ?? [d])
      .map((id) => this.jobsById.get(id)?.out)
      .find((d) => d && (d.state === "failed" || d.state === "cancelled" || d.outcome === "failed"));
    if (failedDep) {
      this.moveTo(job, "failed", now, { failure: { reason: "dependency_failed",
        message: `job ${failedDep.job_id}, which this job depends on, did not complete`,
        dependency_id: failedDep.job_id } });
      return;
    }
    const running = new Map<string, number>();
    for (const j of this.jobsById.values()) {
      if (ACTIVE.includes(j.out.state)) running.set(j.out.target, (running.get(j.out.target) ?? 0) + 1);
    }
    const holds = this.holdsFor(job, now, running);
    if (holds.length > 0) {
      if (JSON.stringify(holds) !== JSON.stringify(job.out.holds)) this.update(job, { holds });
      return;
    }
    const scheduled = job.out.not_before ? Date.parse(job.out.not_before) : null;
    const late = scheduled !== null && now - scheduled > LATE_SECONDS * 1000
      ? { scheduled_for: iso(scheduled), reason: "the workbench service was not running at the " +
          "scheduled start time, so the job started when it resumed" }
      : null;
    this.moveTo(job, "submitted", now, late ? { late_start: late } : {});
  }

  private create(spec: { project_id: string; task: Task; route: "cli" | "interface";
    actor: string | null; molecules: { name: string; result: string; atoms: number }[];
    approval_reasons: string[]; target: string; not_before: string | null; after: string[];
    priority: number; set_name: string | null; rerun_of?: string; method?: string | null;
    basis?: string | null }): SubmissionOut {
    const now = this.clock.now();
    const setId = spec.molecules.length > 1 || spec.set_name ? this.id("set") : null;
    const lastPosition = Math.max(0, ...[...this.jobsById.values()].map((j) => j.out.position));
    const jobs = spec.molecules.map((m, i) => {
      const method = spec.method ?? "r2scan-3c";
      const out: JobOut = {
        job_id: this.id("job"), project_id: spec.project_id, set_id: setId, name: m.name,
        target: spec.target, task: spec.task, method,
        basis: spec.basis ?? (method === "r2scan-3c" ? "def2-mtzvpp" : "def2-tzvp"),
        route: spec.route, actor: spec.actor, created_at: iso(now), state: "queued",
        outcome: null, failure: null, priority: spec.priority, position: lastPosition + i + 1,
        not_before: spec.not_before, approval: spec.approval_reasons.length ? "pending" : "not_required",
        approval_reasons: spec.approval_reasons, cancel_requested: false, depends_on: spec.after,
        rerun_of: spec.rerun_of ?? null, holds: [], late_start: null,
        history: [{ state: "queued", at: iso(now) }], confirmed_current: true,
        last_confirmed_at: iso(now),
        provisional_defaults: spec.method ? PROVISIONAL.filter((k) => k !== "method") : PROVISIONAL,
        bundle_dir: `~/qchem-workbench/jobs/${spec.project_id}`, result_available: false,
      };
      const job: MockJob = { out, result: m.result, atoms: m.atoms, phaseSince: now };
      this.jobsById.set(out.job_id, job);
      this.emitJob(out);
      return out;
    });
    if (setId) {
      this.setsById.set(setId, { set_id: setId, project_id: spec.project_id,
        name: spec.set_name ?? `${spec.molecules.length} molecules`, created_at: iso(now),
        route: spec.route, actor: spec.actor, job_ids: jobs.map((j) => j.job_id) });
    }
    return { jobs: structuredClone(jobs), set_id: setId,
      approval_required: spec.approval_reasons.length > 0, approval_reasons: spec.approval_reasons };
  }

  private seedDemo(): void {
    this.projectList = structuredClone(SEED_PROJECTS);
    const base = this.clock.now() - START;
    const at = (minutes: number) => iso(START + base + minutes * 60_000);
    for (const s of SEED_SETS) {
      this.setsById.set(s.set_id, { set_id: s.set_id, project_id: s.project_id, name: s.name,
        created_at: at(s.created), route: s.route, actor: s.actor,
        job_ids: SEED_JOBS.filter((j) => j.set_id === s.set_id).map((j) => j.job_id) });
    }
    SEED_JOBS.forEach((seed, index) => {
      const stored = RESULTS[seed.result]!;
      const created = at(seed.created);
      const history: JobOut["history"] = [{ state: "queued", at: created }];
      if (seed.state !== "queued") {
        history.push({ state: "submitted", at: at(seed.created + 0.1) },
          { state: "running", at: at(seed.created + 0.2) });
      }
      if (seed.state === "finished") history.push({ state: "finished", at: at(seed.created + 3) });
      const out: JobOut = {
        job_id: seed.job_id, project_id: seed.project_id, set_id: seed.set_id, name: seed.name,
        target: seed.target, task: seed.task, method: "r2scan-3c", basis: "def2-mtzvpp",
        route: seed.route, actor: seed.actor, created_at: created, state: seed.state,
        outcome: seed.state === "finished" ? stored.result.status : null, failure: null,
        priority: 0, position: index + 1,
        not_before: seed.not_before !== undefined ? at(seed.not_before) : null,
        approval: seed.approval_reasons ? "pending" : "not_required",
        approval_reasons: seed.approval_reasons ?? [], cancel_requested: false,
        depends_on: seed.depends_on ?? [], rerun_of: null, holds: [], late_start: null, history,
        confirmed_current: true, last_confirmed_at: history[history.length - 1]!.at,
        provisional_defaults: PROVISIONAL, bundle_dir: `~/qchem-workbench/jobs/${seed.job_id}`,
        result_available: seed.state === "finished",
      };
      this.jobsById.set(seed.job_id, { out, result: seed.result, atoms: seed.atoms,
        phaseSince: Date.parse(history[history.length - 1]!.at) });
    });
    this.counter = 100;
    this.tick();
  }

  private findProject(project: string): ProjectOut {
    const found = this.projectList.find((p) => p.project_id === project || p.name === project);
    if (!found) throw new ApiError(404, `there is no project named or with ID ${project}`);
    return found;
  }

  private findJob(jobId: string): MockJob {
    const job = this.jobsById.get(jobId);
    if (!job) throw new ApiError(404, `there is no job ${jobId}`);
    return job;
  }

  private findSet(setId: string): MockSet {
    const set = this.setsById.get(setId);
    if (!set) throw new ApiError(404, `there is no job set ${setId}`);
    return set;
  }

  private queued(jobId: string): MockJob {
    const job = this.findJob(jobId);
    if (job.out.state !== "queued") {
      throw new ApiError(409, `job ${jobId} is ${job.out.state}, and only a queued job can be ` +
        "reordered or rescheduled");
    }
    return job;
  }

  private pending(jobId: string): MockJob {
    const job = this.findJob(jobId);
    if (job.out.approval !== "pending" || job.out.state !== "queued") {
      throw new ApiError(409, `job ${jobId} is not waiting for approval`);
    }
    return job;
  }

  private setOut(set: MockSet): SetOut {
    return { set_id: set.set_id, project_id: set.project_id, name: set.name,
      created_at: set.created_at, route: set.route, actor: set.actor,
      jobs: set.job_ids.map((id) => structuredClone(this.jobsById.get(id)!.out)) };
  }

  private targetOut(name: string): TargetOut {
    const jobs = [...this.jobsById.values()].filter((j) => j.out.target === name);
    return { name, config: structuredClone(this.targetConfigs.get(name)!),
      available: !this.unavailable.has(name), unavailable_reason: this.unavailable.get(name) ?? null,
      running: jobs.filter((j) => ACTIVE.includes(j.out.state)).length,
      queued: jobs.filter((j) => j.out.state === "queued").length };
  }
}

/** The service's own form for local times in hold messages, for example "2026-11-24 20:00". */
function formatLocal(ms: number): string {
  const d = new Date(ms);
  const pad = (n: number) => n.toString().padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ` +
    `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
```

Run (in `web/app`): `npx vitest run src/api/mock`
Expected: PASS. (`Tests  14 passed`)

- [ ] **Step 5: Write the contract tests.** The first fails when the committed types fall behind the contract; the second validates every mock answer, every stored result and every live event against `docs/api/openapi.json`, and fails when the contract gains an operation the interface neither calls nor explains.

Create `web/app/src/api/schema.test.ts`:

```ts
// @vitest-environment node
import { readFileSync } from "node:fs";
import openapiTS, { astToString } from "openapi-typescript";
import { describe, expect, it } from "vitest";

const OPENAPI = new URL("../../../../docs/api/openapi.json", import.meta.url);

describe("the generated API types", () => {
  it("match docs/api/openapi.json (run npm run gen:api after the contract changes)", async () => {
    const generated = astToString(await openapiTS(OPENAPI));
    const committed = readFileSync(new URL("./schema.d.ts", import.meta.url), "utf8");
    expect(committed.endsWith(generated)).toBe(true);
  });
});
```

Create `web/app/src/api/contract.test.ts`:

```ts
// @vitest-environment node
// The mock API must answer exactly as the service's published contract says, so the interface
// built against the mock works against the service. Every response, and every live event, is
// validated against docs/api/openapi.json.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { Ajv2020 } from "ajv/dist/2020.js";
import addFormats from "ajv-formats";
import { beforeAll, describe, expect, it } from "vitest";
import { MockWorkbench } from "./mock/mockApi";
import { NOT_USED, OPERATIONS, type LiveEvent, type Operation } from "./port";
import { REQUIRED_SCHEMAS } from "./types";

const OPENAPI_PATH = fileURLToPath(new URL("../../../../docs/api/openapi.json", import.meta.url));
const document = JSON.parse(readFileSync(OPENAPI_PATH, "utf8")) as {
  paths: Record<string, Record<string, { responses: Record<string, {
    content?: Record<string, { schema: object }> }>; security?: Record<string, string[]>[];
    parameters?: { name: string; in: string }[] }>>;
  components: { schemas: Record<string, object> };
};

const ajv = new Ajv2020({ strict: false, allErrors: true });
addFormats.default(ajv);
ajv.addSchema(document as object, "openapi.json");

/** The schema of an operation's success response; null for a response without a body. */
function responseSchema(op: Operation): object | null {
  const { method, path, status } = OPERATIONS[op];
  const response = document.paths[path]?.[method]?.responses[String(status)];
  if (!response) throw new Error(`docs/api/openapi.json has no ${status} response for ${method} ${path}`);
  if (!response.content) return null;
  const schema = response.content["application/json"]?.schema;
  if (!schema) throw new Error(`the ${status} response of ${method} ${path} is not JSON`);
  return schema;
}

/** Point a schema taken out of the document at the document's own components. */
function rebase(schema: object): object {
  return JSON.parse(JSON.stringify(schema).replaceAll('"#/components/', '"openapi.json#/components/'));
}

function expectValid(schema: object | null, value: unknown, label: string): void {
  if (schema === null) {
    expect(value, `${label} answers without a body`).toBeUndefined();
    return;
  }
  const validate = ajv.compile(rebase(schema));
  const ok = validate(value);
  expect(ok, `${label}: ${ajv.errorsText(validate.errors)}`).toBe(true);
}

describe("the published contract", () => {
  it("defines every schema the interface relies on", () => {
    const missing = REQUIRED_SCHEMAS.filter((name) => !(name in document.components.schemas));
    expect(missing).toEqual([]);
  });

  it("has a route for every operation the interface calls", () => {
    for (const op of Object.keys(OPERATIONS) as Operation[]) {
      expect(() => responseSchema(op), op).not.toThrow();
    }
  });

  it("declares the session-key header on every operation a browser session can call", () => {
    // http.ts adds X-QCW-Session-Key to every request; the contract must expect it wherever a
    // browser session is accepted.
    const missing = Object.entries(document.paths).flatMap(([path, methods]) =>
      Object.entries(methods).filter(([, op]) => (op.security ?? []).some((s) => "browserSession" in s) &&
        !(op.parameters ?? []).some((p) => p.in === "header" && p.name === "X-QCW-Session-Key"))
        .map(([m]) => `${m} ${path}`));
    expect(missing).toEqual([]);
  });

  it("has no operation the interface neither calls nor explains", () => {
    const called = new Set(Object.values(OPERATIONS).map((o) => `${o.method} ${o.path}`));
    const unexplained = Object.entries(document.paths).flatMap(([path, methods]) =>
      Object.keys(methods).map((m) => `${m} ${path}`))
      .filter((key) => !called.has(key) && !(key in NOT_USED));
    expect(unexplained).toEqual([]);
  });
});

describe("the mock API answers as the contract says", () => {
  const clock = { t: Date.parse("2026-11-24T09:00:00Z"), now() { return this.t; } };
  const api = new MockWorkbench({ clock });
  const events: LiveEvent[] = [];
  api.subscribe((e) => events.push(e));
  const calls: Record<Operation, () => Promise<unknown>> = {
    health: () => api.health(),
    service: () => api.service(),
    projects: () => api.projects(),
    createProject: () => api.createProject({ name: "Contract check" }),
    registerProject: () => api.registerProject({ path: "~/elsewhere/old-project" }),
    project: () => api.project("prj-thesis"),
    submit: () => api.submit({ project: "prj-thesis", input_toml:
      '[calculation]\ntask = "opt-freq"\n\n[[molecule]]\nname = "water"\nsmiles = "O"\n',
      files: {}, target: "local", device: null, not_before: null, after: [], priority: 0,
      set_name: null }),
    jobs: () => api.jobs(),
    job: () => api.job("job-water"),
    result: () => api.result("job-water"),
    cancel: () => api.cancel("job-running"),
    setPriority: () => api.setPriority("job-after-tonight", 5),
    move: () => api.move("job-after-tonight", { to: "top" }),
    reschedule: () => api.reschedule("job-after-tonight", "2026-11-25T03:00:00Z"),
    rerun: () => api.rerun("job-water"),
    sets: () => api.sets("prj-thesis"),
    set: () => api.set("set-c2h4o"),
    cancelSet: () => api.cancelSet("set-c2h4o"),
    rescheduleSet: () => api.rescheduleSet("set-c2h4o", null),
    targets: () => api.targets(),
    patchTarget: () => api.patchTarget("local", { run_windows: ["mon-fri 20:00-07:00"] }),
    settings: () => api.settings(),
    patchSettings: () => api.patchSettings({ engine_image: "qcw-engine:0.1.0.dev0" }),
    setApprovalLimits: () => api.setApprovalLimits({ max_jobs_per_submission: 10, max_atoms: 80,
      targets_requiring_approval: [] }),
    approvals: () => api.approvals(),
    approve: () => api.approve("job-awaiting"),
    reject: async () => {
      const held = api.submitFromCommandLine("claude-code", [{ name: "big", atoms: 90 }]);
      return api.reject(held.jobs[0]!.job_id);
    },
    rebuildIndex: () => api.rebuildIndex(),
    setEmailPassword: async () => {
      await api.patchSettings({ notifications: { desktop: true, kinds: ["job_failed"],
        email: { smtp_host: "smtp.example.org", smtp_port: 587, security: "starttls",
          username: "researcher", from_address: "qcw@example.org",
          to_address: "researcher@example.org", include_names: false } } });
      return api.setEmailPassword("app-password");
    },
  };

  beforeAll(() => {
    expect(document.components.schemas.JobOut).toBeDefined();
  });

  for (const op of Object.keys(OPERATIONS) as Operation[]) {
    it(`${op} returns a ${OPERATIONS[op].method.toUpperCase()} ${OPERATIONS[op].path} response`, async () => {
      expectValid(responseSchema(op), await calls[op](), op);
    });
  }

  it("returns every stored demonstration result in the contract's shape", async () => {
    for (const id of ["job-water", "job-acetaldehyde", "job-vinyl-alcohol", "job-oxirane",
      "job-not-minimum", "job-scf-failed"]) {
      expectValid(responseSchema("result"), await api.result(id), id);
    }
  });

  it("sends live job events whose data is a JobOut", () => {
    clock.t += 10 * 60_000;
    api.tick();
    const jobs = events.filter((e) => e.kind === "job");
    expect(jobs.length).toBeGreaterThan(0);
    // JobMessage: the data line of an "event: job" message holds a JobOut.
    for (const e of jobs) {
      expectValid({ $ref: "#/components/schemas/JobMessage" }, { event: "job", id: e.id, data: e.job }, e.id);
    }
  });
});
```

Run (in `web/app`): `npx vitest run src/api/contract.test.ts src/api/schema.test.ts`
Expected: PASS. (`Tests  36 passed`)

- [ ] **Step 6: Write the service adapter.** A browser session needs the `qcw_session` cookie and the session key that the service's sign-in page stores in `sessionStorage` under `qcwSessionKey` (Plan 2b as of 2026-11-24: `qcw open` opens a private sign-in file that redeems the one-time code). The adapter reads the key in one place and sends it as `X-QCW-Session-Key` on every request. `EventSource` cannot send that header, so the adapter reads `GET /api/v1/events` with `fetch` and parses the stream, reopening it with `Last-Event-ID`.

Create `web/app/src/api/sse.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { parseSse, readSse, type SseMessage } from "./sse";

describe("the event stream reader", () => {
  it("reads job and resync messages and skips keep-alive comments", () => {
    expect(parseSse('id: e1:1\nevent: job\ndata: {"job_id":"a"}\n\n: keep-alive\n\nevent: resync\ndata: {}\n\nid: e1:2'))
      .toEqual({ messages: [{ id: "e1:1", event: "job", data: '{"job_id":"a"}' },
        { id: null, event: "resync", data: "{}" }], rest: "id: e1:2" });
  });

  it("joins a message that arrives split across chunks", async () => {
    const chunks = ['id: e1:4\nev', 'ent: job\ndata: {"n"', ':1}\n\n'];
    const body = new ReadableStream<Uint8Array>({ start(c) {
      for (const s of chunks) c.enqueue(new TextEncoder().encode(s));
      c.close();
    } });
    const seen: SseMessage[] = [];
    await readSse(body, (m) => seen.push(m), new AbortController().signal);
    expect(seen).toEqual([{ id: "e1:4", event: "job", data: '{"n":1}' }]);
  });
});
```

Create `web/app/src/api/http.test.ts`:

```ts
import { describe, expect, it, vi } from "vitest";
import { HttpWorkbench, pageBaseUrl, readSessionKey } from "./http";
import { ApiError, OPERATIONS, ServiceUnreachable, type LiveEvent, type Operation, type WorkbenchApi } from "./port";

const KEY = "k".repeat(43);

function answering(status: number, body: unknown, key: string | null = KEY) {
  const seen: Request[] = [];
  const fetchImpl = vi.fn(async (input: Request) => {
    seen.push(input);
    return new Response(status === 204 ? null : JSON.stringify(body), { status,
      headers: { "Content-Type": "application/json" } });
  });
  return { seen, api: new HttpWorkbench({ baseUrl: "http://127.0.0.1:8765",
    fetch: fetchImpl as unknown as typeof fetch, sessionKey: () => key }) };
}

/** One call of every operation, with arguments of the right shape. */
const CALLS: Record<Operation, (api: WorkbenchApi) => Promise<unknown>> = {
  health: (a) => a.health(), service: (a) => a.service(), projects: (a) => a.projects(),
  createProject: (a) => a.createProject({ name: "p" }), registerProject: (a) => a.registerProject({ path: "/p" }),
  project: (a) => a.project("p"), submit: (a) => a.submit({ project: "p", input_toml: "x", target: "local", priority: 0 }),
  jobs: (a) => a.jobs(), job: (a) => a.job("j"), result: (a) => a.result("j"), cancel: (a) => a.cancel("j"),
  setPriority: (a) => a.setPriority("j", 1), move: (a) => a.move("j", { to: "top" }),
  reschedule: (a) => a.reschedule("j", null), rerun: (a) => a.rerun("j"), sets: (a) => a.sets("p"),
  set: (a) => a.set("s"), cancelSet: (a) => a.cancelSet("s"), rescheduleSet: (a) => a.rescheduleSet("s", null),
  targets: (a) => a.targets(), patchTarget: (a) => a.patchTarget("local", {}), settings: (a) => a.settings(),
  patchSettings: (a) => a.patchSettings({}), setApprovalLimits: (a) => a.setApprovalLimits({ max_atoms: 50, max_jobs_per_submission: 20, targets_requiring_approval: [] }),
  approvals: (a) => a.approvals(), approve: (a) => a.approve("j"), reject: (a) => a.reject("j"),
  rebuildIndex: (a) => a.rebuildIndex(), setEmailPassword: (a) => a.setEmailPassword("pw"),
};

function streaming(text: string, status = 200) {
  return new Response(new ReadableStream<Uint8Array>({ start(c) {
    c.enqueue(new TextEncoder().encode(text));
    c.close();
  } }), { status, headers: { "Content-Type": "text/event-stream" } });
}

describe("the service adapter", () => {
  it("serves the API from the folder the page was loaded from", () => {
    expect(pageBaseUrl("http://127.0.0.1:8765/#/jobs")).toBe("http://127.0.0.1:8765");
    expect(pageBaseUrl("https://ood.example/rnode/n1/8765/index.html#/jobs")).toBe("https://ood.example/rnode/n1/8765");
  });

  it("reads the session key the sign-in page stored, and nothing else", () => {
    expect(readSessionKey({ getItem: (k) => (k === "qcwSessionKey" ? KEY : null) })).toBe(KEY);
    expect(readSessionKey({ getItem: () => { throw new Error("blocked"); } })).toBeNull();
  });

  it("sends the session key in a header on every operation, and never in the URL", async () => {
    for (const [op, call] of Object.entries(CALLS) as [Operation, (a: WorkbenchApi) => Promise<unknown>][]) {
      const { api, seen } = answering(OPERATIONS[op].status, {});
      await call(api);
      expect(seen[0]!.headers.get("X-QCW-Session-Key"), op).toBe(KEY);
      expect(seen[0]!.url, op).not.toContain(KEY);
    }
  });

  it("sends no session key when this tab has none", async () => {
    const { api, seen } = answering(401, { detail: "no credential" }, null);
    await expect(api.projects()).rejects.toMatchObject({ status: 401 });
    expect(seen[0]!.headers.has("X-QCW-Session-Key")).toBe(false);
  });

  it("sends each job state filter as its own query parameter", async () => {
    const { api, seen } = answering(200, []);
    await api.jobs({ project: "Thesis chapter 3", state: ["queued", "running"] });
    expect(seen[0]!.url).toBe("http://127.0.0.1:8765/api/v1/jobs?project=Thesis%20chapter%203&state=queued&state=running");
  });

  it("turns an error document into an ApiError with the service's own words", async () => {
    const { api } = answering(409, { detail: "job job-1 has no result (it is queued)" });
    await expect(api.result("job-1")).rejects.toEqual(new ApiError(409, "job job-1 has no result (it is queued)"));
  });

  it("joins FastAPI's request validation errors into one sentence", async () => {
    const { api } = answering(422, { detail: [{ loc: ["body", "priority"], msg: "Input should be a valid integer" }] });
    await expect(api.setPriority("job-1", 1)).rejects.toMatchObject({ status: 422,
      detail: "priority: Input should be a valid integer" });
  });

  it("reports a service that does not answer as unreachable", async () => {
    const api = new HttpWorkbench({ baseUrl: "http://127.0.0.1:8765", sessionKey: () => KEY,
      fetch: (async () => { throw new TypeError("Failed to fetch"); }) as unknown as typeof fetch });
    await expect(api.health()).rejects.toBeInstanceOf(ServiceUnreachable);
  });
});

describe("the live event stream", () => {
  it("reads job and resync messages with the session key, then reopens with the last event ID", async () => {
    const requests: { url: string; headers: Record<string, string> }[] = [];
    const fetchImpl = vi.fn(async (url: string, init: RequestInit) => {
      requests.push({ url, headers: init.headers as Record<string, string> });
      return requests.length === 1
        ? streaming('id: e1:4\nevent: job\ndata: {"job_id":"job-1"}\n\n: keep-alive\n\nevent: resync\ndata: {}\n\n')
        : new Promise<Response>(() => {}); // the second stream stays open
    });
    const api = new HttpWorkbench({ baseUrl: "http://127.0.0.1:8765", sessionKey: () => KEY, retryMs: 1,
      fetch: fetchImpl as unknown as typeof fetch });
    const events: LiveEvent[] = [];
    const stop = api.subscribe((e) => events.push(e));
    await vi.waitFor(() => expect(requests).toHaveLength(2));
    stop();
    expect(events).toEqual([{ kind: "link", state: "open" }, { kind: "job", id: "e1:4", job: { job_id: "job-1" } },
      { kind: "resync" }, { kind: "link", state: "retrying" }]);
    expect(requests[0]).toEqual({ url: "http://127.0.0.1:8765/api/v1/events",
      headers: { Accept: "text/event-stream", "X-QCW-Session-Key": KEY } });
    expect(requests[1]!.headers["Last-Event-ID"]).toBe("e1:4");
  });

  it("reports a signed-out tab without a request when it has no session key", async () => {
    const fetchImpl = vi.fn();
    const api = new HttpWorkbench({ baseUrl: "http://127.0.0.1:8765", sessionKey: () => null, retryMs: 60_000,
      fetch: fetchImpl as unknown as typeof fetch });
    const events: LiveEvent[] = [];
    const stop = api.subscribe((e) => events.push(e));
    await vi.waitFor(() => expect(events).toEqual([{ kind: "link", state: "signed-out" }]));
    stop();
    expect(fetchImpl).not.toHaveBeenCalled();
  });

  it("reports a signed-out tab when the service refuses the stream with 401", async () => {
    const api = new HttpWorkbench({ baseUrl: "http://127.0.0.1:8765", sessionKey: () => KEY, retryMs: 60_000,
      fetch: (async () => new Response('{"detail":"no"}', { status: 401 })) as unknown as typeof fetch });
    const events: LiveEvent[] = [];
    const stop = api.subscribe((e) => events.push(e));
    await vi.waitFor(() => expect(events).toEqual([{ kind: "link", state: "signed-out" }]));
    stop();
  });
});
```

Run (in `web/app`): `npx vitest run src/api/sse.test.ts src/api/http.test.ts`
Expected: FAIL: `Failed to resolve import "./sse"` and `"./http"`.

Create `web/app/src/api/sse.ts`:

```ts
// A reader for the service's Server-Sent Events stream (the EventMessage schema of
// docs/api/openapi.json). The browser's EventSource cannot send the X-QCW-Session-Key header a
// browser session needs, so the interface reads the stream with fetch and parses it here.

export interface SseMessage {
  id: string | null;
  event: string;
  data: string;
}

/** Split a stream's text into messages; returns the complete messages and the unfinished rest. */
export function parseSse(buffer: string): { messages: SseMessage[]; rest: string } {
  const messages: SseMessage[] = [];
  const text = buffer.replace(/\r\n?/g, "\n");
  const blocks = text.split("\n\n");
  const rest = blocks.pop() ?? "";
  for (const block of blocks) {
    let id: string | null = null;
    let event = "message";
    const data: string[] = [];
    for (const line of block.split("\n")) {
      if (line === "" || line.startsWith(":")) continue; // ": keep-alive" comments
      const colon = line.indexOf(":");
      const field = colon < 0 ? line : line.slice(0, colon);
      const value = colon < 0 ? "" : line.slice(colon + 1).replace(/^ /, "");
      if (field === "id") id = value;
      else if (field === "event") event = value;
      else if (field === "data") data.push(value);
    }
    if (data.length > 0 || event !== "message") messages.push({ id, event, data: data.join("\n") });
  }
  return { messages, rest };
}

/** Read a response body to its end, passing each message to `onMessage`. */
export async function readSse(body: ReadableStream<Uint8Array>, onMessage: (m: SseMessage) => void,
                              signal: AbortSignal): Promise<void> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (!signal.aborted) {
      const { done, value } = await reader.read();
      if (done) return;
      buffer += decoder.decode(value, { stream: true });
      const { messages, rest } = parseSse(buffer);
      buffer = rest;
      messages.forEach(onMessage);
    }
  } finally {
    reader.releaseLock();
  }
}
```

Create `web/app/src/api/http.ts`:

```ts
// The adapter that talks to the workbench service over its local HTTP API.
//
// A browser session needs two secrets (docs/decisions.md, "The local HTTP API trusts the token
// file and browser sessions"): the HttpOnly qcw_session cookie, which the browser attaches by
// itself, and the session key, which the service's sign-in page stores in sessionStorage under
// "qcwSessionKey". This file is the only place that reads the key, and it sends it in the
// X-QCW-Session-Key header of every request. The key never goes into a URL or into storage that outlives the tab.
import createClient, { type Middleware } from "openapi-fetch";
import { ApiError, ServiceUnreachable } from "./port";
import type { JobQuery, LinkState, LiveEvent, WorkbenchApi } from "./port";
import type { paths } from "./schema";
import { readSse } from "./sse";
import type {
  ApprovalLimits, HealthOut, JobOut, MoveIn, ProjectIn, ProjectOut, RebuildOut, RegisterIn,
  ResultOut, ServiceOut, SetOut, Settings, SettingsPatch, SubmissionIn, SubmissionOut, TargetOut,
  TargetPatch,
} from "./types";

export const SESSION_KEY_STORAGE = "qcwSessionKey";
export const SESSION_KEY_HEADER = "X-QCW-Session-Key";

/** The session key the sign-in page stored, or null when this tab has not been signed in. */
export function readSessionKey(storage: Pick<Storage, "getItem"> | null = safeSessionStorage()): string | null {
  try {
    const key = storage?.getItem(SESSION_KEY_STORAGE) ?? null;
    return key === "" ? null : key;
  } catch {
    return null; // storage can be blocked by browser settings
  }
}

function safeSessionStorage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.sessionStorage;
  } catch {
    return null;
  }
}

export interface HttpOptions {
  /** The service's address, for example http://127.0.0.1:8765; defaults to the page's folder. */
  baseUrl?: string;
  fetch?: typeof fetch;
  /** Where the session key comes from; defaults to this tab's sessionStorage. */
  sessionKey?: () => string | null;
  /** Milliseconds before reopening the event stream after it ended or failed. */
  retryMs?: number;
}

export function pageBaseUrl(href: string): string {
  const url = new URL(".", href.split("#")[0]);
  return url.href.replace(/\/$/, "");
}

function detailText(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // FastAPI's own request validation errors: [{loc, msg, type}, ...]
    return detail.map((d: { loc?: unknown[]; msg?: string }) =>
      `${(d.loc ?? []).filter((p) => p !== "body").join(".")}: ${d.msg ?? ""}`).join("; ");
  }
  return `the service answered with HTTP ${status}`;
}

export class HttpWorkbench implements WorkbenchApi {
  readonly kind = "service" as const;
  private readonly client;
  private readonly baseUrl: string;
  private readonly fetchImpl: typeof fetch;
  private readonly sessionKey: () => string | null;
  private readonly retryMs: number;

  constructor(options: HttpOptions = {}) {
    this.baseUrl = options.baseUrl ?? pageBaseUrl(window.location.href);
    this.fetchImpl = options.fetch ?? globalThis.fetch.bind(globalThis);
    this.sessionKey = options.sessionKey ?? (() => readSessionKey());
    this.retryMs = options.retryMs ?? 5000;
    this.client = createClient<paths>({ baseUrl: this.baseUrl, fetch: this.fetchImpl,
      credentials: "same-origin" });
    const withKey: Middleware = {
      onRequest: ({ request }) => {
        const key = this.sessionKey();
        if (key !== null) request.headers.set(SESSION_KEY_HEADER, key);
        return request;
      },
    };
    this.client.use(withKey);
  }

  private async call<T>(request: () => Promise<{ data?: unknown; error?: unknown; response: Response }>): Promise<T> {
    let outcome;
    try {
      outcome = await request();
    } catch (error) {
      throw new ServiceUnreachable(`the workbench service at ${this.baseUrl} is not answering ` +
        `(${(error as Error).message})`);
    }
    const { data, error, response } = outcome;
    if (!response.ok) throw new ApiError(response.status, detailText(error, response.status));
    return data as T;
  }

  health(): Promise<HealthOut> { return this.call(() => this.client.GET("/api/v1/health")); }
  service(): Promise<ServiceOut> { return this.call(() => this.client.GET("/api/v1/service")); }
  projects(): Promise<ProjectOut[]> { return this.call(() => this.client.GET("/api/v1/projects")); }
  createProject(body: ProjectIn): Promise<ProjectOut> {
    return this.call(() => this.client.POST("/api/v1/projects", { body }));
  }
  registerProject(body: RegisterIn): Promise<ProjectOut> {
    return this.call(() => this.client.POST("/api/v1/projects/register", { body }));
  }
  project(project: string): Promise<ProjectOut> {
    return this.call(() => this.client.GET("/api/v1/projects/{project}", { params: { path: { project } } }));
  }
  submit(body: SubmissionIn): Promise<SubmissionOut> {
    return this.call(() => this.client.POST("/api/v1/submissions", { body }));
  }
  jobs(query: JobQuery = {}): Promise<JobOut[]> {
    return this.call(() => this.client.GET("/api/v1/jobs", { params: { query } }));
  }
  job(job_id: string): Promise<JobOut> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}", { params: { path: { job_id } } }));
  }
  result(job_id: string): Promise<ResultOut> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/result", { params: { path: { job_id } } }));
  }
  cancel(job_id: string): Promise<JobOut> {
    return this.call(() => this.client.POST("/api/v1/jobs/{job_id}/cancel", { params: { path: { job_id } } }));
  }
  setPriority(job_id: string, priority: number): Promise<JobOut> {
    return this.call(() => this.client.POST("/api/v1/jobs/{job_id}/priority",
      { params: { path: { job_id } }, body: { priority } }));
  }
  move(job_id: string, body: MoveIn): Promise<JobOut> {
    return this.call(() => this.client.POST("/api/v1/jobs/{job_id}/move", { params: { path: { job_id } }, body }));
  }
  reschedule(job_id: string, not_before: string | null): Promise<JobOut> {
    return this.call(() => this.client.POST("/api/v1/jobs/{job_id}/reschedule",
      { params: { path: { job_id } }, body: { not_before } }));
  }
  rerun(job_id: string, target?: string): Promise<SubmissionOut> {
    return this.call(() => this.client.POST("/api/v1/jobs/{job_id}/rerun",
      { params: { path: { job_id } }, body: { target: target ?? null } }));
  }
  sets(project: string): Promise<SetOut[]> {
    return this.call(() => this.client.GET("/api/v1/sets", { params: { query: { project } } }));
  }
  set(set_id: string): Promise<SetOut> {
    return this.call(() => this.client.GET("/api/v1/sets/{set_id}", { params: { path: { set_id } } }));
  }
  cancelSet(set_id: string): Promise<SetOut> {
    return this.call(() => this.client.POST("/api/v1/sets/{set_id}/cancel", { params: { path: { set_id } } }));
  }
  rescheduleSet(set_id: string, not_before: string | null): Promise<SetOut> {
    return this.call(() => this.client.POST("/api/v1/sets/{set_id}/reschedule",
      { params: { path: { set_id } }, body: { not_before } }));
  }
  targets(): Promise<TargetOut[]> { return this.call(() => this.client.GET("/api/v1/targets")); }
  patchTarget(name: string, body: TargetPatch): Promise<TargetOut> {
    return this.call(() => this.client.PATCH("/api/v1/targets/{name}", { params: { path: { name } }, body }));
  }
  settings(): Promise<Settings> { return this.call(() => this.client.GET("/api/v1/settings")); }
  patchSettings(body: SettingsPatch): Promise<Settings> {
    return this.call(() => this.client.PATCH("/api/v1/settings", { body }));
  }
  setApprovalLimits(body: ApprovalLimits): Promise<Settings> {
    return this.call(() => this.client.PUT("/api/v1/settings/approval", { body }));
  }
  approvals(): Promise<JobOut[]> { return this.call(() => this.client.GET("/api/v1/approvals")); }
  approve(job_id: string): Promise<JobOut> {
    return this.call(() => this.client.POST("/api/v1/approvals/{job_id}/approve", { params: { path: { job_id } } }));
  }
  reject(job_id: string): Promise<JobOut> {
    return this.call(() => this.client.POST("/api/v1/approvals/{job_id}/reject", { params: { path: { job_id } } }));
  }
  rebuildIndex(): Promise<RebuildOut> { return this.call(() => this.client.POST("/api/v1/index/rebuild")); }
  async setEmailPassword(password: string): Promise<void> {
    await this.call(() => this.client.PUT("/api/v1/settings/email-password", { body: { password } }));
  }

  /**
   * Read GET /api/v1/events with fetch, so that the request carries the session key, and
   * reopen it after it ends or fails, sending the last event ID so that the service replays
   * what was missed (or answers "resync" when it cannot).
   */
  subscribe(listener: (event: LiveEvent) => void): () => void {
    const stop = new AbortController();
    const link = (state: LinkState) => listener({ kind: "link", state });
    let lastId: string | null = null;
    const wait = (ms: number) => new Promise<void>((resolve) => {
      const t = setTimeout(resolve, ms);
      stop.signal.addEventListener("abort", () => { clearTimeout(t); resolve(); }, { once: true });
    });
    const run = async () => {
      while (!stop.signal.aborted) {
        const key = this.sessionKey();
        if (key === null) {
          link("signed-out");
          await wait(this.retryMs);
          continue;
        }
        try {
          const headers: Record<string, string> = { Accept: "text/event-stream", [SESSION_KEY_HEADER]: key };
          if (lastId !== null) headers["Last-Event-ID"] = lastId;
          const response = await this.fetchImpl(`${this.baseUrl}/api/v1/events`,
            { headers, credentials: "same-origin", signal: stop.signal, cache: "no-store" });
          if (response.status === 401) {
            link("signed-out");
          } else if (!response.ok || response.body === null) {
            link("retrying");
          } else {
            link("open");
            await readSse(response.body, (m) => {
              if (m.event === "job") {
                if (m.id !== null) lastId = m.id;
                listener({ kind: "job", id: m.id ?? "", job: JSON.parse(m.data) as JobOut });
              } else if (m.event === "resync") {
                listener({ kind: "resync" });
              }
            }, stop.signal);
            if (!stop.signal.aborted) link("retrying");
          }
        } catch {
          if (stop.signal.aborted) return;
          link("retrying");
        }
        await wait(this.retryMs);
      }
    };
    void run();
    return () => stop.abort();
  }
}
```

Run (in `web/app`): `npx vitest run`
Expected: PASS: every test file so far. (`Tests  71 passed`)

Run (in `web/app`): `npm run typecheck`
Expected: No output, exit code 0.

- [ ] **Commit**

```bash
git add web/app/src/api web/app/src/schedule web/app/scripts/make_mock_results.py
git commit -m "Add the API client with a mock of the contract that returns stub-engine results, the service adapter, and the contract test"
```

---

### Task 3: The shell, the connection-state display, live updates and the job screens (the demonstration starts)

Build the window: the header with the always-visible connection-state display, the section list, keyboard shortcuts, live updates, the job list with live status, and the job detail with its holds, late-start reason, history and schedule controls. From this task on, `npm run dev` serves a navigable demonstration against the mock.

**Files:**
- Create: `web/app/index.html`, `web/app/src/main.tsx`, `web/app/src/styles/app.css`, `web/app/src/styles/tokens.css` (generated), `web/app/scripts/write-tokens-css.mjs`, `web/app/scripts/check-bundle.mjs`
- Create: `web/app/src/ui/` `tokens.ts`, `Icon.tsx`, `ConnectionBar.tsx`, `Badges.tsx`, `RowTable.tsx`, `shortcuts.ts`, `useNow.ts`; `web/app/src/chem/stub.ts`; `web/app/src/format/labels.ts`, `time.ts`; `web/app/src/live/connection.ts`, `LiveProvider.tsx`
- Create: `web/app/src/app/` `api-context.tsx`, `select-api.ts`, `Layout.tsx`, `DemoControls.tsx`, `router.tsx`; `web/app/src/screens/JobsScreen.tsx`, `JobScreen.tsx`
- Modify: `web/app/package.json` (scripts)
- Test: `web/app/src/ui/tokens.test.ts`, `tokensCss.test.ts`, `RowTable.test.tsx`, `shortcuts.test.ts`; `web/app/src/format/time.test.ts`; `web/app/src/live/connection.test.ts`, `LiveProvider.test.ts`

**Interfaces:**
- Consumes: `WorkbenchApi`, `MockWorkbench`, `HttpWorkbench`, `LiveEvent`, `LinkState` (Task 2).
- Produces: `useApi()`, `ApiProvider`; `LiveProvider`, `useLink()`, `LinkStore`, `applyEvent(...)`; `serviceView`, `targetView`, `ConnectionView`; `ConnectionBar`, `useConnectionViews()`, `worstTone()`; `StateBadge`, `Confirmed`, `NotMinimum`, `ProvisionalNote`, `GasPhaseNote`, `HoldList`, `StubNotice`, `ErrorNote`; `RowTable`, `Column`; `Icon`; `SHORTCUTS`, `shortcutHandler`; `useNow`; `themeCss()`, `contrast()`; `isStub(result)`, `STUB_NOTICE`, `STUB_ENGINE_KEY`.
- Produces: the labels and time formats of `format/`; `makeRouter()` with `/`, `/jobs`, `/jobs/$jobId`; `JobTable`, `jobMatches`; the `NAV` list in `Layout.tsx`, which later tasks extend.

- [ ] **Step 1: Write the failing tests for the theme, times, connection state, live updates, the keyboard table and the shortcuts.** Readable contrast is tested: every text colour reaches WCAG 2.2's 4.5:1 and control borders 3:1 in both themes. The service's Content-Security-Policy allows stylesheets from the service only, so the theme is a generated file, kept in step with `tokens.ts` by a test.

Create `web/app/src/ui/tokens.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { contrast, DARK, LIGHT, type Theme } from "./tokens";

// WCAG 2.2: 4.5:1 for body text (1.4.3) and 3:1 for icons, borders of controls and focus
// indicators (1.4.11).
function failures(t: Theme): string[] {
  const text: [keyof Theme, keyof Theme][] = [
    ["text", "bg"], ["text", "panel"], ["text", "panelAlt"], ["textMuted", "panel"],
    ["textMuted", "panelAlt"], ["textMuted", "bg"], ["accent", "panel"], ["accentText", "accent"],
    ["ok", "okBg"], ["busy", "busyBg"], ["warning", "warningBg"], ["error", "errorBg"],
    ["ok", "panel"], ["warning", "panel"], ["error", "panel"], ["busy", "panel"],
  ];
  const graphics: [keyof Theme, keyof Theme][] = [["control", "panel"], ["control", "panelAlt"], ["control", "bg"], ["accent", "bg"]];
  return [
    ...text.filter(([a, b]) => contrast(t[a], t[b]) < 4.5).map(([a, b]) => `${a} on ${b}: ${contrast(t[a], t[b]).toFixed(2)}`),
    ...graphics.filter(([a, b]) => contrast(t[a], t[b]) < 3).map(([a, b]) => `${a} on ${b}: ${contrast(t[a], t[b]).toFixed(2)}`),
  ];
}

describe("readable contrast", () => {
  it("computes the WCAG ratio of black on white as 21", () => {
    expect(contrast("#000000", "#ffffff")).toBeCloseTo(21, 5);
  });
  it("gives every text colour of the light theme at least 4.5:1 and every control border 3:1", () => {
    expect(failures(LIGHT)).toEqual([]);
  });
  it("gives every text colour of the dark theme at least 4.5:1 and every control border 3:1", () => {
    expect(failures(DARK)).toEqual([]);
  });
});
```

Create `web/app/src/ui/tokensCss.test.ts`:

```ts
// @vitest-environment node
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { themeCss } from "./tokens";

describe("the theme stylesheet", () => {
  it("matches the colours in tokens.ts (run node scripts/write-tokens-css.mjs after a change)", () => {
    const css = readFileSync(new URL("../styles/tokens.css", import.meta.url), "utf8");
    expect(css).toBe("/* Generated by scripts/write-tokens-css.mjs from src/ui/tokens.ts; do not edit. */\n" + themeCss());
  });
});
```

Create `web/app/src/format/time.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { formatAgo, formatDuration, formatLocal, fromLocalInput, toLocalInput } from "./time";

describe("times", () => {
  it("shows a time in local time in the service's own form", () => {
    expect(formatLocal(new Date(2026, 10, 24, 20, 0).toISOString())).toBe("2026-11-24 20:00");
  });
  it("turns a datetime-local value into UTC and back", () => {
    const iso = fromLocalInput("2026-11-24T20:30");
    expect(iso).toBe(new Date(2026, 10, 24, 20, 30).toISOString().replace(".000Z", "Z"));
    expect(toLocalInput(iso)).toBe("2026-11-24T20:30");
  });
  it("says how long ago a job was last confirmed", () => {
    const now = Date.parse("2026-11-24T09:00:00Z");
    expect(formatAgo("2026-11-24T08:59:30Z", now)).toBe("just now");
    expect(formatAgo("2026-11-24T08:56:00Z", now)).toBe("4 min ago");
    expect(formatAgo("2026-11-24T06:00:00Z", now)).toBe("3 h ago");
  });
  it("writes a run time in minutes and seconds", () => {
    expect(formatDuration("2026-11-24T02:00:00Z", "2026-11-24T02:03:12Z")).toBe("3 min 12 s");
  });
});
```

Create `web/app/src/live/connection.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import type { TargetOut } from "../api/types";
import { serviceView, targetView } from "./connection";

const local: TargetOut = { name: "local", available: true, unavailable_reason: null, running: 1,
  queued: 2, config: { name: "local", kind: "local-docker", max_concurrent: 1, cpus_per_job: null,
    gpu_devices: null, run_windows: [], min_free_disk_mb: 1024 } };
const at = new Date(2026, 10, 24, 20, 5, 9).getTime();

describe("the connection-state display", () => {
  it("gives every state its own icon and label, so that colour is never the only signal", () => {
    const views = [serviceView("open", at), serviceView("connecting", null),
      serviceView("retrying", at), serviceView("signed-out", at), targetView(local, "open", at),
      targetView({ ...local, running: 0 }, "open", at), targetView({ ...local, available: false }, "open", at),
      targetView(local, "retrying", at)];
    expect(views.every((v) => v.label.length > 0 && v.tooltip.length > 0)).toBe(true);
    // Each tone always comes with the same icon shape, and no two states share a label.
    const iconsByTone = new Map<string, Set<string>>();
    for (const v of views) iconsByTone.set(v.tone, (iconsByTone.get(v.tone) ?? new Set()).add(v.icon));
    expect(Object.fromEntries([...iconsByTone].map(([tone, icons]) => [tone, [...icons].sort()])))
      .toEqual({ ok: ["check"], busy: ["sync"], warning: ["alert", "sync"], error: ["cross", "key"] });
    expect(new Set(views.map((v) => v.label)).size).toBe(views.length);
  });

  it("says that jobs keep running while the link to the service is down", () => {
    expect(serviceView("retrying", at).tooltip).toBe("The window lost its link to the workbench " +
      "service and retries every few seconds. Jobs keep running, and no job is marked failed " +
      "because of this. The states shown were last confirmed at 20:05:09. If the service " +
      "stopped, start it with qcw service start.");
  });

  it("names the reason a target is unavailable and what happens to its jobs", () => {
    const view = targetView({ ...local, available: false,
      unavailable_reason: "Docker Desktop is not running" }, "open", at);
    expect([view.tone, view.icon, view.label]).toEqual(["error", "cross", "Unavailable"]);
    expect(view.tooltip).toBe("Docker Desktop is not running. Queued jobs wait, and running jobs " +
      "keep their last known state until the target can be reached again; no job is marked " +
      "failed because of this. 1 running and 2 queued; at most 1 at once.");
  });

  it("shows a target as unknown, with the last check, while the service cannot be reached", () => {
    expect(targetView(local, "retrying", at)).toMatchObject({ tone: "warning", label: "Unknown",
      tooltip: "The window cannot reach the workbench service, so the state of target local is " +
        "shown as last known, from 20:05:09." });
  });

  it("tells a signed-out browser to run qcw open", () => {
    expect(serviceView("signed-out", null).tooltip).toMatch(/Run qcw open in a terminal/);
  });
});
```

Create `web/app/src/live/LiveProvider.test.ts`:

```ts
import { QueryClient } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { applyEvent, LinkStore } from "./LiveProvider";

describe("live updates", () => {
  it("puts a job event's job into the cache and refreshes the lists", async () => {
    const client = new QueryClient();
    const store = new LinkStore(() => 1000);
    const refresh = vi.fn();
    const job = await new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } })
      .job("job-tonight");
    applyEvent({ kind: "job", id: "e1:9", job }, client, store, refresh);
    expect(client.getQueryData(["job", "job-tonight"])).toEqual(job);
    expect(refresh).toHaveBeenCalledOnce();
    expect(store.get().lastHeard).toBe(1000);
  });

  it("refreshes everything when the service asks for a resync", () => {
    const client = new QueryClient();
    const spy = vi.spyOn(client, "invalidateQueries");
    applyEvent({ kind: "resync" }, client, new LinkStore(), () => {});
    expect(spy).toHaveBeenCalledWith();
  });

  it("refreshes everything when the link comes back, and keeps the last time it was heard", () => {
    const client = new QueryClient();
    const spy = vi.spyOn(client, "invalidateQueries");
    let now = 1000;
    const store = new LinkStore(() => now);
    applyEvent({ kind: "link", state: "open" }, client, store, () => {});
    now = 5000;
    applyEvent({ kind: "link", state: "retrying" }, client, store, () => {});
    expect(store.get()).toEqual({ link: "retrying", lastHeard: 1000 });
    applyEvent({ kind: "link", state: "open" }, client, store, () => {});
    expect(spy).toHaveBeenCalledTimes(2);
    expect(store.get()).toEqual({ link: "open", lastHeard: 5000 });
  });
});
```

Create `web/app/src/ui/RowTable.test.tsx`:

```tsx
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { RowTable } from "./RowTable";

const rows = [{ id: "a" }, { id: "b" }, { id: "c" }];

describe("a keyboard table", () => {
  it("moves between rows with the arrow keys and opens one with Enter", async () => {
    const open = vi.fn();
    render(<RowTable rows={rows} rowKey={(r) => r.id} label="Rows" empty="none" onOpen={open}
      columns={[{ header: "ID", cell: (r) => r.id }]} />);
    const user = userEvent.setup();
    await user.tab();
    expect(document.activeElement?.textContent).toBe("a");
    await user.keyboard("{ArrowDown}{ArrowDown}{ArrowDown}");
    expect(document.activeElement?.textContent).toBe("c");
    await user.keyboard("{Home}{Enter}");
    expect(open).toHaveBeenCalledWith({ id: "a" });
  });

  it("keeps only one row in the tab order", () => {
    render(<RowTable rows={rows} rowKey={(r) => r.id} label="Rows" empty="none"
      columns={[{ header: "ID", cell: (r) => r.id }]} />);
    const tabbable = screen.getAllByRole("row").filter((r) => r.getAttribute("tabindex") === "0");
    expect(tabbable).toHaveLength(1);
  });

  it("says so when there are no rows", () => {
    render(<RowTable rows={[]} rowKey={() => ""} label="Rows" empty="No jobs yet." columns={[]} />);
    expect(screen.getByText("No jobs yet.")).toBeTruthy();
  });
});
```

Create `web/app/src/ui/shortcuts.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { shortcutHandler, type Shortcut } from "./shortcuts";

function press(handler: (e: KeyboardEvent) => void, key: string, target?: HTMLElement) {
  const event = new KeyboardEvent("keydown", { key, cancelable: true });
  Object.defineProperty(event, "target", { value: target ?? document.body });
  handler(event);
  return event;
}

describe("keyboard shortcuts", () => {
  it("opens the jobs list with g then j", () => {
    const ran: Shortcut[] = [];
    const handler = shortcutHandler((s) => ran.push(s));
    press(handler, "g");
    expect(press(handler, "j").defaultPrevented).toBe(true);
    expect(ran.map((s) => s.to)).toEqual(["/jobs"]);
  });

  it("starts a new job with n", () => {
    const ran: Shortcut[] = [];
    press(shortcutHandler((s) => ran.push(s)), "n");
    expect(ran.map((s) => s.to)).toEqual(["/submit"]);
  });

  it("never fires while the researcher types in a field", () => {
    const ran: Shortcut[] = [];
    const handler = shortcutHandler((s) => ran.push(s));
    const input = document.createElement("input");
    press(handler, "n", input);
    press(handler, "?", input);
    expect(ran).toEqual([]);
  });

  it("forgets a started sequence after another key", () => {
    const ran: Shortcut[] = [];
    const handler = shortcutHandler((s) => ran.push(s));
    press(handler, "g");
    press(handler, "x");
    press(handler, "j");
    expect(ran).toEqual([]);
  });
});
```

Run (in `web/app`): `npx vitest run src/ui src/format src/live`
Expected: FAIL: each file fails to resolve the module it tests.

- [ ] **Step 2: Write the theme and generate its stylesheet.**

Create `web/app/src/ui/tokens.ts`:

```ts
// The workbench's own colours, for a light and a dark theme. tokens.test.ts checks every text
// and icon pair against WCAG 2.2 contrast ratios, so readable contrast is a tested property.

export interface Theme {
  bg: string; // page background
  panel: string; // panels and tables
  panelAlt: string; // alternate table rows, panel headers
  border: string; // dividers between rows and panels (decorative)
  control: string; // borders of inputs and buttons, at least 3:1 against panels
  text: string;
  textMuted: string;
  accent: string; // links, focus ring, primary buttons
  accentText: string; // text on accent
  ok: string;
  busy: string;
  warning: string;
  error: string;
  okBg: string;
  busyBg: string;
  warningBg: string;
  errorBg: string;
}

export const LIGHT: Theme = {
  bg: "#eef1f4", panel: "#ffffff", panelAlt: "#f5f7f9", border: "#c3cbd3", control: "#6b7785",
  text: "#14202b", textMuted: "#4a5866", accent: "#0b5c8a", accentText: "#ffffff",
  ok: "#1d6b33", busy: "#0b5c8a", warning: "#8a4b00", error: "#b0201b",
  okBg: "#e3f2e7", busyBg: "#e1eef7", warningBg: "#fdf0dc", errorBg: "#fbe5e4",
};

export const DARK: Theme = {
  bg: "#11171d", panel: "#19212a", panelAlt: "#1f2933", border: "#3a4754", control: "#7f8c99",
  text: "#e6edf3", textMuted: "#a9b6c3", accent: "#6cb8e6", accentText: "#0a1620",
  ok: "#6fd18a", busy: "#6cb8e6", warning: "#f2b45a", error: "#ff8a80",
  okBg: "#15301f", busyBg: "#132a3a", warningBg: "#33260f", errorBg: "#3a1a19",
};

function vars(t: Theme): string {
  return Object.entries(t).map(([k, v]) => `--${k.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}: ${v};`).join(" ");
}

/** The CSS custom properties of both themes; the dark one follows the system setting. */
export function themeCss(): string {
  return `:root { ${vars(LIGHT)} color-scheme: light; }\n` +
    `@media (prefers-color-scheme: dark) { :root { ${vars(DARK)} color-scheme: dark; } }\n`;
}

function channel(c: number): number {
  const s = c / 255;
  return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
}

function luminance(hex: string): number {
  const n = Number.parseInt(hex.slice(1), 16);
  return 0.2126 * channel((n >> 16) & 255) + 0.7152 * channel((n >> 8) & 255) + 0.0722 * channel(n & 255);
}

/** The WCAG 2.2 contrast ratio of two colours. */
export function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
}
```

Create `web/app/scripts/write-tokens-css.mjs`:

```js
// Write src/styles/tokens.css from src/ui/tokens.ts: node scripts/write-tokens-css.mjs
// The service's Content-Security-Policy allows stylesheets from the service only (style-src
// 'self'), so the theme is a file in the bundle, never a <style> element made at run time.
import { mkdirSync, writeFileSync } from "node:fs";
import { themeCss } from "../src/ui/tokens.ts";

mkdirSync(new URL("../src/styles/", import.meta.url), { recursive: true });
writeFileSync(new URL("../src/styles/tokens.css", import.meta.url),
  "/* Generated by scripts/write-tokens-css.mjs from src/ui/tokens.ts; do not edit. */\n" + themeCss());
```

Run (in `web/app`): `node scripts/write-tokens-css.mjs`
Expected: Writes `src/styles/tokens.css`.

- [ ] **Step 3: Write the formats, the labels, the stand-in label and the connection-state rules.** Where the command line prints a marking, `labels.ts` uses its words. `chem/stub.ts` recognises a stub-engine result the way `core/result.py`'s `is_stub` does.

Create `web/app/src/format/time.ts`:

```ts
// Times in the interface: the service sends ISO 8601 times with an offset, and the interface
// shows them in the computer's local time, as the service's own hold messages do.

const pad = (n: number) => n.toString().padStart(2, "0");

/** "2026-11-24 20:00", local time. */
export function formatLocal(iso: string): string {
  const d = new Date(iso);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** "20:00:05", local time, for times on the current day such as the last check. */
export function formatClock(ms: number): string {
  const d = new Date(ms);
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

/** "just now", "4 min ago", "3 h ago" or "2 days ago". */
export function formatAgo(iso: string, now: number): string {
  const seconds = Math.max(0, Math.round((now - Date.parse(iso)) / 1000));
  if (seconds < 45) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 36) return `${hours} h ago`;
  return `${Math.round(hours / 24)} days ago`;
}

/** The value of an <input type="datetime-local"> for an ISO time, in local time. */
export function toLocalInput(iso: string): string {
  return formatLocal(iso).replace(" ", "T");
}

/** An ISO time (UTC) for the value of an <input type="datetime-local">, read as local time. */
export function fromLocalInput(value: string): string {
  const [date, time] = value.split("T");
  const [y, m, d] = date!.split("-").map(Number);
  const [hh, mm] = time!.split(":").map(Number);
  return new Date(y!, m! - 1, d!, hh!, mm!).toISOString().replace(".000Z", "Z");
}

/** The duration between two ISO times, such as "3 min 12 s". */
export function formatDuration(fromIso: string, toIso: string): string {
  const s = Math.max(0, Math.round((Date.parse(toIso) - Date.parse(fromIso)) / 1000));
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m} min ${s % 60} s`;
  return `${Math.floor(m / 60)} h ${m % 60} min`;
}
```

Create `web/app/src/format/labels.ts`:

```ts
// The words the interface uses for job states, holds, routes and chemistry markings. Where the
// command line prints a marking, the interface prints the same words (spec section 4, "Same
// chemistry checks").
import type { HoldCode, JobOut, JobState } from "../api/types";

export const STATE_LABEL: Record<JobState, string> = {
  queued: "Queued",
  submitted: "Submitted",
  running: "Running",
  finished: "Finished",
  failed: "Failed",
  cancelled: "Cancelled",
};

export const STATE_HELP: Record<JobState, string> = {
  queued: "Waiting in the workbench's queue for its target.",
  submitted: "Handed to the target, which will start it.",
  running: "The engine is running the calculation.",
  finished: "The calculation ended and wrote its result; the outcome says whether it succeeded.",
  failed: "The job produced no usable result.",
  cancelled: "The job was cancelled.",
};

export const HOLD_LABEL: Record<HoldCode, string> = {
  awaiting_approval: "Waiting for approval",
  dependency: "Waiting for another job",
  start_time: "Scheduled",
  run_window: "Outside the run window",
  target_unavailable: "Target unavailable",
  disk_low: "Disk nearly full",
  target_full: "Waiting for a free slot",
  gpu_busy: "Waiting for a GPU",
};

/** The command line's own sentence (cli/main.py) for the defaults a job did not set. */
export function provisionalLine(keys: readonly string[]): string {
  return `Provisional defaults (pending expert review): ${keys.join(", ")}.`;
}

export const GAS_PHASE = "All results are gas-phase values.";

/** The command line's marking for a structure that is not a minimum (cli/main.py). */
export function notMinimumLabel(imaginaryCount: number | null): string {
  return "NOT A MINIMUM" + (imaginaryCount ? ": imaginary frequencies present" : "");
}

export const NOT_MINIMUM_HELP =
  "This structure is not a minimum on the potential-energy surface: it has imaginary " +
  "frequencies or a residual gradient above the optimiser's thresholds. Its frequencies may " +
  "be unreliable, it has no thermochemistry, and it should not be reported as an optimised " +
  "structure. Re-optimise it, for example from a slightly displaced geometry, and repeat the " +
  "frequency calculation.";

export function submittedBy(job: Pick<JobOut, "route" | "actor">): string {
  const where = job.route === "cli" ? "the command line" : "the interface";
  return job.actor ? `Submitted from ${where} by ${job.actor}` : `Submitted from ${where}`;
}

export const TASK_LABEL: Record<JobOut["task"], string> = {
  "single-point": "Single point",
  opt: "Optimisation",
  freq: "Frequencies",
  "opt-freq": "Optimisation then frequencies",
};

/** The outcome-aware status a researcher reads first. */
export function jobStatusText(job: JobOut): string {
  if (job.state === "finished") return job.outcome === "failed" ? "Finished: calculation failed" : "Finished";
  if (job.state === "queued" && job.holds.length > 0) return HOLD_LABEL[job.holds[0]!.code];
  return STATE_LABEL[job.state];
}
```

Create `web/app/src/chem/stub.ts`:

```ts
// Results from the workbench's stub engine hold stand-in values: the engine wrote them to show
// how the app works, and no calculation was run (core/result.py, is_stub). The interface labels
// every such result and never shows citations for it.
import type { Result } from "../api/types";

/** The key the stub engine writes into a result's engine versions (core/result.py). */
export const STUB_ENGINE_KEY = "stub-engine";

export const STUB_NOTICE = "Stand-in data: no calculation was run. The workbench's stub engine " +
  "wrote these values to show how the app works; they must not be reported as results.";

export function isStub(result: Pick<Result, "provenance">): boolean {
  return STUB_ENGINE_KEY in result.provenance.engine_versions;
}
```

Create `web/app/src/live/connection.ts`:

```ts
// What the connection-state display shows (spec section 3): for the service link and for each
// compute target, a tone (which sets the colour), an icon, a text label and a tooltip that says
// what happens next. Colour never carries the meaning alone: every tone has its own icon shape
// and label. Plan 3 adds SSH and Slurm targets with "connecting", "disconnected" and "waiting
// for authentication"; they are added here as new cases of targetView.
import type { LinkState } from "../api/port";
import type { TargetOut } from "../api/types";
import { formatClock } from "../format/time";

export type Tone = "ok" | "busy" | "warning" | "error";
export type IconName = "check" | "sync" | "alert" | "cross" | "key";

export interface ConnectionView {
  key: string;
  name: string;
  tone: Tone;
  icon: IconName;
  label: string;
  tooltip: string;
}

/** The link between this browser and the service: "connecting" until the first answer. */
export type ServiceLink = LinkState | "connecting";

export function serviceView(link: ServiceLink, lastHeard: number | null): ConnectionView {
  const since = lastHeard === null ? "" : ` The states shown were last confirmed at ${formatClock(lastHeard)}.`;
  switch (link) {
    case "open":
      return { key: "service", name: "Workbench service", tone: "ok", icon: "check", label: "Live",
        tooltip: "This window receives job changes as they happen." };
    case "connecting":
      return { key: "service", name: "Workbench service", tone: "busy", icon: "sync", label: "Connecting",
        tooltip: "The window is opening its link to the workbench service on this computer." };
    case "retrying":
      return { key: "service", name: "Workbench service", tone: "warning", icon: "sync",
        label: "Reconnecting",
        tooltip: "The window lost its link to the workbench service and retries every few seconds. " +
          "Jobs keep running, and no job is marked failed because of this." + since +
          " If the service stopped, start it with qcw service start." };
    case "signed-out":
      return { key: "service", name: "Workbench service", tone: "error", icon: "key", label: "Signed out",
        tooltip: "This browser is not signed in to the workbench. Run qcw open in a terminal to sign " +
          "it in. Jobs keep running in the meantime." };
  }
}

export function targetView(target: TargetOut, link: ServiceLink, lastHeard: number | null): ConnectionView {
  const name = `Target ${target.name}`;
  if (link !== "open") {
    return { key: target.name, name, tone: "warning", icon: "alert", label: "Unknown",
      tooltip: `The window cannot reach the workbench service, so the state of target ${target.name} ` +
        "is shown as last known" + (lastHeard === null ? "." : `, from ${formatClock(lastHeard)}.`) };
  }
  const load = `${target.running} running and ${target.queued} queued; at most ` +
    `${target.config.max_concurrent} at once.`;
  if (!target.available) {
    const reason = target.unavailable_reason ?? `target ${target.name} cannot be reached`;
    return { key: target.name, name, tone: "error", icon: "cross", label: "Unavailable",
      tooltip: `${reason}. Queued jobs wait, and running jobs keep their last known state until ` +
        "the target can be reached again; no job is marked failed because of this. " + load };
  }
  return { key: target.name, name, tone: target.running > 0 ? "busy" : "ok",
    icon: target.running > 0 ? "sync" : "check", label: target.running > 0 ? "Running" : "Ready",
    tooltip: `Target ${target.name} can start jobs. ${load}` };
}
```

Create `web/app/src/live/LiveProvider.tsx`:

```tsx
// Keeps every screen current: job events from the service update the cached job at once and
// refresh the lists that contain it; a resync request, or a link that comes back, refreshes
// everything, so a screen never keeps showing a state the service has moved past.
import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useMemo, useSyncExternalStore, type ReactNode } from "react";
import type { LiveEvent, WorkbenchApi } from "../api/port";
import type { ServiceLink } from "./connection";

export interface LinkSnapshot {
  link: ServiceLink;
  /** When the window last heard from the service (ms since 1970), or null before the first time. */
  lastHeard: number | null;
}

export class LinkStore {
  private snapshot: LinkSnapshot = { link: "connecting", lastHeard: null };
  private listeners = new Set<() => void>();
  constructor(private readonly now: () => number = Date.now) {}
  get = (): LinkSnapshot => this.snapshot;
  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };
  set(next: Partial<LinkSnapshot>): void {
    this.snapshot = { ...this.snapshot, ...next };
    for (const l of this.listeners) l();
  }
  heard(): void {
    this.set({ lastHeard: this.now() });
  }
}

/** Lists whose contents change when any job changes. */
export const LIST_KEYS = [["jobs"], ["approvals"], ["targets"], ["sets"], ["set"], ["service"]] as const;

export function applyEvent(event: LiveEvent, client: QueryClient, store: LinkStore,
                           refreshLists: () => void): void {
  if (event.kind === "link") {
    const wasOpen = store.get().link === "open";
    store.set({ link: event.state });
    if (event.state === "open") {
      store.heard();
      if (!wasOpen) void client.invalidateQueries();
    }
    return;
  }
  store.heard();
  if (event.kind === "resync") {
    void client.invalidateQueries();
    return;
  }
  client.setQueryData(["job", event.job.job_id], event.job);
  if (event.job.result_available) void client.invalidateQueries({ queryKey: ["result", event.job.job_id] });
  refreshLists();
}

const LinkContext = createContext<LinkStore | null>(null);

export function LiveProvider({ api, children, store }: { api: WorkbenchApi; children: ReactNode;
  store?: LinkStore }) {
  const client = useQueryClient();
  const links = useMemo(() => store ?? new LinkStore(), [store]);
  useEffect(() => {
    let pending: ReturnType<typeof setTimeout> | null = null;
    const refreshLists = () => {
      if (pending !== null) return;
      pending = setTimeout(() => {
        pending = null;
        for (const key of LIST_KEYS) void client.invalidateQueries({ queryKey: [...key] });
      }, 200);
    };
    const stop = api.subscribe((event) => applyEvent(event, client, links, refreshLists));
    return () => {
      stop();
      if (pending !== null) clearTimeout(pending);
    };
  }, [api, client, links]);
  return <LinkContext.Provider value={links}>{children}</LinkContext.Provider>;
}

export function useLink(): LinkSnapshot {
  const store = useContext(LinkContext);
  if (store === null) throw new Error("useLink needs a LiveProvider");
  return useSyncExternalStore(store.subscribe, store.get);
}
```

- [ ] **Step 4: Write the shared interface parts.** The connection bar shows one chip for the service link and one for each target, with colour, icon, label and a tooltip on hover and on keyboard focus; the header's lower edge takes the colour of the worst state. Task 6 makes the chips links to the targets page.

Create `web/app/src/ui/Icon.tsx`:

```tsx
// The workbench's own line icons, drawn on a 16-unit grid. Each connection tone has a distinct
// shape, so the state reads without colour.
import type { IconName } from "../live/connection";

type Name = IconName | "flask" | "list" | "plus" | "shield" | "server" | "gear" | "folder" | "keyboard";

const PATHS: Record<Name, string> = {
  check: "M3 8.5l3 3 7-7",
  sync: "M13 5.5A5.5 5.5 0 0 0 3.2 6M3 10.5A5.5 5.5 0 0 0 12.8 10M13 2.5v3h-3M3 13.5v-3h3",
  alert: "M8 2l6.5 11.5h-13zM8 6.5v3.5M8 12v.5",
  cross: "M4 4l8 8M12 4l-8 8",
  key: "M6.5 9.5a3 3 0 1 1 2-2l5 5v1.5h-1.5l-.5-.5v-1h-1v-1h-1z",
  flask: "M6 2h4M7 2v4l-4 7.5h10L9 6V2",
  list: "M5 4h9M5 8h9M5 12h9M2 4h.5M2 8h.5M2 12h.5",
  plus: "M8 3v10M3 8h10",
  shield: "M8 2l5 2v4c0 3-2.5 5-5 6-2.5-1-5-3-5-6V4z",
  server: "M2.5 3h11v4h-11zM2.5 9h11v4h-11zM5 5h.5M5 11h.5",
  gear: "M8 5.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5zM8 1.5v2M8 12.5v2M1.5 8h2M12.5 8h2M3.4 3.4l1.4 1.4M11.2 11.2l1.4 1.4M3.4 12.6l1.4-1.4M11.2 4.8l1.4-1.4",
  folder: "M1.5 4h5l1.5 1.5h6.5v7.5h-13z",
  keyboard: "M1.5 4.5h13v7h-13zM4 7h.5M6.5 7h.5M9 7h.5M11.5 7h.5M4.5 9.5h7",
};

export function Icon({ name, label }: { name: Name; label?: string }) {
  return (
    <svg className="icon" viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor"
      strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"
      role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true}>
      <path d={PATHS[name]} />
    </svg>
  );
}
```

Create `web/app/src/ui/ConnectionBar.tsx`:

```tsx
// The always-visible connection-state display (spec section 3): one chip for the link to the
// service and one for each compute target, each with colour, icon, text label and a tooltip
// that appears on hover and on keyboard focus. The header's lower edge takes the colour of the
// worst state, so a problem is visible from anywhere on the page.
import { useQuery } from "@tanstack/react-query";
import { useId } from "react";
import { useApi } from "../app/api-context";
import { serviceView, targetView, type ConnectionView, type Tone } from "../live/connection";
import { useLink } from "../live/LiveProvider";
import { Icon } from "./Icon";

const RANK: Record<Tone, number> = { ok: 0, busy: 1, warning: 2, error: 3 };

export function worstTone(views: readonly ConnectionView[]): Tone {
  return views.reduce<Tone>((worst, v) => (RANK[v.tone] > RANK[worst] ? v.tone : worst), "ok");
}

function Chip({ view }: { view: ConnectionView }) {
  const tip = useId();
  return (
    <span tabIndex={0} className={`chip tone-${view.tone}`} aria-describedby={tip}
      data-testid={`connection-${view.key}`}>
      <Icon name={view.icon} />
      <span className="chip-name">{view.name}</span>
      <span className="chip-label">{view.label}</span>
      <span role="tooltip" id={tip} className="tooltip">{view.tooltip}</span>
    </span>
  );
}

export function useConnectionViews(): ConnectionView[] {
  const api = useApi();
  const { link, lastHeard } = useLink();
  const targets = useQuery({ queryKey: ["targets"], queryFn: () => api.targets(),
    refetchInterval: 30_000 });
  return [serviceView(link, lastHeard),
    ...(targets.data ?? []).map((t) => targetView(t, link, lastHeard))];
}

export function ConnectionBar({ views }: { views: ConnectionView[] }) {
  return (
    <nav className="connection-bar" aria-label="Connection state">
      {views.map((v) => <Chip key={v.key} view={v} />)}
    </nav>
  );
}
```

Create `web/app/src/ui/useNow.ts`:

```ts
import { useEffect, useState } from "react";

/** The current time, refreshed every `ms` milliseconds, for "4 min ago" texts. */
export function useNow(ms = 15_000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), ms);
    return () => window.clearInterval(id);
  }, [ms]);
  return now;
}
```

Create `web/app/src/ui/Badges.tsx`:

```tsx
import type { JobOut } from "../api/types";
import { formatAgo, formatLocal } from "../format/time";
import { GAS_PHASE, HOLD_LABEL, jobStatusText, notMinimumLabel, NOT_MINIMUM_HELP, provisionalLine,
  STATE_HELP } from "../format/labels";
import { useLink } from "../live/LiveProvider";
import { STUB_NOTICE } from "../chem/stub";
import { Icon } from "./Icon";

const STATE_TONE: Record<JobOut["state"], string> = { queued: "muted", submitted: "busy",
  running: "busy", finished: "ok", failed: "error", cancelled: "muted" };

export function StateBadge({ job }: { job: JobOut }) {
  const tone = job.state === "finished" && job.outcome === "failed" ? "error"
    : job.state === "queued" && job.holds.some((h) => h.code === "awaiting_approval") ? "warning"
      : STATE_TONE[job.state];
  return <span className={`badge tone-${tone}`} title={STATE_HELP[job.state]}>{jobStatusText(job)}</span>;
}

/** When the job's state was last confirmed; marked stale when it is not current. */
export function Confirmed({ job, now }: { job: JobOut; now: number }) {
  const { link } = useLink();
  const stale = !job.confirmed_current || (link !== "open" && !["finished", "failed", "cancelled"].includes(job.state));
  return (
    <span className={stale ? "confirmed stale" : "confirmed"}
      title={`Last confirmed ${formatLocal(job.last_confirmed_at)}`}>
      {stale && <Icon name="alert" />}{stale ? "last known, " : ""}{formatAgo(job.last_confirmed_at, now)}
    </span>
  );
}

export function NotMinimum({ count }: { count: number | null }) {
  return (
    <div className="marking tone-error" role="note">
      <strong>{notMinimumLabel(count)}</strong>
      <p>{NOT_MINIMUM_HELP}</p>
    </div>
  );
}

export function ProvisionalNote({ keys }: { keys: readonly string[] }) {
  if (keys.length === 0) return null;
  return <p className="note provisional">{provisionalLine(keys)}</p>;
}

export function GasPhaseNote() {
  return <p className="note">{GAS_PHASE}</p>;
}

export function HoldList({ job }: { job: JobOut }) {
  if (job.holds.length === 0) return null;
  return (
    <ul className="holds" aria-label="Why the job waits">
      {job.holds.map((h) => (
        <li key={h.code}><strong>{HOLD_LABEL[h.code]}:</strong> {h.message}</li>
      ))}
    </ul>
  );
}

/** The label on every result from the stub engine (spec: stand-in data is never reported). */
export function StubNotice() {
  return <p className="marking tone-warning stub-notice" role="note" data-testid="stub-notice"><strong>{STUB_NOTICE}</strong></p>;
}

export function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null;
  return <p className="marking tone-error" role="alert">{(error as Error).message}</p>;
}
```

Create `web/app/src/ui/RowTable.tsx`:

```tsx
// A table whose rows the researcher moves through with the arrow keys, Home and End, and opens
// with Enter. One row is in the tab order at a time (a roving tab index), so Tab leaves the
// table in one step.
import { useRef, useState, type KeyboardEvent, type ReactNode } from "react";

export interface Column<T> {
  header: string;
  cell: (row: T) => ReactNode;
  className?: string;
}

export function RowTable<T>({ rows, columns, rowKey, onOpen, onKey, label, empty }: {
  rows: readonly T[];
  columns: Column<T>[];
  rowKey: (row: T) => string;
  onOpen?: (row: T) => void;
  /** Extra keys on a row, such as Alt+Up to move a queued job; return true when handled. */
  onKey?: (row: T, event: KeyboardEvent<HTMLTableRowElement>) => boolean;
  label: string;
  empty: string;
}) {
  const [active, setActive] = useState(0);
  const body = useRef<HTMLTableSectionElement>(null);
  const focusRow = (index: number) => {
    const clamped = Math.max(0, Math.min(rows.length - 1, index));
    setActive(clamped);
    (body.current?.children[clamped] as HTMLElement | undefined)?.focus();
  };
  const keyDown = (row: T, index: number, event: KeyboardEvent<HTMLTableRowElement>) => {
    if (onKey?.(row, event)) {
      event.preventDefault();
      return;
    }
    const moves: Record<string, number> = { ArrowDown: index + 1, ArrowUp: index - 1, Home: 0,
      End: rows.length - 1 };
    if (event.key in moves && !event.altKey) {
      event.preventDefault();
      focusRow(moves[event.key]!);
    } else if (event.key === "Enter" && onOpen) {
      event.preventDefault();
      onOpen(row);
    }
  };
  if (rows.length === 0) return <p className="empty">{empty}</p>;
  const current = Math.min(active, rows.length - 1);
  return (
    <table className="rows" aria-label={label}>
      <thead>
        <tr>{columns.map((c) => <th key={c.header} scope="col" className={c.className}>{c.header}</th>)}</tr>
      </thead>
      <tbody ref={body}>
        {rows.map((row, index) => (
          <tr key={rowKey(row)} tabIndex={index === current ? 0 : -1}
            className={onOpen ? "openable" : undefined}
            onFocus={() => setActive(index)} onKeyDown={(e) => keyDown(row, index, e)}
            onDoubleClick={onOpen ? () => onOpen(row) : undefined}>
            {columns.map((c) => <td key={c.header} className={c.className}>{c.cell(row)}</td>)}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
```

Create `web/app/src/ui/shortcuts.ts`:

```ts
// Keyboard shortcuts for the whole window. Two-key sequences start with "g" (go to), as in
// many desktop and web tools; single keys act at once. Shortcuts never fire while the
// researcher types in a field.

export interface Shortcut {
  keys: string; // "g j", "n", "?", "/"
  description: string;
  to?: string; // a route to open
  action?: "help" | "search";
}

export const SHORTCUTS: Shortcut[] = [
  { keys: "g p", description: "Go to projects", to: "/projects" },
  { keys: "g j", description: "Go to jobs", to: "/jobs" },
  { keys: "g a", description: "Go to approvals", to: "/approvals" },
  { keys: "g t", description: "Go to targets and queues", to: "/targets" },
  { keys: "g s", description: "Go to settings", to: "/settings" },
  { keys: "n", description: "New job", to: "/submit" },
  { keys: "/", description: "Search the job list", action: "search" },
  { keys: "?", description: "Show the keyboard shortcuts", action: "help" },
];

export const TABLE_KEYS = [
  { keys: "Up, Down", description: "Move between rows of a table" },
  { keys: "Home, End", description: "First or last row" },
  { keys: "Enter", description: "Open the selected row" },
  { keys: "Alt+Up, Alt+Down", description: "Move a queued job up or down its queue" },
  { keys: "Escape", description: "Close a dialog or cancel" },
];

function typing(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null;
  return !!el && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName));
}

/** Returns a keydown handler that runs `run` for each completed shortcut. */
export function shortcutHandler(run: (s: Shortcut) => void, timeoutMs = 1200) {
  let pending: string | null = null;
  let since = 0;
  return (event: KeyboardEvent) => {
    if (event.ctrlKey || event.metaKey || event.altKey || typing(event.target)) return;
    const key = event.key;
    const now = Date.now();
    const sequence = pending !== null && now - since < timeoutMs ? `${pending} ${key}` : key;
    const match = SHORTCUTS.find((s) => s.keys === sequence);
    if (match) {
      event.preventDefault();
      pending = null;
      run(match);
      return;
    }
    if (SHORTCUTS.some((s) => s.keys.startsWith(`${key} `))) {
      pending = key;
      since = now;
    } else {
      pending = null;
    }
  };
}
```

Run (in `web/app`): `npx vitest run src/ui src/format src/live`
Expected: PASS. (`Tests  23 passed`)

- [ ] **Step 5: Write the application shell and the job screens.** `select-api.ts` picks the adapter: the bundle the service ships always talks to the service, and `npm run dev` uses the mock unless `VITE_QCW_API=real`. The demo controls load only in development, so the shipped bundle has no mock.

Create `web/app/src/app/api-context.tsx`:

```tsx
import { createContext, useContext, type ReactNode } from "react";
import type { WorkbenchApi } from "../api/port";

const ApiContext = createContext<WorkbenchApi | null>(null);

export function ApiProvider({ api, children }: { api: WorkbenchApi; children: ReactNode }) {
  return <ApiContext.Provider value={api}>{children}</ApiContext.Provider>;
}

export function useApi(): WorkbenchApi {
  const api = useContext(ApiContext);
  if (api === null) throw new Error("useApi needs an ApiProvider");
  return api;
}
```

Create `web/app/src/app/select-api.ts`:

```ts
// Which adapter the interface uses. The bundle the service ships always talks to the service.
// During development, `npm run dev` uses the mock API, and VITE_QCW_API=real switches to the
// service through the dev server's proxy (vite.config.ts).
import { HttpWorkbench } from "../api/http";
import { MockWorkbench } from "../api/mock/mockApi";
import type { WorkbenchApi } from "../api/port";

declare global {
  interface Window {
    /** The mock API, for the demo controls and the browser tests; absent against the service. */
    __qcwMock?: MockWorkbench;
  }
}

export function selectApi(): WorkbenchApi {
  const useMock = !import.meta.env.PROD && import.meta.env.VITE_QCW_API !== "real";
  if (!useMock) return new HttpWorkbench();
  const seed = new URLSearchParams(window.location.search).get("seed") === "empty" ? "empty" : "demo";
  const mock = new MockWorkbench({ seed });
  window.setInterval(() => mock.tick(), 1000);
  window.__qcwMock = mock;
  return mock;
}
```

Create `web/app/src/app/DemoControls.tsx`:

```tsx
// Controls for trying the interface against the mock API: they simulate an agent submitting
// from the command line, Docker Desktop stopping, the service link dropping and a signed-out
// browser. They are not part of the bundle the service ships, which has no mock.
import { useState } from "react";

export function DemoControls() {
  const mock = window.__qcwMock;
  const [docker, setDocker] = useState(true);
  const [linkDown, setLinkDown] = useState(false);
  const [signedOut, setSignedOut] = useState(false);
  if (!mock) return null;
  return (
    <details className="demo-controls">
      <summary>Demo controls (mock service only)</summary>
      <button type="button" onClick={() => mock.submitFromCommandLine("claude-code",
        [{ name: "porphyrin fragment", atoms: 72 }])}>
        Submit a large job from the command line
      </button>
      <button type="button" onClick={() => { mock.setTargetAvailable("local", !docker); setDocker(!docker); }}>
        {docker ? "Stop Docker Desktop" : "Start Docker Desktop"}
      </button>
      <button type="button" onClick={() => { mock.setLink(linkDown ? "open" : "down"); setLinkDown(!linkDown); }}>
        {linkDown ? "Restore the service link" : "Drop the service link"}
      </button>
      <button type="button" onClick={() => { mock.setLink(signedOut ? "open" : "signed-out"); setSignedOut(!signedOut); }}>
        {signedOut ? "Sign this browser in again" : "Sign this browser out"}
      </button>
    </details>
  );
}
```

Create `web/app/src/app/Layout.tsx`:

```tsx
import { useQuery } from "@tanstack/react-query";
import { Link, Outlet, useNavigate } from "@tanstack/react-router";
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { ConnectionBar, useConnectionViews, worstTone } from "../ui/ConnectionBar";
import { Icon } from "../ui/Icon";
import { SHORTCUTS, shortcutHandler, TABLE_KEYS } from "../ui/shortcuts";
import { useLink } from "../live/LiveProvider";
import { useApi } from "./api-context";

// Development only: the shipped bundle has no mock API, so it leaves the demo controls out.
const DemoControls = import.meta.env.PROD ? () => null
  : lazy(() => import("./DemoControls").then((m) => ({ default: m.DemoControls })));

type IconName = Parameters<typeof Icon>[0]["name"];

/** The sections in the left-hand list, in order. */
const NAV: { to: string; label: string; icon: IconName }[] = [
  { to: "/jobs", label: "Jobs", icon: "list" },
];

/** The working name, shown until the final name is chosen (spec section 1). */
export const APP_NAME = "qchem-workbench";

function Brand() {
  return (
    <Link to="/jobs" className="brand" aria-label={`${APP_NAME}, go to jobs`}>
      <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" className="brand-mark">
        <circle cx="12" cy="12" r="3.2" fill="currentColor" />
        <ellipse cx="12" cy="12" rx="10" ry="4.2" fill="none" stroke="currentColor" strokeWidth="1.4" />
        <ellipse cx="12" cy="12" rx="10" ry="4.2" fill="none" stroke="currentColor" strokeWidth="1.4"
          transform="rotate(60 12 12)" />
        <ellipse cx="12" cy="12" rx="10" ry="4.2" fill="none" stroke="currentColor" strokeWidth="1.4"
          transform="rotate(120 12 12)" />
      </svg>
      <span>{APP_NAME}</span>
      <span className="working-name">working name</span>
    </Link>
  );
}

function ShortcutHelp({ open, onClose }: { open: boolean; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (open && !ref.current?.open) ref.current?.showModal();
    if (!open && ref.current?.open) ref.current.close();
  }, [open]);
  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby="shortcut-title" className="dialog">
      <h2 id="shortcut-title">Keyboard shortcuts</h2>
      <table className="rows">
        <tbody>
          {[...SHORTCUTS, ...TABLE_KEYS].map((s) => (
            <tr key={s.keys}><td><kbd>{s.keys}</kbd></td><td>{s.description}</td></tr>
          ))}
        </tbody>
      </table>
      <form method="dialog"><button autoFocus>Close</button></form>
    </dialog>
  );
}

function SignedOut() {
  return (
    <section className="panel signed-out" aria-labelledby="signed-out-title">
      <h1 id="signed-out-title">Sign this browser in</h1>
      <p>This browser is not signed in to the workbench running on this computer. Open a terminal and run:</p>
      <pre><code>qcw open</code></pre>
      <p>The command opens this window signed in. Jobs keep running while the window is signed out.</p>
    </section>
  );
}

export function Layout() {
  const api = useApi();
  const navigate = useNavigate();
  const { link } = useLink();
  const views = useConnectionViews();
  const [help, setHelp] = useState(false);
  const approvals = useQuery({ queryKey: ["approvals"], queryFn: () => api.approvals(),
    enabled: link !== "signed-out" });
  useEffect(() => {
    const handler = shortcutHandler((s) => {
      if (s.action === "help") setHelp(true);
      else if (s.action === "search") {
        void navigate({ to: "/jobs" }).then(() => document.getElementById("job-search")?.focus());
      } else if (s.to) void navigate({ to: s.to });
    });
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [navigate]);
  const waiting = approvals.data?.length ?? 0;
  return (
    <div className="app">
      <a href="#main" className="skip">Skip to the main content</a>
      <header className={`app-header edge-${worstTone(views)}`}>
        <Brand />
        {api.kind === "mock" && (
          <p className="demo-banner" role="note">Demonstration data: the mock service returns stored
            example results, and nothing is computed.</p>
        )}
        <ConnectionBar views={views} />
      </header>
      <div className="app-body">
        <nav className="sidebar" aria-label="Sections">
          <ul>
            {NAV.map((n) => (
              <li key={n.to}>
                <Link to={n.to} activeProps={{ "aria-current": "page", className: "active" }}>
                  <Icon name={n.icon} /> {n.to === "/approvals" && waiting > 0 ? `${n.label} (${waiting})` : n.label}
                </Link>
              </li>
            ))}
          </ul>
          <button type="button" className="link-button" onClick={() => setHelp(true)}>
            <Icon name="keyboard" /> Shortcuts <kbd>?</kbd>
          </button>
          {api.kind === "mock" && <Suspense fallback={null}><DemoControls /></Suspense>}
        </nav>
        <main id="main" tabIndex={-1}>
          {link === "signed-out" ? <SignedOut /> : <Outlet />}
        </main>
      </div>
      <ShortcutHelp open={help} onClose={() => setHelp(false)} />
    </div>
  );
}
```

Create `web/app/src/screens/JobsScreen.tsx`:

```tsx
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import type { JobOut, JobState } from "../api/types";
import { useApi } from "../app/api-context";
import { STATE_LABEL, submittedBy, TASK_LABEL } from "../format/labels";
import { formatLocal } from "../format/time";
import { useNow } from "../ui/useNow";
import { Confirmed, ErrorNote, StateBadge } from "../ui/Badges";
import { RowTable, type Column } from "../ui/RowTable";

const STATES: JobState[] = ["queued", "submitted", "running", "finished", "failed", "cancelled"];

export function jobMatches(job: JobOut, text: string): boolean {
  const needle = text.trim().toLowerCase();
  if (needle === "") return true;
  return [job.name, job.job_id, job.method, job.basis, job.task, job.actor ?? "", job.target]
    .some((field) => field.toLowerCase().includes(needle));
}

export function JobTable({ jobs, label }: { jobs: JobOut[]; label: string }) {
  const navigate = useNavigate();
  const now = useNow();
  const columns: Column<JobOut>[] = [
    { header: "Molecule", cell: (j) => j.name },
    { header: "Calculation", cell: (j) => `${TASK_LABEL[j.task]}, ${j.method}/${j.basis}` },
    { header: "State", cell: (j) => <StateBadge job={j} /> },
    { header: "Confirmed", cell: (j) => <Confirmed job={j} now={now} /> },
    { header: "Target", cell: (j) => j.target },
    { header: "Submitted", cell: (j) => <span title={submittedBy(j)}>{formatLocal(j.created_at)}{j.route === "cli" ? " (command line)" : ""}</span> },
  ];
  return <RowTable rows={jobs} columns={columns} rowKey={(j) => j.job_id} label={label}
    empty="No jobs match." onOpen={(j) => void navigate({ to: "/jobs/$jobId", params: { jobId: j.job_id } })} />;
}

export function JobsScreen() {
  const api = useApi();
  const [states, setStates] = useState<JobState[]>([]);
  const [text, setText] = useState("");
  const jobs = useQuery({ queryKey: ["jobs", { states }], queryFn: () =>
    api.jobs(states.length ? { state: states } : {}) });
  const shown = useMemo(() => (jobs.data ?? []).filter((j) => jobMatches(j, text)), [jobs.data, text]);
  const toggle = (s: JobState) => setStates((cur) => cur.includes(s) ? cur.filter((x) => x !== s) : [...cur, s]);
  return (
    <section className="panel" aria-labelledby="jobs-title">
      <div className="panel-head">
        <h1 id="jobs-title">Jobs</h1>
        <label className="search">Search <input id="job-search" type="search" value={text}
          onChange={(e) => setText(e.target.value)} placeholder="molecule, method, job ID or actor" /></label>
      </div>
      <fieldset className="filters">
        <legend>Show states</legend>
        {STATES.map((s) => (
          <label key={s}><input type="checkbox" checked={states.includes(s)} onChange={() => toggle(s)} /> {STATE_LABEL[s]}</label>
        ))}
      </fieldset>
      <ErrorNote error={jobs.error} />
      <JobTable jobs={shown} label="Jobs" />
    </section>
  );
}
```

Create `web/app/src/screens/JobScreen.tsx`: Task 4 links the job set, Task 5 adds the result views and Task 6 links the targets page.

```tsx
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import type { JobOut } from "../api/types";
import { useApi } from "../app/api-context";
import { STATE_LABEL, submittedBy, TASK_LABEL } from "../format/labels";
import { formatLocal, fromLocalInput, toLocalInput } from "../format/time";
import { useLink } from "../live/LiveProvider";
import { Confirmed, ErrorNote, HoldList, ProvisionalNote, StateBadge } from "../ui/Badges";
import { useNow } from "../ui/useNow";

function Staleness({ job }: { job: JobOut }) {
  const { link } = useLink();
  const ended = ["finished", "failed", "cancelled"].includes(job.state);
  if (ended || (job.confirmed_current && link === "open")) return null;
  return (
    <p className="marking tone-warning" role="status">
      This is the last known state, confirmed {formatLocal(job.last_confirmed_at)}.{" "}
      {link !== "open" ? "The window cannot reach the workbench service; start it with qcw service start, and the state updates when it answers."
        : <>Target {job.target} cannot be reached right now. The job keeps running and is never marked failed because of this.</>}
    </p>
  );
}

function Schedule({ job }: { job: JobOut }) {
  const api = useApi();
  const client = useQueryClient();
  const [when, setWhen] = useState(job.not_before ? toLocalInput(job.not_before) : "");
  const [priority, setPriority] = useState(String(job.priority));
  const done = (j: JobOut) => client.setQueryData(["job", j.job_id], j);
  const reschedule = useMutation({ mutationFn: (v: string | null) => api.reschedule(job.job_id, v), onSuccess: done });
  const prio = useMutation({ mutationFn: (p: number) => api.setPriority(job.job_id, p), onSuccess: done });
  const move = useMutation({ mutationFn: (to: "top" | "bottom") => api.move(job.job_id, { to }), onSuccess: done });
  const error = reschedule.error ?? prio.error ?? move.error;
  return (
    <fieldset>
      <legend>Schedule</legend>
      <label>Start at <input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} /></label>{" "}
      <button type="button" disabled={when === ""} onClick={() => reschedule.mutate(fromLocalInput(when))}>Set start time</button>{" "}
      <button type="button" disabled={job.not_before === null} onClick={() => { setWhen(""); reschedule.mutate(null); }}>Start as soon as possible</button>
      <p>
        <label>Priority <input type="number" value={priority} onChange={(e) => setPriority(e.target.value)} style={{ width: "6em" }} /></label>{" "}
        <button type="button" onClick={() => prio.mutate(Number(priority))}>Set priority</button>{" "}
        <button type="button" onClick={() => move.mutate("top")}>Move to the top of the queue</button>{" "}
        <button type="button" onClick={() => move.mutate("bottom")}>Move to the bottom</button>
      </p>
      <ErrorNote error={error} />
    </fieldset>
  );
}

export function JobScreen({ jobId }: { jobId: string }) {
  const api = useApi();
  const navigate = useNavigate();
  const now = useNow();
  const job = useQuery({ queryKey: ["job", jobId], queryFn: () => api.job(jobId) });
  const j = job.data;
  const cancel = useMutation({ mutationFn: () => api.cancel(jobId) });
  const rerun = useMutation({ mutationFn: () => api.rerun(jobId),
    onSuccess: (out) => void navigate({ to: "/jobs/$jobId", params: { jobId: out.jobs[0]!.job_id } }) });
  if (job.error) return <ErrorNote error={job.error} />;
  if (!j) return <p>Loading the job...</p>;
  return (
    <>
      <section className="panel" aria-labelledby="job-title">
        <div className="panel-head">
          <h1 id="job-title">{j.name}</h1>
          <StateBadge job={j} />
          <Confirmed job={j} now={now} />
          <div className="actions">
            {!["finished", "failed", "cancelled"].includes(j.state) &&
              <button type="button" className="danger" onClick={() => cancel.mutate()}>Cancel the job</button>}
            <button type="button" onClick={() => rerun.mutate()}>Run again</button>
          </div>
        </div>
        <Staleness job={j} />
        <HoldList job={j} />
        {j.late_start && <p className="marking tone-warning" role="note">Started late: scheduled for {formatLocal(j.late_start.scheduled_for)}; {j.late_start.reason}.</p>}
        {j.failure && <p className="marking tone-error" role="alert">{j.failure.message}{j.failure.dependency_id && <> (<Link to="/jobs/$jobId" params={{ jobId: j.failure.dependency_id }}>open that job</Link>)</>}</p>}
        <dl className="facts">
          <dt>Calculation</dt><dd>{TASK_LABEL[j.task]}, {j.method}/{j.basis}</dd>
          <dt>Target</dt><dd>{j.target}</dd>
          <dt>Submitted</dt><dd>{formatLocal(j.created_at)}; {submittedBy(j)}</dd>
          {j.approval !== "not_required" && <><dt>Approval</dt><dd>{j.approval}{j.approval_reasons.length ? `: ${j.approval_reasons.join("; ")}` : ""}</dd></>}
          {j.set_id && <><dt>Job set</dt><dd className="mono">{j.set_id}</dd></>}
          {j.depends_on.length > 0 && <><dt>Starts after</dt><dd>{j.depends_on.join(", ")}</dd></>}
          {j.not_before && <><dt>Start time</dt><dd>{formatLocal(j.not_before)}</dd></>}
          {j.rerun_of && <><dt>Re-run of</dt><dd><Link to="/jobs/$jobId" params={{ jobId: j.rerun_of }}>{j.rerun_of}</Link></dd></>}
          <dt>History</dt><dd>{j.history.map((h) => `${STATE_LABEL[h.state]} ${formatLocal(h.at)}`).join(" → ")}</dd>
          <dt>Job folder</dt><dd className="mono">{j.bundle_dir}</dd>
        </dl>
        <ProvisionalNote keys={j.provisional_defaults} />
        {j.state === "queued" && <Schedule job={j} />}
        <ErrorNote error={cancel.error ?? rerun.error} />
      </section>
    </>
  );
}
```

Create `web/app/src/app/router.tsx`:

```tsx
// The interface's pages. The router keeps the page in the address's #fragment, so the service
// serves one index.html at any path prefix (for example under Open OnDemand later) without a
// server-side fallback route.
import { createHashHistory, createRootRoute, createRoute, createRouter, redirect } from "@tanstack/react-router";
import { JobScreen } from "../screens/JobScreen";
import { JobsScreen } from "../screens/JobsScreen";
import { Layout } from "./Layout";

const root = createRootRoute({ component: Layout });
const index = createRoute({ getParentRoute: () => root, path: "/",
  beforeLoad: () => { throw redirect({ to: "/jobs" }); } });
const jobs = createRoute({ getParentRoute: () => root, path: "/jobs", component: JobsScreen });
const job = createRoute({ getParentRoute: () => root, path: "/jobs/$jobId",
  component: function JobRoute() { return <JobScreen jobId={job.useParams().jobId} />; } });

const tree = root.addChildren([index, jobs, job]);

export function makeRouter() {
  return createRouter({ routeTree: tree, history: createHashHistory() });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof makeRouter>;
  }
}
```

Create `web/app/src/main.tsx`:

```tsx
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { ApiError } from "./api/port";
import { ApiProvider } from "./app/api-context";
import { makeRouter } from "./app/router";
import { selectApi } from "./app/select-api";
import { LiveProvider } from "./live/LiveProvider";
import "./styles/tokens.css";
import "./styles/app.css";

const api = selectApi();
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Live events keep cached data current, so screens do not poll; a refused request
      // (4xx) is not retried, because retrying cannot change the answer.
      staleTime: 30_000,
      retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2,
    },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ApiProvider api={api}>
      <QueryClientProvider client={queryClient}>
        <LiveProvider api={api}>
          <RouterProvider router={makeRouter()} />
        </LiveProvider>
      </QueryClientProvider>
    </ApiProvider>
  </StrictMode>,
);
```

Create `web/app/index.html`:

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>qchem-workbench</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

Create `web/app/src/styles/app.css`:

```css
/* A compact desktop layout: a header with the connection state, a section list on the left,
   and panels with dense tables, as in the scientific desktop tools researchers know. The
   colours come from src/ui/tokens.ts. */
* { box-sizing: border-box; }
html, body { margin: 0; height: 100%; }
body {
  background: var(--bg); color: var(--text);
  font: 14px/1.45 system-ui, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
}
code, pre, kbd, .mono { font-family: ui-monospace, "Cascadia Mono", Consolas, "Liberation Mono", monospace; font-size: 13px; }
a { color: var(--accent); }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
h1 { font-size: 18px; margin: 0; }
h2 { font-size: 15px; margin: 16px 0 8px; }
.skip { position: absolute; left: -999px; }
.skip:focus { left: 8px; top: 8px; background: var(--panel); padding: 4px 8px; z-index: 10; }

.app { display: flex; flex-direction: column; min-height: 100vh; }
.app-header {
  display: flex; align-items: center; gap: 16px; padding: 6px 12px; background: var(--panel);
  border-bottom: 4px solid var(--ok); flex-wrap: wrap;
}
.app-header.edge-busy { border-bottom-color: var(--busy); }
.app-header.edge-warning { border-bottom-color: var(--warning); }
.app-header.edge-error { border-bottom-color: var(--error); }
.brand { display: flex; align-items: center; gap: 8px; color: var(--text); text-decoration: none; font-weight: 600; }
.brand-mark { color: var(--accent); }
.working-name { font-weight: 400; font-size: 12px; color: var(--text-muted); }
.demo-banner { margin: 0; padding: 2px 8px; background: var(--warning-bg); color: var(--warning); border-radius: 3px; font-size: 13px; }
.connection-bar { display: flex; gap: 6px; margin-left: auto; flex-wrap: wrap; }
.chip {
  position: relative; display: inline-flex; align-items: center; gap: 6px; padding: 3px 8px;
  border: 1px solid currentColor; border-radius: 3px; text-decoration: none; font-size: 13px;
}
.chip-name { color: var(--text); }
.chip-label { font-weight: 600; }
.tooltip {
  display: none; position: absolute; right: 0; top: calc(100% + 6px); width: 320px; z-index: 5;
  background: var(--panel); color: var(--text); border: 1px solid var(--control); padding: 8px;
  border-radius: 3px; box-shadow: 0 2px 8px rgb(0 0 0 / 20%); font-weight: 400;
}
.chip:hover .tooltip, .chip:focus-visible .tooltip { display: block; }

.tone-ok { color: var(--ok); background: var(--ok-bg); }
.tone-busy { color: var(--busy); background: var(--busy-bg); }
.tone-warning { color: var(--warning); background: var(--warning-bg); }
.tone-error { color: var(--error); background: var(--error-bg); }
.tone-muted { color: var(--text-muted); background: var(--panel-alt); }

.app-body { display: flex; flex: 1; min-height: 0; }
.sidebar { width: 210px; flex: none; background: var(--panel); border-right: 1px solid var(--border); padding: 8px 0; }
.sidebar ul { list-style: none; margin: 0; padding: 0; }
.sidebar a, .link-button {
  display: flex; align-items: center; gap: 8px; padding: 6px 14px; color: var(--text);
  text-decoration: none; background: none; border: 0; font: inherit; width: 100%; text-align: left; cursor: pointer;
}
.sidebar a.active { background: var(--busy-bg); color: var(--busy); font-weight: 600; border-left: 3px solid var(--accent); padding-left: 11px; }
.sidebar a:hover, .link-button:hover { background: var(--panel-alt); }
.demo-controls { margin: 16px 10px; font-size: 13px; color: var(--text-muted); }
.demo-controls button { display: block; width: 100%; margin-top: 6px; }
main { flex: 1; padding: 14px; overflow: auto; min-width: 0; }
main:focus { outline: none; }

.panel { background: var(--panel); border: 1px solid var(--border); border-radius: 4px; padding: 12px 14px; margin-bottom: 14px; }
.panel-head { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 8px; }
.panel-head .actions { margin-left: auto; display: flex; gap: 8px; flex-wrap: wrap; }
.grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 14px; }

button, input, select, textarea {
  font: inherit; color: var(--text); background: var(--panel); border: 1px solid var(--control);
  border-radius: 3px; padding: 4px 8px;
}
button { cursor: pointer; }
button.primary { background: var(--accent); color: var(--accent-text); border-color: var(--accent); font-weight: 600; }
button.danger { color: var(--error); border-color: var(--error); }
button:disabled { opacity: 0.6; cursor: default; }
textarea { width: 100%; }
label { display: inline-flex; gap: 6px; align-items: center; }
.field { display: flex; flex-direction: column; gap: 3px; margin: 8px 0; align-items: stretch; }
.field > span { font-weight: 600; }
.hint { color: var(--text-muted); font-size: 13px; margin: 2px 0; }
fieldset { border: 1px solid var(--border); border-radius: 3px; margin: 8px 0; padding: 6px 10px; }
.filters { display: flex; gap: 12px; flex-wrap: wrap; }

table.rows { border-collapse: collapse; width: 100%; font-size: 13.5px; }
table.rows th { text-align: left; background: var(--panel-alt); border-bottom: 1px solid var(--control); padding: 4px 8px; font-weight: 600; }
table.rows td { border-bottom: 1px solid var(--border); padding: 4px 8px; vertical-align: top; }
table.rows tbody tr:nth-child(even) { background: var(--panel-alt); }
table.rows tr.openable { cursor: pointer; }
table.rows tr:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
.empty { color: var(--text-muted); }

.badge { display: inline-block; padding: 0 6px; border-radius: 3px; font-size: 12.5px; font-weight: 600; white-space: nowrap; }
.confirmed { font-size: 12.5px; color: var(--text-muted); display: inline-flex; gap: 4px; align-items: center; }
.confirmed.stale { color: var(--warning); font-weight: 600; }
.marking { border: 1px solid currentColor; border-radius: 3px; padding: 8px 10px; margin: 8px 0; }
.marking p { margin: 4px 0 0; color: var(--text); }
.note { color: var(--text-muted); font-size: 13px; margin: 4px 0; }
.note.provisional { color: var(--warning); }
.holds { margin: 6px 0; padding-left: 18px; }
dl.facts { display: grid; grid-template-columns: max-content 1fr; gap: 3px 14px; margin: 6px 0; }
dl.facts dt { color: var(--text-muted); }
dl.facts dd { margin: 0; }
.tabs { display: flex; gap: 2px; border-bottom: 1px solid var(--control); margin: 10px 0; }
.tabs [role="tab"] { border: 1px solid transparent; border-bottom: 0; border-radius: 3px 3px 0 0; background: none; padding: 5px 12px; }
.tabs [role="tab"][aria-selected="true"] { border-color: var(--control); background: var(--panel); font-weight: 600; margin-bottom: -1px; }
.spectrum svg { width: 100%; height: auto; background: var(--panel); border: 1px solid var(--border); }
.spectrum .axis { stroke: var(--text-muted); }
.spectrum .tick { fill: var(--text-muted); font-size: 11px; }
.spectrum .curve { stroke: var(--accent); fill: none; stroke-width: 1.5; }
.spectrum .stick { stroke: var(--accent); stroke-width: 2; }
.spectrum .measured { stroke: var(--error); stroke-width: 1.5; stroke-dasharray: 4 3; }
.spectrum .trace { stroke: var(--ok); fill: none; stroke-width: 1.2; }
.legend { display: flex; gap: 14px; font-size: 13px; color: var(--text-muted); margin: 4px 0; flex-wrap: wrap; }
.dialog { border: 1px solid var(--control); border-radius: 4px; background: var(--panel); color: var(--text); max-width: 560px; }
.dialog::backdrop { background: rgb(0 0 0 / 35%); }
kbd { border: 1px solid var(--control); border-radius: 3px; padding: 0 4px; background: var(--panel-alt); }
pre { background: var(--panel-alt); padding: 8px; border-radius: 3px; overflow: auto; white-space: pre-wrap; }
.icon { flex: none; }
.structure svg { background: var(--panel); border: 1px solid var(--border); border-radius: 3px; touch-action: none; cursor: grab; max-width: 100%; height: auto; }
.structure .bond { stroke: var(--text-muted); stroke-width: 5; stroke-linecap: round; }
.structure .atom { stroke: var(--text); stroke-width: 1; }
.structure .atom-label { font-size: 11px; fill: #ffffff; font-weight: 600; pointer-events: none; }
.structure .atom-label.dark { fill: #14202b; }
.stub-notice { font-size: 14px; }
```

- [ ] **Step 6: Check the shipped bundle.** The service serves the interface with `script-src 'self'; style-src 'self'`, so `index.html` may load scripts and styles only from files, and the bundle must not contain the mock.

Create `web/app/scripts/check-bundle.mjs`:

```js
// After vite build: node scripts/check-bundle.mjs dist
// The service serves the bundle with "script-src 'self'; style-src 'self'", so index.html may
// load scripts and stylesheets only from files; the bundle must not contain the mock API.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

const dist = process.argv[2] ?? "dist";
const html = readFileSync(join(dist, "index.html"), "utf8");
const problems = [];
if (/<script(?![^>]*\bsrc=)[^>]*>/i.test(html)) problems.push("index.html has an inline <script>");
if (/<style[\s>]/i.test(html) || /\sstyle="/i.test(html)) problems.push("index.html has inline styles");
for (const file of readdirSync(join(dist, "assets"))) {
  if (!file.endsWith(".js")) continue;
  const text = readFileSync(join(dist, "assets", file), "utf8");
  if (text.includes("job-acetaldehyde") || text.includes("submitFromCommandLine")) {
    problems.push(`${file} contains the mock API`);
  }
}
for (const p of problems) console.error(p);
console.log(problems.length === 0 ? "bundle check passed" : `${problems.length} bundle problems`);
process.exit(problems.length === 0 ? 0 : 1);
```

In `web/app/package.json`, replace:

```json
"build": "tsc -p . && vite build",
```

with:

```json
"build": "tsc -p . && vite build && node scripts/check-bundle.mjs dist",
    "tokens": "node scripts/write-tokens-css.mjs",
```

Run (in `web/app`): `npm run typecheck`
Expected: No output, exit code 0.

Run (in `web/app`): `npx vitest run`
Expected: PASS: every test file so far. (`Tests  94 passed`)

Run (in `web/app`): `npm run build`
Expected: Vite writes `dist/`, and the last line is `bundle check passed`.

- [ ] **Step 7: Click through it.** Run `npm run dev` in `web/app` and open `http://localhost:5173/`: the demonstration banner, the service and target chips, ten jobs with live status, the running job finishing within about a minute, the hold messages of "water, overnight" and "large ester", and the demo controls (stopping Docker Desktop turns the `local` chip red with its reason; dropping the service link shows Reconnecting and marks the running job's state as last known). Layout and wording are checked by eye.

- [ ] **Commit**

```bash
git add web/app
git commit -m "Add the interface shell with the connection-state display, live updates, keyboard navigation and the job screens, runnable against the mock"
```

---

### Task 4: Projects, molecule input and the new-job form, with job sets and their energy table

Let the researcher create a project, enter one or more molecules as SMILES or XYZ (typed or read from a file), choose the task, target, device, start time, priority and jobs to wait for, and submit; several molecules become a job set, whose page ranks them by energy. The form preselects the `stub` target when the service has one, so a demonstration shows results within seconds.

**Files:**
- Create: `web/app/src/screens/ProjectsScreen.tsx`, `ProjectScreen.tsx`, `SubmitScreen.tsx`, `SetScreen.tsx`; `web/app/src/submit/jobInput.ts`, `draft.ts`; `web/app/src/chem/units.ts`, `isomers.ts`; `web/app/src/ui/download.ts`
- Modify: `web/app/src/app/router.tsx`, `web/app/src/app/Layout.tsx`, `web/app/src/screens/JobScreen.tsx`
- Test: `web/app/src/submit/jobInput.test.ts`, `draft.test.ts`; `web/app/src/chem/units.test.ts`, `isomers.test.ts`; `web/app/src/screens/ProjectsScreen.test.tsx`

**Interfaces:**
- Consumes: `api.projects()`, `createProject()`, `registerProject()`, `project()`, `sets()`, `set()`, `jobs()`, `submit()`, `targets()`, `result()`, `cancelSet()`, `rescheduleSet()`; `JobTable`, `StubNotice`, `isStub`.
- Produces: `buildJobInput(calc, molecules)`, `tomlString(value)`, `Task`, `MoleculeEntry`; `Draft`, `DraftMolecule`, `emptyMolecule()`, `draftProblems(draft)`, `toSubmission(draft)`, `xyzAtomCount(text)`; `HARTREE_TO_KJ_PER_MOL = 2625.499639479`, `HARTREE_TO_KCAL_PER_MOL`, `HARTREE_TO_EV = 27.211386245981`, `fromHartree`, `formatHartree`, `formatRelative`, `dipoleMagnitude`, `EnergyUnit`; `hillFormula`, `isomerTable`, `IsomerInput`; `downloadText(filename, text, type?)`; the routes `/projects`, `/projects/$projectId`, `/submit?project=`, `/sets/$setId`.

- [ ] **Step 1: Write the failing tests for the job input, the form's checks, the units and the energy table.** The conversion factors are CODATA 2022: confirm the Hartree energy on NIST's page (`https://physics.nist.gov/cgi-bin/cuu/Value?hr`), 4.3597447222060e-18 J and 27.211386245981 eV; with the exact Avogadro constant, one hartree is 2625.499639479 kJ/mol. If NIST shows other values, stop and report them.

Create `web/app/src/submit/jobInput.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { buildJobInput, tomlString } from "./jobInput";

describe("the job input the interface sends", () => {
  it("leaves out the method and basis so that the service applies its defaults", () => {
    const text = buildJobInput({ task: "opt-freq", method: null, basis: null },
      [{ name: "acetaldehyde", source: { kind: "smiles", smiles: " CC=O " }, charge: null }]);
    expect(text).toBe(
      '[calculation]\ntask = "opt-freq"\n\n[[molecule]]\nname = "acetaldehyde"\n' +
      'smiles = "CC=O"\n');
  });

  it("writes an XYZ structure as one escaped string with its charge", () => {
    const text = buildJobInput({ task: "single-point", method: "b3lyp-d3bj", basis: "def2-svp" },
      [{ name: "hydroxide", source: { kind: "xyz", xyz: "O 0 0 0\nH 0 0 0.97\n" }, charge: -1 }]);
    expect(text).toBe(
      '[calculation]\ntask = "single-point"\nmethod = "b3lyp-d3bj"\nbasis = "def2-svp"\n\n' +
      '[[molecule]]\nname = "hydroxide"\nxyz = "O 0 0 0\\nH 0 0 0.97"\ncharge = -1\n');
  });

  it("escapes quotes, backslashes and control characters in names", () => {
    expect(tomlString('a "b" \\ c\u0001')).toBe('"a \\"b\\" \\\\ c\\u0001"');
  });

  it("refuses an input without molecules", () => {
    expect(() => buildJobInput({ task: "opt", method: null, basis: null }, [])).toThrow(
      "a job input needs at least one molecule");
  });
});
```

Create `web/app/src/submit/draft.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { draftProblems, toSubmission, xyzAtomCount, type Draft } from "./draft";

const draft = (fields: Partial<Draft> = {}): Draft => ({ project: "prj-thesis", task: "opt-freq",
  target: "local", device: "auto", startAt: null, priority: "0", after: [], setName: "",
  molecules: [{ name: "acetaldehyde", kind: "smiles", text: "CC=O", charge: "" }], ...fields });

describe("the new-job form", () => {
  it("sends the interface's job input with the schedule and leaves the method to the defaults", () => {
    expect(toSubmission(draft({ startAt: "2026-11-24T20:00:00Z", after: ["job-1"], priority: "2",
      setName: " C2H4O " }))).toEqual({ project: "prj-thesis",
      input_toml: '[calculation]\ntask = "opt-freq"\n\n[[molecule]]\nname = "acetaldehyde"\nsmiles = "CC=O"\n',
      files: {}, target: "local", device: null, not_before: "2026-11-24T20:00:00Z", after: ["job-1"],
      priority: 2, set_name: "C2H4O" });
  });

  it("names every problem before anything is sent", () => {
    expect(draftProblems(draft({ project: "", priority: "high", molecules: [
      { name: "a", kind: "xyz", text: "not a structure", charge: "1.5" },
      { name: "a", kind: "smiles", text: "", charge: "" }] }))).toEqual([
      "Choose a project.",
      "Molecule 1: no line reads as an element and three coordinates in ångström.",
      "Molecule 1: the charge must be a whole number.",
      "Molecule 2: the name a is used twice.",
      "Molecule 2 needs a SMILES string.",
      "The priority must be a whole number."]);
  });

  it("counts the atoms of an XYZ file with or without its two header lines", () => {
    expect(xyzAtomCount("3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n")).toBe(3);
    expect(xyzAtomCount("O 0 0 0\nH 0 0 0.97")).toBe(2);
  });

  it("asks the service for a device only when the researcher chose one", () => {
    expect(toSubmission(draft({ device: "cpu" })).device).toBe("cpu");
  });
});
```

Create `web/app/src/chem/units.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { dipoleMagnitude, formatHartree, formatRelative, fromHartree } from "./units";

describe("energy units", () => {
  it("converts 0.017 hartree to 44.6335 kJ/mol", () => {
    expect(fromHartree(0.017, "kJ/mol")).toBeCloseTo(44.63349387, 7);
  });
  it("converts one hartree to 627.5095 kcal/mol", () => {
    expect(fromHartree(1, "kcal/mol")).toBeCloseTo(627.509474063, 8);
  });
  it("converts the water fixture's HOMO of -0.29 hartree to -7.8913 eV", () => {
    expect(fromHartree(-0.29, "eV")).toBeCloseTo(-7.89130201, 7);
  });
  it("prints an absolute energy with ten decimals, as the command line does", () => {
    expect(formatHartree(-76.41888582246563)).toBe("-76.4188858225 hartree");
  });
  it("prints a relative energy with a sign, and zero without one", () => {
    expect(formatRelative(44.633, "kJ/mol")).toBe("+44.63 kJ/mol");
    expect(formatRelative(-0.001, "kJ/mol")).toBe("0.00 kJ/mol");
  });
  it("measures the water fixture's dipole as 1.8534 D", () => {
    expect(dipoleMagnitude([0, 0, -1.8533805707326236])).toBeCloseTo(1.85338057, 8);
  });
});
```

Create `web/app/src/chem/isomers.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { hillFormula, isomerTable, type IsomerInput } from "./isomers";

const C2H4O = ["C", "C", "O", "H", "H", "H", "H"];
const STD = { temperature_k: 298.15, pressure_pa: 101325 };
const row = (fields: Partial<IsomerInput>): IsomerInput => ({ jobId: "j", name: "x",
  method: "r2scan-3c", basis: "def2-mtzvpp", elements: C2H4O, energy: -153.8, gibbs: null,
  conditions: STD, isMinimum: true, ...fields });

describe("the isomer energy table", () => {
  it("writes formulas in Hill order", () => {
    expect(hillFormula(C2H4O)).toBe("C2H4O");
    expect(hillFormula(["O", "H", "H"])).toBe("H2O");
  });

  it("gives each isomer's electronic and Gibbs energy relative to the lowest, in kJ/mol", () => {
    const [group] = isomerTable([
      row({ jobId: "a", name: "acetaldehyde", energy: -153.854, gibbs: -153.8312 }),
      row({ jobId: "v", name: "vinyl alcohol", energy: -153.837, gibbs: -153.8146 }),
    ]);
    expect(group!.rows.map((r) => [r.name, Number(r.deltaE!.toFixed(4)), Number(r.deltaG!.toFixed(4))]))
      .toEqual([["acetaldehyde", 0, 0], ["vinyl alcohol", 44.6335, 43.5833]]);
    expect(group!.warnings).toEqual([]);
  });

  it("gives no Gibbs energy to a structure that is not a minimum, and says so", () => {
    const [group] = isomerTable([
      row({ jobId: "a", energy: -153.854, gibbs: -153.8312 }),
      row({ jobId: "b", energy: -153.85, gibbs: null, isMinimum: false }),
    ]);
    const b = group!.rows.find((r) => r.jobId === "b")!;
    expect([b.deltaG, b.note]).toEqual([null, "NOT A MINIMUM: no Gibbs energy"]);
    expect(b.deltaE).toBeCloseTo(10.502, 3);
  });

  it("compares nothing between structures with different formulas", () => {
    const [group] = isomerTable([row({ jobId: "a" }), row({ jobId: "w", elements: ["O", "H", "H"] })]);
    expect(group!.rows.every((r) => r.deltaE === null)).toBe(true);
    expect(group!.warnings).toEqual(["The structures have different formulas (C2H4O, H2O), so " +
      "they are not isomers and their energies are not compared."]);
  });

  it("compares energies only within one method and basis set", () => {
    const groups = isomerTable([row({ jobId: "a" }), row({ jobId: "b", method: "b3lyp-d3bj",
      basis: "def2-tzvp" })]);
    expect(groups.map((g) => g.level)).toEqual(["r2scan-3c/def2-mtzvpp", "b3lyp-d3bj/def2-tzvp"]);
    expect(groups[0]!.warnings[0]).toMatch(/^These jobs used different methods or basis sets/);
  });

  it("does not compare Gibbs energies computed at different temperatures", () => {
    const [group] = isomerTable([
      row({ jobId: "a", gibbs: -153.83 }),
      row({ jobId: "b", gibbs: -153.81, conditions: { temperature_k: 350, pressure_pa: 101325 } }),
    ]);
    expect(group!.rows.map((r) => r.deltaG)).toEqual([null, null]);
  });

  it("lists a job without a result last, without relative energies", () => {
    const [group] = isomerTable([row({ jobId: "late", energy: null, elements: null }),
      row({ jobId: "a", energy: -153.854 })]);
    expect(group!.rows.map((r) => [r.jobId, r.note])).toEqual([["a", "no thermochemistry"], ["late", "no result yet"]]);
  });
});
```

Run (in `web/app`): `npx vitest run src/submit src/chem`
Expected: FAIL: each file fails to resolve the module it tests.

Create `web/app/src/submit/jobInput.ts`:

```ts
// Build the declarative job input (TOML) that the service parses (Plan 1, core/inputfile.py).
// The interface sends the same input a researcher could write by hand, so a job from the
// interface and one from `qcw submit` go through the same parsing and checks.

export type Task = "single-point" | "opt" | "freq" | "opt-freq";

export type MoleculeSource =
  | { kind: "smiles"; smiles: string }
  | { kind: "xyz"; xyz: string };

export interface MoleculeEntry {
  name: string;
  source: MoleculeSource;
  /** Left out of the input when null, so the service takes it from the SMILES or uses 0. */
  charge: number | null;
}

export interface CalculationChoice {
  task: Task;
  /** Left out when null, so the service applies its (provisional) default and records it. */
  method: string | null;
  basis: string | null;
}

/** A TOML basic string: quotes, backslashes and control characters are escaped. */
export function tomlString(value: string): string {
  let out = '"';
  for (const ch of value) {
    const code = ch.codePointAt(0)!;
    if (ch === '"') out += '\\"';
    else if (ch === "\\") out += "\\\\";
    else if (ch === "\n") out += "\\n";
    else if (ch === "\t") out += "\\t";
    else if (ch === "\r") out += "\\r";
    else if (code < 0x20 || code === 0x7f) out += `\\u${code.toString(16).padStart(4, "0")}`;
    else out += ch;
  }
  return out + '"';
}

export function buildJobInput(calc: CalculationChoice, molecules: readonly MoleculeEntry[]): string {
  if (molecules.length === 0) {
    throw new Error("a job input needs at least one molecule");
  }
  const lines = ["[calculation]", `task = ${tomlString(calc.task)}`];
  if (calc.method !== null) lines.push(`method = ${tomlString(calc.method)}`);
  if (calc.basis !== null) lines.push(`basis = ${tomlString(calc.basis)}`);
  for (const m of molecules) {
    lines.push("", "[[molecule]]", `name = ${tomlString(m.name)}`);
    if (m.source.kind === "smiles") {
      lines.push(`smiles = ${tomlString(m.source.smiles.trim())}`);
    } else {
      lines.push(`xyz = ${tomlString(m.source.xyz.trim())}`);
    }
    if (m.charge !== null) lines.push(`charge = ${m.charge}`);
  }
  return lines.join("\n") + "\n";
}
```

Create `web/app/src/submit/draft.ts`:

```ts
// The new-job form's state, checked before it is sent. The service checks everything again;
// these checks give the researcher feedback before a round trip.
import type { SubmissionIn } from "../api/types";
import { buildJobInput, type MoleculeEntry, type Task } from "./jobInput";

export interface DraftMolecule {
  name: string;
  kind: "smiles" | "xyz";
  text: string;
  charge: string; // "" leaves the charge to the SMILES or to 0
}

export interface Draft {
  project: string;
  molecules: DraftMolecule[];
  task: Task;
  target: string;
  device: "auto" | "cpu" | "gpu";
  startAt: string | null; // ISO, or null to start as soon as possible
  priority: string;
  after: string[];
  setName: string;
}

export function emptyMolecule(): DraftMolecule {
  return { name: "", kind: "smiles", text: "", charge: "" };
}

export function xyzAtomCount(text: string): number {
  return text.split(/\r?\n/).map((l) => l.trim().split(/\s+/))
    .filter((p) => p.length >= 4 && /^[A-Za-z]{1,3}$/.test(p[0]!) && p.slice(1, 4).every((v) => Number.isFinite(Number(v))))
    .length;
}

export function draftProblems(d: Draft): string[] {
  const problems: string[] = [];
  if (d.project === "") problems.push("Choose a project.");
  if (d.molecules.length === 0) problems.push("Add at least one molecule.");
  const names = new Set<string>();
  d.molecules.forEach((m, i) => {
    const which = `Molecule ${i + 1}`;
    if (m.name.trim() === "") problems.push(`${which} needs a name.`);
    else if (names.has(m.name.trim())) problems.push(`${which}: the name ${m.name.trim()} is used twice.`);
    names.add(m.name.trim());
    if (m.text.trim() === "") problems.push(`${which} needs a ${m.kind === "smiles" ? "SMILES string" : "structure"}.`);
    else if (m.kind === "xyz" && xyzAtomCount(m.text) === 0) {
      problems.push(`${which}: no line reads as an element and three coordinates in ångström.`);
    }
    if (m.charge.trim() !== "" && !/^[+-]?\d+$/.test(m.charge.trim())) {
      problems.push(`${which}: the charge must be a whole number.`);
    }
  });
  if (!/^[+-]?\d+$/.test(d.priority.trim())) problems.push("The priority must be a whole number.");
  return problems;
}

export function toSubmission(d: Draft): SubmissionIn {
  const molecules: MoleculeEntry[] = d.molecules.map((m) => ({ name: m.name.trim(),
    source: m.kind === "smiles" ? { kind: "smiles", smiles: m.text } : { kind: "xyz", xyz: m.text },
    charge: m.charge.trim() === "" ? null : Number(m.charge) }));
  return {
    project: d.project,
    input_toml: buildJobInput({ task: d.task, method: null, basis: null }, molecules),
    files: {},
    target: d.target,
    device: d.device === "auto" ? null : d.device,
    not_before: d.startAt,
    after: d.after,
    priority: Number(d.priority),
    set_name: d.setName.trim() === "" ? null : d.setName.trim(),
  };
}
```

Create `web/app/src/chem/units.ts`:

```ts
// Unit conversions for displayed energies. The service reports energies in hartree; the
// interface converts only for display and export, and always states the unit.
//
// Source: CODATA 2022 (NIST, https://physics.nist.gov/cgi-bin/cuu/Value?hr): the Hartree energy
// is 4.3597447222060e-18 J and 27.211386245981 eV; the Avogadro constant is 6.02214076e23 mol^-1
// (exact). The thermochemical calorie is 4.184 J (exact).

export const HARTREE_TO_KJ_PER_MOL = 2625.499639479; // 4.3597447222060e-18 J x 6.02214076e23 / 1000
export const HARTREE_TO_KCAL_PER_MOL = HARTREE_TO_KJ_PER_MOL / 4.184;
export const HARTREE_TO_EV = 27.211386245981;

export type EnergyUnit = "kJ/mol" | "kcal/mol" | "eV";

export function fromHartree(value: number, unit: EnergyUnit): number {
  switch (unit) {
    case "kJ/mol":
      return value * HARTREE_TO_KJ_PER_MOL;
    case "kcal/mol":
      return value * HARTREE_TO_KCAL_PER_MOL;
    case "eV":
      return value * HARTREE_TO_EV;
  }
}

/** An absolute energy in hartree with ten decimals, as the command line prints it. */
export function formatHartree(value: number): string {
  return `${value.toFixed(10)} hartree`;
}

/** A relative energy with a fixed number of decimals and an explicit sign for non-zero values. */
export function formatRelative(value: number, unit: EnergyUnit, decimals = 2): string {
  const rounded = value.toFixed(decimals);
  const zero = Number(rounded) === 0;
  return `${zero ? (0).toFixed(decimals) : value > 0 ? `+${rounded}` : rounded} ${unit}`;
}

/** The length of a dipole vector in debye. */
export function dipoleMagnitude(vector: readonly number[]): number {
  return Math.hypot(...vector);
}
```

Create `web/app/src/chem/isomers.ts`:

```ts
// The relative-energy table of a job set (spec section 2, job 2). Energies are compared only
// when they are comparable: the same method and basis set, the same formula, and for Gibbs
// energies the same temperature and pressure and a structure that is a minimum.
import { HARTREE_TO_KJ_PER_MOL } from "./units";

export interface IsomerInput {
  jobId: string;
  name: string;
  method: string;
  basis: string;
  /** null when the job has no completed result yet. */
  elements: readonly string[] | null;
  energy: number | null; // hartree
  gibbs: number | null; // hartree, absolute, including E0
  conditions: { temperature_k: number; pressure_pa: number } | null;
  isMinimum: boolean | null;
}

export interface IsomerRow extends IsomerInput {
  formula: string | null;
  deltaE: number | null; // kJ/mol
  deltaG: number | null; // kJ/mol
  note: string | null;
}

export interface IsomerGroup {
  level: string;
  rows: IsomerRow[];
  warnings: string[];
}

/** The Hill formula: C first, then H, then the other elements in alphabetical order. */
export function hillFormula(elements: readonly string[]): string {
  const counts = new Map<string, number>();
  for (const e of elements) counts.set(e, (counts.get(e) ?? 0) + 1);
  const keys = [...counts.keys()];
  const order = counts.has("C")
    ? ["C", ...(counts.has("H") ? ["H"] : []), ...keys.filter((k) => k !== "C" && k !== "H").sort()]
    : keys.sort();
  return order.map((k) => `${k}${counts.get(k)! > 1 ? counts.get(k) : ""}`).join("");
}

export function isomerTable(inputs: readonly IsomerInput[]): IsomerGroup[] {
  const levels = new Map<string, IsomerInput[]>();
  for (const row of inputs) {
    const level = `${row.method}/${row.basis}`;
    levels.set(level, [...(levels.get(level) ?? []), row]);
  }
  const groups: IsomerGroup[] = [];
  for (const [level, members] of levels) {
    const warnings: string[] = [];
    if (levels.size > 1) {
      warnings.push("These jobs used different methods or basis sets, so energies are compared " +
        "only within each level of theory.");
    }
    const done = members.filter((m) => m.energy !== null && m.elements !== null);
    const formulas = [...new Set(done.map((m) => hillFormula(m.elements!)))];
    const sameFormula = formulas.length <= 1;
    if (!sameFormula) {
      warnings.push(`The structures have different formulas (${formulas.join(", ")}), so they ` +
        "are not isomers and their energies are not compared.");
    }
    const minE = Math.min(...done.map((m) => m.energy!));
    const withG = done.filter((m) => m.gibbs !== null && m.isMinimum === true);
    const conditions = [...new Set(withG.map((m) =>
      `${m.conditions!.temperature_k} K and ${m.conditions!.pressure_pa} Pa`))];
    const sameConditions = conditions.length <= 1;
    if (!sameConditions) {
      warnings.push(`The Gibbs energies were computed at different conditions (${conditions.join("; ")}), ` +
        "so they are not compared.");
    }
    const minG = Math.min(...withG.map((m) => m.gibbs!));
    const rows = members.map((m): IsomerRow => {
      const formula = m.elements ? hillFormula(m.elements) : null;
      if (m.energy === null || m.elements === null) {
        return { ...m, formula, deltaE: null, deltaG: null, note: "no result yet" };
      }
      const hasG = m.gibbs !== null && m.isMinimum === true;
      let note: string | null = null;
      if (m.isMinimum === false) note = "NOT A MINIMUM: no Gibbs energy";
      else if (m.isMinimum === null) note = "no frequencies: no Gibbs energy";
      else if (m.gibbs === null) note = "no thermochemistry";
      return { ...m, formula,
        deltaE: sameFormula ? (m.energy - minE) * HARTREE_TO_KJ_PER_MOL : null,
        deltaG: sameFormula && sameConditions && hasG ? (m.gibbs! - minG) * HARTREE_TO_KJ_PER_MOL : null,
        note };
    });
    rows.sort((a, b) => (a.deltaE ?? Infinity) - (b.deltaE ?? Infinity));
    groups.push({ level, rows, warnings });
  }
  return groups;
}
```

Run (in `web/app`): `npx vitest run src/submit src/chem`
Expected: PASS. (`Tests  21 passed`)

- [ ] **Step 2: Write a failing test for the projects page, then the four screens.** The interface sends the same declarative input a researcher writes by hand; molecules go inline as `smiles = ...` or `xyz = ...`. Plan 4b adds structure files other than XYZ, the sketch, the name lookup and the method list with its caveat notes to this form.

Create `web/app/src/screens/ProjectsScreen.test.tsx`:

```tsx
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { ProjectsScreen } from "./ProjectsScreen";

function setup() {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  const root = createRootRoute({ component: Outlet });
  const list = createRoute({ getParentRoute: () => root, path: "/projects", component: ProjectsScreen });
  const one = createRoute({ getParentRoute: () => root, path: "/projects/$projectId",
    component: function One() { return <h1>opened {one.useParams().projectId}</h1>; } });
  const router = createRouter({ routeTree: root.addChildren([list, one]),
    history: createMemoryHistory({ initialEntries: ["/projects"] }) });
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
    <RouterProvider router={router} /></QueryClientProvider></ApiProvider>);
  return api;
}

describe("the projects page", () => {
  it("lists the projects and opens a new one after creating it", async () => {
    const api = setup();
    expect(await screen.findByText("Thesis chapter 3")).toBeTruthy();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Name"), "Keto-enol tautomers");
    await user.click(screen.getByRole("button", { name: "Create the project" }));
    const created = (await api.projects()).find((p) => p.name === "Keto-enol tautomers")!;
    expect(created.path).toBe("~/qchem-workbench/keto-enol-tautomers");
    expect(await screen.findByText(`opened ${created.project_id}`)).toBeTruthy();
  });
});
```

Run (in `web/app`): `npx vitest run src/screens/ProjectsScreen.test.tsx`
Expected: FAIL: `Failed to resolve import "./ProjectsScreen"`.

Create `web/app/src/ui/download.ts`:

```ts
/** Offer `text` to the browser as a file download. */
export function downloadText(filename: string, text: string, type = "text/plain"): void {
  const url = URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}
```

Create `web/app/src/screens/ProjectsScreen.tsx`:

```tsx
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import type { ProjectOut } from "../api/types";
import { useApi } from "../app/api-context";
import { formatLocal } from "../format/time";
import { ErrorNote } from "../ui/Badges";
import { RowTable } from "../ui/RowTable";

export function ProjectsScreen() {
  const api = useApi();
  const client = useQueryClient();
  const navigate = useNavigate();
  const projects = useQuery({ queryKey: ["projects"], queryFn: () => api.projects() });
  const [name, setName] = useState("");
  const [path, setPath] = useState("");
  const [existing, setExisting] = useState("");
  const done = (p: ProjectOut) => {
    void client.invalidateQueries({ queryKey: ["projects"] });
    void navigate({ to: "/projects/$projectId", params: { projectId: p.project_id } });
  };
  const create = useMutation({ mutationFn: () => api.createProject({ name: name.trim(),
    path: path.trim() === "" ? null : path.trim() }), onSuccess: done });
  const register = useMutation({ mutationFn: () => api.registerProject({ path: existing.trim() }), onSuccess: done });
  const submitCreate = (e: FormEvent) => { e.preventDefault(); create.mutate(); };
  const submitRegister = (e: FormEvent) => { e.preventDefault(); register.mutate(); };
  return (
    <>
      <section className="panel" aria-labelledby="projects-title">
        <h1 id="projects-title">Projects</h1>
        <p className="hint">Each project is a folder on this computer that holds its molecules, jobs and results.</p>
        <ErrorNote error={projects.error} />
        <RowTable rows={projects.data ?? []} rowKey={(p) => p.project_id} label="Projects"
          empty="No projects yet. Create one below."
          onOpen={(p) => void navigate({ to: "/projects/$projectId", params: { projectId: p.project_id } })}
          columns={[
            { header: "Name", cell: (p) => p.name },
            { header: "Folder", cell: (p) => <span className="mono">{p.path}</span> },
            { header: "Created", cell: (p) => formatLocal(p.created_at) },
            { header: "Available", cell: (p) => p.available ? "yes" : "the folder cannot be found" },
          ]} />
      </section>
      <div className="grid-2">
        <form className="panel" onSubmit={submitCreate} aria-labelledby="new-project">
          <h2 id="new-project">New project</h2>
          <label className="field"><span>Name</span>
            <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={200} /></label>
          <label className="field"><span>Folder (optional)</span>
            <input value={path} onChange={(e) => setPath(e.target.value)} placeholder="the projects folder in settings" /></label>
          <button className="primary" disabled={name.trim() === "" || create.isPending}>Create the project</button>
          <ErrorNote error={create.error} />
        </form>
        <form className="panel" onSubmit={submitRegister} aria-labelledby="add-project">
          <h2 id="add-project">Add an existing project folder</h2>
          <p className="hint">For a project folder copied from another computer or restored from a backup.</p>
          <label className="field"><span>Folder</span>
            <input value={existing} onChange={(e) => setExisting(e.target.value)} required /></label>
          <button disabled={existing.trim() === "" || register.isPending}>Add the folder</button>
          <ErrorNote error={register.error} />
        </form>
      </div>
    </>
  );
}
```

Create `web/app/src/screens/ProjectScreen.tsx`:

```tsx
import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useApi } from "../app/api-context";
import { formatLocal } from "../format/time";
import { ErrorNote } from "../ui/Badges";
import { RowTable } from "../ui/RowTable";
import { JobTable } from "./JobsScreen";

export function ProjectScreen({ projectId }: { projectId: string }) {
  const api = useApi();
  const navigate = useNavigate();
  const project = useQuery({ queryKey: ["project", projectId], queryFn: () => api.project(projectId) });
  const jobs = useQuery({ queryKey: ["jobs", { project: projectId }], queryFn: () => api.jobs({ project: projectId }) });
  const sets = useQuery({ queryKey: ["sets", projectId], queryFn: () => api.sets(projectId) });
  if (project.error) return <ErrorNote error={project.error} />;
  const p = project.data;
  return (
    <>
      <section className="panel" aria-labelledby="project-title">
        <div className="panel-head">
          <h1 id="project-title">{p?.name ?? "Project"}</h1>
          <div className="actions">
            <Link to="/submit" search={{ project: projectId }} className="button-link">New job in this project</Link>
          </div>
        </div>
        {p && <p className="hint mono">{p.path}</p>}
      </section>
      <section className="panel" aria-labelledby="sets-title">
        <h2 id="sets-title">Job sets</h2>
        <p className="hint">A job set groups related jobs, such as isomers to rank by energy.</p>
        <ErrorNote error={sets.error} />
        <RowTable rows={sets.data ?? []} rowKey={(s) => s.set_id} label="Job sets" empty="No job sets in this project."
          onOpen={(s) => void navigate({ to: "/sets/$setId", params: { setId: s.set_id } })}
          columns={[
            { header: "Name", cell: (s) => s.name },
            { header: "Jobs", cell: (s) => `${s.jobs.length} (${s.jobs.filter((j) => j.state === "finished").length} finished)` },
            { header: "Created", cell: (s) => formatLocal(s.created_at) },
          ]} />
      </section>
      <section className="panel" aria-labelledby="project-jobs">
        <h2 id="project-jobs">Jobs</h2>
        <ErrorNote error={jobs.error} />
        <JobTable jobs={jobs.data ?? []} label="Jobs in this project" />
      </section>
    </>
  );
}
```

Create `web/app/src/screens/SubmitScreen.tsx`:

```tsx
// New job (spec section 2, jobs 1 to 3; scheduling in section 4). Molecules come in as SMILES
// strings or XYZ structures, typed or read from a file; the service builds 3D structures from
// SMILES with RDKit. The method picker, 2D sketching, other file formats and name lookup come
// with the molecule services of Plan 4b; until then the service applies its default method,
// which the job then lists among its provisional defaults.
import { useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { useApi } from "../app/api-context";
import { TASK_LABEL } from "../format/labels";
import { fromLocalInput } from "../format/time";
import { draftProblems, emptyMolecule, toSubmission, type Draft, type DraftMolecule } from "../submit/draft";
import type { Task } from "../submit/jobInput";
import { ErrorNote } from "../ui/Badges";

const TASK_HELP: Record<Task, string> = {
  "single-point": "The energy, dipole moment and orbital energies at the given structure.",
  opt: "Find the nearest minimum-energy structure.",
  freq: "Vibrational frequencies and IR intensities at the given structure, which should already be optimised with the same method.",
  "opt-freq": "Optimise, then compute frequencies, the IR spectrum and, at a minimum, thermochemistry. Use this to check a structure by IR or rank isomers.",
};

function MoleculeRow({ m, index, onChange, onRemove }: { m: DraftMolecule; index: number;
  onChange: (m: DraftMolecule) => void; onRemove?: () => void }) {
  const readFile = async (file: File) => onChange({ ...m, kind: "xyz", text: await file.text(),
    name: m.name || file.name.replace(/\.xyz$/i, "") });
  return (
    <fieldset>
      <legend>Molecule {index + 1}</legend>
      <label className="field"><span>Name</span>
        <input value={m.name} onChange={(e) => onChange({ ...m, name: e.target.value })} maxLength={200} /></label>
      <div className="filters" role="radiogroup" aria-label={`Molecule ${index + 1} input`}>
        <label><input type="radio" name={`kind-${index}`} checked={m.kind === "smiles"} onChange={() => onChange({ ...m, kind: "smiles" })} /> SMILES</label>
        <label><input type="radio" name={`kind-${index}`} checked={m.kind === "xyz"} onChange={() => onChange({ ...m, kind: "xyz" })} /> XYZ coordinates (ångström)</label>
      </div>
      {m.kind === "smiles" ? (
        <label className="field"><span>SMILES</span>
          <input className="mono" value={m.text} onChange={(e) => onChange({ ...m, text: e.target.value })} placeholder="CC=O" /></label>
      ) : (
        <>
          <label className="field"><span>XYZ structure</span>
            <textarea className="mono" rows={5} value={m.text} onChange={(e) => onChange({ ...m, text: e.target.value })}
              placeholder={"O 0.0000 0.0000 0.1173\nH 0.0000 0.7572 -0.4692\nH 0.0000 -0.7572 -0.4692"} /></label>
          <label>Read an XYZ file <input type="file" accept=".xyz,text/plain"
            onChange={(e) => { const f = e.target.files?.[0]; if (f) void readFile(f); }} /></label>
        </>
      )}
      <p className="hint">SMILES and XYZ files are read on this computer; nothing is sent elsewhere.</p>
      <label className="field"><span>Charge (optional)</span>
        <input value={m.charge} onChange={(e) => onChange({ ...m, charge: e.target.value })} inputMode="numeric" style={{ width: "6em" }} /></label>
      <p className="hint">Version 1 runs closed-shell molecules only (spin multiplicity 1).</p>
      {onRemove && <button type="button" onClick={onRemove}>Remove molecule {index + 1}</button>}
    </fieldset>
  );
}

export function SubmitScreen({ project }: { project?: string }) {
  const api = useApi();
  const navigate = useNavigate();
  const projects = useQuery({ queryKey: ["projects"], queryFn: () => api.projects() });
  const targets = useQuery({ queryKey: ["targets"], queryFn: () => api.targets() });
  const [d, setD] = useState<Draft>({ project: project ?? "", molecules: [emptyMolecule()], task: "opt-freq",
    target: "", device: "auto", startAt: null, priority: "0", after: [], setName: "" });
  const [startText, setStartText] = useState("");
  const [tried, setTried] = useState(false);
  const chosen = d.project || projects.data?.[0]?.project_id || "";
  // The stub target writes stand-in results within seconds, so a demonstration starts there.
  const target = d.target || (targets.data?.some((t) => t.name === "stub") ? "stub" : "local");
  const draft = { ...d, project: chosen, target, startAt: startText ? fromLocalInput(startText) : null };
  const open = useQuery({ queryKey: ["jobs", { project: chosen, open: true }], enabled: chosen !== "",
    queryFn: () => api.jobs({ project: chosen, state: ["queued", "submitted", "running"] }) });
  const submit = useMutation({ mutationFn: () => api.submit(toSubmission(draft)),
    onSuccess: (out) => void navigate(out.set_id
      ? { to: "/sets/$setId", params: { setId: out.set_id } }
      : { to: "/jobs/$jobId", params: { jobId: out.jobs[0]!.job_id } }) });
  const problems = draftProblems(draft);
  const send = (e: FormEvent) => {
    e.preventDefault();
    setTried(true);
    if (problems.length === 0) submit.mutate();
  };
  const setMolecule = (i: number, m: DraftMolecule) => setD({ ...d, molecules: d.molecules.map((x, j) => j === i ? m : x) });
  return (
    <form className="panel" onSubmit={send} aria-labelledby="submit-title" noValidate>
      <h1 id="submit-title">New job</h1>
      <div className="grid-2">
        <div>
          <label className="field"><span>Project</span>
            <select value={chosen} onChange={(e) => setD({ ...d, project: e.target.value })}>
              {(projects.data ?? []).map((p) => <option key={p.project_id} value={p.project_id}>{p.name}</option>)}
            </select></label>
          {d.molecules.map((m, i) => (
            <MoleculeRow key={i} m={m} index={i} onChange={(x) => setMolecule(i, x)}
              onRemove={d.molecules.length > 1 ? () => setD({ ...d, molecules: d.molecules.filter((_, j) => j !== i) }) : undefined} />
          ))}
          <button type="button" onClick={() => setD({ ...d, molecules: [...d.molecules, emptyMolecule()] })}>Add another molecule</button>
          {d.molecules.length > 1 && (
            <label className="field"><span>Job set name</span>
              <input value={d.setName} onChange={(e) => setD({ ...d, setName: e.target.value })} placeholder="for example, C2H4O isomers" />
              <span className="hint">The molecules become one job set, so that their energies can be compared.</span></label>
          )}
        </div>
        <div>
          <fieldset>
            <legend>Calculation</legend>
            {(Object.keys(TASK_LABEL) as Task[]).map((t) => (
              <label key={t} className="field" style={{ flexDirection: "row", alignItems: "flex-start" }}>
                <input type="radio" name="task" checked={d.task === t} onChange={() => setD({ ...d, task: t })} />
                <span><strong>{TASK_LABEL[t]}</strong><br /><span className="hint">{TASK_HELP[t]}</span></span>
              </label>
            ))}
            <p className="note provisional">Method and basis set: the workbench default, which is provisional until a chemist reviews it. The job lists every default it used.</p>
          </fieldset>
          <fieldset>
            <legend>Where and when</legend>
            <label className="field"><span>Target</span>
              <select value={target} onChange={(e) => setD({ ...d, target: e.target.value })}>
                {(targets.data ?? [{ name: "local" }]).map((t) => <option key={t.name} value={t.name}>
                  {t.name === "stub" ? "stub (stand-in values, no calculation)" : t.name}</option>)}
              </select></label>
            <label className="field"><span>Device</span>
              <select value={d.device} onChange={(e) => setD({ ...d, device: e.target.value as Draft["device"] })}>
                <option value="auto">Automatic: the GPU when it can run the method, otherwise the CPU</option>
                <option value="cpu">CPU</option><option value="gpu">GPU</option>
              </select></label>
            <label className="field"><span>Start</span>
              <input type="datetime-local" value={startText} onChange={(e) => setStartText(e.target.value)} />
              <span className="hint">Leave empty to start as soon as the target has a free slot and its run window is open.</span></label>
            <label className="field"><span>Priority</span>
              <input value={d.priority} onChange={(e) => setD({ ...d, priority: e.target.value })} inputMode="numeric" style={{ width: "6em" }} />
              <span className="hint">Higher numbers start first within a target's queue.</span></label>
            <label className="field"><span>Start after these jobs finish</span>
              <select multiple value={d.after} size={Math.min(6, Math.max(2, open.data?.length ?? 2))}
                onChange={(e) => setD({ ...d, after: [...e.target.selectedOptions].map((o) => o.value) })}>
                {(open.data ?? []).map((j) => <option key={j.job_id} value={j.job_id}>{j.name} ({j.state})</option>)}
              </select>
              <span className="hint">If one of them fails, this job does not start, and it shows which one failed.</span></label>
          </fieldset>
        </div>
      </div>
      {tried && problems.length > 0 && (
        <ul className="marking tone-error" role="alert">{problems.map((p) => <li key={p}>{p}</li>)}</ul>
      )}
      <ErrorNote error={submit.error} />
      <button className="primary" disabled={submit.isPending}>Submit</button>
    </form>
  );
}
```

Create `web/app/src/screens/SetScreen.tsx`:

```tsx
// A job set and, when its jobs are isomers, their relative energies (spec section 2, job 2).
import { useMutation, useQueries, useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import type { ResultOut } from "../api/types";
import { useApi } from "../app/api-context";
import { isomerTable, type IsomerInput } from "../chem/isomers";
import { downloadText } from "../ui/download";
import { formatHartree, formatRelative, fromHartree, HARTREE_TO_KJ_PER_MOL, type EnergyUnit } from "../chem/units";
import { GAS_PHASE } from "../format/labels";
import { fromLocalInput } from "../format/time";
import { ErrorNote, StateBadge, StubNotice } from "../ui/Badges";
import { isStub } from "../chem/stub";

export function SetScreen({ setId }: { setId: string }) {
  const api = useApi();
  const [unit, setUnit] = useState<EnergyUnit>("kJ/mol");
  const [when, setWhen] = useState("");
  const set = useQuery({ queryKey: ["set", setId], queryFn: () => api.set(setId) });
  const jobs = set.data?.jobs ?? [];
  const results = useQueries({ queries: jobs.map((j) => ({ queryKey: ["result", j.job_id],
    queryFn: () => api.result(j.job_id), enabled: j.state === "finished" && j.result_available })) });
  const cancel = useMutation({ mutationFn: () => api.cancelSet(setId) });
  const reschedule = useMutation({ mutationFn: (v: string | null) => api.rescheduleSet(setId, v) });
  if (set.error) return <ErrorNote error={set.error} />;
  const inputs: IsomerInput[] = jobs.map((j, i) => {
    const out: ResultOut | undefined = results[i]?.data;
    const done = out?.summary.status === "completed";
    return { jobId: j.job_id, name: j.name, method: j.method, basis: j.basis,
      elements: done ? out!.result.final_molecule?.elements ?? null : null,
      energy: done ? out!.summary.energy_hartree : null,
      gibbs: done ? out!.summary.thermochemistry?.gibbs_hartree ?? null : null,
      conditions: out?.summary.thermochemistry ? { temperature_k: out.summary.thermochemistry.temperature_k,
        pressure_pa: out.summary.thermochemistry.pressure_pa } : null,
      isMinimum: done ? out!.summary.is_minimum : null };
  });
  const groups = isomerTable(inputs);
  const show = (kj: number | null) => kj === null ? "" : formatRelative(fromHartree(kj / HARTREE_TO_KJ_PER_MOL, unit), unit);
  const csv = () => ["# Relative energies; gas-phase values", "level,name,job_id,formula,E_hartree,dE_kJ_mol,G_hartree,dG_kJ_mol,note",
    ...groups.flatMap((g) => g.rows.map((r) => [g.level, `"${r.name}"`, r.jobId, r.formula ?? "", r.energy ?? "",
      r.deltaE?.toFixed(4) ?? "", r.gibbs ?? "", r.deltaG?.toFixed(4) ?? "", r.note ?? ""].join(",")))].join("\n") + "\n";
  return (
    <section className="panel" aria-labelledby="set-title">
      <div className="panel-head">
        <h1 id="set-title">{set.data?.name ?? "Job set"}</h1>
        <div className="actions">
          <label>Units <select value={unit} onChange={(e) => setUnit(e.target.value as EnergyUnit)}>
            <option>kJ/mol</option><option>kcal/mol</option><option>eV</option></select></label>
          <button type="button" onClick={() => downloadText(`${set.data?.name ?? setId}-energies.csv`, csv(), "text/csv")}>Download the table (CSV)</button>
        </div>
      </div>
      {results.some((r) => r.data && isStub(r.data.result)) && <StubNotice />}
      <p className="note">{GAS_PHASE} Relative energies of tautomers can change between the gas phase and solution.</p>
      {groups.map((g) => (
        <div key={g.level}>
          <h2>{g.level}</h2>
          {g.warnings.map((w) => <p key={w} className="marking tone-warning" role="note">{w}</p>)}
          <table className="rows" aria-label={`Relative energies, ${g.level}`}>
            <thead><tr><th>Molecule</th><th>Formula</th><th className="num">E (hartree)</th><th className="num">ΔE</th>
              <th className="num">G (hartree)</th><th className="num">ΔG</th><th>Note</th></tr></thead>
            <tbody>
              {g.rows.map((r) => (
                <tr key={r.jobId}>
                  <td><Link to="/jobs/$jobId" params={{ jobId: r.jobId }}>{r.name}</Link></td>
                  <td>{r.formula}</td>
                  <td className="num mono">{r.energy === null ? "" : formatHartree(r.energy).replace(" hartree", "")}</td>
                  <td className="num">{show(r.deltaE)}</td>
                  <td className="num mono">{r.gibbs === null ? "" : formatHartree(r.gibbs).replace(" hartree", "")}</td>
                  <td className="num">{show(r.deltaG)}</td>
                  <td className={r.note?.startsWith("NOT A MINIMUM") ? "tone-error" : undefined}>{r.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
      <h2>Jobs</h2>
      <ul>{jobs.map((j) => <li key={j.job_id}><Link to="/jobs/$jobId" params={{ jobId: j.job_id }}>{j.name}</Link> <StateBadge job={j} /></li>)}</ul>
      {jobs.some((j) => j.state === "queued") && (
        <fieldset>
          <legend>Schedule the queued jobs of this set</legend>
          <label>Start at <input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} /></label>{" "}
          <button type="button" disabled={when === ""} onClick={() => reschedule.mutate(fromLocalInput(when))}>Set start time</button>{" "}
          <button type="button" onClick={() => reschedule.mutate(null)}>Start as soon as possible</button>{" "}
          <button type="button" className="danger" onClick={() => cancel.mutate()}>Cancel the set</button>
        </fieldset>
      )}
      <ErrorNote error={cancel.error ?? reschedule.error} />
    </section>
  );
}
```

- [ ] **Step 3: Add the routes, the sections and the job's link to its set.** In `web/app/src/app/router.tsx`:

In `web/app/src/app/router.tsx`, replace:

```tsx
import { Layout } from "./Layout";
```

with:

```tsx
import { ProjectScreen } from "../screens/ProjectScreen";
import { ProjectsScreen } from "../screens/ProjectsScreen";
import { SetScreen } from "../screens/SetScreen";
import { SubmitScreen } from "../screens/SubmitScreen";
import { Layout } from "./Layout";
```

In `web/app/src/app/router.tsx`, replace:

```tsx

const tree = root.addChildren([index, jobs, job]);
```

with:

```tsx

const projects = createRoute({ getParentRoute: () => root, path: "/projects", component: ProjectsScreen });
const project = createRoute({ getParentRoute: () => root, path: "/projects/$projectId",
  component: function ProjectRoute() { return <ProjectScreen projectId={project.useParams().projectId} />; } });
const submit = createRoute({ getParentRoute: () => root, path: "/submit",
  validateSearch: (search: Record<string, unknown>): { project?: string } =>
    typeof search.project === "string" ? { project: search.project } : {},
  component: function SubmitRoute() { return <SubmitScreen project={submit.useSearch().project} />; } });
const set = createRoute({ getParentRoute: () => root, path: "/sets/$setId",
  component: function SetRoute() { return <SetScreen setId={set.useParams().setId} />; } });

const tree = root.addChildren([index, jobs, job, projects, project, submit, set]);
```

In `web/app/src/app/Layout.tsx`, add Projects before Jobs and New job after it:

In `web/app/src/app/Layout.tsx`, replace:

```tsx
  { to: "/jobs", label: "Jobs", icon: "list" },
```

with:

```tsx
  { to: "/projects", label: "Projects", icon: "folder" },
  { to: "/jobs", label: "Jobs", icon: "list" },
  { to: "/submit", label: "New job", icon: "plus" },
```

In `web/app/src/screens/JobScreen.tsx`, replace:

```tsx
{j.set_id && <><dt>Job set</dt><dd className="mono">{j.set_id}</dd></>}
```

with:

```tsx
{j.set_id && <><dt>Job set</dt><dd><Link to="/sets/$setId" params={{ setId: j.set_id }}>open the set</Link></dd></>}
```

Run (in `web/app`): `npx vitest run src/screens/ProjectsScreen.test.tsx`
Expected: PASS. (`Tests  1 passed`)

Run (in `web/app`): `npm run typecheck`
Expected: No output, exit code 0.

Run (in `web/app`): `npx vitest run`
Expected: PASS. (`Tests  116 passed`)

- [ ] **Step 4: Click through it.** Create a project, press `n`, submit `CC=O` named acetaldehyde to the preselected `stub` target and watch it finish; add `C=CO` and `C1CO1` as a second submission with three molecules and a set name, and open the set's energy table.

- [ ] **Commit**

```bash
git add web/app/src
git commit -m "Add projects, molecule input and the new-job form with scheduling, and the job-set energy table"
```

---

### Task 5: Result views: energy, structure, IR spectrum, thermochemistry and the methods paragraph (the demonstration is complete)

Show a finished job's result in tabs: the summary with energy, dipole, orbital energies, thermochemistry and the chemistry markings; the structure, which the researcher turns with the mouse or the arrow keys, with its coordinates; the IR spectrum against measured peaks; the export with the methods paragraph; and the provenance. Every stub-engine result carries the stand-in label and shows no citations.

**Files:**
- Create: `web/app/src/chem/spectrum.ts`, `web/app/src/chem/export.ts`, `web/app/src/results/ResultPanels.tsx`, `web/app/src/results/SpectrumView.tsx`, `web/app/src/structure/geometry.ts`, `web/app/src/structure/StructureSlot.tsx`
- Modify: `web/app/src/screens/JobScreen.tsx` (replaced)
- Test: `web/app/src/chem/spectrum.test.ts`, `web/app/src/chem/export.test.ts`, `web/app/src/structure/geometry.test.ts`

**Interfaces:**
- Consumes: `api.result(jobId)`, `ResultOut`, `isStub`, `StubNotice`, the units and labels.
- Produces: `scaleModes`, `broadened`, `parsePeakList`, `matchPeaks`, `parseSpectrum`, `DEFAULT_SCALE_FACTOR = 1`, `DEFAULT_FWHM_CM1 = 10`, `DISPLAY_DEFAULTS_SOURCE`; `moleculeXyz`, `resultSummaryText`, `frequenciesCsv`; `ResultSummaryPanel`, `StructurePanel`, `ExportPanel`, `ProvenancePanel`, `SpectrumView`; `guessBonds`, `rotate`, `project`; `StructureSlot({molecule, label})`, the one place where the 3D editor (Plan 5) renders into the interface.

- [ ] **Step 1: Write the failing tests.** The spectrum tests use the water fixture of `tests/conftest.py`; the export tests use the stub engine's water result from Task 2.

Create `web/app/src/chem/spectrum.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { broadened, matchPeaks, parsePeakList, parseSpectrum, scaleModes } from "./spectrum";

// The water fixture of tests/conftest.py.
const FREQS = [1636.55, 3869.16, 3990.46];
const INTS = [79.2, 4.8, 42.5];

describe("the predicted IR spectrum", () => {
  it("scales each harmonic frequency by the chosen factor", () => {
    expect(scaleModes(FREQS, INTS, 0.96).map((m) => Number(m.scaled.toFixed(4))))
      .toEqual([1571.088, 3714.3936, 3830.8416]);
  });

  it("leaves frequencies unchanged at the default factor of 1", () => {
    expect(scaleModes(FREQS, INTS, 1).map((m) => m.scaled)).toEqual(FREQS);
  });

  it("marks an imaginary mode and leaves it out of the broadened curve", () => {
    const modes = scaleModes([-412.3, 1600], [210, 50], 1);
    expect(modes[0]!.imaginary).toBe(true);
    const curve = broadened(modes, 10, 400, 420, 20);
    expect(curve.y[0]).toBeCloseTo(50 * 25 / (1200 * 1200 + 25), 10);
  });

  it("puts the full intensity at the centre of an isolated band and half at half the width", () => {
    const modes = scaleModes([1000], [80], 1);
    const curve = broadened(modes, 10, 995, 1000, 5);
    expect(curve.x).toEqual([995, 1000]);
    expect(curve.y).toEqual([40, 80]);
  });

  it("refuses a scale factor that is not positive", () => {
    expect(() => scaleModes(FREQS, INTS, 0)).toThrow("the scale factor must be a positive number");
  });
});

describe("measured peaks", () => {
  it("reads one peak per line with an optional label, and reports lines it cannot read", () => {
    expect(parsePeakList("# from the FTIR report\n1595 m\n3657, s, O-H stretch\n3756\tw\nabout 1700\n"))
      .toEqual({ peaks: [{ wavenumber: 1595, label: "m" },
        { wavenumber: 3657, label: "s, O-H stretch" }, { wavenumber: 3756, label: "w" }],
      problems: ['line 5: "about 1700" does not start with a wavenumber in cm-1'] });
  });

  it("pairs each measured peak with the nearest scaled mode and gives the difference", () => {
    const modes = scaleModes(FREQS, INTS, 0.96);
    const matches = matchPeaks([{ wavenumber: 1595, label: "" }, { wavenumber: 3756, label: "" }], modes);
    expect(matches.map((m) => [m.mode?.number, Number(m.difference?.toFixed(4))]))
      .toEqual([[1, -23.912], [2, -41.6064]]);
  });

  it("skips modes weaker than the intensity threshold when pairing", () => {
    const modes = scaleModes(FREQS, INTS, 1);
    expect(matchPeaks([{ wavenumber: 3870, label: "" }], modes, 10)[0]!.mode?.number).toBe(3);
  });
});

describe("a measured spectrum file", () => {
  it("reads two columns after a header, sorts them and scales absorbance to 0..1", () => {
    expect(parseSpectrum("cm-1,A\n2000,0.5\n1000,0.1\n1500,0.9\n", "absorbance"))
      .toEqual({ x: [1000, 1500, 2000], y: [0, 1, 0.5] });
  });

  it("turns a transmittance trace over so that bands point up", () => {
    expect(parseSpectrum("1000 100\n1500 20\n2000 60", "transmittance").y).toEqual([0, 1, 0.5]);
  });

  it("refuses a file without two rows of numbers", () => {
    expect(() => parseSpectrum("wavenumber;T\n", "transmittance")).toThrow(
      "the file has fewer than two rows of two numbers (wavenumber, value)");
  });
});
```

Create `web/app/src/chem/export.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import results from "../api/mock/results.json";
import type { JobOut, ResultOut } from "../api/types";
import { frequenciesCsv, moleculeXyz, resultSummaryText } from "./export";
import { scaleModes } from "./spectrum";

// The stub engine's result for the water fixture (scripts/make_mock_results.py).
const water = (results as unknown as Record<string, ResultOut>)["job-water"]!;
const notMinimum = (results as unknown as Record<string, ResultOut>)["job-not-minimum"]!;
const job = { job_id: "job-water", name: "water", task: "opt-freq", method: "r2scan-3c",
  basis: "def2-mtzvpp", provisional_defaults: ["method", "scf_conv_tol"] } as JobOut;

describe("exports for a paper", () => {
  it("writes the final structure as an XYZ file", () => {
    expect(moleculeXyz(water.result.final_molecule!, "water  r2SCAN-3c\nfinal")).toBe(
      "3\nwater r2SCAN-3c final\n" +
      "O      0.00000000     0.00000000     0.11730000\n" +
      "H      0.00000000     0.75720000    -0.46920000\n" +
      "H      0.00000000    -0.75720000    -0.46920000\n");
  });

  it("states the gas phase, the dipole, the orbitals and the provisional defaults", () => {
    const text = resultSummaryText(job, water);
    expect(text).toContain("All results are gas-phase values.\n");
    expect(text).toContain("Electronic energy: -76.1305314079 hartree\n");
    expect(text).toContain("Dipole moment about the centre of mass: 0.5850 D (x -0.1450, y -0.3750, z -0.4250 D)\n");
    expect(text).toContain("HOMO: -0.320400 hartree (-8.719 eV)\nLUMO: 0.038400 hartree (1.045 eV)\n" +
      "HOMO-LUMO gap: 9.763 eV\n");
    expect(text).toContain("Provisional defaults (pending expert review): method, scf_conv_tol.\n");
  });

  it("labels a stub-engine result as stand-in data and lists no references", () => {
    const text = resultSummaryText(job, water);
    expect(text.split("\n")[1]).toBe("STAND-IN DATA. Stand-in data: no calculation was run. The " +
      "workbench's stub engine wrote these values to show how the app works; they must not be " +
      "reported as results.");
    expect(text).not.toContain("References");
  });

  it("marks a structure that is not a minimum as the command line does", () => {
    expect(resultSummaryText(job, notMinimum)).toContain("NOT A MINIMUM: imaginary frequencies present\n");
  });

  it("writes the frequencies with the scale factor and line width used", () => {
    expect(frequenciesCsv(scaleModes([1636.55, -20], [79.2, 1], 0.96), 0.96, 10)).toBe(
      "# Harmonic frequencies and IR intensities; gas-phase values\n" +
      "# Scale factor 0.96 (chosen by the researcher); Lorentzian line width 10 cm-1 for display only\n" +
      "mode,harmonic_cm1,scaled_cm1,intensity_km_mol,imaginary\n" +
      "1,1636.55,1571.088,79.2,false\n2,-20,-19.2,1,true\n");
  });
});
```

Create `web/app/src/structure/geometry.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { guessBonds, project, rotate, type Vec3 } from "./geometry";

const WATER: Vec3[] = [[0, 0, 0.1173], [0, 0.7572, -0.4692], [0, -0.7572, -0.4692]];

describe("the structure view's geometry", () => {
  it("bonds water's oxygen to both hydrogens and not the hydrogens to each other", () => {
    expect(guessBonds(["O", "H", "H"], WATER)).toEqual([[0, 1], [0, 2]]);
  });

  it("turns a point a quarter turn about the vertical axis", () => {
    const [p] = rotate([[1, 0, 0], [-1, 0, 0]], Math.PI / 2, 0);
    expect(p!.map((v) => Number(v.toFixed(6)) + 0)).toEqual([0, 0, -1]);
  });

  it("fits the structure inside the view with its margin", () => {
    const points = project([[-2, 0, 0], [2, 1, 0]], 400, 40);
    expect(points.map((p) => [p.x, p.y])).toEqual([[40, 200], [360, 120]]);
  });
});
```

Run (in `web/app`): `npx vitest run src/chem/spectrum.test.ts src/chem/export.test.ts src/structure`
Expected: FAIL: each file fails to resolve the module it tests.

- [ ] **Step 2: Write the spectrum, export and structure code.** The display defaults are provisional and record their source: the scale factor is 1 (unscaled) until validation tier C (Plan 6) fits the workbench's own factors, and each mode is broadened with a 10 cm⁻¹ Lorentzian. `StructureSlot` is the slot the 3D editor takes over: Plan 5 replaces its body with the editor's viewer, and no other file changes.

Create `web/app/src/chem/spectrum.ts`:

```ts
// The predicted IR spectrum and its comparison with measured peaks (spec section 2, job 1).
//
// Display defaults, provisional until the chemist collaborator's review:
// - The scale factor is 1 (unscaled), because the workbench's own fitted factor for each
//   method comes from validation tier C (Plan 6), which has not run yet. The researcher can
//   type a published factor; the export states which factor was used.
// - Each mode is broadened with a Lorentzian of 10 cm-1 full width at half maximum, a
//   workbench display choice. Peak heights equal the computed intensities, so the curve's
//   height at an isolated mode reads in km/mol.
export const DEFAULT_SCALE_FACTOR = 1;
export const DEFAULT_FWHM_CM1 = 10;
export const DISPLAY_DEFAULTS_SOURCE =
  "Workbench display choice, provisional until the chemist collaborator's review; the fitted " +
  "scale factor of each method comes from validation tier C";

export interface Mode {
  /** 1-based mode number in the order the engine reported them. */
  number: number;
  harmonic: number; // cm-1; negative for an imaginary mode
  scaled: number; // cm-1
  intensity: number; // km/mol
  imaginary: boolean;
}

export function scaleModes(frequencies: readonly number[], intensities: readonly number[],
                           factor: number): Mode[] {
  if (frequencies.length !== intensities.length) {
    throw new Error(`${frequencies.length} frequencies but ${intensities.length} intensities`);
  }
  if (!(factor > 0)) {
    throw new Error("the scale factor must be a positive number");
  }
  return frequencies.map((f, i) => ({ number: i + 1, harmonic: f, scaled: f * factor,
    intensity: intensities[i]!, imaginary: f < 0 }));
}

/** The broadened spectrum on a grid from `from` to `to` (cm-1), imaginary modes left out. */
export function broadened(modes: readonly Mode[], fwhm: number, from: number, to: number,
                          step = 2): { x: number[]; y: number[] } {
  if (!(fwhm > 0)) throw new Error("the line width must be a positive number");
  const half = fwhm / 2;
  const real = modes.filter((m) => !m.imaginary);
  const x: number[] = [];
  const y: number[] = [];
  for (let v = from; v <= to + 1e-9; v += step) {
    let sum = 0;
    for (const m of real) {
      const d = v - m.scaled;
      sum += m.intensity * (half * half) / (d * d + half * half);
    }
    x.push(v);
    y.push(sum);
  }
  return { x, y };
}

export interface MeasuredPeak {
  wavenumber: number;
  label: string;
}

/**
 * Read measured peaks, one per line: a wavenumber in cm-1, then an optional label such as
 * "s", "C=O stretch" or "broad". Commas, tabs and semicolons may separate the two. Blank lines
 * and lines starting with # are skipped.
 */
export function parsePeakList(text: string): { peaks: MeasuredPeak[]; problems: string[] } {
  const peaks: MeasuredPeak[] = [];
  const problems: string[] = [];
  text.split(/\r?\n/).forEach((raw, index) => {
    const line = raw.trim();
    if (line === "" || line.startsWith("#")) return;
    const match = /^([0-9]+(?:\.[0-9]+)?)\s*(?:cm-1|cm⁻¹)?\s*[,;\t]?\s*(.*)$/i.exec(line);
    const value = match ? Number(match[1]) : NaN;
    if (!match || !(value > 0 && value < 10000)) {
      problems.push(`line ${index + 1}: "${line}" does not start with a wavenumber in cm-1`);
      return;
    }
    peaks.push({ wavenumber: value, label: match[2]!.trim() });
  });
  return { peaks, problems };
}

export interface PeakMatch {
  measured: MeasuredPeak;
  mode: Mode | null;
  /** Scaled prediction minus measurement, in cm-1. */
  difference: number | null;
}

/**
 * Pair each measured peak with the nearest scaled real mode whose intensity is at least
 * `minIntensity` km/mol. A pairing is a reading aid, not an assignment.
 */
export function matchPeaks(measured: readonly MeasuredPeak[], modes: readonly Mode[],
                           minIntensity = 1): PeakMatch[] {
  const candidates = modes.filter((m) => !m.imaginary && m.intensity >= minIntensity);
  return measured.map((peak) => {
    let best: Mode | null = null;
    for (const m of candidates) {
      if (best === null || Math.abs(m.scaled - peak.wavenumber) < Math.abs(best.scaled - peak.wavenumber)) {
        best = m;
      }
    }
    return { measured: peak, mode: best, difference: best ? best.scaled - peak.wavenumber : null };
  });
}

export type TraceKind = "absorbance" | "transmittance";

/**
 * Read a measured spectrum exported as two columns (wavenumber, then absorbance or
 * transmittance), separated by commas, semicolons, tabs or spaces. Header lines that do not
 * start with two numbers are skipped. The values are scaled to 0..1 for display, and a
 * transmittance trace is turned over so that bands point up, as the predicted ones do.
 */
export function parseSpectrum(text: string, kind: TraceKind): { x: number[]; y: number[] } {
  const rows: [number, number][] = [];
  for (const raw of text.split(/\r?\n/)) {
    const parts = raw.trim().split(/[\s,;]+/);
    if (parts.length < 2) continue;
    const a = Number(parts[0]);
    const b = Number(parts[1]);
    if (Number.isFinite(a) && Number.isFinite(b) && parts[0] !== "" && parts[1] !== "") rows.push([a, b]);
  }
  if (rows.length < 2) {
    throw new Error("the file has fewer than two rows of two numbers (wavenumber, value)");
  }
  rows.sort((p, q) => p[0] - q[0]);
  const values = rows.map((r) => r[1]);
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const span = hi - lo || 1;
  return { x: rows.map((r) => r[0]),
    y: values.map((v) => (kind === "absorbance" ? (v - lo) / span : (hi - v) / span)) };
}
```

Create `web/app/src/chem/export.ts`:

```ts
// What a researcher takes away for a paper (spec section 2, job 3): coordinates, the energy,
// the dipole moment, the frontier orbital energies, the methods paragraph and its citations.
// Every export states that the values are gas-phase values, names the provisional defaults the
// job used, and marks a structure that is not a minimum.
import type { JobOut, Molecule, ResultOut } from "../api/types";
import { provisionalLine } from "../format/labels";
import type { Mode } from "./spectrum";
import { isStub, STUB_NOTICE } from "./stub";
import { dipoleMagnitude, formatHartree, fromHartree } from "./units";

export function moleculeXyz(molecule: Molecule, comment: string): string {
  const rows = molecule.elements.map((e, i) => {
    const [x, y, z] = molecule.coordinates_angstrom[i]!;
    return `${e.padEnd(2)} ${x.toFixed(8).padStart(14)} ${y.toFixed(8).padStart(14)} ${z.toFixed(8).padStart(14)}`;
  });
  return `${molecule.elements.length}\n${comment.replace(/\s+/g, " ")}\n${rows.join("\n")}\n`;
}

export function resultSummaryText(job: JobOut, out: ResultOut): string {
  const r = out.result;
  const s = out.summary;
  const lines = [`${job.name}: ${job.task}, ${job.method}/${job.basis}, job ${job.job_id}`];
  if (isStub(r)) lines.push(`STAND-IN DATA. ${STUB_NOTICE}`);
  lines.push("All results are gas-phase values.");
  if (s.energy_hartree !== null) lines.push(`Electronic energy: ${formatHartree(s.energy_hartree)}`);
  if (s.is_minimum === false) {
    lines.push("NOT A MINIMUM" + (s.imaginary_count ? ": imaginary frequencies present" : ""));
  }
  if (r.dipole_debye) {
    const [x, y, z] = r.dipole_debye;
    lines.push(`Dipole moment about the centre of mass: ${dipoleMagnitude(r.dipole_debye).toFixed(4)} D ` +
      `(x ${x.toFixed(4)}, y ${y.toFixed(4)}, z ${z.toFixed(4)} D)`);
  }
  if (r.orbitals) {
    const homo = r.orbitals.homo_hartree;
    const lumo = r.orbitals.lumo_hartree;
    lines.push(`HOMO: ${homo.toFixed(6)} hartree (${fromHartree(homo, "eV").toFixed(3)} eV)`);
    if (lumo !== null && lumo !== undefined) {
      lines.push(`LUMO: ${lumo.toFixed(6)} hartree (${fromHartree(lumo, "eV").toFixed(3)} eV)`);
      lines.push(`HOMO-LUMO gap: ${fromHartree(lumo - homo, "eV").toFixed(3)} eV`);
    }
  }
  const t = s.thermochemistry;
  if (t) {
    lines.push(`Thermochemistry at ${t.temperature_k} K and ${t.pressure_pa} Pa (point group ` +
      `${t.point_group}, symmetry number ${t.symmetry_number}):`,
    `  zero-point energy (a correction to E): ${formatHartree(t.zpe_hartree)}`,
    `  enthalpy H (absolute, includes E): ${formatHartree(t.enthalpy_hartree)}`,
    `  Gibbs energy G (absolute, includes E): ${formatHartree(t.gibbs_hartree)}`);
  }
  for (const w of s.warnings) lines.push(`Warning: ${w}`);
  if (job.provisional_defaults.length > 0) lines.push(provisionalLine(job.provisional_defaults));
  if (s.methods_paragraph) lines.push("", "Methods", s.methods_paragraph);
  if (s.citations.length > 0 && !isStub(r)) lines.push("", "References", ...s.citations.map((c, i) => `${i + 1}. ${c.full}`));
  return lines.join("\n") + "\n";
}

export function frequenciesCsv(modes: readonly Mode[], factor: number, fwhm: number): string {
  return [
    "# Harmonic frequencies and IR intensities; gas-phase values",
    `# Scale factor ${factor} (${factor === 1 ? "unscaled" : "chosen by the researcher"}); ` +
      `Lorentzian line width ${fwhm} cm-1 for display only`,
    "mode,harmonic_cm1,scaled_cm1,intensity_km_mol,imaginary",
    ...modes.map((m) => `${m.number},${m.harmonic},${Number(m.scaled.toFixed(4))},${m.intensity},${m.imaginary}`),
  ].join("\n") + "\n";
}
```

Create `web/app/src/structure/geometry.ts`:

```ts
// The geometry behind the structure view: bonds from covalent radii when a structure carries
// none, rotation, and an orthographic projection that fits the structure in the view.

export type Vec3 = readonly [number, number, number];

// Covalent radii in ångström (Cordero et al., Dalton Trans. 2008, 2832, Table 2), for the
// elements version 1 accepts most often; others use 1.5 Å.
const RADII: Record<string, number> = { H: 0.31, B: 0.84, C: 0.76, N: 0.71, O: 0.66, F: 0.57,
  Si: 1.11, P: 1.07, S: 1.05, Cl: 1.02, Br: 1.2, I: 1.39, Li: 1.28, Na: 1.66, Mg: 1.41, Al: 1.21,
  K: 2.03, Ca: 1.76, Se: 1.2, As: 1.19, Ge: 1.2 };

export function covalentRadius(element: string): number {
  return RADII[element] ?? 1.5;
}

/** Pairs of atoms closer than 1.2 times the sum of their covalent radii, a common bonding rule. */
export function guessBonds(elements: readonly string[], xyz: readonly Vec3[]): [number, number][] {
  const out: [number, number][] = [];
  for (let i = 0; i < xyz.length; i++) {
    for (let j = i + 1; j < xyz.length; j++) {
      const d = Math.hypot(xyz[i]![0] - xyz[j]![0], xyz[i]![1] - xyz[j]![1], xyz[i]![2] - xyz[j]![2]);
      if (d > 0.1 && d < 1.2 * (covalentRadius(elements[i]!) + covalentRadius(elements[j]!))) out.push([i, j]);
    }
  }
  return out;
}

/** Rotate points about the view's y axis by `yaw` and then its x axis by `pitch` (radians),
 * about their centroid. */
export function rotate(xyz: readonly Vec3[], yaw: number, pitch: number): Vec3[] {
  const n = xyz.length || 1;
  const c = xyz.reduce((a, p) => [a[0] + p[0] / n, a[1] + p[1] / n, a[2] + p[2] / n], [0, 0, 0]);
  const [cy, sy, cp, sp] = [Math.cos(yaw), Math.sin(yaw), Math.cos(pitch), Math.sin(pitch)];
  return xyz.map(([x0, y0, z0]) => {
    const [x, y, z] = [x0 - c[0], y0 - c[1], z0 - c[2]];
    const x1 = cy * x + sy * z;
    const z1 = -sy * x + cy * z;
    return [x1, cp * y - sp * z1, sp * y + cp * z1] as Vec3;
  });
}

/** Screen positions for points, fitted with a margin into a square of `size` pixels;
 * the screen's y axis points down. */
export function project(xyz: readonly Vec3[], size: number, margin = 40): { x: number; y: number; depth: number }[] {
  const extent = Math.max(1, ...xyz.map(([x, y]) => Math.max(Math.abs(x), Math.abs(y))));
  const scale = (size / 2 - margin) / extent;
  return xyz.map(([x, y, z]) => ({ x: size / 2 + x * scale, y: size / 2 - y * scale, depth: z }));
}
```

Create `web/app/src/structure/StructureSlot.tsx`:

```tsx
// The slot where the interface shows a structure. Today it holds a light ball-and-stick view
// that the researcher turns by dragging or with the arrow keys. The 3D editor (Plan 5) renders
// into this slot instead: this file is the only one the interface changes to embed it, and
// every screen that shows or edits a structure goes through it.
import { useId, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import type { Molecule } from "../api/types";
import { covalentRadius, guessBonds, project, rotate, type Vec3 } from "./geometry";

const SIZE = 360;
// The workbench's own element colours; text-free shapes, so each atom also carries its symbol.
const COLOURS: Record<string, string> = { H: "#e8ecef", C: "#4b5560", N: "#3d6fd6", O: "#d6453d",
  F: "#4fb35a", Cl: "#3aa34a", Br: "#9b4a2c", I: "#7b3fa0", S: "#d1b02f", P: "#e08a2e" };

export function StructureSlot({ molecule, label }: { molecule: Molecule; label: string }) {
  const [view, setView] = useState({ yaw: 0.6, pitch: 0.35 });
  const drag = useRef<{ x: number; y: number } | null>(null);
  const help = useId();
  const xyz = molecule.coordinates_angstrom as unknown as Vec3[];
  const bonds = useMemo(() => (molecule.bonds && molecule.bonds.length > 0
    ? molecule.bonds.map((b) => [b[0], b[1]] as [number, number])
    : guessBonds(molecule.elements, xyz)), [molecule, xyz]);
  const points = project(rotate(xyz, view.yaw, view.pitch), SIZE);
  const order = points.map((_, i) => i).sort((a, b) => points[a]!.depth - points[b]!.depth);
  const turn = (dyaw: number, dpitch: number) => setView((v) => ({ yaw: v.yaw + dyaw, pitch: v.pitch + dpitch }));
  const keys = (e: KeyboardEvent) => {
    const step = e.shiftKey ? 0.5 : 0.15;
    const moves: Record<string, [number, number]> = { ArrowLeft: [-step, 0], ArrowRight: [step, 0],
      ArrowUp: [0, -step], ArrowDown: [0, step] };
    if (moves[e.key]) { e.preventDefault(); turn(...moves[e.key]!); }
    if (e.key === "Home") { e.preventDefault(); setView({ yaw: 0.6, pitch: 0.35 }); }
  };
  const down = (e: PointerEvent) => { drag.current = { x: e.clientX, y: e.clientY }; (e.target as Element).setPointerCapture?.(e.pointerId); };
  const move = (e: PointerEvent) => {
    if (!drag.current) return;
    turn((e.clientX - drag.current.x) / 120, (e.clientY - drag.current.y) / 120);
    drag.current = { x: e.clientX, y: e.clientY };
  };
  return (
    <figure className="structure">
      <svg viewBox={`0 0 ${SIZE} ${SIZE}`} width={SIZE} height={SIZE} tabIndex={0} role="img"
        aria-label={`${label}: ${molecule.elements.length} atoms`} aria-describedby={help}
        onKeyDown={keys} onPointerDown={down} onPointerMove={move} onPointerUp={() => { drag.current = null; }}>
        {bonds.map(([a, b]) => (
          <line key={`${a}-${b}`} className="bond" x1={points[a]!.x} y1={points[a]!.y} x2={points[b]!.x} y2={points[b]!.y} />
        ))}
        {order.map((i) => {
          const e = molecule.elements[i]!;
          const r = 6 + 10 * covalentRadius(e);
          return (
            <g key={i}>
              <circle cx={points[i]!.x} cy={points[i]!.y} r={r} fill={COLOURS[e] ?? "#b07cc6"} className="atom" />
              <text x={points[i]!.x} y={points[i]!.y + 4} textAnchor="middle" className={e === "H" ? "atom-label dark" : "atom-label"}>{e}</text>
            </g>
          );
        })}
      </svg>
      <figcaption id={help} className="hint">Drag, or use the arrow keys (Shift for larger steps), to turn the
        structure; Home resets the view.</figcaption>
    </figure>
  );
}
```

Run (in `web/app`): `npx vitest run src/chem src/structure`
Expected: PASS. (`Tests  32 passed`)

- [ ] **Step 3: Write the result views and add them to the job page.** Replace `web/app/src/screens/JobScreen.tsx` with the version below, which adds the result tabs with arrow-key navigation and the stand-in label above them.

Create `web/app/src/results/ResultPanels.tsx`:

```tsx
// The result of one job: its summary with the chemistry markings, the export for a paper
// (spec section 2, job 3) and its provenance (spec section 4).
import type { JobOut, ResultOut } from "../api/types";
import { moleculeXyz, resultSummaryText } from "../chem/export";
import { downloadText } from "../ui/download";
import { dipoleMagnitude, formatHartree, fromHartree } from "../chem/units";
import { formatDuration, formatLocal } from "../format/time";
import { GasPhaseNote, NotMinimum, ProvisionalNote } from "../ui/Badges";
import { isStub } from "../chem/stub";
import { StructureSlot } from "../structure/StructureSlot";

export function ResultSummaryPanel({ job, out }: { job: JobOut; out: ResultOut }) {
  const s = out.summary;
  const r = out.result;
  if (s.status === "failed" && s.failure) {
    return (
      <div className="marking tone-error" role="alert">
        <strong>The calculation failed: {s.failure.message}</strong>
        {s.failure.last_energy_hartree != null && <p>Last energy: {formatHartree(s.failure.last_energy_hartree)}</p>}
        {s.failure.suggestions && s.failure.suggestions.length > 0 && (
          <ul>{s.failure.suggestions.map((x) => <li key={x}>{x}</li>)}</ul>
        )}
      </div>
    );
  }
  return (
    <>
      <GasPhaseNote />
      {s.is_minimum === false && <NotMinimum count={s.imaginary_count} />}
      {s.warnings.map((w) => <p key={w} className="marking tone-warning" role="note">{w}</p>)}
      <dl className="facts">
        {s.energy_hartree !== null && <><dt>Electronic energy</dt><dd className="mono">{formatHartree(s.energy_hartree)}</dd></>}
        {s.is_minimum === true && <><dt>Stationary point</dt><dd>A minimum: no imaginary frequencies, residual gradient below the thresholds</dd></>}
        {r.dipole_debye && <><dt>Dipole moment</dt><dd>{dipoleMagnitude(r.dipole_debye).toFixed(4)} D about the centre of mass</dd></>}
        {r.orbitals && <><dt>HOMO</dt><dd>{r.orbitals.homo_hartree.toFixed(6)} hartree ({fromHartree(r.orbitals.homo_hartree, "eV").toFixed(3)} eV)</dd></>}
        {r.orbitals?.lumo_hartree != null && <><dt>LUMO</dt><dd>{r.orbitals.lumo_hartree.toFixed(6)} hartree ({fromHartree(r.orbitals.lumo_hartree, "eV").toFixed(3)} eV)</dd></>}
        {s.thermochemistry && (
          <>
            <dt>Conditions</dt><dd>{s.thermochemistry.temperature_k} K, {s.thermochemistry.pressure_pa} Pa; point group {s.thermochemistry.point_group}, symmetry number {s.thermochemistry.symmetry_number}</dd>
            <dt>Zero-point energy</dt><dd className="mono">{formatHartree(s.thermochemistry.zpe_hartree)} (a correction to E)</dd>
            <dt>Enthalpy H</dt><dd className="mono">{formatHartree(s.thermochemistry.enthalpy_hartree)} (absolute, includes E)</dd>
            <dt>Gibbs energy G</dt><dd className="mono">{formatHartree(s.thermochemistry.gibbs_hartree)} (absolute, includes E)</dd>
          </>
        )}
        <dt>Device</dt><dd>{s.device === "gpu" ? "GPU" : s.device === "cpu" ? "CPU" : "none"}</dd>
      </dl>
      <ProvisionalNote keys={job.provisional_defaults} />
    </>
  );
}

export function ExportPanel({ job, out }: { job: JobOut; out: ResultOut }) {
  const s = out.summary;
  const molecule = out.result.final_molecule;
  const text = resultSummaryText(job, out);
  const copy = (value: string) => void navigator.clipboard.writeText(value);
  return (
    <>
      <GasPhaseNote />
      {s.methods_paragraph && (
        <>
          <h2>Methods paragraph</h2>
          <p className="methods" data-testid="methods-paragraph">{s.methods_paragraph}</p>
          <button type="button" onClick={() => copy(s.methods_paragraph!)}>Copy the methods paragraph</button>
          {!isStub(out.result) && s.citations.length > 0 && (
            <>
              <h2>References</h2>
              <ol>{s.citations.map((c) => <li key={c.key}>{c.full}</li>)}</ol>
            </>
          )}
        </>
      )}
      <h2>Files</h2>
      <p className="actions">
        {molecule && <button type="button" onClick={() => downloadText(`${job.name}.xyz`,
          moleculeXyz(molecule, `${job.name} ${job.method}/${job.basis} job ${job.job_id} (gas phase)`))}>
          Download the structure (XYZ)</button>}{" "}
        <button type="button" onClick={() => downloadText(`${job.name}-summary.txt`, text)}>Download the summary (text)</button>{" "}
        <button type="button" onClick={() => downloadText(`${job.name}-result.json`,
          JSON.stringify(out, null, 2) + "\n", "application/json")}>Download the full result (JSON)</button>
      </p>
      <h2>Summary</h2>
      <pre>{text}</pre>
    </>
  );
}

export function StructurePanel({ job, out }: { job: JobOut; out: ResultOut }) {
  const m = out.result.final_molecule;
  if (!m) return <p className="empty">This result has no structure.</p>;
  return (
    <div className="grid-2">
      <StructureSlot molecule={m} label={`${job.task === "opt" || job.task === "opt-freq" ? "Optimised" : "Final"} structure of ${job.name}`} />
      <table className="rows" aria-label="Coordinates in ångström">
        <thead><tr><th className="num">Atom</th><th>Element</th><th className="num">x (Å)</th><th className="num">y (Å)</th><th className="num">z (Å)</th></tr></thead>
        <tbody>
          {m.elements.map((e, i) => (
            <tr key={i}><td className="num">{i + 1}</td><td>{e}</td>
              {m.coordinates_angstrom[i]!.map((c, k) => <td key={k} className="num mono">{c.toFixed(5)}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ProvenancePanel({ job, out }: { job: JobOut; out: ResultOut }) {
  const p = out.result.provenance;
  return (
    <>
      <dl className="facts">
        <dt>Workbench</dt><dd>{p.workbench_version}</dd>
        <dt>Engine</dt><dd>{Object.entries(p.engine_versions).map(([k, v]) => `${k} ${v}`).join(", ")}</dd>
        <dt>Container image</dt><dd className="mono">{p.image.reference} ({p.image.digest})</dd>
        <dt>Device</dt><dd>{p.device ?? "none"}{p.gpu ? `: ${p.gpu.name}, driver ${p.gpu.driver_version}` : ""}{p.gpu_mode === "synchronous" ? ", synchronous kernel launches" : ""}</dd>
        <dt>Target</dt><dd>{p.target}</dd>
        <dt>Route</dt><dd>{p.route === "cli" ? "command line" : "interface"}{p.actor ? `, actor ${p.actor}` : ""}</dd>
        <dt>Input molecule</dt><dd className="mono">{p.molecule_hash}</dd>
        <dt>Ran</dt><dd>{formatLocal(p.started_at)} to {formatLocal(p.finished_at)} ({formatDuration(p.started_at, p.finished_at)})</dd>
        <dt>Job</dt><dd className="mono">{job.job_id}; result {out.result.result_id}</dd>
      </dl>
      <h2>Resolved settings</h2>
      <table className="rows">
        <thead><tr><th>Setting</th><th>Value</th><th>Origin</th><th>Source</th></tr></thead>
        <tbody>
          {Object.entries(p.settings).sort(([a], [b]) => a.localeCompare(b)).map(([key, s]) => (
            <tr key={key}><td className="mono">{key}</td><td className="mono">{JSON.stringify(s.value)}</td>
              <td>{s.origin === "user" ? "set in the input" : s.origin}{s.provisional ? ", provisional" : ""}</td><td>{s.source}</td></tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
```

Create `web/app/src/results/SpectrumView.tsx`:

```tsx
// The IR spectrum against measured peaks (spec section 2, job 1). The wavenumber axis runs
// from high to low, as in measured IR spectra. The predicted spectrum is drawn as sticks and a
// broadened curve; measured peaks are dashed lines, and an imported measured trace is drawn
// scaled to the same height.
import { useId, useMemo, useState } from "react";
import { broadened, DEFAULT_FWHM_CM1, DEFAULT_SCALE_FACTOR, DISPLAY_DEFAULTS_SOURCE, matchPeaks,
  parsePeakList, parseSpectrum, scaleModes, type TraceKind } from "../chem/spectrum";
import { frequenciesCsv } from "../chem/export";
import { downloadText } from "../ui/download";
import type { JobOut, ResultOut } from "../api/types";

const W = 760;
const H = 300;
const PAD = { left: 48, right: 12, top: 12, bottom: 36 };

export function SpectrumView({ job, out }: { job: JobOut; out: ResultOut }) {
  const vib = out.result.vibrations!;
  const ids = { factor: useId(), fwhm: useId(), peaks: useId(), from: useId(), to: useId() };
  const [factorText, setFactorText] = useState(String(DEFAULT_SCALE_FACTOR));
  const [fwhmText, setFwhmText] = useState(String(DEFAULT_FWHM_CM1));
  const [range, setRange] = useState({ from: 400, to: 4000 });
  const [peakText, setPeakText] = useState("");
  const [trace, setTrace] = useState<{ x: number[]; y: number[]; name: string } | null>(null);
  const [traceKind, setTraceKind] = useState<TraceKind>("transmittance");
  const [traceError, setTraceError] = useState<string | null>(null);
  const factor = Number(factorText);
  const fwhm = Number(fwhmText);
  const valid = factor > 0 && fwhm > 0 && range.from < range.to;
  const modes = useMemo(() => valid ? scaleModes(vib.frequencies_cm1, vib.ir_intensities_km_mol, factor) : [],
    [vib, factor, valid]);
  const curve = useMemo(() => valid ? broadened(modes, fwhm, range.from, range.to, 2) : { x: [], y: [] },
    [modes, fwhm, range, valid]);
  const { peaks, problems } = parsePeakList(peakText);
  const matches = matchPeaks(peaks, modes);
  const maxY = Math.max(1, ...curve.y, ...modes.filter((m) => !m.imaginary).map((m) => m.intensity));
  const sx = (v: number) => PAD.left + ((range.to - v) / (range.to - range.from)) * (W - PAD.left - PAD.right);
  const sy = (v: number) => H - PAD.bottom - (v / maxY) * (H - PAD.top - PAD.bottom);
  const inRange = (v: number) => v >= range.from && v <= range.to;
  const ticks = [];
  for (let v = Math.ceil(range.from / 500) * 500; v <= range.to; v += 500) ticks.push(v);
  const imaginary = modes.filter((m) => m.imaginary);

  const loadTrace = async (file: File) => {
    try {
      const data = parseSpectrum(await file.text(), traceKind);
      setTrace({ ...data, name: file.name });
      setTraceError(null);
    } catch (error) {
      setTraceError(`${file.name}: ${(error as Error).message}`);
    }
  };

  return (
    <div className="spectrum">
      <div className="grid-2">
        <div>
          <label className="field" htmlFor={ids.factor}><span>Frequency scale factor</span>
            <input id={ids.factor} inputMode="decimal" value={factorText} onChange={(e) => setFactorText(e.target.value)} /></label>
          <p className="hint">{factor === 1 ? "Unscaled harmonic frequencies. " : ""}The workbench's own
            fitted factor for each method comes from its validation (tier C), which has not run yet;
            you can type a published factor for this method. Provisional default: {DISPLAY_DEFAULTS_SOURCE}.</p>
          <label className="field" htmlFor={ids.fwhm}><span>Line width (FWHM, cm⁻¹)</span>
            <input id={ids.fwhm} inputMode="decimal" value={fwhmText} onChange={(e) => setFwhmText(e.target.value)} /></label>
          <div className="filters">
            <label htmlFor={ids.from}>From <input id={ids.from} type="number" value={range.from} step={100}
              onChange={(e) => setRange({ ...range, from: Number(e.target.value) })} /></label>
            <label htmlFor={ids.to}>to <input id={ids.to} type="number" value={range.to} step={100}
              onChange={(e) => setRange({ ...range, to: Number(e.target.value) })} /> cm⁻¹</label>
          </div>
          {!valid && <p className="marking tone-error" role="alert">The scale factor and line width must be
            positive numbers, and the range must run from a lower to a higher wavenumber.</p>}
        </div>
        <div>
          <label className="field" htmlFor={ids.peaks}><span>Measured peaks</span>
            <textarea id={ids.peaks} rows={6} value={peakText} onChange={(e) => setPeakText(e.target.value)}
              placeholder={"One peak per line: wavenumber in cm-1, then an optional label\n1715 s C=O\n2970 m"} /></label>
          {problems.map((p) => <p key={p} className="hint tone-warning">{p}</p>)}
          <fieldset>
            <legend>Measured spectrum file (two columns: wavenumber, value)</legend>
            <label><input type="radio" name="trace-kind" checked={traceKind === "transmittance"} onChange={() => setTraceKind("transmittance")} /> Transmittance</label>{" "}
            <label><input type="radio" name="trace-kind" checked={traceKind === "absorbance"} onChange={() => setTraceKind("absorbance")} /> Absorbance</label>
            <input type="file" accept=".csv,.txt,.tsv,.dat" aria-label="Measured spectrum file"
              onChange={(e) => { const f = e.target.files?.[0]; if (f) void loadTrace(f); }} />
            {traceError && <p className="hint tone-error" role="alert">{traceError}</p>}
            {trace && <p className="hint">Showing {trace.name}, scaled to the height of the plot.</p>}
          </fieldset>
        </div>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} role="img"
        aria-label={`Predicted IR spectrum of ${job.name}, ${modes.length} modes, scale factor ${factor}`}>
        <line className="axis" x1={PAD.left} y1={H - PAD.bottom} x2={W - PAD.right} y2={H - PAD.bottom} />
        <line className="axis" x1={PAD.left} y1={PAD.top} x2={PAD.left} y2={H - PAD.bottom} />
        {ticks.map((t) => (
          <g key={t}>
            <line className="axis" x1={sx(t)} x2={sx(t)} y1={H - PAD.bottom} y2={H - PAD.bottom + 4} />
            <text className="tick" x={sx(t)} y={H - PAD.bottom + 16} textAnchor="middle">{t}</text>
          </g>
        ))}
        <text className="tick" x={(W + PAD.left) / 2} y={H - 4} textAnchor="middle">Wavenumber (cm⁻¹)</text>
        <text className="tick" x={12} y={H / 2} transform={`rotate(-90 12 ${H / 2})`} textAnchor="middle">Intensity (km/mol)</text>
        {trace && (
          <polyline className="trace" points={trace.x.map((x, i) => inRange(x) ? `${sx(x)},${sy(trace.y[i]! * maxY)}` : "")
            .filter(Boolean).join(" ")} />
        )}
        <polyline className="curve" points={curve.x.map((x, i) => `${sx(x)},${sy(curve.y[i]!)}`).join(" ")} />
        {modes.filter((m) => !m.imaginary && inRange(m.scaled)).map((m) => (
          <line key={m.number} className="stick" x1={sx(m.scaled)} x2={sx(m.scaled)} y1={sy(0)} y2={sy(m.intensity)} />
        ))}
        {peaks.filter((p) => inRange(p.wavenumber)).map((p, i) => (
          <line key={`${p.wavenumber}-${i}`} className="measured" x1={sx(p.wavenumber)} x2={sx(p.wavenumber)} y1={PAD.top} y2={sy(0)} />
        ))}
      </svg>
      <div className="legend"><span>Solid: predicted ({factor === 1 ? "unscaled" : `scaled by ${factor}`})</span>
        <span>Dashed: measured peaks</span>{trace && <span>Green: {trace.name}</span>}</div>
      {imaginary.length > 0 && (
        <p className="marking tone-error">The spectrum leaves out {imaginary.length} imaginary
          mode{imaginary.length > 1 ? "s" : ""} ({imaginary.map((m) => `${Math.abs(m.harmonic).toFixed(1)}i cm⁻¹`).join(", ")}),
          which a minimum would not have.</p>
      )}
      <h2>Modes</h2>
      <table className="rows">
        <thead><tr><th className="num">Mode</th><th className="num">Harmonic (cm⁻¹)</th><th className="num">Scaled (cm⁻¹)</th><th className="num">Intensity (km/mol)</th></tr></thead>
        <tbody>
          {modes.map((m) => (
            <tr key={m.number}><td className="num">{m.number}</td>
              <td className="num">{m.imaginary ? `${Math.abs(m.harmonic).toFixed(2)}i` : m.harmonic.toFixed(2)}</td>
              <td className="num">{m.imaginary ? "" : m.scaled.toFixed(1)}</td><td className="num">{m.intensity.toFixed(1)}</td></tr>
          ))}
        </tbody>
      </table>
      {matches.length > 0 && (
        <>
          <h2>Measured peaks and the nearest predicted mode</h2>
          <p className="hint">A pairing by nearest wavenumber is a reading aid, not an assignment.</p>
          <table className="rows">
            <thead><tr><th className="num">Measured (cm⁻¹)</th><th>Label</th><th className="num">Nearest mode</th><th className="num">Predicted (cm⁻¹)</th><th className="num">Difference (cm⁻¹)</th></tr></thead>
            <tbody>
              {matches.map((m, i) => (
                <tr key={i}><td className="num">{m.measured.wavenumber}</td><td>{m.measured.label}</td>
                  <td className="num">{m.mode?.number ?? "none"}</td><td className="num">{m.mode ? m.mode.scaled.toFixed(1) : ""}</td>
                  <td className="num">{m.difference === null ? "" : `${m.difference > 0 ? "+" : ""}${m.difference.toFixed(1)}`}</td></tr>
              ))}
            </tbody>
          </table>
        </>
      )}
      <p><button type="button" disabled={!valid} onClick={() => downloadText(`${job.name}-frequencies.csv`,
        frequenciesCsv(modes, factor, fwhm), "text/csv")}>Download the frequencies (CSV)</button></p>
    </div>
  );
}
```

Replace `web/app/src/screens/JobScreen.tsx`:

```tsx
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useState, type KeyboardEvent } from "react";
import type { JobOut } from "../api/types";
import { useApi } from "../app/api-context";
import { STATE_LABEL, submittedBy, TASK_LABEL } from "../format/labels";
import { formatLocal, fromLocalInput, toLocalInput } from "../format/time";
import { useLink } from "../live/LiveProvider";
import { ExportPanel, ProvenancePanel, ResultSummaryPanel, StructurePanel } from "../results/ResultPanels";
import { isStub } from "../chem/stub";
import { SpectrumView } from "../results/SpectrumView";
import { Confirmed, ErrorNote, HoldList, ProvisionalNote, StateBadge, StubNotice } from "../ui/Badges";
import { useNow } from "../ui/useNow";

type Tab = "summary" | "structure" | "spectrum" | "export" | "provenance";

function Tabs({ tabs, current, onChange }: { tabs: { id: Tab; label: string }[]; current: Tab;
  onChange: (t: Tab) => void }) {
  const keyDown = (e: KeyboardEvent, index: number) => {
    const next = e.key === "ArrowRight" ? index + 1 : e.key === "ArrowLeft" ? index - 1 : null;
    if (next === null) return;
    const tab = tabs[(next + tabs.length) % tabs.length]!;
    onChange(tab.id);
    document.getElementById(`tab-${tab.id}`)?.focus();
  };
  return (
    <div role="tablist" className="tabs" aria-label="Result views">
      {tabs.map((t, i) => (
        <button key={t.id} id={`tab-${t.id}`} role="tab" type="button" aria-selected={t.id === current}
          aria-controls={`panel-${t.id}`} tabIndex={t.id === current ? 0 : -1}
          onClick={() => onChange(t.id)} onKeyDown={(e) => keyDown(e, i)}>{t.label}</button>
      ))}
    </div>
  );
}

function Staleness({ job }: { job: JobOut }) {
  const { link } = useLink();
  const ended = ["finished", "failed", "cancelled"].includes(job.state);
  if (ended || (job.confirmed_current && link === "open")) return null;
  return (
    <p className="marking tone-warning" role="status">
      This is the last known state, confirmed {formatLocal(job.last_confirmed_at)}.{" "}
      {link !== "open" ? "The window cannot reach the workbench service; start it with qcw service start, and the state updates when it answers."
        : <>Target {job.target} cannot be reached right now. The job keeps running and is never marked failed because of this.</>}
    </p>
  );
}

function Schedule({ job }: { job: JobOut }) {
  const api = useApi();
  const client = useQueryClient();
  const [when, setWhen] = useState(job.not_before ? toLocalInput(job.not_before) : "");
  const [priority, setPriority] = useState(String(job.priority));
  const done = (j: JobOut) => client.setQueryData(["job", j.job_id], j);
  const reschedule = useMutation({ mutationFn: (v: string | null) => api.reschedule(job.job_id, v), onSuccess: done });
  const prio = useMutation({ mutationFn: (p: number) => api.setPriority(job.job_id, p), onSuccess: done });
  const move = useMutation({ mutationFn: (to: "top" | "bottom") => api.move(job.job_id, { to }), onSuccess: done });
  const error = reschedule.error ?? prio.error ?? move.error;
  return (
    <fieldset>
      <legend>Schedule</legend>
      <label>Start at <input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} /></label>{" "}
      <button type="button" disabled={when === ""} onClick={() => reschedule.mutate(fromLocalInput(when))}>Set start time</button>{" "}
      <button type="button" disabled={job.not_before === null} onClick={() => { setWhen(""); reschedule.mutate(null); }}>Start as soon as possible</button>
      <p>
        <label>Priority <input type="number" value={priority} onChange={(e) => setPriority(e.target.value)} style={{ width: "6em" }} /></label>{" "}
        <button type="button" onClick={() => prio.mutate(Number(priority))}>Set priority</button>{" "}
        <button type="button" onClick={() => move.mutate("top")}>Move to the top of the queue</button>{" "}
        <button type="button" onClick={() => move.mutate("bottom")}>Move to the bottom</button>
      </p>
      <ErrorNote error={error} />
    </fieldset>
  );
}

export function JobScreen({ jobId }: { jobId: string }) {
  const api = useApi();
  const navigate = useNavigate();
  const now = useNow();
  const [tab, setTab] = useState<Tab>("summary");
  const job = useQuery({ queryKey: ["job", jobId], queryFn: () => api.job(jobId) });
  const j = job.data;
  const result = useQuery({ queryKey: ["result", jobId], queryFn: () => api.result(jobId),
    enabled: j?.state === "finished" && j.result_available });
  const cancel = useMutation({ mutationFn: () => api.cancel(jobId) });
  const rerun = useMutation({ mutationFn: () => api.rerun(jobId),
    onSuccess: (out) => void navigate({ to: "/jobs/$jobId", params: { jobId: out.jobs[0]!.job_id } }) });
  if (job.error) return <ErrorNote error={job.error} />;
  if (!j) return <p>Loading the job...</p>;
  const out = result.data;
  const tabs: { id: Tab; label: string }[] = [{ id: "summary", label: "Summary" }];
  if (out?.result.final_molecule) tabs.push({ id: "structure", label: "Structure" });
  if (out?.result.vibrations) tabs.push({ id: "spectrum", label: "IR spectrum" });
  if (out && out.summary.status === "completed") tabs.push({ id: "export", label: "Export" });
  if (out) tabs.push({ id: "provenance", label: "Provenance" });
  const shown = tabs.some((t) => t.id === tab) ? tab : "summary";
  return (
    <>
      <section className="panel" aria-labelledby="job-title">
        <div className="panel-head">
          <h1 id="job-title">{j.name}</h1>
          <StateBadge job={j} />
          <Confirmed job={j} now={now} />
          <div className="actions">
            {!["finished", "failed", "cancelled"].includes(j.state) &&
              <button type="button" className="danger" onClick={() => cancel.mutate()}>Cancel the job</button>}
            <button type="button" onClick={() => rerun.mutate()}>Run again</button>
          </div>
        </div>
        <Staleness job={j} />
        <HoldList job={j} />
        {j.late_start && <p className="marking tone-warning" role="note">Started late: scheduled for {formatLocal(j.late_start.scheduled_for)}; {j.late_start.reason}.</p>}
        {j.failure && <p className="marking tone-error" role="alert">{j.failure.message}{j.failure.dependency_id && <> (<Link to="/jobs/$jobId" params={{ jobId: j.failure.dependency_id }}>open that job</Link>)</>}</p>}
        <dl className="facts">
          <dt>Calculation</dt><dd>{TASK_LABEL[j.task]}, {j.method}/{j.basis}</dd>
          <dt>Target</dt><dd>{j.target}</dd>
          <dt>Submitted</dt><dd>{formatLocal(j.created_at)}; {submittedBy(j)}</dd>
          {j.approval !== "not_required" && <><dt>Approval</dt><dd>{j.approval}{j.approval_reasons.length ? `: ${j.approval_reasons.join("; ")}` : ""}</dd></>}
          {j.set_id && <><dt>Job set</dt><dd><Link to="/sets/$setId" params={{ setId: j.set_id }}>open the set</Link></dd></>}
          {j.depends_on.length > 0 && <><dt>Starts after</dt><dd>{j.depends_on.join(", ")}</dd></>}
          {j.not_before && <><dt>Start time</dt><dd>{formatLocal(j.not_before)}</dd></>}
          {j.rerun_of && <><dt>Re-run of</dt><dd><Link to="/jobs/$jobId" params={{ jobId: j.rerun_of }}>{j.rerun_of}</Link></dd></>}
          <dt>History</dt><dd>{j.history.map((h) => `${STATE_LABEL[h.state]} ${formatLocal(h.at)}`).join(" → ")}</dd>
          <dt>Job folder</dt><dd className="mono">{j.bundle_dir}</dd>
        </dl>
        <ProvisionalNote keys={j.provisional_defaults} />
        {j.state === "queued" && <Schedule job={j} />}
        <ErrorNote error={cancel.error ?? rerun.error} />
      </section>
      {out && (
        <section className="panel" aria-label="Result">
          {isStub(out.result) && <StubNotice />}
          <Tabs tabs={tabs} current={shown} onChange={setTab} />
          <div role="tabpanel" id={`panel-${shown}`} aria-labelledby={`tab-${shown}`}>
            {shown === "summary" && <ResultSummaryPanel job={j} out={out} />}
            {shown === "structure" && <StructurePanel job={j} out={out} />}
            {shown === "spectrum" && <SpectrumView job={j} out={out} />}
            {shown === "export" && <ExportPanel job={j} out={out} />}
            {shown === "provenance" && <ProvenancePanel job={j} out={out} />}
          </div>
        </section>
      )}
      <ErrorNote error={result.error} />
    </>
  );
}
```

Run (in `web/app`): `npm run typecheck`
Expected: No output, exit code 0.

Run (in `web/app`): `npx vitest run`
Expected: PASS. (`Tests  135 passed`)

- [ ] **Step 4: Show it.** Open "water" in the demo: the stand-in label, energy and thermochemistry on Summary, the structure turning with the arrow keys, the IR spectrum with `1595 m`, `3657 s` and `3756 w` typed as measured peaks, and the Export tab's methods paragraph, which for a stub result is the stand-in notice and has no references. "water, constrained" shows NOT A MINIMUM and no thermochemistry; "difficult case" shows the failure and its suggestions.

- [ ] **Commit**

```bash
git add web/app/src
git commit -m "Add the result views: energy, structure, IR spectrum, thermochemistry and the methods paragraph, with stub-engine results labelled as stand-in data"
```

---

### Task 6: Targets, queues, run windows and the service's state

Show each compute target with its connection state, its queue in the order the scheduler considers it, and its concurrency limit and run windows, which the researcher edits; the queue reorders with buttons or Alt+Up and Alt+Down. The page also shows the service's sleep prevention and notification state.

**Files:**
- Create: `web/app/src/screens/TargetsScreen.tsx`
- Modify: `web/app/src/app/router.tsx`, `web/app/src/app/Layout.tsx`, `web/app/src/ui/ConnectionBar.tsx`, `web/app/src/screens/JobScreen.tsx`
- Test: `web/app/src/screens/TargetsScreen.test.ts`

**Interfaces:**
- Consumes: `api.targets()`, `api.service()`, `api.jobs({target, state})`, `api.move()`, `api.patchTarget()`; `targetView`, `windowProblem`, `WINDOW_FORM`.
- Produces: the route `/targets`; `queueOrder(jobs)`.

- [ ] **Step 1: Write the failing test for the queue order, then the page.**

Create `web/app/src/screens/TargetsScreen.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import type { JobOut } from "../api/types";
import { queueOrder } from "./TargetsScreen";

const job = (job_id: string, priority: number, position: number) => ({ job_id, priority, position }) as JobOut;

describe("a target's queue", () => {
  it("lists higher priorities first, then the queue position", () => {
    expect(queueOrder([job("a", 0, 1), job("b", 5, 3), job("c", 0, 0.5), job("d", 5, 2)]).map((j) => j.job_id))
      .toEqual(["d", "b", "c", "a"]);
  });
});
```

Run (in `web/app`): `npx vitest run src/screens/TargetsScreen.test.ts`
Expected: FAIL: `Failed to resolve import "./TargetsScreen"`.

Create `web/app/src/screens/TargetsScreen.tsx`:

```tsx
// Compute targets and their queues (spec section 4, Scheduling): each target's connection
// state, its concurrency limit and run windows, and its queue, which the researcher reorders
// with buttons or with Alt+Up and Alt+Down.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import type { JobOut, TargetOut } from "../api/types";
import { useApi } from "../app/api-context";
import { TASK_LABEL } from "../format/labels";
import { formatLocal } from "../format/time";
import { targetView } from "../live/connection";
import { useLink } from "../live/LiveProvider";
import { windowProblem, WINDOW_FORM } from "../schedule/windows";
import { ErrorNote, StateBadge } from "../ui/Badges";
import { Icon } from "../ui/Icon";
import { RowTable } from "../ui/RowTable";

/** Queued jobs in the order the scheduler considers them: higher priority first, then position. */
export function queueOrder(jobs: readonly JobOut[]): JobOut[] {
  return [...jobs].sort((a, b) => b.priority - a.priority || a.position - b.position);
}

function Queue({ target }: { target: string }) {
  const api = useApi();
  const navigate = useNavigate();
  const queued = useQuery({ queryKey: ["jobs", { target, state: "queued" }],
    queryFn: () => api.jobs({ target, state: ["queued"] }) });
  const move = useMutation({ mutationFn: (v: { job: string; before?: string; after?: string }) =>
    api.move(v.job, { before: v.before ?? null, after: v.after ?? null, to: null }) });
  const rows = queueOrder(queued.data ?? []);
  const shift = (job: JobOut, up: boolean) => {
    const i = rows.findIndex((r) => r.job_id === job.job_id);
    const neighbour = rows[up ? i - 1 : i + 1];
    if (neighbour) move.mutate(up ? { job: job.job_id, before: neighbour.job_id } : { job: job.job_id, after: neighbour.job_id });
  };
  return (
    <>
      <RowTable rows={rows} rowKey={(j) => j.job_id} label={`Queue of target ${target}`}
        empty="No job is queued on this target."
        onOpen={(j) => void navigate({ to: "/jobs/$jobId", params: { jobId: j.job_id } })}
        onKey={(j, e) => {
          if (e.altKey && (e.key === "ArrowUp" || e.key === "ArrowDown")) { shift(j, e.key === "ArrowUp"); return true; }
          return false;
        }}
        columns={[
          { header: "Order", cell: (j) => rows.indexOf(j) + 1, className: "num" },
          { header: "Molecule", cell: (j) => j.name },
          { header: "Calculation", cell: (j) => TASK_LABEL[j.task] },
          { header: "Priority", cell: (j) => j.priority, className: "num" },
          { header: "Waits for", cell: (j) => <><StateBadge job={j} /> {j.holds.map((h) => h.message).join("; ")}</> },
          { header: "Start time", cell: (j) => j.not_before ? formatLocal(j.not_before) : "as soon as possible" },
          { header: "Move", cell: (j) => (
            <>
              <button type="button" onClick={() => shift(j, true)} aria-label={`Move ${j.name} up`}>Up</button>{" "}
              <button type="button" onClick={() => shift(j, false)} aria-label={`Move ${j.name} down`}>Down</button>
            </>) },
        ]} />
      <ErrorNote error={move.error} />
    </>
  );
}

function TargetSettings({ t }: { t: TargetOut }) {
  const api = useApi();
  const client = useQueryClient();
  const [max, setMax] = useState(String(t.config.max_concurrent ?? 1));
  const [windows, setWindows] = useState((t.config.run_windows ?? []).join("\n"));
  const lines = windows.split("\n").map((w) => w.trim()).filter(Boolean);
  const problems = lines.map(windowProblem).filter((p): p is string => p !== null);
  const save = useMutation({ mutationFn: () => api.patchTarget(t.name, { max_concurrent: Number(max), run_windows: lines }),
    onSuccess: () => void client.invalidateQueries({ queryKey: ["targets"] }) });
  const valid = /^\d+$/.test(max) && Number(max) >= 1 && Number(max) <= 64 && problems.length === 0;
  const submit = (e: FormEvent) => { e.preventDefault(); if (valid) save.mutate(); };
  return (
    <form onSubmit={submit} aria-label={`Settings of target ${t.name}`}>
      <label className="field"><span>Jobs at once (1 to 64)</span>
        <input value={max} onChange={(e) => setMax(e.target.value)} inputMode="numeric" style={{ width: "6em" }} /></label>
      <label className="field"><span>Run windows, one per line</span>
        <textarea className="mono" rows={3} value={windows} onChange={(e) => setWindows(e.target.value)}
          placeholder="mon-fri 20:00-07:00" />
        <span className="hint">Jobs start only inside a window, in this computer's local time; a running job is not
          stopped when its window closes. Leave empty to start jobs at any time. Form: {WINDOW_FORM}.</span></label>
      {problems.map((p) => <p key={p} className="hint tone-error" role="alert">{p}</p>)}
      <button disabled={!valid || save.isPending}>Save target {t.name}</button>
      {save.isSuccess && <span className="hint" role="status"> Saved.</span>}
      <ErrorNote error={save.error} />
    </form>
  );
}

export function TargetsScreen() {
  const api = useApi();
  const { link, lastHeard } = useLink();
  const targets = useQuery({ queryKey: ["targets"], queryFn: () => api.targets() });
  const service = useQuery({ queryKey: ["service"], queryFn: () => api.service() });
  return (
    <>
      <section className="panel" aria-labelledby="service-title">
        <h1 id="service-title">Targets and queues</h1>
        {service.data && (
          <dl className="facts">
            <dt>Workbench service</dt><dd>version {service.data.version}, at {service.data.url}, started {formatLocal(service.data.started_at)}</dd>
            <dt>Sleep</dt><dd>{service.data.sleep}</dd>
            <dt>Notifications</dt><dd>{service.data.notifications}</dd>
            {service.data.storage_problem && <><dt>Storage</dt><dd className="tone-error">{service.data.storage_problem}</dd></>}
          </dl>
        )}
        <ErrorNote error={targets.error ?? service.error} />
      </section>
      {(targets.data ?? []).map((t) => {
        const view = targetView(t, link, lastHeard);
        return (
          <section key={t.name} className="panel" aria-labelledby={`target-${t.name}`}>
            <div className="panel-head">
              <h2 id={`target-${t.name}`}>Target {t.name}</h2>
              <span className={`badge tone-${view.tone}`}><Icon name={view.icon} /> {view.label}</span>
            </div>
            <p>{view.tooltip}</p>
            <div className="grid-2">
              <div><h2>Queue</h2><Queue target={t.name} /></div>
              <div><h2>Settings</h2><TargetSettings t={t} /></div>
            </div>
          </section>
        );
      })}
    </>
  );
}
```

Run (in `web/app`): `npx vitest run src/screens/TargetsScreen.test.ts`
Expected: PASS. (`Tests  1 passed`)

- [ ] **Step 2: Add the route and section, and link the connection chips and the job's last-known-state note to the page.**

In `web/app/src/app/router.tsx`, replace:

```tsx
import { Layout } from "./Layout";
```

with:

```tsx
import { TargetsScreen } from "../screens/TargetsScreen";
import { Layout } from "./Layout";
```

In `web/app/src/app/router.tsx`, replace:

```tsx

const tree = root.addChildren([index, jobs, job, projects, project, submit, set]);
```

with:

```tsx

const targets = createRoute({ getParentRoute: () => root, path: "/targets", component: TargetsScreen });

const tree = root.addChildren([index, jobs, job, projects, project, submit, set, targets]);
```

In `web/app/src/app/Layout.tsx`, replace:

```tsx
  { to: "/submit", label: "New job", icon: "plus" },
```

with:

```tsx
  { to: "/submit", label: "New job", icon: "plus" },
  { to: "/targets", label: "Targets and queues", icon: "server" },
```

In `web/app/src/ui/ConnectionBar.tsx`, replace:

```tsx
import { useQuery } from "@tanstack/react-query";
```

with:

```tsx
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
```

In `web/app/src/ui/ConnectionBar.tsx`, replace:

```tsx
    <span tabIndex={0} className={`chip tone-${view.tone}`} aria-describedby={tip}
      data-testid={`connection-${view.key}`}>
```

with:

```tsx
    <Link to="/targets" className={`chip tone-${view.tone}`} aria-describedby={tip}
      data-testid={`connection-${view.key}`}>
```

In `web/app/src/ui/ConnectionBar.tsx`, replace:

```tsx
    </span>
  );
}
```

with:

```tsx
    </Link>
  );
}
```

In `web/app/src/screens/JobScreen.tsx`, replace:

```tsx
: <>Target {job.target} cannot be reached right now. The job keeps running and is never marked failed because of this.</>}
```

with:

```tsx
: <>Target {job.target} cannot be reached right now; see <Link to="/targets">Targets and queues</Link>. The job keeps running and is never marked failed because of this.</>}
```

Run (in `web/app`): `npm run typecheck`
Expected: No output, exit code 0.

Run (in `web/app`): `npx vitest run`
Expected: PASS. (`Tests  136 passed`)

- [ ] **Commit**

```bash
git add web/app/src
git commit -m "Add the targets page with each queue, keyboard reordering, run windows checked while typed, and the service's state"
```

---

### Task 7: Approvals

List the command-line jobs that wait for approval, with who submitted them and why they wait; approve or reject each (rejecting asks for confirmation); and edit the approval limits. The service accepts these operations only from a browser session.

**Files:**
- Create: `web/app/src/screens/ApprovalsScreen.tsx`
- Modify: `web/app/src/app/router.tsx`, `web/app/src/app/Layout.tsx`
- Test: `web/app/src/screens/ApprovalsScreen.test.tsx`

**Interfaces:**
- Consumes: `api.approvals()`, `approve()`, `reject()`, `settings()`, `setApprovalLimits()`.
- Produces: the route `/approvals`; the section shows the number of waiting jobs.

- [ ] **Step 1: Write the failing test, then the page, its route and its section.**

Create `web/app/src/screens/ApprovalsScreen.test.tsx`:

```tsx
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { ApprovalsScreen } from "./ApprovalsScreen";

function setup() {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  const root = createRootRoute({ component: Outlet });
  const page = createRoute({ getParentRoute: () => root, path: "/approvals", component: ApprovalsScreen });
  const job = createRoute({ getParentRoute: () => root, path: "/jobs/$jobId", component: () => null });
  const router = createRouter({ routeTree: root.addChildren([page, job]),
    history: createMemoryHistory({ initialEntries: ["/approvals"] }) });
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
    <RouterProvider router={router} /></QueryClientProvider></ApiProvider>);
  return api;
}

describe("the approvals page", () => {
  it("shows who submitted a waiting job and why it waits, and approves it", async () => {
    const api = setup();
    const row = (await screen.findByText("large ester")).closest("tr")!;
    expect(within(row).getByText("claude-code")).toBeTruthy();
    expect(within(row).getByText("a molecule with 64 atoms is above the limit of 50 atoms")).toBeTruthy();
    await userEvent.setup().click(within(row).getByRole("button", { name: "Approve large ester" }));
    expect((await api.job("job-awaiting")).approval).toBe("approved");
  });

  it("asks for confirmation before rejecting, then cancels the job", async () => {
    const api = setup();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Reject large ester" }));
    expect((await api.job("job-awaiting")).state).toBe("queued");
    await user.click(screen.getByRole("button", { name: "Reject and cancel large ester" }));
    expect((await api.job("job-awaiting")).state).toBe("cancelled");
  });
});
```

Run (in `web/app`): `npx vitest run src/screens/ApprovalsScreen.test.tsx`
Expected: FAIL: `Failed to resolve import "./ApprovalsScreen"`.

Create `web/app/src/screens/ApprovalsScreen.tsx`:

```tsx
// Jobs from the command line that exceed the researcher's limits wait here (spec section 4,
// "Approval for compute"). Only a browser session can approve, reject or change the limits;
// the service refuses the command line's token for these operations.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useEffect, useState, type FormEvent } from "react";
import type { ApprovalLimits, JobOut } from "../api/types";
import { useApi } from "../app/api-context";
import { TASK_LABEL } from "../format/labels";
import { formatLocal } from "../format/time";
import { ErrorNote } from "../ui/Badges";

function Waiting({ job }: { job: JobOut }) {
  const api = useApi();
  const client = useQueryClient();
  const [confirm, setConfirm] = useState(false);
  const after = () => void client.invalidateQueries({ queryKey: ["approvals"] });
  const approve = useMutation({ mutationFn: () => api.approve(job.job_id), onSuccess: after });
  const reject = useMutation({ mutationFn: () => api.reject(job.job_id), onSuccess: after });
  return (
    <tr>
      <td><Link to="/jobs/$jobId" params={{ jobId: job.job_id }}>{job.name}</Link></td>
      <td>{TASK_LABEL[job.task]}, {job.method}/{job.basis}</td>
      <td>{job.target}</td>
      <td>{job.actor ?? "not labelled"}</td>
      <td>{formatLocal(job.created_at)}</td>
      <td>{job.approval_reasons.join("; ")}</td>
      <td>
        <button type="button" className="primary" onClick={() => approve.mutate()} disabled={approve.isPending}
          aria-label={`Approve ${job.name}`}>Approve</button>{" "}
        {confirm ? (
          <>
            <button type="button" className="danger" onClick={() => reject.mutate()} autoFocus
              aria-label={`Reject and cancel ${job.name}`}>Reject and cancel</button>{" "}
            <button type="button" onClick={() => setConfirm(false)}>Keep</button>
          </>
        ) : <button type="button" onClick={() => setConfirm(true)} aria-label={`Reject ${job.name}`}>Reject</button>}
        <ErrorNote error={approve.error ?? reject.error} />
      </td>
    </tr>
  );
}

function Limits({ limits }: { limits: ApprovalLimits }) {
  const api = useApi();
  const client = useQueryClient();
  const [jobs, setJobs] = useState(String(limits.max_jobs_per_submission));
  const [atoms, setAtoms] = useState(String(limits.max_atoms));
  const [targets, setTargets] = useState((limits.targets_requiring_approval ?? []).join(", "));
  useEffect(() => {
    setJobs(String(limits.max_jobs_per_submission));
    setAtoms(String(limits.max_atoms));
    setTargets((limits.targets_requiring_approval ?? []).join(", "));
  }, [limits]);
  const save = useMutation({ mutationFn: () => api.setApprovalLimits({ max_jobs_per_submission: Number(jobs),
    max_atoms: Number(atoms), targets_requiring_approval: targets.split(",").map((t) => t.trim()).filter(Boolean) }),
  onSuccess: (s) => client.setQueryData(["settings"], s) });
  const valid = /^\d+$/.test(jobs) && Number(jobs) >= 1 && /^\d+$/.test(atoms) && Number(atoms) >= 1;
  const submit = (e: FormEvent) => { e.preventDefault(); if (valid) save.mutate(); };
  return (
    <form className="panel" onSubmit={submit} aria-labelledby="limits-title">
      <h2 id="limits-title">Approval limits</h2>
      <p className="hint">Jobs submitted from the command line, for example by an agent, wait here when they
        exceed these limits. Jobs you submit in this window never wait for approval. Software that runs
        as you could change these limits in the settings file, which is a documented limit.</p>
      <label className="field"><span>Most jobs in one submission</span>
        <input value={jobs} onChange={(e) => setJobs(e.target.value)} inputMode="numeric" /></label>
      <label className="field"><span>Most atoms in one molecule</span>
        <input value={atoms} onChange={(e) => setAtoms(e.target.value)} inputMode="numeric" /></label>
      <label className="field"><span>Targets whose jobs always wait (comma-separated)</span>
        <input value={targets} onChange={(e) => setTargets(e.target.value)} /></label>
      {!valid && <p className="hint tone-error">Both limits must be whole numbers of at least 1.</p>}
      <button disabled={!valid || save.isPending}>Save the limits</button>
      {save.isSuccess && <span className="hint" role="status"> Saved.</span>}
      <ErrorNote error={save.error} />
    </form>
  );
}

export function ApprovalsScreen() {
  const api = useApi();
  const waiting = useQuery({ queryKey: ["approvals"], queryFn: () => api.approvals() });
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api.settings() });
  return (
    <>
      <section className="panel" aria-labelledby="approvals-title">
        <h1 id="approvals-title">Jobs waiting for approval</h1>
        <ErrorNote error={waiting.error} />
        {waiting.data && waiting.data.length === 0 && <p className="empty">No job is waiting for approval.</p>}
        {waiting.data && waiting.data.length > 0 && (
          <table className="rows" aria-label="Jobs waiting for approval">
            <thead><tr><th>Molecule</th><th>Calculation</th><th>Target</th><th>Submitted by</th><th>Submitted</th><th>Why it waits</th><th>Decision</th></tr></thead>
            <tbody>{waiting.data.map((j) => <Waiting key={j.job_id} job={j} />)}</tbody>
          </table>
        )}
      </section>
      {settings.data && <Limits limits={settings.data.approval!} />}
    </>
  );
}
```

In `web/app/src/app/router.tsx`, replace:

```tsx
import { Layout } from "./Layout";
```

with:

```tsx
import { ApprovalsScreen } from "../screens/ApprovalsScreen";
import { Layout } from "./Layout";
```

In `web/app/src/app/router.tsx`, replace:

```tsx

const tree = root.addChildren([index, jobs, job, projects, project, submit, set, targets]);
```

with:

```tsx

const approvals = createRoute({ getParentRoute: () => root, path: "/approvals", component: ApprovalsScreen });

const tree = root.addChildren([index, jobs, job, projects, project, submit, set, targets, approvals]);
```

In `web/app/src/app/Layout.tsx`, replace:

```tsx
  { to: "/targets", label: "Targets and queues", icon: "server" },
```

with:

```tsx
  { to: "/approvals", label: "Approvals", icon: "shield" },
  { to: "/targets", label: "Targets and queues", icon: "server" },
```

Run (in `web/app`): `npx vitest run src/screens/ApprovalsScreen.test.tsx`
Expected: PASS. (`Tests  2 passed`)

Run (in `web/app`): `npm run typecheck`
Expected: No output, exit code 0.

- [ ] **Commit**

```bash
git add web/app/src
git commit -m "Add the approvals page, where only the researcher approves or rejects command-line jobs and changes the limits"
```

---

### Task 8: Settings: notifications, email, the service and the search index

Let the researcher change the engine image, the folder for new projects and the notifications (desktop, which events, and email with its server, the option to include names and the SMTP password, which the service keeps in the system keyring); show how the service starts and its sleep prevention; and rebuild the search index.

**Files:**
- Create: `web/app/src/screens/SettingsScreen.tsx`
- Modify: `web/app/src/app/router.tsx`, `web/app/src/app/Layout.tsx`
- Test: `web/app/src/screens/SettingsScreen.test.tsx`

**Interfaces:**
- Consumes: `api.settings()`, `patchSettings()`, `setEmailPassword()`, `service()`, `rebuildIndex()`.
- Produces: the route `/settings`.

- [ ] **Step 1: Write the failing test, then the page, its route and its section.** Changing how the service starts (at login or at boot) needs an API route that Plan 2b's contract does not have yet; Plan 4b adds it and the control. This page shows the current mode.

Create `web/app/src/screens/SettingsScreen.test.tsx`:

```tsx
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { SettingsScreen } from "./SettingsScreen";

describe("the settings page", () => {
  it("saves the folder for new projects", async () => {
    const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
    render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
      <SettingsScreen /></QueryClientProvider></ApiProvider>);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Folder for new projects"), "D:/research");
    await user.click(screen.getByRole("button", { name: "Save the settings" }));
    expect(await screen.findByText("Saved.")).toBeTruthy();
    expect((await api.settings()).projects_root).toBe("D:/research");
  });
});
```

Run (in `web/app`): `npx vitest run src/screens/SettingsScreen.test.tsx`
Expected: FAIL: `Failed to resolve import "./SettingsScreen"`.

Create `web/app/src/screens/SettingsScreen.tsx`:

```tsx
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import type { NotificationSettings, Settings } from "../api/types";
import { useApi } from "../app/api-context";
import { ErrorNote } from "../ui/Badges";

const KINDS: { kind: NonNullable<NotificationSettings["kinds"]>[number]; label: string }[] = [
  { kind: "job_finished", label: "A job finished" }, { kind: "job_failed", label: "A job failed" },
  { kind: "job_cancelled", label: "A job was cancelled" }, { kind: "set_ended", label: "A job set ended" },
  { kind: "approval_needed", label: "A job waits for approval" },
];

const START_MODE: Record<NonNullable<Settings["start_mode"]>, string> = {
  none: "The service starts when a command or this window needs it.",
  login: "The service starts when you log in.",
  boot: "The service starts when the computer starts, before anyone logs in.",
};

function SettingsForm({ s }: { s: Settings }) {
  const api = useApi();
  const client = useQueryClient();
  const n = s.notifications!;
  const [image, setImage] = useState(s.engine_image ?? "");
  const [root, setRoot] = useState(s.projects_root ?? "");
  const [desktop, setDesktop] = useState(n.desktop ?? true);
  const [kinds, setKinds] = useState(n.kinds ?? []);
  const [email, setEmail] = useState(n.email ?? null);
  const [password, setPassword] = useState("");
  const save = useMutation({ mutationFn: () => api.patchSettings({ engine_image: image.trim() || null,
    projects_root: root.trim() || null, notifications: { desktop, kinds, email } }),
  onSuccess: (next) => client.setQueryData(["settings"], next) });
  const keep = useMutation({ mutationFn: () => api.setEmailPassword(password), onSuccess: () => setPassword("") });
  const submit = (e: FormEvent) => { e.preventDefault(); save.mutate(); };
  const toggle = (k: (typeof kinds)[number]) => setKinds(kinds.includes(k) ? kinds.filter((x) => x !== k) : [...kinds, k]);
  return (
    <form className="panel" onSubmit={submit} aria-labelledby="settings-title">
      <h1 id="settings-title">Settings</h1>
      <label className="field"><span>Engine image</span>
        <input className="mono" value={image} onChange={(e) => setImage(e.target.value)} /></label>
      <label className="field"><span>Folder for new projects</span>
        <input className="mono" value={root} onChange={(e) => setRoot(e.target.value)} placeholder="~/qchem-workbench" /></label>
      <fieldset>
        <legend>Notifications</legend>
        <label><input type="checkbox" checked={desktop} onChange={(e) => setDesktop(e.target.checked)} /> Desktop notifications</label>
        <p className="hint">Notify me when:</p>
        {KINDS.map((k) => <label key={k.kind} style={{ display: "flex" }}><input type="checkbox" checked={kinds.includes(k.kind)} onChange={() => toggle(k.kind)} /> {k.label}</label>)}
        <label style={{ display: "flex", marginTop: 8 }}><input type="checkbox" checked={email !== null}
          onChange={(e) => setEmail(e.target.checked ? { smtp_host: "", smtp_port: 587, security: "starttls", username: "",
            from_address: "", to_address: "", include_names: false } : null)} /> Email as well</label>
        {email && (
          <div className="grid-2">
            <label className="field"><span>SMTP server</span><input value={email.smtp_host} onChange={(e) => setEmail({ ...email, smtp_host: e.target.value })} /></label>
            <label className="field"><span>Port</span><input value={String(email.smtp_port)} inputMode="numeric" onChange={(e) => setEmail({ ...email, smtp_port: Number(e.target.value) })} /></label>
            <label className="field"><span>Security</span><select value={email.security} onChange={(e) => setEmail({ ...email, security: e.target.value as "starttls" | "ssl" })}>
              <option value="starttls">STARTTLS</option><option value="ssl">TLS from the start</option></select></label>
            <label className="field"><span>User name</span><input value={email.username} onChange={(e) => setEmail({ ...email, username: e.target.value })} /></label>
            <label className="field"><span>From</span><input value={email.from_address} onChange={(e) => setEmail({ ...email, from_address: e.target.value })} /></label>
            <label className="field"><span>To</span><input value={email.to_address} onChange={(e) => setEmail({ ...email, to_address: e.target.value })} /></label>
            <label style={{ display: "flex" }}><input type="checkbox" checked={email.include_names ?? false}
              onChange={(e) => setEmail({ ...email, include_names: e.target.checked })} /> Include molecule and job-set names</label>
            <p className="hint">By default an email names only the kind of event and the project and job IDs. Some
              institutions restrict sending unpublished compound names by email.</p>
          </div>
        )}
      </fieldset>
      <p className="hint">Service port {s.port}: change it with qcw settings set; a new port applies when the service restarts.
        Start: {START_MODE[s.start_mode ?? "none"]} Change it with qcw service install.</p>
      <button className="primary" disabled={save.isPending}>Save the settings</button>
      {save.isSuccess && <span className="hint" role="status"> Saved.</span>}
      <ErrorNote error={save.error} />
      {n.email && (
        <fieldset>
          <legend>Email password</legend>
          <p className="hint">The service keeps the password in the system keyring; it is never written to a file.</p>
          <label>Password <input type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} /></label>{" "}
          <button type="button" disabled={password === "" || keep.isPending} onClick={() => keep.mutate()}>Keep the password</button>
          {keep.isSuccess && <span className="hint" role="status"> Kept in the keyring.</span>}
          <ErrorNote error={keep.error} />
        </fieldset>
      )}
    </form>
  );
}

export function SettingsScreen() {
  const api = useApi();
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api.settings() });
  const service = useQuery({ queryKey: ["service"], queryFn: () => api.service() });
  const rebuild = useMutation({ mutationFn: () => api.rebuildIndex() });
  return (
    <>
      <ErrorNote error={settings.error} />
      {settings.data && <SettingsForm s={settings.data} />}
      {service.data && (
        <section className="panel" aria-labelledby="service-settings-title">
          <h2 id="service-settings-title">The workbench service</h2>
          <dl className="facts">
            <dt>Sleep</dt><dd>{service.data.sleep}. The service keeps the computer awake while jobs are queued or
              running, and lets it sleep again when none are.</dd>
            <dt>Notifications</dt><dd>{service.data.notifications}</dd>
            <dt>Address</dt><dd className="mono">{service.data.url}</dd>
          </dl>
        </section>
      )}
      <section className="panel" aria-labelledby="index-title">
        <h2 id="index-title">Search index</h2>
        <p className="hint">The search index is rebuilt from the project folders; rebuilding loses no data.</p>
        <button type="button" onClick={() => rebuild.mutate()} disabled={rebuild.isPending}>Rebuild the index</button>
        {rebuild.data && <p role="status">Found {rebuild.data.projects} projects, {rebuild.data.jobs} jobs and {rebuild.data.sets} job sets{rebuild.data.problems.length ? `; problems: ${rebuild.data.problems.join("; ")}` : "."}</p>}
        <ErrorNote error={rebuild.error} />
      </section>
    </>
  );
}
```

In `web/app/src/app/router.tsx`, replace:

```tsx
import { Layout } from "./Layout";
```

with:

```tsx
import { SettingsScreen } from "../screens/SettingsScreen";
import { Layout } from "./Layout";
```

In `web/app/src/app/router.tsx`, replace:

```tsx

const tree = root.addChildren([index, jobs, job, projects, project, submit, set, targets, approvals]);
```

with:

```tsx

const settings = createRoute({ getParentRoute: () => root, path: "/settings", component: SettingsScreen });

const tree = root.addChildren([index, jobs, job, projects, project, submit, set, targets, approvals, settings]);
```

In `web/app/src/app/Layout.tsx`, replace:

```tsx
  { to: "/targets", label: "Targets and queues", icon: "server" },
```

with:

```tsx
  { to: "/targets", label: "Targets and queues", icon: "server" },
  { to: "/settings", label: "Settings", icon: "gear" },
```

Run (in `web/app`): `npx vitest run src/screens/SettingsScreen.test.tsx`
Expected: PASS. (`Tests  1 passed`)

Run (in `web/app`): `npm run typecheck`
Expected: No output, exit code 0.

- [ ] **Commit**

```bash
git add web/app/src
git commit -m "Add the settings page with notifications, email and its keyring password, the service's state and the index rebuild"
```

---

### Task 9: Invariants, the demonstration path in a browser, and close-out

Add the invariants suite with each guarantee named in plain English and the one Playwright path through the demonstration, then record the decisions, the README lines and the roadmap note.

**Files:**
- Create: `web/app/src/invariants/invariants.test.tsx`, `web/app/playwright.config.ts`, `web/app/e2e/demo-path.spec.ts`
- Modify: `docs/decisions.md`, `docs/superpowers/plans/2026-11-23-roadmap.md`, `README.md`

**Interfaces:**
- Consumes: everything above.
- Produces: `npm run e2e` in `web/app`.

- [ ] **Step 1: Write the invariants suite.**

Create `web/app/src/invariants/invariants.test.tsx`:

```tsx
// The interface's guarantees, one test each, named in plain English (spec section 7).
import { QueryClient } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import results from "../api/mock/results.json";
import type { JobOut, ResultOut } from "../api/types";
import { frequenciesCsv, resultSummaryText } from "../chem/export";
import { isomerTable } from "../chem/isomers";
import { DISPLAY_DEFAULTS_SOURCE, scaleModes } from "../chem/spectrum";
import { isStub } from "../chem/stub";
import { GAS_PHASE } from "../format/labels";
import { serviceView, targetView } from "../live/connection";
import { applyEvent, LinkStore } from "../live/LiveProvider";
import { ResultSummaryPanel } from "../results/ResultPanels";

const RESULTS = results as unknown as Record<string, ResultOut>;
const job = (id: string) => ({ job_id: id, name: id, task: "opt-freq", method: "r2scan-3c",
  basis: "def2-mtzvpp", provisional_defaults: ["method"] }) as JobOut;
const clock = () => ({ t: Date.parse("2026-11-24T09:00:00Z"), now() { return this.t; } });

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? sourceFiles(path) : /\.(ts|tsx)$/.test(name) && !/\.test\./.test(name) ? [path] : [];
  });
}

describe("invariants", () => {
  it("A dropped connection never marks a job as failed", async () => {
    const api = new MockWorkbench({ clock: clock() });
    const before = (await api.jobs()).map((j) => [j.job_id, j.state]);
    api.setTargetAvailable("local", false);
    api.setLink("down");
    api.setLink("open");
    expect((await api.jobs()).map((j) => [j.job_id, j.state])).toEqual(before);
  });

  it("A job whose state the service cannot confirm is shown as its last known state", async () => {
    const api = new MockWorkbench({ clock: clock() });
    api.setTargetAvailable("local", false);
    const running = await api.job("job-running");
    expect([running.state, running.confirmed_current]).toEqual(["running", false]);
    expect(running.last_confirmed_at).toBeTruthy();
  });

  it("Every connection state has a text label and an icon, so colour is never the only signal", () => {
    const t = { name: "local", available: false, unavailable_reason: "x", running: 0, queued: 0,
      config: { name: "local", max_concurrent: 1 } } as Parameters<typeof targetView>[0];
    for (const v of [serviceView("open", 0), serviceView("connecting", null), serviceView("retrying", 0),
      serviceView("signed-out", 0), targetView(t, "open", 0), targetView({ ...t, available: true }, "open", 0),
      targetView(t, "retrying", 0)]) {
      expect(v.label.length > 0 && v.icon.length > 0 && v.tooltip.length > 0).toBe(true);
    }
  });

  it("Every job change the service pushes replaces the job shown on screen", async () => {
    const client = new QueryClient();
    const stale = await new MockWorkbench({ clock: clock() }).job("job-tonight");
    client.setQueryData(["job", "job-tonight"], stale);
    const fresh = { ...stale, priority: 9 };
    applyEvent({ kind: "job", id: "e:1", job: fresh }, client, new LinkStore(), () => {});
    expect(client.getQueryData(["job", "job-tonight"])).toEqual(fresh);
  });

  it("Every result shown or exported is labelled as a gas-phase value", () => {
    for (const [id, out] of Object.entries(RESULTS)) {
      if (out.summary.status === "completed") expect(resultSummaryText(job(id), out), id).toContain(GAS_PHASE);
    }
    expect(frequenciesCsv(scaleModes([1000], [1], 1), 1, 10)).toContain("gas-phase values");
  });

  it("A stand-in result from the stub engine is always labelled and never cited", () => {
    for (const [id, out] of Object.entries(RESULTS)) {
      expect(isStub(out.result), id).toBe(true);
      expect(out.summary.citations, id).toEqual([]);
      if (out.summary.status === "completed") {
        const text = resultSummaryText(job(id), out);
        expect(text, id).toContain("STAND-IN DATA.");
        expect(text, id).not.toContain("References");
      }
    }
  });

  it("A structure that is not a minimum is never presented as a minimum", () => {
    const out = RESULTS["job-not-minimum"]!;
    render(<ResultSummaryPanel job={job("job-not-minimum")} out={out} />);
    expect(screen.getByText("NOT A MINIMUM: imaginary frequencies present")).toBeTruthy();
    expect(screen.queryByText(/^A minimum/)).toBeNull();
    expect(resultSummaryText(job("job-not-minimum"), out)).toContain("NOT A MINIMUM");
  });

  it("Thermochemistry is shown only for a result that is a minimum", () => {
    render(<ResultSummaryPanel job={job("job-not-minimum")} out={RESULTS["job-not-minimum"]!} />);
    expect(screen.queryByText("Gibbs energy G")).toBeNull();
    const [group] = isomerTable([{ jobId: "a", name: "a", method: "m", basis: "b", elements: ["H", "H"],
      energy: -1, gibbs: -0.99, conditions: { temperature_k: 298.15, pressure_pa: 101325 }, isMinimum: false }]);
    expect(group!.rows[0]!.deltaG).toBeNull();
  });

  it("Every display default the interface applies records its source and is marked provisional", () => {
    expect(DISPLAY_DEFAULTS_SOURCE).toMatch(/provisional/);
  });

  it("The session key is read in one place and never stored outside sessionStorage", () => {
    const files = sourceFiles(join(process.cwd(), "src"));
    const readers = files.filter((f) => readFileSync(f, "utf8").includes("qcwSessionKey"));
    expect(readers.map((f) => f.replace(/\\/g, "/").replace(/^.*\/src\//, "src/"))).toEqual(["src/api/http.ts"]);
    expect(files.filter((f) => readFileSync(f, "utf8").includes("localStorage"))).toEqual([]);
  });
});
```

Run (in `web/app`): `npx vitest run src/invariants`
Expected: PASS. (`Tests  10 passed`)

- [ ] **Step 2: Write the demonstration path.** One browser test walks the path the project lead shows: create a project, submit a molecule to the stub target, watch it finish, and read the summary, structure, IR spectrum and methods paragraph with the stand-in label. It runs here against the mock; Plan 4b runs it against the service's stub target.

Create `web/app/playwright.config.ts`:

```ts
import { defineConfig, devices } from "@playwright/test";

// The critical flows run in Chromium against the mock API, served by the Vite dev server.
export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  fullyParallel: false,
  reporter: "list",
  use: { baseURL: "http://127.0.0.1:5174", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: "npx vite --port 5174 --strictPort --host 127.0.0.1",
    url: "http://127.0.0.1:5174",
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
```

Create `web/app/e2e/demo-path.spec.ts`:

```ts
// The one browser path through the demonstration: create a project, submit a molecule to the
// stub target, watch the job finish, and open each result view. It runs against the mock API
// here; Plan 4b runs the same path against the service's stub target.
import { expect, test, type Page } from "@playwright/test";

/** Let the mock's scheduler run forward in 5-second steps, as if `seconds` had passed. */
async function fastForward(page: Page, seconds: number) {
  await page.evaluate((total) => {
    const mock = window.__qcwMock;
    if (!mock) return; // against the service, time passes by itself
    const real = Date.now;
    const start = real();
    try {
      for (let s = 5; s <= total; s += 5) {
        Date.now = () => start + s * 1000;
        mock.tick();
      }
    } finally {
      Date.now = real;
    }
  }, seconds);
}

test("create a project, submit a molecule, watch it finish and read its result", async ({ page }) => {
  await page.goto("/?seed=empty#/projects");
  await page.getByLabel("Name").fill("Demo for the group meeting");
  await page.getByRole("button", { name: "Create the project" }).click();
  await expect(page.getByRole("heading", { name: "Demo for the group meeting" })).toBeVisible();

  await page.getByRole("link", { name: "New job in this project" }).click();
  await page.getByRole("textbox", { name: "Name", exact: true }).fill("water");
  await page.getByRole("textbox", { name: "SMILES" }).fill("O");
  await expect(page.getByRole("combobox", { name: "Target", exact: true })).toHaveValue("stub");
  await page.getByRole("button", { name: "Submit" }).click();
  await expect(page.getByRole("heading", { name: "water" })).toBeVisible();

  await fastForward(page, 120);
  await expect(page.locator(".badge", { hasText: "Finished" })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("stub-notice")).toContainText("no calculation was run");
  await expect(page.getByText(/^Electronic energy/)).toBeVisible();
  await expect(page.getByText("Gibbs energy G")).toBeVisible();

  await page.getByRole("tab", { name: "Structure" }).click();
  await expect(page.getByRole("img", { name: /structure of water: 3 atoms/ })).toBeVisible();
  await page.getByRole("tab", { name: "IR spectrum" }).click();
  await expect(page.getByRole("img", { name: /Predicted IR spectrum of water/ })).toBeVisible();
  await page.getByRole("tab", { name: "Export" }).click();
  await expect(page.getByTestId("methods-paragraph")).toContainText("stand-in values from the workbench's stub engine");
  await expect(page.getByRole("heading", { name: "References" })).toHaveCount(0);
});
```

Run (in `web/app`): `npx playwright install chromium`
Expected: Playwright downloads Chromium once.

Run (in `web/app`): `npm run e2e`
Expected: `1 passed`.

- [ ] **Step 3: Run everything.**

Run (in `web/app`): `npx vitest run`
Expected: PASS. (`Tests  149 passed`)

Run (in `web`): `npm run build`
Expected: The licence check prints `Every licence is within the policy.`, the manifest is written, Vite builds, and `bundle check passed`.

- [ ] **Step 4: Record the decisions.** Append the section "Decisions to record" below the tasks to `docs/decisions.md` as `## Interface foundation (Plan 4a)`.

- [ ] **Step 5: Update the roadmap and the README.** Below the roadmap's table add: `Plan 4 is split into 4a (the interface on the published API contract, with a mock that returns stub-engine results, built while Plan 2b is implemented) and 4b (the molecule services, Ketcher, the name lookup, remote-target settings, start at login, project export and the bundle served by the service, after Plan 2b merges).` In `README.md`, under "Development setup", add one line per item: `Install the web tools with npm install in web/ (Node 24 or later).`, `Run the interface against the mock API with npm run dev in web/app and open http://localhost:5173/.`, `Run the interface tests with npm test and npm run e2e in web/app, and the licence check with npm run check-licences in web/.`

- [ ] **Commit**

```bash
git add web/app docs/decisions.md docs/superpowers/plans/2026-11-23-roadmap.md README.md
git commit -m "Add the interface invariants and the demonstration path in a browser, and record the interface decisions"
```

---


## Decisions to record

Append to `docs/decisions.md` under `## Interface foundation (Plan 4a)`, with the line "Decided 2026-11-25 by Claude for the project lead." and one bullet for each row of the table "Decisions this plan makes", each stating the decision and its reason.

## Self-review notes

| Requirement | Where |
|---|---|
| A clickable demonstration early (the project lead, 2026-11-25): projects, molecule input, submission, live job list, result view with energy, structure, IR spectrum, thermochemistry and methods paragraph | Tasks 3 to 5 |
| Stub-engine results labelled "stand-in data, no calculation was run", with citations hidden | Tasks 3, 5 and 9 (`isStub`, `StubNotice`, the invariant) |
| Built against `docs/api/openapi.json`, with a mock of the contract until Plan 2b's handlers exist | Tasks 1 and 2 |
| Session key in `sessionStorage`, sent as `X-QCW-Session-Key` with the cookie | Task 2 (`http.ts` and its tests) |
| One web root and one licence checker with Plan 5; a clean slot for the editor | Tasks 1 and 5 |
| Four jobs of spec section 2: IR check (Task 5), isomer ranking (Task 4), properties for a paper (Task 5); batch runs are the command line's, and their jobs show their route and actor (Tasks 3 and 7) | Tasks 3 to 7 |
| Connection state with colour, icon, label and tooltip; last known state with its time (spec section 3) | Tasks 3 and 6 |
| Scheduling: queues, reordering, priorities, delayed start, run windows, dependencies (spec section 4) | Tasks 3, 4 and 6 |
| Approvals in the browser only | Task 7 |
| Email notifications, sleep prevention and the start mode shown | Task 8 |
| Provisional-default labels and NOT A MINIMUM as the command line shows them; gas-phase label | Tasks 3, 5 and 9 |
| Light tests: unit tests with literal values, invariants, the contract test, one Playwright path | Every task, and Task 9 |

Plan 4b adds: the bundle served by the service, with the sign-in landing on the interface and the same Playwright path against the service's stub target; structure files other than XYZ; Ketcher; the PubChem lookup with its notice and opt-out; the method list with caveat notes; the start-at-login control; remote-target connection settings; project export; and JCAMP-DX spectra.
