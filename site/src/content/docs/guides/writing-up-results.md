---
title: Writing up results
description: Copy the methods paragraph, download a result, and export a whole project.
---

Each finished job carries a methods paragraph with its references, ready for a paper or a thesis.

## The methods paragraph

1. Open a finished job and click the **Export** tab.
2. Read the paragraph. It names the program versions, the method, basis set, density fitting, convergence and grid settings, the optimiser and its thresholds, whether frequencies are scaled, the thermochemistry conditions, and the device the job ran on.
3. Click **Copy the methods paragraph**, and copy the numbered references below it.

Check the paragraph against your own text before you submit it. A job from the demo's `stub` target carries a sentence saying no calculation was run, and no references.

## Files for one job

Under **Files** on the Export tab:

- **Download the structure (XYZ)** saves the final geometry.
- **Download the summary (text)** saves the energy, dipole, orbitals, thermochemistry, provisional defaults, methods paragraph and references.
- **Download the full result (JSON)** saves everything, including provenance.

The **Provenance** tab lists the engine versions, the container image and its digest, the device, the run time, and every setting with where it came from.

## Export a project

1. Click **Projects** and open the project.
2. Click **Export the project (ZIP)**.

The archive holds the project folder as it is: inputs, results, provenance and raw engine output, with a `METHODS.md` that collects the methods paragraph of every result. A colleague can add the unpacked folder with **Add an existing project folder** or `qcw project register`.
