import { LoginPromptDialog } from "../live/LoginPrompts";
import { NotificationBell } from "./NotificationBell";
import { useQuery } from "@tanstack/react-query";
import { Link, Outlet, useNavigate } from "@tanstack/react-router";
import { lazy, Suspense, useEffect, useState } from "react";
import { ConnectionBar, ConnectionSummary, useConnectionViews, worstTone } from "../ui/ConnectionBar";
import { useNarrow } from "../ui/useNarrow";
import { CopyBlock } from "../ui/CopyBlock";
import { Dialog } from "../ui/Dialog";
import { SHORTCUTS, shortcutHandler, SKETCHER_KEYS, TABLE_KEYS } from "../ui/shortcuts";
import { useLink } from "../live/LiveProvider";
import { useApi } from "./api-context";
import { FolderOpen, Keyboard, ListChecks, Menu, Moon, Plus, Server, Settings, ShieldCheck, Sun, type LucideIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Kbd } from "@/components/ui/kbd";
import { cn } from "@/lib/utils";
import { useAppearance } from "./appearance";
import { CurrentProjectProvider, useCurrentProject } from "./current-project";
import { TONE_EDGE } from "../ui/icons";
import quacken from "@/assets/quacken.svg";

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

/** The application's name (spec section 1). Code identifiers keep the earlier name qchem-workbench until Plan 7. */
export const APP_NAME = "Quachem Workbench";

function Brand() {
  return (
    <Link to="/jobs" aria-label={`${APP_NAME}, go to jobs`}
      className="flex items-center gap-2.5 rounded-md text-[15px] font-semibold tracking-[-0.015em] text-foreground no-underline">
      <img src={quacken} alt="" width={30} height={26} className="dark:drop-shadow-[0_0_1px_rgb(255_255_255/0.55)]" />
      <span>{APP_NAME}</span>
    </Link>
  );
}

function ThemeButton() {
  const { appearance, resolved, setAppearance } = useAppearance();
  const next = resolved === "dark" ? "light" : "dark";
  return (
    <Button variant="outline" size="icon" className="size-8 rounded-full" aria-label={`Switch to the ${next} theme`} title={`Switch to the ${next} theme`}
      onClick={() => setAppearance({ ...appearance, theme: next })}>
      {resolved === "dark" ? <Sun aria-hidden="true" /> : <Moon aria-hidden="true" />}
    </Button>
  );
}

function SignedOut() {
  return (
    <section className="max-w-2xl rounded-xl border border-border bg-surface p-5 shadow-card" aria-labelledby="signed-out-title">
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
  const narrow = useNarrow();
  const [sections, setSections] = useState(false);
  // The panel is part of the narrow layout only; widening the window closes it.
  useEffect(() => { if (!narrow) setSections(false); }, [narrow]);
  const sectionList = (onChoose?: () => void) => (
    <>
      <ul className="flex flex-col gap-1">
        {NAV.map((n) => (
          <li key={n.to}>
            <Link to={n.to} search={n.to === "/submit" && projectId ? { project: projectId } : undefined} activeProps={{ "aria-current": "page" }}
              onClick={onChoose}
              className="group/nav relative flex h-9 items-center gap-2.5 rounded-lg px-3 font-medium text-text2 no-underline transition-colors hover:bg-head hover:text-foreground data-[status=active]:bg-brand-tint data-[status=active]:font-semibold data-[status=active]:text-brand data-[status=active]:before:absolute data-[status=active]:before:inset-y-2 data-[status=active]:before:-left-2 data-[status=active]:before:w-[3px] data-[status=active]:before:rounded-r-full data-[status=active]:before:bg-brand">
              <n.icon aria-hidden="true" className="size-4 text-muted-foreground transition-colors group-hover/nav:text-foreground group-data-[status=active]/nav:text-brand" />
              <span className="flex-1">{n.label}</span>
              {n.to === "/approvals" && waiting > 0 && (
                <span className="min-w-5 rounded-full bg-review-bg px-1.5 text-center font-mono text-[11px] leading-5 font-semibold text-review">
                  <span className="sr-only">(</span>{waiting}<span className="sr-only">)</span></span>
              )}
            </Link>
          </li>
        ))}
      </ul>
      <hr aria-hidden="true" className="my-3 border-border" />
      <Button variant="ghost" className="justify-start gap-2.5 rounded-lg px-3 font-medium" onClick={() => { onChoose?.(); setHelp(true); }}>
        <Keyboard aria-hidden="true" className="text-muted-foreground" /> Shortcuts <Kbd className="ml-auto">?</Kbd>
      </Button>
      {api.kind === "mock" && <Suspense fallback={null}><DemoControls /></Suspense>}
    </>
  );
  return (
    <div className="flex h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-surface focus:px-3 focus:py-1.5">
        Skip to the main content</a>
      <header className={cn("flex min-h-14 shrink-0 flex-wrap items-center border-b-2 bg-surface py-2",
        narrow ? "gap-x-2 gap-y-1.5 px-3" : "gap-x-4 gap-y-2 px-5", TONE_EDGE[worstTone(views)])}>
        {narrow && (
          <Button variant="outline" size="icon" className="size-8" aria-label="Sections" title="Sections"
            aria-haspopup="dialog" onClick={() => setSections(true)}>
            <Menu aria-hidden="true" /></Button>
        )}
        <Brand />
        <div className="flex-1" />
        {/* On a narrow screen the one chip takes a row of its own below the brand and the buttons. */}
        {narrow
          ? <div className="order-last flex w-full min-w-0"><ConnectionSummary views={views} /></div>
          : <ConnectionBar views={views} />}
        {link !== "signed-out" && <NotificationBell />}
        <ThemeButton />
      </header>
      {/* A strip of its own below the header, so the header stays one row with the mock too. */}
      {api.kind === "mock" && (
        <p className="shrink-0 border-b border-border bg-warning-bg px-5 py-1.5 text-xs font-medium text-warning" role="note">
          Demonstration data: the mock service returns stored example results, and nothing is computed.</p>
      )}
      {/* The nav and main are positioned, so screen-reader-only text inside them is placed and clipped
          there; placed against the page, it made the window scroll as well as main. */}
      <div className="flex min-h-0 flex-1">
        {!narrow && (
          <nav className="relative flex w-52 shrink-0 flex-col gap-0.5 xl:w-56 overflow-y-auto border-r border-border bg-surface px-2 py-4" aria-label="Sections">
            {sectionList()}
          </nav>
        )}
        <main id="main" tabIndex={-1} className={cn("relative min-w-0 flex-1 overflow-auto outline-none lg:px-8 lg:py-6", narrow ? "px-3 py-4" : "px-5 py-5")}>
          {link === "signed-out" ? <SignedOut /> : <Outlet />}
        </main>
      </div>
      {link !== "signed-out" && <LoginPromptDialog />}
      {sections && (
        <Dialog title="Sections" size="sm" onClose={() => setSections(false)}
          className="my-0 mr-auto ml-0 h-dvh max-h-dvh w-[min(85vw,320px)] rounded-none rounded-r-xl">
          <nav className="flex flex-col gap-0.5" aria-label="Sections">{sectionList(() => setSections(false))}</nav>
        </Dialog>
      )}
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
