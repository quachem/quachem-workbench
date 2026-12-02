import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { AppearanceSettings } from "./AppearanceSettings";

describe("the appearance settings", () => {
  it("applies the dark theme at once and saves it for this browser", async () => {
    document.cookie = "qcw_appearance=light.teal; Path=/";
    render(<AppearanceSettings />);
    await userEvent.setup().click(screen.getByRole("radio", { name: "Dark" }));
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    expect(document.cookie).toContain("qcw_appearance=dark.teal");
  });

  it("applies an accent at once, from the keyboard", async () => {
    document.cookie = "qcw_appearance=light.teal; Path=/";
    render(<AppearanceSettings />);
    const user = userEvent.setup();
    screen.getByRole("radio", { name: "Teal" }).focus();
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("radio", { name: "Blue" })).toHaveProperty("checked", true);
    expect(document.documentElement.classList.contains("accent-blue")).toBe(true);
  });

  it("applies the colour-blind-safe colours at once and saves them for this browser", async () => {
    document.cookie = "qcw_appearance=light.teal; Path=/";
    render(<AppearanceSettings />);
    await userEvent.setup().click(screen.getByRole("radio", { name: /^Colour-blind safe/ }));
    expect(document.documentElement.classList.contains("cvd")).toBe(true);
    expect(document.cookie).toContain("qcw_appearance=light.teal.cvd");
  });
});
