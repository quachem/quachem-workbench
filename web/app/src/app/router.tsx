// The interface's pages. The router keeps the page in the address's #fragment, so the service
// serves one index.html at any path prefix (for example under Open OnDemand later) without a
// server-side fallback route.
import { createHashHistory, createRootRoute, createRoute, createRouter, redirect } from "@tanstack/react-router";
import { lazy, Suspense } from "react";
import { JobsScreen } from "../screens/JobsScreen";
import { Layout } from "./Layout";

// The Jobs list is the landing page and loads with the interface. Every other screen is its own
// chunk that loads when the researcher first opens it, so a new screen adds to its own chunk and
// not to the interface's initial JavaScript, which has a budget (scripts/check-bundle.mjs).
const JobPage = lazy(() => import("../screens/JobScreen").then((m) => ({ default: m.JobPage })));
const ProjectScreen = lazy(() => import("../screens/ProjectScreen").then((m) => ({ default: m.ProjectScreen })));
const ProjectsScreen = lazy(() => import("../screens/ProjectsScreen").then((m) => ({ default: m.ProjectsScreen })));
const SetScreen = lazy(() => import("../screens/SetScreen").then((m) => ({ default: m.SetScreen })));
const SubmitScreen = lazy(() => import("../screens/SubmitScreen").then((m) => ({ default: m.SubmitScreen })));
const TargetsScreen = lazy(() => import("../screens/TargetsScreen").then((m) => ({ default: m.TargetsScreen })));
const ApprovalsScreen = lazy(() => import("../screens/ApprovalsScreen").then((m) => ({ default: m.ApprovalsScreen })));
const SettingsScreen = lazy(() => import("../screens/SettingsScreen").then((m) => ({ default: m.SettingsScreen })));

// The component gallery (#/design), for checking the design by eye; development builds only, so
// the shipped bundle leaves it out.
const DesignGallery = import.meta.env.PROD ? null
  : lazy(() => import("../design/DesignGallery").then((m) => ({ default: m.DesignGallery })));

function Loading({ children }: { children: React.ReactNode }) {
  return <Suspense fallback={<p role="status" className="p-4 text-muted-foreground">Loading...</p>}>{children}</Suspense>;
}

const root = createRootRoute({ component: Layout });
const index = createRoute({ getParentRoute: () => root, path: "/",
  beforeLoad: () => { throw redirect({ to: "/jobs" }); } });
const jobs = createRoute({ getParentRoute: () => root, path: "/jobs", component: JobsScreen });
const job = createRoute({ getParentRoute: () => root, path: "/jobs/$jobId",
  component: function JobRoute() { return <Loading><JobPage jobId={job.useParams().jobId} /></Loading>; } });

const projects = createRoute({ getParentRoute: () => root, path: "/projects", component: function ProjectsRoute() { return <Loading><ProjectsScreen /></Loading>; } });
const project = createRoute({ getParentRoute: () => root, path: "/projects/$projectId",
  component: function ProjectRoute() { return <Loading><ProjectScreen projectId={project.useParams().projectId} /></Loading>; } });
const submit = createRoute({ getParentRoute: () => root, path: "/submit",
  validateSearch: (search: Record<string, unknown>): { project?: string } =>
    typeof search.project === "string" ? { project: search.project } : {},
  component: function SubmitRoute() { return <Loading><SubmitScreen project={submit.useSearch().project} /></Loading>; } });
const set = createRoute({ getParentRoute: () => root, path: "/sets/$setId",
  component: function SetRoute() { return <Loading><SetScreen setId={set.useParams().setId} /></Loading>; } });

const targets = createRoute({ getParentRoute: () => root, path: "/targets", component: function TargetsRoute() { return <Loading><TargetsScreen /></Loading>; } });

const approvals = createRoute({ getParentRoute: () => root, path: "/approvals", component: function ApprovalsRoute() { return <Loading><ApprovalsScreen /></Loading>; } });

const settings = createRoute({ getParentRoute: () => root, path: "/settings", component: function SettingsRoute() { return <Loading><SettingsScreen /></Loading>; } });

const design = createRoute({ getParentRoute: () => root, path: "/design",
  component: function DesignRoute() { return DesignGallery ? <Loading><DesignGallery /></Loading> : null; } });

const tree = root.addChildren([index, jobs, job, projects, project, submit, set, targets, approvals, settings,
  ...(import.meta.env.PROD ? [] : [design])]);

export function makeRouter() {
  return createRouter({ routeTree: tree, history: createHashHistory() });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof makeRouter>;
  }
}
