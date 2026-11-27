---
title: Your first calculation
description: Optimise water and compute its frequencies, then read the result.
---

This guide optimises a water molecule and computes its vibrational frequencies. It assumes the workbench is open in your browser ([Getting started](/guides/getting-started/)).

## Make a project

1. Click **Projects** in the left-hand list.
2. Type a name, such as `First steps`, and click **Create the project**.

The project page opens. Every job in the project is saved as files in the project's folder.

## Submit the job

1. On the project page, click **New job in this project**.
2. Type `water` in **Name** and `O` in **SMILES**.

   A SMILES string spells out a molecule's bonds on one line. The workbench builds a 3D structure from it with RDKit on your computer. You can also read a structure file, look a name up in PubChem, or draw the molecule with **Draw it**.

3. Leave the task as **Optimisation then frequencies**.
4. Leave the method as **r2SCAN-3c (provisional)**.

   The form explains each method in plain language. Defaults marked provisional are waiting for review by a chemist collaborator, and the form names the source of each one.

5. Under **Where and when**, choose the `local` target. Choose **GPU** if you have one, or **CPU**.
6. Click **Submit**.

![The New job form with the molecule on the left and the calculation, method and target on the right](../../../assets/screens/app-new-job.png)

## Follow it

The job page opens with a **Queued** badge, which changes to **Running**. While the job runs, a **Progress** box shows the current stage, the optimisation step, the energy and the largest gradient against the optimiser's threshold. The terminal running `qcw start` prints the same steps.

On the project's recorded run, this job took 3 min 22 s on the CPU (walkthrough 6 in the repository's `docs/walkthroughs`).

## Read the result

When the job finishes, the badge turns green and five tabs appear.

- **Summary** gives the energy, whether the structure is a minimum, the dipole moment, HOMO and LUMO, and the thermochemistry. All values are for the gas phase.
- **Structure** shows the optimised geometry, which you can turn with the mouse or the arrow keys, and its coordinates.
- **IR spectrum** shows the predicted spectrum and its modes ([Checking a structure by IR](/guides/check-a-structure-by-ir/)).
- **Export** holds the methods paragraph and the downloads ([Writing up results](/guides/writing-up-results/)).
- **Provenance** lists the engine versions, the container image, the device and every resolved setting with its source.

![The Structure tab of a finished water job, with the ball-and-stick drawing and the coordinates table; the demo's stand-in banner is above the tabs](../../../assets/screens/app-structure.png)

If the summary shows a red **NOT A MINIMUM** box, the structure has imaginary frequencies or a residual gradient above the thresholds. Re-optimise it from a slightly displaced geometry before you use its frequencies or thermochemistry.
