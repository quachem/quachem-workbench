// The interface's pages. The router keeps the page in the address's #fragment, so the service
// serves one index.html at any path prefix (for example under Open OnDemand later) without a
// server-side fallback route.
import { createHashHistory, createRootRoute, createRoute, createRouter, redirect } from "@tanstack/react-router";
import { JobScreen } from "../screens/JobScreen";
import { JobsScreen } from "../screens/JobsScreen";
import { ProjectScreen } from "../screens/ProjectScreen";
import { ProjectsScreen } from "../screens/ProjectsScreen";
import { SetScreen } from "../screens/SetScreen";
import { SubmitScreen } from "../screens/SubmitScreen";
import { TargetsScreen } from "../screens/TargetsScreen";
import { ApprovalsScreen } from "../screens/ApprovalsScreen";
import { SettingsScreen } from "../screens/SettingsScreen";
import { Layout } from "./Layout";

const root = createRootRoute({ component: Layout });
const index = createRoute({ getParentRoute: () => root, path: "/",
  beforeLoad: () => { throw redirect({ to: "/jobs" }); } });
const jobs = createRoute({ getParentRoute: () => root, path: "/jobs", component: JobsScreen });
const job = createRoute({ getParentRoute: () => root, path: "/jobs/$jobId",
  component: function JobRoute() { return <JobScreen jobId={job.useParams().jobId} />; } });

const projects = createRoute({ getParentRoute: () => root, path: "/projects", component: ProjectsScreen });
const project = createRoute({ getParentRoute: () => root, path: "/projects/$projectId",
  component: function ProjectRoute() { return <ProjectScreen projectId={project.useParams().projectId} />; } });
const submit = createRoute({ getParentRoute: () => root, path: "/submit",
  validateSearch: (search: Record<string, unknown>): { project?: string } =>
    typeof search.project === "string" ? { project: search.project } : {},
  component: function SubmitRoute() { return <SubmitScreen project={submit.useSearch().project} />; } });
const set = createRoute({ getParentRoute: () => root, path: "/sets/$setId",
  component: function SetRoute() { return <SetScreen setId={set.useParams().setId} />; } });

const targets = createRoute({ getParentRoute: () => root, path: "/targets", component: TargetsScreen });

const approvals = createRoute({ getParentRoute: () => root, path: "/approvals", component: ApprovalsScreen });

const settings = createRoute({ getParentRoute: () => root, path: "/settings", component: SettingsScreen });

const tree = root.addChildren([index, jobs, job, projects, project, submit, set, targets, approvals, settings]);

export function makeRouter() {
  return createRouter({ routeTree: tree, history: createHashHistory() });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof makeRouter>;
  }
}
