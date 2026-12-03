# New job form layout

The developer found the New job form cramped and hard to read. The right column carries the calculation, its caveats and its sources, while the left column carries only the molecule. The UV-Vis add-on is a small checkbox that is easy to miss. This design changes the layout and the presentation only; the job input the form sends stays the same.

## Layout

- On a wide screen (at least 1100 px of content width) the form has a main column of numbered sections and a narrower summary column on the right. The summary column stays in view as the page scrolls (`position: sticky`). On a narrower screen the summary follows the sections, above the Submit button.
- The main column has four sections in reading order, each a panel with a numbered heading: **1 Molecules**, **2 Calculation**, **3 Spectra** and **4 Where and when**.
- Text in the sections keeps the 80-character paragraph width already in force. Inputs that hold short values (charge, priority, number of states, wavelength) keep their short widths.

## 1 Molecules

The section keeps the project choice, the entry mode, the molecule rows, Add another molecule and the job set name, with their current behaviour.

## 2 Calculation

- The four tasks are cards in a two-by-two grid on a wide screen, and one per row on a narrow one, with the task name and its one-sentence description.
- The method choice follows, with the method's note under it.
- The orange run-on sentence of provisional defaults and the separate Sources list are replaced by one **provisional defaults** panel (below).

## 3 Spectra

- The IR spectrum is part of the frequency tasks, and the section says so in one line ("Frequency tasks include the IR spectrum.") when such a task is chosen.
- **UV-Vis** is a card at the same size and weight as a task card: the title "UV-Vis spectrum", a one-sentence description ("Excited states and the predicted UV-Vis spectrum, computed after the structure is ready."), and a switch on the card. The whole card toggles the switch.
- With the switch on, the UV-Vis settings show under the card in a two-column grid on a wide screen: method and basis set, number of states and wavelength limit, spin and approximation. The solvent choice takes the full width. The list of methods the step does not offer stays a collapsed disclosure.

## 4 Where and when

Target (with Add a target) and Device sit side by side on a wide screen. Start, Priority and Run after another job go in a collapsed disclosure "Scheduling", open when any of them has a value.

## Summary column

- The heading "This job", then one line per part in plain words: the molecules ("3 molecules, as a job set" or the one name), the task and method ("Optimisation then frequencies, r2SCAN-3c"), the UV-Vis step when on ("then UV-Vis: CAM-B3LYP, 10 singlet states, in diethylamine"), and the target and device.
- The count of settings left at provisional defaults, as a link to the provisional defaults panels.
- The form's problems, when a submit was tried.
- The Submit button.

## Provisional defaults panel

- One per section that has defaults (Calculation, and UV-Vis when on): a single line "N settings use provisional defaults until a chemist has reviewed them." with a disclosure "Show them".
- Open, it is a table with the columns Setting and Source. Each setting has a readable name (the UV-Vis ones start with "UV-Vis", for example "UV-Vis approximation").
- The tone is quiet (muted text with the warning colour only on a small marker), so the panel reads as information, not as an error.

## The job page's list

The job page lists provisional defaults with raw keys such as "uv vis.approximation". It gets the same readable names, from the same naming function the form uses.

## Testing

- The summary lines and the readable setting names are pure functions with unit tests and literal expected values.
- The existing form tests keep passing; tests that find elements by text change only where the wording changes.
- Layout is checked by eye in both themes and at a narrow width, with screenshots from `npm run screens`.
