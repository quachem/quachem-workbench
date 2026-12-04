import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiError } from "../api/port";
import { ApiProvider } from "../app/api-context";
import { LiveProvider } from "../live/LiveProvider";
import { downloadUrl } from "../ui/download";
import { ProjectScreen } from "./ProjectScreen";

vi.mock("../ui/download", () => ({ downloadUrl: vi.fn(), downloadBlob: vi.fn(), downloadText: vi.fn() }));

function setup() {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  const root = createRootRoute({ component: Outlet });
  const page = createRoute({ getParentRoute: () => root, path: "/projects/$projectId",
    component: function Page() { return <ProjectScreen projectId={page.useParams().projectId} />; } });
  const submit = createRoute({ getParentRoute: () => root, path: "/submit", component: () => null });
  const router = createRouter({ routeTree: root.addChildren([page, submit]),
    history: createMemoryHistory({ initialEntries: ["/projects/prj-thesis"] }) });
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <LiveProvider api={api}><RouterProvider router={router} /></LiveProvider></QueryClientProvider></ApiProvider>);
  return api;
}

describe("renaming a project", () => {
  it("changes the project's name from the Rename dialog and shows it in the heading", async () => {
    const api = setup();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rename" }));
    const field = screen.getByLabelText("Name");
    await user.clear(field);
    await user.type(field, "Thesis, final");
    await user.click(screen.getByRole("button", { name: "Save the name" }));
    expect((await screen.findByRole("heading", { name: "Thesis, final" })).textContent).toBe("Thesis, final");
    expect((await api.project("prj-thesis")).name).toBe("Thesis, final");
  });

  it("says that another project has the name when the service refuses with 409", async () => {
    setup();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rename" }));
    const field = screen.getByLabelText("Name");
    await user.clear(field);
    await user.type(field, "teaching examples");
    await user.click(screen.getByRole("button", { name: "Save the name" }));
    expect((await screen.findByRole("alert")).textContent).toContain("a project named teaching examples already exists");
  });
});

describe("the project's folder", () => {
  it("shows the folder's full path with a button that copies it", async () => {
    setup();
    expect((await screen.findByText("/home/researcher/qchem-workbench/thesis-chapter-3")).tagName).toBe("CODE");
    expect(screen.getByRole("button", { name: "Copy the folder path" })).toBeTruthy();
  });
});

describe("exporting a project", () => {
  it("downloads the archive by following the single-use link the service gave, under the folder's name", async () => {
    setup();
    vi.mocked(downloadUrl).mockClear();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Export the project (ZIP)" }));
    await waitFor(() => expect(downloadUrl).toHaveBeenCalledTimes(1));
    const [name, url] = vi.mocked(downloadUrl).mock.calls[0]!;
    expect(name).toBe("thesis-chapter-3.zip");
    expect(url).toMatch(/^data:application\/zip;base64,UEsFBg|^data:application\/zip;base64,UEsDB/);
  });

  it("says how many files the archive leaves out, and points to METHODS.md", async () => {
    const api = setup();
    const link = await api.projectArchive("prj-thesis");
    vi.spyOn(api, "projectArchive").mockResolvedValue({ ...link, skipped: 2 });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Export the project (ZIP)" }));
    expect((await screen.findByText(/^2 files were left out/)).textContent).toBe("2 files were left out of the archive because " +
      "they are not plain files, are hard-linked under a second name, or were swapped for another file while the archive was planned. " +
      "METHODS.md in the archive lists them. A file that changes while the archive is being written stops the download with an error.");
  });

  it("describes the archive on the Export button, and says in the demonstration that it holds no job files", async () => {
    setup();
    const button = await screen.findByRole("button", { name: "Export the project (ZIP)" });
    expect(document.getElementById(button.getAttribute("aria-describedby")!)?.textContent).toBe("A ZIP of the project folder " +
      "(inputs, results, provenance and raw engine output) with each result's methods paragraph, for sharing with a group. " +
      "In this demonstration the archive holds only a note, no job files.");
  });

  it("shows the service's reason when the archive cannot be made", async () => {
    const api = setup();
    vi.spyOn(api, "projectArchive").mockRejectedValue(new ApiError(409,
      "the project's files add up to 3000000000 bytes, over the archive limit of 2147483648 bytes; copy the project folder instead"));
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Export the project (ZIP)" }));
    expect((await screen.findByRole("alert")).textContent).toContain("over the archive limit of 2147483648 bytes");
  });

  it("is reached and started with the keyboard alone", async () => {
    setup();
    vi.mocked(downloadUrl).mockClear();
    const user = userEvent.setup();
    const button = await screen.findByRole("button", { name: "Export the project (ZIP)" });
    await user.tab(); // the Projects breadcrumb
    await user.tab(); // Rename
    await user.tab(); // New job in this project
    await user.tab();
    expect(document.activeElement).toBe(button);
    await user.keyboard("{Enter}");
    await waitFor(() => expect(downloadUrl).toHaveBeenCalledTimes(1));
  });
});
