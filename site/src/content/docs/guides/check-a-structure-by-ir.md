---
title: Checking a structure by IR
description: Compare a predicted IR spectrum with the peaks you measured.
---

You have a measured IR spectrum and a candidate structure. This guide predicts the structure's spectrum and puts your peaks beside it.

## Run the calculation

1. Open a project and click **New job in this project**.
2. Enter the candidate structure: type a SMILES string, read a structure file (XYZ, MOL, SDF or PDB), or click **Draw it** to sketch it.
3. Keep the task **Optimisation then frequencies**. Frequencies mean something only at a minimum, so the job optimises first.
4. Choose a target and click **Submit**, then wait for the green **Finished** badge.
5. On the **Summary** tab, check that the stationary point reads **A minimum**.

## Compare with your spectrum

1. Click the **IR spectrum** tab.

   The tab shows the predicted spectrum, the line width (10 cm⁻¹ by default), the range (400 to 4000 cm⁻¹) and a table of modes with their intensities.

2. Type your measured peaks into **Measured peaks**, one per line, with an optional label:

   ```
   3756 asym. O-H stretch
   3657 sym. O-H stretch
   1595 H-O-H bend
   ```

   Or load your spectrum with **Measured spectrum file** (JCAMP-DX or a two-column text file).

3. Read the plot. Your peaks appear as dashed lines over the predicted spectrum, and a table pairs each with the nearest predicted mode. The pairing by nearest wavenumber is a reading aid, and it does not assign the bands.

   ![The IR spectrum tab with three measured peaks typed in and drawn as dashed lines over the predicted spectrum](../../../assets/screens/app-ir-spectrum.png)

## Scale the frequencies

Computed harmonic frequencies usually sit above measured fundamentals. The **Frequency scale factor** starts at 1, which shows unscaled values. You can type a published factor for your method. The workbench's own fitted factors come from its validation suite and will appear once that run is published.

## Save what you need

- **Download the frequencies (CSV)** and **Download the frequencies (JCAMP-DX)** save the predicted spectrum.
- Measured peaks are not yet saved with the result, so keep your own copy of the list.
