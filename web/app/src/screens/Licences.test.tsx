import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Licences } from "./Licences";

const MANIFEST = {
  packages: [{ name: "react", version: "19.3.1", licence: "MIT" }, { name: "robust-predicates", version: "3.0.3", licence: "Unlicense", note: "reviewed" }],
  components: [{ component: "InChI", version: "1.06", package: "indigo-ketcher@1.49.0",
    licence: "IUPAC/InChI-Trust InChI Licence No. 1.0, a modified GNU Lesser General Public Licence 2.1",
    licenceSource: "https://github.com/epam/Indigo/blob/indigo-1.49.0/third_party/inchi/LICENCE",
    source: "https://github.com/epam/Indigo/tree/indigo-1.49.0/third_party/inchi",
    upstream: "https://www.inchi-trust.org/downloads/ (the InChI Trust releases)", review: "r",
    licenceText: "IUPAC/InChI-Trust Licence for the\nInternational Chemical Identifier (InChI) Software <b>x</b>" }],
};

afterEach(() => vi.unstubAllGlobals());

function show(body: unknown, ok = true) {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(body), { status: ok ? 200 : 404 })));
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><Licences /></QueryClientProvider>);
}

describe("the third-party software list", () => {
  it("names the InChI library in the sketcher with its version, licence, sources and full licence text", async () => {
    show(MANIFEST);
    const note = await screen.findByTestId("bundled-component");
    expect(note.textContent).toContain("The 2D sketcher contains the InChI library, version 1.06.");
    expect(note.textContent).toContain("It is part of Indigo (indigo-ketcher@1.49.0), which runs the sketcher, and loads only when you open the sketcher.");
    expect(note.textContent).toContain("under the IUPAC/InChI-Trust InChI Licence No. 1.0, a modified GNU Lesser General Public Licence 2.1");
    expect(screen.getByRole("link", { name: "https://github.com/epam/Indigo/tree/indigo-1.49.0/third_party/inchi" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "https://github.com/epam/Indigo/blob/indigo-1.49.0/third_party/inchi/LICENCE" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "https://www.inchi-trust.org/downloads/" })).toBeTruthy();
    expect(note.querySelector("pre")!.textContent).toBe(MANIFEST.components[0]!.licenceText);
    expect(note.querySelector("pre b")).toBeNull(); // shown as text, never as HTML
  });

  it("lists every package with its licence", async () => {
    show(MANIFEST);
    expect(await screen.findByText("All 2 packages and their licences")).toBeTruthy();
    expect(screen.getByText("robust-predicates 3.0.3: Unlicense")).toBeTruthy();
    expect(screen.getByText(/ships 2 third-party packages/)).toBeTruthy();
  });

  it("makes a link only for an https address", async () => {
    show({ ...MANIFEST, components: [{ ...MANIFEST.components[0]!, source: "javascript:alert(1)", upstream: "http://x.example/" }] });
    await screen.findByTestId("bundled-component");
    expect(document.querySelectorAll("a[href^='javascript'], a[href^='http:']").length).toBe(0);
  });

  it("lists each typeface with its licence and its full licence text", async () => {
    show({ ...MANIFEST, vendored: [{ name: "Inter", version: "4.1", licence: "SIL Open Font License 1.1",
      source: "https://github.com/rsms/inter/releases/tag/v4.1", licenceSource: "https://github.com/rsms/inter/blob/v4.1/LICENSE.txt",
      note: "The interface's text typeface.", licenceText: "Copyright (c) 2016 The Inter Project Authors" }] });
    const list = await screen.findByTestId("vendored");
    expect(list.textContent).toContain("Inter 4.1");
    expect(list.textContent).toContain("SIL Open Font License 1.1");
    expect(screen.getByText("Copyright (c) 2016 The Inter Project Authors")).toBeTruthy();
    expect(screen.getByRole("link", { name: "https://github.com/rsms/inter/releases/tag/v4.1" })).toBeTruthy();
  });

  it("makes no link for a vendored source that is not an https address", async () => {
    show({ ...MANIFEST, vendored: [{ name: "X", version: "1", licence: "MIT", source: "javascript:alert(1)",
      licenceSource: "http://x.example/", note: "n", licenceText: "t" }] });
    await screen.findByTestId("vendored");
    expect(document.querySelectorAll("a[href^='javascript'], a[href^='http:']").length).toBe(0);
  });

  it("says when the list cannot be read", async () => {
    show({}, false);
    expect((await screen.findByRole("alert")).textContent).toBe("the list of third-party software could not be read (HTTP 404)");
  });

  it("is reached with the keyboard: the licence text opens from its summary", async () => {
    show(MANIFEST);
    const user = userEvent.setup();
    const summary = await screen.findByText("The full licence text of InChI 1.06");
    for (let i = 0; i < 10 && document.activeElement !== summary; i++) await user.tab();
    expect(document.activeElement).toBe(summary);
  });
});
