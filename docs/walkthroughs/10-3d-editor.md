# 10. The 3D editor

## What the researcher wants to get done

A researcher wants to build or adjust a structure in 3D before calculating it: change a bond length or a dihedral angle to make a conformer, attach a common group, tidy the geometry, check its symmetry, and send the result to a job. The spec (section 4, "Molecule input and editing" and "Keyboard and commands in the 3D editor") asks for all of this with the mouse, with hotkeys or with typed commands, a docked command line that prompts for missing arguments, undo and redo, a command log, scenes with several molecules, symmetry tools, and complete keyboard-only use.

Some vocabulary: a bond angle is the angle at a middle atom between two bonds; a dihedral (torsion) angle is the twist between two bonds seen along the bond that joins them, and rotating it is how conformers are built. A point group names a molecule's symmetry; water's is C2v (a two-fold axis and two mirror planes). The point group matters for thermochemistry, because the symmetry number enters the entropy.

## How to open the editor

The editor is not part of the workbench window yet. It runs as the developer demonstration page in `web/editor`. The README's route is `npm run demo` in `web/editor`, which starts a service of its own on a temporary data folder and the development server, and opens a signed-in Chromium window on ethanol. To avoid a second service, this recording started only the development server against the already running service (`QCW_SERVICE_URL=http://127.0.0.1:<port> node ../node_modules/vite/bin/vite.js --port 5174 --strictPort` in `web/editor`) and signed in through it with a code from `uv run qcw open --print-url`. The page is the same either way.

## Steps

1. Open the editor page.

   The page is titled "Molecule editor demo". A row of plain browser buttons offers "Open XYZ, SDF or MOL" (a file chooser), Water, Ethanol, Empty, "Save XYZ", "Save log" and "Replay a log". Ethanol is open in a dark 3D view. Under the view a status line reads "9 atoms, charge 0, 26 electrons, 0 selected". At the bottom is the command line, labelled "Command:", with "Keys type commands" beside it, and a collapsed "Command log".

2. Click in the command line, type `help distance` and press Enter.

   The output area shows "distance: Measure the distance between two atoms, or set it by moving the smaller side.", its usage `distance <atom>, <atom>[, <length in Å>]`, the alias `dist`, and the example `distance 1, 2, 1.09`.

3. Type `show labels` and press Enter.

   Each atom gets a label with its element and number: C1, C2, O3 and H4 to H9.

4. Type `distance 2, 3` and press Enter, then `dihedral 4, 1, 2, 3` and Enter.

   The output reads "distance 2-3: 1.4304 Å" (the C–O bond) and "dihedral 4-1-2-3: 0.00°".

5. Type `rotate 1, 2, 60` and press Enter.

   The view turns the part of the molecule on one side of the C1–C2 bond by 60°. The output shows the command and no confirmation line.

6. Type `fragment methyl, 9` and press Enter.

   Atom 9 is the hydroxyl hydrogen, and a fragment placed on a hydrogen replaces it, so ethanol becomes ethyl methyl ether. The output reads "methyl attached", and the status line reads "12 atoms".

