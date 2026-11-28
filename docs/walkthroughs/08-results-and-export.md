# 8. Results and export

## What the researcher wants to get done

A researcher wants to read a finished result, trust its markings, and take the work away: a methods paragraph for a paper and an archive of the whole project for the group. The spec asks that an optimisation ending with imaginary frequencies is marked "not a minimum" and never shown as a normal optimised structure (section 4, "Error handling"), that every result is labelled as a gas-phase value (section 5), and that the project export holds inputs, results, provenance and the generated methods paragraph (section 4, "Sharing").

An imaginary frequency is a vibration with a negative force constant: along that motion the energy goes down instead of up, so the structure is at a hilltop or a saddle point rather than in a valley. Such a structure is not a stable molecule, and its thermochemistry would be meaningless.

This walkthrough uses two real CPU calculations with r2SCAN-3c: the water result from walkthrough 4, and planar ammonia, which was built flat on purpose. Ammonia's stable shape is a pyramid, and the flat form is the top of the barrier the molecule crosses when it turns inside out. An optimisation that starts exactly flat stays flat by symmetry, so it ends at that saddle point.

## Steps

Start the service and sign in as in walkthrough 1. Docker Desktop must be running.

1. Open the finished water job.

   The header shows "water", a green "Finished" badge, the calculation, target, submission, history and job folder, and the orange provisional-defaults line. Below it are the tabs Summary, Structure, IR spectrum, Export and Provenance.

   ![The water result's Summary tab](images/08-result-summary.png)

2. Read the Summary tab.

   The first line is "All results are gas-phase values." The tab shows the electronic energy, "Stationary point: A minimum: no imaginary frequencies, residual gradient below the thresholds", the dipole moment, HOMO, LUMO, the conditions with the point group, the zero-point energy ("a correction to E"), the enthalpy and Gibbs energy ("absolute, includes E"), the device, and the provisional-defaults line again.

3. Open New job, type `planar ammonia` in Name, choose "XYZ coordinates (ångström)", and paste:

   ```
   4
   planar ammonia
   N 0.0000 0.0000 0.0000
   H 1.0100 0.0000 0.0000
   H -0.5050 0.8747 0.0000
   H -0.5050 -0.8747 0.0000
   ```

   Choose `local` in Target and `CPU` in Device, keep "Optimisation then frequencies", and click Submit.

   The job runs for about four minutes and then shows a green "Finished" badge.

4. Read its Summary tab.

   Under "All results are gas-phase values." a red box reads "NOT A MINIMUM: imaginary frequencies present", followed by: "This structure is not a minimum on the potential-energy surface: it has imaginary frequencies or a residual gradient above the optimiser's thresholds. Its frequencies may be unreliable, it has no thermochemistry, and it should not be reported as an optimised structure. Re-optimise it, for example from a slightly displaced geometry, and repeat the frequency calculation." The energy, dipole moment (0.0000 D, as a flat ammonia has no dipole), HOMO and LUMO follow, and there is no thermochemistry.

   ![The NOT A MINIMUM marking on the planar ammonia result (dark theme)](images/08-not-a-minimum.png)

5. Click the IR spectrum tab.

   The first mode in the Modes table reads "844.91i", with an empty Scaled column; the "i" marks an imaginary frequency. This is the umbrella motion that would fold the flat molecule into its pyramid.

6. Click Jobs.

   The planar ammonia row shows "Finished", in the same green as water, with no marking.

7. Open the water job's Export tab.

   It shows the methods paragraph, "Copy the methods paragraph", the numbered references, three downloads (structure XYZ, summary text, full result JSON) and a preview of the summary text (walkthrough 6 describes them).

8. Click Projects, open the project, and click "Export the project (ZIP)".

   The browser downloads `walkthrough-demo.zip` at once. The project page explains: "The archive holds the project folder as it is (inputs, results, provenance and raw engine output) with the methods paragraph of every result, for sharing with a group."

9. Open the archive.

   It holds one folder, `walkthrough-demo`, with:

   - `README.txt`, which lists the contents, says all results are gas-phase values and that a result is never changed after it is written, and explains how to add the unpacked folder with "Add an existing project folder" or `qcw project register`;
   - `METHODS.md`, with a section per completed result ("## water (job ...)") holding its methods paragraph and references; stub results carry the stand-in sentence instead;
   - `project.json` and `sets/<set id>.json` for each job set;
   - `jobs/<job id>/job.json` (the molecule and resolved settings) and `events.jsonl` (the job's history) for every job, including cancelled ones;
   - `jobs/<job id>/bundle/bundle.json` (the input) and, for finished jobs, `bundle/output/result.json`; real jobs also have `engine.log` (the raw PySCF output, 39 kB for water) and `container.log`.

## Where the app differs from the plan

1. **"NOT A MINIMUM" appears only inside the result.** The job's header badge and the Jobs list show a plain green "Finished" for planar ammonia, and the project's job list and a set's table use the same state badge. A researcher scanning the list sees it as a normal optimised structure. (Spec section 4, "Error handling": "It is never shown as a normal optimised structure"; section 7 invariant.) Suggestion: show "Finished, not a minimum" in an amber badge wherever the job's state appears, and in the set table's Note column. Fixed on 2026-11-25.
2. **The explanation does not say which problem this result has.** The red box names both possible causes, imaginary frequencies or a residual gradient, although this result had one imaginary mode at 844.91i cm⁻¹. Suggestion: state the actual cause, for example "1 imaginary frequency (845i cm⁻¹)", and link to the mode in the IR tab. Partly addressed on 2026-11-25: the badge and the Jobs list now read "NOT A MINIMUM: imaginary frequencies present" when the result has imaginary modes; the red box in the result still lists both possible causes and gives no frequency. Fixed in 729ed31: the red box names the actual cause, for example "NOT A MINIMUM: 1 imaginary frequency (412i cm⁻¹)", and links to the mode in the IR tab.
3. **The provisional-defaults line appears twice on a finished job.** It is printed under the job's details and again at the end of the Summary tab. Suggestion: keep the copy in the job details and link to the Provenance tab. Fixed in 40db690: the provisional line appears once, under the job's details, with a link to the Provenance tab.
4. **The result's structure cannot be opened in the 3D editor.** The Structure tab shows the light drawing that Plan 4a built as a slot for the editor. (Spec section 4: "A full 3D editor is part of version 1"; Plan 4a, `StructureSlot`, "Plan 5's viewer replaces its body"; Plan 5b embeds it for Plan 4b.) Suggestion: show the result in the editor's viewer and offer "Edit as a new structure", which also gives the flat-ammonia advice "re-optimise from a slightly displaced geometry" a path. Fixed in 4abfc89: the Structure tab offers "Edit as a new structure", which opens the result in the 3D editor and hands the edited structure to New job.
