import { LoginPrompts } from "../live/LoginPrompts";
import { useQuery } from "@tanstack/react-query";
import { Link, Outlet, useNavigate } from "@tanstack/react-router";
import { lazy, Suspense, useEffect, useState } from "react";
import { ConnectionBar, useConnectionViews, worstTone } from "../ui/ConnectionBar";
import { CopyBlock } from "../ui/CopyBlock";
import { Dialog } from "../ui/Dialog";
import { SHORTCUTS, shortcutHandler, SKETCHER_KEYS, TABLE_KEYS } from "../ui/shortcuts";
import { useLink } from "../live/LiveProvider";
import { useApi } from "./api-context";
import { FolderOpen, Keyboard, ListChecks, Moon, Plus, Server, Settings, ShieldCheck, Sun, type LucideIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Kbd } from "@/components/ui/kbd";
import { cn } from "@/lib/utils";
import { useAppearance } from "./appearance";
import { CurrentProjectProvider, useCurrentProject } from "./current-project";
import { TONE_EDGE } from "../ui/icons";

// Development only: the shipped bundle has no mock API, so it leaves the demo controls out.
const DemoControls = import.meta.env.PROD ? () => null
  : lazy(() => import("./DemoControls").then((m) => ({ default: m.DemoControls })));

/** The sections in the side navigation, in the order of the Instrument mockup. */
const NAV: { to: string; label: string; icon: LucideIcon }[] = [
  { to: "/jobs", label: "Jobs", icon: ListChecks },
  { to: "/projects", label: "Projects", icon: FolderOpen },
  { to: "/submit", label: "New job", icon: Plus },
  { to: "/targets", label: "Targets and queues", icon: Server },
  { to: "/approvals", label: "Approvals", icon: ShieldCheck },
  { to: "/settings", label: "Settings", icon: Settings },
];

/** The working name, shown until the final name is chosen (spec section 1). */
export const APP_NAME = "qchem-workbench";

function Brand() {
  return (
    <Link to="/jobs" aria-label={`${APP_NAME}, go to jobs`}
      className="flex items-center gap-2 text-sm font-semibold text-foreground no-underline">
      <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor"
        strokeWidth="2" className="text-brand">
        <circle cx="12" cy="12" r="3" /><circle cx="5" cy="6" r="2" /><circle cx="19" cy="6" r="2" />
        <circle cx="12" cy="20" r="2" /><path d="M6.5 7.2 10 10.5M17.5 7.2 14 10.5M12 15v3" />
      </svg>
      <span>{APP_NAME}</span>
      <span className="text-xs font-normal text-muted-foreground">working name</span>
    </Link>
  );
}

function ThemeButton() {
  const { appearance, resolved, setAppearance } = useAppearance();
  const next = resolved === "dark" ? "light" : "dark";
  return (
    <Button variant="outline" size="icon" aria-label={`Switch to the ${next} theme`} title={`Switch to the ${next} theme`}
      onClick={() => setAppearance({ ...appearance, theme: next })}>
      {resolved === "dark" ? <Sun aria-hidden="true" /> : <Moon aria-hidden="true" />}
    </Button>
  );
}

function SignedOut() {
  return (
    <section className="max-w-2xl rounded-lg border border-border bg-surface p-4" aria-labelledby="signed-out-title">
      <h1 id="signed-out-title" className="mb-2">Sign this browser in</h1>
      <p>This browser is not signed in to the workbench running on this computer. Open a terminal and run:</p>
      <div className="my-3"><CopyBlock as="pre" label="command" text="qcw open" className="rounded-md bg-head px-3 py-2"><code>qcw open</code></CopyBlock></div>
      <p>Run qcw open in a terminal. It opens a new tab that is signed in. Each tab has its own session key, so this tab stays signed out. Jobs keep running while a window is signed out.</p>
    </section>
  );
}

export function Layout() {
  return <CurrentProjectProvider><LayoutFrame /></CurrentProjectProvider>;
}

function LayoutFrame() {
  const api = useApi();
  const { projectId } = useCurrentProject();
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
    <div className="flex h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-surface focus:px-3 focus:py-1.5">
        Skip to the main content</a>
      <header className={cn("flex min-h-12 shrink-0 flex-wrap items-center gap-4 border-b-2 bg-surface px-4 py-1.5", TONE_EDGE[worstTone(views)])}>
        <Brand />
        <div className="flex-1" />
        <ConnectionBar views={views} />
        <ThemeButton />
      </header>
      {/* A strip of its own below the header, so the header stays one row with the mock too. */}
      {api.kind === "mock" && (
        <p className="shrink-0 border-b border-border bg-warning-bg px-4 py-1 text-xs font-medium text-warning" role="note">
          Demonstration data: the mock service returns stored example results, and nothing is computed.</p>
      )}
      <div className="flex min-h-0 flex-1">
        <nav className="flex w-50 shrink-0 flex-col gap-0.5 overflow-y-auto border-r border-border bg-surface px-2 py-3" aria-label="Sections">
          <ul className="flex flex-col gap-0.5">
            {NAV.map((n) => (
              <li key={n.to}>
                <Link to={n.to} search={n.to === "/submit" && projectId ? { project: projectId } : undefined} activeProps={{ "aria-current": "page" }}
                  className="flex h-8 items-center gap-2 rounded-md px-2.5 text-text2 no-underline hover:bg-head data-[status=active]:bg-brand-tint data-[status=active]:font-semibold data-[status=active]:text-brand">
                  <n.icon aria-hidden="true" className="size-4" />
                  <span className="flex-1">{n.label}</span>
                  {n.to === "/approvals" && waiting > 0 && (
                    <span className="rounded-full bg-review-bg px-1.5 text-xs font-semibold text-review">
                      <span className="sr-only">(</span>{waiting}<span className="sr-only">)</span></span>
                  )}
                </Link>
              </li>
            ))}
          </ul>
          <Button variant="ghost" className="mt-2 justify-start px-2.5" onClick={() => setHelp(true)}>
            <Keyboard aria-hidden="true" /> Shortcuts <Kbd>?</Kbd>
          </Button>
          {api.kind === "mock" && <Suspense fallback={null}><DemoControls /></Suspense>}
        </nav>
        <main id="main" tabIndex={-1} className="min-w-0 flex-1 overflow-auto px-6 py-5 outline-none">
          {link !== "signed-out" && <LoginPrompts />}
          {link === "signed-out" ? <SignedOut /> : <Outlet />}
        </main>
      </div>
      {help && (
        <Dialog title="Keyboard shortcuts" size="sm" onClose={() => setHelp(false)}>
          <table className="rows">
            <tbody>
              {[...SHORTCUTS, ...TABLE_KEYS].map((s) => (
                <tr key={s.keys}><td><Kbd>{s.keys}</Kbd></td><td>{s.description}</td></tr>
              ))}
            </tbody>
          </table>
          <h3 className="mb-1 mt-4 text-sm font-semibold">In the 2D sketcher</h3>
          <table className="rows">
            <tbody>
              {SKETCHER_KEYS.map((s) => (
                <tr key={s.keys}><td><Kbd>{s.keys}</Kbd></td><td>{s.description}</td></tr>
              ))}
            </tbody>
          </table>
        </Dialog>
      )}
    </div>
  );
}
