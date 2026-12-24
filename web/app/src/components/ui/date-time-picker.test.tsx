// The date and time picker, driven as a researcher would: by pointer and by keyboard alone.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { DateTimePicker, parseTime } from "./date-time-picker";

function show(initial: string, onChange = vi.fn()) {
  function Host() {
    const [value, setValue] = useState(initial);
    return <label>Start at <DateTimePicker value={value} onChange={(v) => { setValue(v); onChange(v); }} placeholder="As soon as possible" /></label>;
  }
  render(<Host />);
  return onChange;
}

describe("the time field of the picker", () => {
  it("reads 24-hour times with or without the colon and refuses others", () => {
    expect(["21:30", "2130", "9:05", "24:00", "12:60", "noon"].map(parseTime)).toEqual(["21:30", "21:30", "09:05", null, null, null]);
  });
});

describe("the date and time picker", () => {
  it("shows the chosen time on its field, or the placeholder when none is set", () => {
    show("");
    expect(screen.getByRole("button", { name: "Start at" }).textContent).toBe("As soon as possible");
  });

  it("sets the day picked in the calendar and the time typed", async () => {
    const onChange = show("2026-12-05T21:30");
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Start at" }));
    const dialog = screen.getByRole("dialog", { name: "Choose a date and time" });
    await user.click(within(dialog).getByRole("button", { name: /^Monday, 7 December 2026$|^Monday, December 7, 2026$/ }));
    const time = within(dialog).getByLabelText("Time");
    await user.clear(time);
    await user.type(time, "0815");
    await user.click(within(dialog).getByRole("button", { name: "Set" }));
    expect(onChange).toHaveBeenCalledWith("2026-12-07T08:15");
    expect(screen.queryByRole("dialog", { name: "Choose a date and time" })).toBeNull();
  });

  it("is operated with the keyboard alone: arrows move by a day or a week, Page Down by a month", async () => {
    const onChange = show("2026-12-05T21:30");
    const user = userEvent.setup();
    screen.getByRole("button", { name: "Start at" }).focus();
    await user.keyboard("{Enter}");
    expect(document.activeElement?.getAttribute("data-day")).toBe("2026-12-05");
    await user.keyboard("{ArrowRight}{ArrowDown}{PageDown}");
    expect(document.activeElement?.getAttribute("data-day")).toBe("2027-01-13");
    await user.keyboard("{Enter}");
    await user.click(screen.getByRole("button", { name: "Set" }));
    expect(onChange).toHaveBeenCalledWith("2027-01-13T21:30");
  });

  it("clears a set time", async () => {
    const onChange = show("2026-12-05T21:30");
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Start at" }));
    await user.click(screen.getByRole("button", { name: "Clear" }));
    expect(onChange).toHaveBeenCalledWith("");
  });

  it("with noneLabel, shows a choice of two options, reveals the calendar for a set time and returns to the empty value from the first", async () => {
    function Host() {
      const [value, setValue] = useState("");
      return <label>Start at <DateTimePicker value={value} onChange={setValue} placeholder="As soon as possible" noneLabel="As soon as possible" /></label>;
    }
    render(<Host />);
    const user = userEvent.setup();
    const field = screen.getByRole("button", { name: "Start at" });
    await user.click(field);
    expect(screen.getByRole("radio", { name: "As soon as possible" }).getAttribute("aria-checked")).toBe("true");
    expect(screen.queryByRole("grid")).toBeNull();
    await user.click(screen.getByRole("radio", { name: "At a set time" }));
    expect(screen.getByRole("grid")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Set" }));
    expect(field.textContent).not.toBe("As soon as possible");
    await user.click(field);
    expect(screen.getByRole("radio", { name: "At a set time" }).getAttribute("aria-checked")).toBe("true");
    await user.click(screen.getByRole("radio", { name: "As soon as possible" }));
    expect(field.textContent).toBe("As soon as possible");
    expect(screen.queryByRole("dialog", { name: "Choose a date and time" })).toBeNull();
  });

  it("refuses a time it cannot read, and says how to type one", async () => {
    show("2026-12-05T21:30");
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Start at" }));
    const time = screen.getByLabelText("Time");
    await user.clear(time);
    await user.type(time, "25:00");
    expect((screen.getByRole("button", { name: "Set" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByRole("alert").textContent).toBe("Type the time as HH:MM, for example 21:30.");
  });
});
