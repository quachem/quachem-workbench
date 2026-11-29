# 4. Job 1: check a structure by IR

## What the researcher wants to get done

The spec's first job (section 2): "A synthetic chemist draws or imports a candidate product, optimises it, computes vibrational frequencies, and compares the scaled predicted IR spectrum with the peaks they measured."

In lab terms: the chemist has made something and has an IR spectrum of it. The calculation predicts where the candidate structure should absorb. If the predicted bands line up with the measured ones, the candidate is plausible; if a strong predicted band has no measured partner, or the reverse, the structure may be wrong. Calculated harmonic frequencies come out a few per cent too high, because real vibrations are not perfect springs, so chemists multiply them by a scale factor (typically between about 0.95 and 0.99, depending on the method) before comparing.

This walkthrough uses water, because its gas-phase fundamentals are well known: 3756 cm⁻¹ (asymmetric O–H stretch), 3657 cm⁻¹ (symmetric O–H stretch) and 1595 cm⁻¹ (H–O–H bend), from T. Shimanouchi, *Tables of Molecular Vibrational Frequencies Consolidated Volume I*, NSRDS-NBS 39 (1972), the source the spec names for validation tier C. The calculation is real: r2SCAN-3c on the CPU, run in the engine container.

## Steps

Start the service and sign in as in walkthrough 1. Docker Desktop must be running, and the engine image must be built.

1. Open a project, click "New job in this project", type `water` in Name and `O` in SMILES.

   The form shows the default task, "Optimisation then frequencies", and the default method, r2SCAN-3c (provisional). This task optimises the structure and then computes its frequencies in one job.

2. Under "Where and when", choose `local` in Target and `CPU` in Device, and click Submit.

   The job page opens with a "Queued" badge, and the job moves through Submitted and Running. The page shows the running state and the history. At the recording on 2026-11-25 it showed no progress; since a fix on 2026-11-26 a Progress box under the state shows the stage, the optimisation step, the energy and the gradients, and the Summary tab lists the steps afterwards (walkthrough 3, step 3, describes the box, and ![A running job's Progress box](images/13-remote-progress.png) shows one). In the recording the job ran for 3 minutes 22 seconds and then showed a green "Finished" badge and five tabs: Summary, Structure, IR spectrum, Export and Provenance.

3. Read the Summary tab.

   It shows "All results are gas-phase values.", the electronic energy (-76.4189210434 hartree), "Stationary point: A minimum: no imaginary frequencies, residual gradient below the thresholds", the dipole moment, HOMO and LUMO, the conditions (298.15 K, 101325 Pa, point group C2v, symmetry number 2) and the thermochemistry. The "A minimum" line matters here: frequencies are only meaningful at a minimum.

4. Click the IR spectrum tab.

   The tab shows "Frequency scale factor" set to 1, with the text "Unscaled harmonic frequencies. The workbench's own fitted factor for each method comes from its validation (tier C), which has not run yet; you can type a published factor for this method", the line width (10 cm⁻¹), the range (400 to 4000 cm⁻¹), a "Measured peaks" box, a "Measured spectrum file" control for JCAMP-DX or two-column files, the plot, and the Modes table. The three modes are 1652.36, 3818.53 and 3936.75 cm⁻¹, with intensities 76.3, 4.0 and 52.9 km/mol.

5. Type the three measured peaks into "Measured peaks", one per line:

   ```
   3756 s asym. O-H stretch
   3657 m sym. O-H stretch
   1595 s H-O-H bend
   ```

   The plot draws each peak as a dashed vertical line next to the solid predicted spectrum, on a wavenumber axis that runs from high to low, as IR spectra usually do. A new table appears, "Measured peaks and the nearest predicted mode", with the note "A pairing by nearest wavenumber is a reading aid, not an assignment." It pairs 3756 with mode 2 (+62.5 cm⁻¹), 3657 with mode 2 as well (+161.5 cm⁻¹), and 1595 with mode 1 (+57.4 cm⁻¹). The predicted bands are higher than the measured ones, as unscaled harmonic frequencies usually are.

   ![The predicted IR spectrum of water with the measured peaks as dashed lines](images/04-ir-spectrum.png)

6. Reload the page and open the IR spectrum tab again.

   The Measured peaks box is empty; the peaks you typed were not kept.

The tab also offers "Download the frequencies (CSV)" and "Download the frequencies (JCAMP-DX)".

## Where the app differs from the plan

1. **No scale factor is offered.** The factor defaults to 1, and the app shows no published factors, so the researcher must find one for r2SCAN-3c elsewhere and type it. (Spec section 4, chemistry defaults table: "The workbench's own fitted factor for each method, with published factors shown beside it.") Suggestion: until validation tier C runs, show one or two published factors for each method with their citations, and let the researcher pick one. Fixed in 4babe08: the IR tab starts with a published factor for the method (r2SCAN-3c 0.9688, Tikhonov et al. 2024) and offers each factor with its source. The workbench's own fitted factor takes its place once the validation suite writes the fitted factors into the app, which it has not done yet: the first workstation run fitted them, and `report --scale-factors` refused that run because one tier A0 job failed (docs/evidence/2026-11-28-validation-workstation).
2. **Measured peaks are lost on reload.** Peaks typed or loaded for a result are not saved with the project, so the comparison has to be re-entered every visit. (Spec section 2, job 1: compare the predicted spectrum with the measured peaks.) Suggestion: save measured peaks beside the result, as researcher data, and include them in the export. Fixed in 62f8a90: the measured peaks, the measured spectrum, the scale factor and the line width are saved with the job and come back after a reload.
3. **Two measured peaks pair with the same mode.** The nearest-wavenumber pairing gave both O–H stretches to mode 2 and none to mode 3, which looks like a wrong assignment even with the disclaimer. Suggestion: pair one-to-one (each mode used once), or mark repeated pairings. Fixed in 62f8a90: peaks pair with modes one to one, closest first, within 60 cm⁻¹.
4. **The intensity letter becomes part of the label.** The box's example, "1715 s C=O", suggests an intensity code, but the table shows the label as "s asym. O-H stretch". Suggestion: read s, m and w as intensities and show them in their own column, or change the example. Fixed in 62f8a90: vs, s, m, w, vw and br are read as intensities into their own column.
5. **The dashed lines carry no labels.** With several measured peaks close together, the plot does not say which dashed line is which. Suggestion: label each dashed line with its wavenumber or its label on hover and in the text alternative. Fixed in 66d982d: each dashed line carries its label on the chart, and the crosshair names the nearest measured peak.
6. **A running job shows no progress.** For more than three minutes the page showed only "Running". (Spec section 2: experimentalists run occasional calculations.) Suggestion: show elapsed time and the current step, such as "optimisation step 4" or "frequencies". Fixed on 2026-11-26: the job page shows the stage, the step and the optimiser's values, and the Jobs list shows them in a few words.