7. Type `clean`, Enter, then `validate`, Enter, then `pointgroup`, Enter.

   The output reads "MMFF94: converged" (a fast force-field tidy-up of the geometry), "no problems found" (RDKit's valence and charge checks), and "point group Cs (symmetry number 1, tolerance 0.01 bohr; atoms are within 0.0000 Å of exact symmetry)".

   ![Ethyl methyl ether built from ethanol with a fragment, cleaned and checked](images/10-editor-fragment.png)

8. Type `distance` alone and press Enter. Type `2` and Enter, then `3` and Enter, then press Escape.

   The command line prompts "distance: pick the first atom or type its index", then "pick the second atom", then "type a length in Å, or press Enter to measure". Escape prints "distance cancelled". Pressing Enter on the empty command line then starts `distance` again from its first prompt; press Escape once more.

9. With the command line empty, press Ctrl+Z, then Ctrl+Y.

   The output reads "undid: clean" and then "redid: clean".

10. Type `angle 2, 3, 9` and Enter, then `angle 2, 3, 9, 115` and Enter.

    The output reads "angle 2-3-9: 111.63°" and then "angle 2-3-9 set to 115.00°": the C–O–C angle of the ether opens to 115°.

11. Type `select elem H` and Enter, then `select none` and Enter.

    The output reads "8 atoms selected" and "0 atoms selected". The selection language follows the common molecular-graphics style (`elem O`, `index 1-5`, `within 3 of sele`, `not hydrogens`).

12. Type `scene new`, Enter, then `add C`, Enter, `add O, 1, 2`, Enter, `addh`, Enter, and `scene list`, Enter.

    `scene new` adds an empty second structure and makes it active. The next commands build formaldehyde: "added C as atom 1", "added O as atom 2" (bonded to atom 1 with a double bond), and "2 hydrogens added". `scene list` prints "1 ethanol: 12 atoms" and "* 2 m2: 4 atoms", each with its content hash; the star marks the active structure.

13. Type `scene switch, 1` and Enter, then `show scene` and Enter.

    The output reads "structure 1 is active", and the status line reads "structure 1 of 2". The view shows the ether with formaldehyde drawn faintly behind it.

    ![A scene with two structures: the active ether and a dimmed formaldehyde](images/10-editor-scene.png)

14. Give the 3D view the keyboard focus, then press `?`. (The view is in the Tab order; the recording moved the focus to it directly.)

    The view's accessible name reads "3D view. Arrow keys rotate, Shift with Up or Down zooms, ] and [ move between atoms, Space selects the atom, Enter picks it." The `?` key lists the hotkeys: `?` (`:keys`), `/` (`:focus-command-line`), Ctrl+A, Ctrl+Shift+A, Ctrl+Shift+Z, Ctrl+Y, Ctrl+Z, Delete (`delete sele`) and Escape (`:cancel`), with notes on the 3D view and the Draw tool and on rebinding with `bind ctrl+k, dihedral`. Escape closes the list. Pressing `?` while the command line has the focus does nothing.

15. In the 3D view, press `]` three times and then Space.

    A focus ring moves through the atoms in index order, and Space selects the focused atom: the status line reads "1 selected", and the log records `select sele or index 3`.

16. Press `/`, type `angle`, press Enter, and pick its atoms from the 3D view: press `[` and Enter, `]` and Enter, `]` and Enter.

    Each Enter in the view answers the current prompt with the focused atom, and the command line moves on to the next prompt. At the last prompt, "type an angle in degrees, or press Enter to measure", Enter in the view picks the focused atom again (`select index 4`) instead of measuring. Pressing `/` and then Enter in the command line measures the angle.

17. Type `tool draw` and press Enter, then give the 3D view the focus and press `n` and then `2`.

    The output reads "Draw tool: typing sets the element and 1, 2 or 3 the bond order; press / to type a command", and the label beside the command line changes to "Draw: keys set the element (C) and bond order (1)". After `n` and `2` it reads "Draw: keys set the element (N) and bond order (2)". Escape returns to "Keys type commands". (Adding atoms in the Draw tool is a mouse action; this recording did not draw with the mouse.)

18. Click Water, then type `pointgroup`, Enter, `distance 1, 2, 1.0`, Enter, `pointgroup`, Enter, `symmetrize`, Enter, `symmetrize C2v`, Enter, and `pointgroup`, Enter.

    Water starts as C2v. Stretching one O–H bond to 1.0 Å lowers it to Cs. `symmetrize` alone answers "no change", because the structure is already exactly Cs. `symmetrize C2v` answers "symmetrized to C2v at a tolerance of 0.08 bohr; atoms moved by at most 0.0195 Å", and both O–H distances then measure 0.9790 Å.

19. Open "Command log" at the bottom of the page.

    The log starts "# qcw editor log 1" and the starting structure's hash, lists each edit with how it was made (for example `symmetrize  # typed interface result sha256:...`), and ends with "# end" and the final hash. "Save log" downloads it, and "Replay a log" replays a saved one.

20. Click "Save XYZ".

    The browser downloads `edited.xyz`. To calculate this structure, you read that file on the New job form (walkthrough 2).

## Where the app differs from the plan

1. **The editor is not in the workbench window.** It runs only as a developer demonstration page with unstyled browser buttons, started from `web/editor` with npm, so a researcher has no way to reach it from the app. (Spec section 4: "A full 3D editor is part of version 1; the researcher opens it when 3D work is useful"; Plan 5b: "the public interface that Plan 4b embeds".) Suggestion: embed the editor in the New job form and in the result's Structure tab, as the plans intended. Fixed in 64ba426 and 4abfc89: the editor opens in the workbench window from New job and from a result's Structure tab.
2. **An edited structure cannot be sent to a job.** The route is Save XYZ, then Choose File on the New job form. The command log, which the spec stores with the structure's provenance, is lost on that route. (Spec section 4, "Command log": "A structure's log is stored with its provenance".) Suggestion: add "Use in a new job" in the editor that carries the structure and its log into the form. Fixed in 4abfc89: "Use this structure" carries the edited structure, its command log and its starting structure into the New job form, and the job keeps them in its provenance.
3. **The window has no tool palette and no fragment list.** Switching tools and attaching groups are typed commands (`tool draw`, `fragment methyl, 9`); there are no buttons for them. (Spec section 4: "Every editor operation can be done with the mouse, with hotkeys or with typed commands", and "attaching common groups from a fragment list".) Suggestion: add a small toolbar with Select, Draw and a fragment menu, each calling the same commands. Fixed in e44457e: a toolbar above the 3D view holds Select, Draw, a fragment menu and Keys.
4. **`?` does nothing in the command line.** With the command line empty and focused, `?` showed no hotkeys; it works only from the 3D view. (Spec section 4, "Hotkeys": "Pressing ? shows every hotkey"; Plan 5a: shortcuts act on the structure while the command line is empty.) Suggestion: treat `?` on an empty command line as the hotkey list. Fixed in e44457e: `?` on an empty command line shows the key list.
5. **Enter in the 3D view cannot accept a prompt's default.** At "press Enter to measure", Enter in the view picks the focused atom again, so a keyboard user must press `/` and then Enter. (Spec section 4, "Keyboard-only use".) Suggestion: when the prompt asks for a value, let Enter in the view accept the default, or move the focus to the command line after the last atom is picked. Fixed in e44457e: Enter in the 3D view accepts the waiting prompt's default when the prompt does not ask for an atom.
6. **`rotate` and `move` print no result.** Other edits confirm what they did ("methyl attached", "angle 2-3-9 set to 115.00°"); these two print nothing, so a typed angle has no visible check. Suggestion: print, for example, "rotated 8 atoms by 60° about 1-2". Fixed in e44457e: `rotate` and `move` say what they did, for example "rotated 3 atoms by 60.00° about the bond 1-2".
7. **The hotkey list shows program names.** Entries read `:keys`, `:focus-command-line`, `:cancel` and `delete sele`. Suggestion: show plain descriptions ("Show hotkeys", "Go to the command line"). Fixed in e44457e: the key list describes each hotkey in plain words.
8. **Scene names do not follow the structure.** After the ethanol became an ether, the scene still listed "ethanol", and the new structure was named "m2". Suggestion: offer a `scene name` command, or name structures by formula. Fixed in e44457e: `scene name` renames a structure, and an edit that changes the formula renames an automatically named structure by its new formula.
9. **`symmetrize` without a group says only "no change".** For water stretched to Cs, the plain command did nothing, which reads like a failure. Suggestion: say "already Cs; name a higher group, for example symmetrize C2v". Fixed in e44457e: plain `symmetrize` names a higher group to try, for example "already Cs; name a higher group to try, for example symmetrize C2v".
10. **Not performed: mouse drawing, dragging and rebinding.** This recording drove the editor by keyboard and typed commands, so drawing atoms with the mouse, dragging atoms or values, right-click deletion and `bind` were not tried. Suggestion: cover them in a short mouse-only pass.
