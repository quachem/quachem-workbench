# 2. Molecule input

## What the researcher wants to get done

A researcher wants to get a molecule into a job without learning an engine's input syntax. The spec (section 4, "Molecule input and editing") offers four ways: a SMILES string, a structure file, a name looked up in PubChem, and a 2D sketch drawn in Ketcher. In each case RDKit on the researcher's own computer builds a 3D structure, and only the PubChem lookup sends anything off the machine, with a visible notice and a setting to turn it off.

A SMILES string is a one-line text spelling of a molecule's bonds, for example `CC=O` for acetaldehyde. It carries no 3D shape, so the app generates one; the calculation's optimisation then refines it.

## Steps

Start the service with `--demo` and sign in, as in walkthrough 1. Create a project if you have none: click Projects, type `Walkthrough demo` in Name, and click "Create the project". The project page opens.

1. On the project page, click "New job in this project".

   The New job form opens with the project preselected. The left column, "Molecule 1", has a Name field, a choice between "SMILES" and "XYZ coordinates (ångström)", the SMILES field (with `CC=O` as a grey example), "Read a structure file (XYZ, MOL, SDF or PDB)" with a Choose File button and a "Draw it" button, the line "Structure files and sketches are read on this computer with RDKit; nothing is sent elsewhere", the "Look up a name" field with its "Look up in PubChem" button and notice, and an optional Charge field with the note that version 1 runs closed-shell molecules only.

2. Type `CC=O` in the SMILES field.

   Nothing else on the form changes. The SMILES string is checked only when you submit.

3. Click Choose File and pick an XYZ file of methanol (the recording used a six-atom `methanol.xyz`).

   The form switches to "XYZ coordinates (ångström)" and shows the file's coordinates in an "XYZ structure" box. The Name field fills with "methanol", the file name appears beside Choose File, and a short line under the PubChem notice reads "CH4O." The `CC=O` you typed is gone.

4. Type `acetaldehyde` in "Look up a name" and click "Look up in PubChem".

   After a second or two the form switches back to SMILES, the SMILES field reads `CC=O`, and a line appears under the notice: "Acetaldehyde (C2H4O). Structure from PubChem (National Library of Medicine), compound 177", with a link to the PubChem page. The Name field still reads "methanol", and "methanol.xyz" is still shown beside Choose File.

   ![The New job form after a PubChem lookup, with the notice and the attribution line](images/02-pubchem-lookup.png)

5. Click "Draw it".

   A dialog, "Draw the molecule", opens with "Loading the sketcher..." and, after a few seconds, the Ketcher drawing area with its toolbars. The line under the title says the drawing stays on this computer and that the workbench adds hydrogens and builds a 3D structure with RDKit.

6. Click the single-bond tool in Ketcher's left toolbar, click in the middle of the canvas, click again just up and to the right of the new bond's end, then click O in the right-hand element list and click the last carbon.

   The canvas shows ethanol drawn as H3C–CH2–OH. About ten seconds after the dialog opened, a yellow message appears under the canvas: "The sketcher did not load. Reload the page, or read a structure file or look a name up instead." The sketcher works normally despite it.

   ![The sketcher with ethanol drawn, and the load warning shown although the sketcher has loaded](images/02-sketcher.png)

7. Click "Use this structure".

   The dialog closes. The form switches to XYZ and shows nine atoms, and the line under the notice reads "C2H6O. The structure had no 3D coordinates, so RDKit generated them and cleaned them up with a force field; the calculation refines the geometry." The Name field still reads "methanol".

8. Click "Draw it" again.

   The dialog opens with an empty canvas, so the ethanol you drew cannot be adjusted. Press Escape to close it.

9. Open the New job form again from the project page, type `typo` in Name and `C1CC` in SMILES, and click Submit.

   `C1CC` opens a ring and never closes it, so it is not a valid SMILES string. No job is created. A red line appears at the bottom of the form next to Submit: "submitted input: molecule 'typo': RDKit could not parse the SMILES string 'C1CC'".

10. Click Settings, untick "Look molecule names up in PubChem", and click "Save the settings".

    The text under the box changes to "Off: no molecule name is sent to PubChem, and the lookup on the new-job form is unavailable." Back on the New job form, the notice under "Look up a name" now reads "Name lookup is turned off, so no name is sent to PubChem. Turn name lookup on in Settings." Walkthrough 11 shows this screen.

## Where the app differs from the plan

1. **The Name field keeps an old name after a lookup or a sketch.** After reading `methanol.xyz`, looking up acetaldehyde and then drawing ethanol, the Name field still read "methanol", so a job would be filed under the wrong molecule. (Spec section 4, "Molecule input and editing"; section 2, job 1, where the researcher draws or imports a candidate product.) Suggestion: replace the name whenever a new structure arrives and the researcher has not typed the name themselves, or ask. Fixed on 2026-11-25.
2. **The sketcher reports that it did not load when it did.** The dialog's ten-second timer is not cleared when Ketcher answers, so the yellow "did not load" warning appears beside a working sketcher every time. (Plan 4b, the sketcher dialog.) Suggestion: cancel the warning once the sketcher reports ready. Fixed on 2026-11-25.
3. **Choosing a file silently replaces what was typed.** The SMILES string disappeared when the file was read, with no notice, and the file name stayed beside Choose File after the lookup replaced the structure. Suggestion: say which source the current structure came from and clear the other sources' traces. Fixed in 8892eab: the form says which source the structure came from and clears the other sources' traces.
4. **The sketcher cannot reopen the current structure.** "Draw it" always starts empty, so a researcher cannot fix a drawn, looked-up or imported structure in 2D. (Spec section 4: a researcher gets a molecule in by a 2D sketch.) Suggestion: load the current structure into Ketcher when the dialog opens. Fixed in 4fd6443: "Draw it" opens Ketcher with the current structure.
5. **The form shows no picture of the molecule before submission.** A SMILES string gets no feedback at all, and the other sources show only a formula line, so a typing mistake that is still valid SMILES goes unnoticed until the result. The form also has no way to open the structure in the 3D editor. (Spec section 4: RDKit generates a 3D structure, and "the researcher opens [the 3D editor] when 3D work is useful".) Suggestion: show a small structure preview and the formula as soon as RDKit has prepared it, with a button that opens the 3D editor. Fixed in f2310d3 and 4abfc89: a SMILES string gets its formula and a 2D picture as it is typed, and "Open in the 3D editor" opens the structure in the editor.
6. **A SMILES error appears far from the field and in program wording.** The message appears at the bottom next to Submit, starts with "submitted input:", and does not say what is wrong with the string. (Spec section 2: experimentalists who will not learn an engine's input syntax.) Suggestion: show the message under the SMILES field and add RDKit's reason, such as an unclosed ring. Fixed in f2310d3 and a97ac93: the SMILES field explains the mistake in plain words with what to type instead, the form does not send a string the field has explained, and a refusal from the service appears under the molecule's structure.
