import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Breadcrumbs } from "./Breadcrumbs";

describe("breadcrumbs", () => {
  it("links each level and marks the last as the current page", () => {
    render(<Breadcrumbs items={[{ label: "Thesis", to: "#/projects/prj-1" }, { label: "C2H4O isomers", to: "#/sets/set-1" }, { label: "vinyl alcohol" }]} />);
    const nav = screen.getByRole("navigation", { name: "Breadcrumbs" });
    expect(within(nav).getAllByRole("link").map((a) => a.textContent)).toEqual(["Thesis", "C2H4O isomers"]);
    expect(within(nav).getByText("vinyl alcohol").getAttribute("aria-current")).toBe("page");
  });
});
