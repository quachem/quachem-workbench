---
title: Ranking isomers by energy
description: Submit several molecules as one job set and compare their energies in one table.
---

In this guide, you compare three C₂H₄O isomers. The same steps work for conformers, tautomers or any molecules computed with the same method.

## Submit the set

1. Open a project and click **New job in this project**.
2. Click **Add another molecule** twice, so the form shows three molecules.
3. Fill them in:

   | Name | SMILES |
   |---|---|
   | `acetaldehyde` | `CC=O` |
   | `vinyl alcohol` | `C=CO` |
   | `ethylene oxide` | `C1CO1` |

4. Type `C2H4O isomers` in **Job set name**.
5. Keep **Optimisation then frequencies**, so the table can include Gibbs energies.
6. Choose a target and click **Submit**.

## Read the table

The job set's page opens with one row per molecule. As each job finishes, its row fills in with the formula, the energy E, the Gibbs energy G, and ΔE and ΔG.

- ΔE and ΔG are relative to the lowest-energy structure in each column, whose row shows 0.00.
- Choose kJ/mol, kcal/mol or eV in **Units**.
- The heading names the method and basis set, because energies are comparable only when they come from the same method and basis set.
- All values are for the gas phase. Relative energies of tautomers can change in solution.

![The job set's table for three C2H4O isomers, with E, ΔE, G and ΔG in kJ/mol, filled with the demo's placeholder values](../../../assets/screens/app-isomer-table.png)

Click a molecule's name to open its job. **Download the table (CSV)** saves the table.

## From the command line

`qcw sets show <set id>` prints the same job set in the terminal. To submit a set in one command, write a TOML input file with one `[[molecule]]` block per molecule ([The command line and AI agents](/guides/command-line-and-agents/)).
