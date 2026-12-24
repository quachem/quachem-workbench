// Driving a Radix Select (components/ui/select.tsx) in tests: its options exist only while the
// list is open, so each helper opens it by its trigger, as a researcher would.
import { screen, within } from "@testing-library/react";
import type { UserEvent } from "@testing-library/user-event";

/** The names of a Select's options, read with the list open; the list is closed again afterwards. */
export async function optionNames(user: UserEvent, trigger: HTMLElement): Promise<string[]> {
  await user.click(trigger);
  const names = within(await screen.findByRole("listbox")).getAllByRole("option").map((o) => o.textContent ?? "");
  await user.keyboard("{Escape}");
  return names;
}

/** Opens a Select and chooses the option with this name. */
export async function choose(user: UserEvent, trigger: HTMLElement, name: string | RegExp): Promise<void> {
  await user.click(trigger);
  await user.click(await screen.findByRole("option", { name }));
}
