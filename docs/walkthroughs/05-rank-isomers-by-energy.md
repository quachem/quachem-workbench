# 5. Job 2: rank isomers by energy

## What the researcher wants to get done

The spec's second job (section 2): "A chemist enters several isomers, tautomers or conformers, optimises each, and gets a table of relative energies (electronic, and Gibbs free energy when frequencies are computed) in kJ/mol."

In lab terms: isomers have the same atoms connected differently, tautomers are isomers that interconvert by moving a hydrogen (keto and enol forms, for example), and conformers are the same molecule twisted into different shapes. The lower a structure's energy, the more of it you expect at equilibrium. The electronic energy E compares the structures at 0 K without vibration; the Gibbs energy G adds vibration, rotation and entropy at room temperature, which is what decides an equilibrium in practice. A difference of about 6 kJ/mol corresponds to roughly a ten-to-one population ratio at room temperature.

This walkthrough uses three C2H4O isomers: acetaldehyde, its enol tautomer vinyl alcohol, and the ring isomer ethylene oxide. It runs on the stub target, so the numbers are stand-in values that only show how the table works. A real run on the local target takes a few minutes for each molecule.

## Steps

Start the service with `--demo` and sign in, as in walkthrough 1, and open a project.

1. Click "New job in this project", then click "Add another molecule" twice.

   The form now shows Molecule 1, Molecule 2 and Molecule 3, each with its own Name, SMILES, file, Draw it, PubChem lookup and Charge controls, and a "Remove molecule" button. Below them a new field appears, "Job set name", with the note "The molecules become one job set, so that their energies can be compared."

2. Fill in the three molecules:

   - Molecule 1: Name `acetaldehyde`, SMILES `CC=O`
   - Molecule 2: Name `vinyl alcohol`, SMILES `C=CO`
   - Molecule 3: Name `ethylene oxide`, SMILES `C1CO1`

   Type `C2H4O isomers` in "Job set name". Leave the task as "Optimisation then frequencies" so the table can include Gibbs energies, and leave the target as stub.

3. Click Submit.

   The app opens the job set's page, "C2H4O isomers". It shows a Units list (kJ/mol, kcal/mol, eV), a "Download the table (CSV)" button, the line "All results are gas-phase values. Relative energies of tautomers can change between the gas phase and solution.", and a table with one row per molecule, each marked "no result yet". A Jobs list at the bottom shows each job as Submitted.

4. Wait about ten seconds.

   The yellow banner "Stand-in data: no calculation was run..." appears, and the table fills in: formula, E in hartree, ΔE, G in hartree and ΔG for each molecule. ΔE and ΔG are measured from the lowest structure in each column, which shows "0.00 kJ/mol". With the stand-in values, acetaldehyde is lowest in E, vinyl alcohol is lowest in G (+14.35 kJ/mol for acetaldehyde), and ethylene oxide is highest in both. The heading above the table names the method, "r2scan-3c/def2-mtzvpp", because energies are comparable only within one method and basis set.

   ![The job set's relative-energy table, with the stand-in banner](images/05-isomer-table.png)

5. Click a molecule's name in the table.

   The job's page opens. Its details include "Job set: open the set", which leads back to the table.

The same set can be read on the command line with `qcw sets show <set id>` (walkthrough 12).

## Where the app differs from the plan

1. **The table keeps the entry order and does not rank.** Ethylene oxide, the highest structure, stays in the last row only because it was entered last; with more isomers the lowest one can be anywhere. (Spec section 2, job 2: "Rank isomers by energy".) Suggestion: sort by ΔG when every row has one, otherwise by ΔE, and let the researcher click a column to sort. Fixed in 14f3e74 and 1896a95: the set page ranks the molecules by G (or by E when a G is missing), names the most stable one in a sentence and shows the relative energies as bars.
2. **The relative-energy table exists only in the interface.** `qcw sets show` lists the jobs and their states, and its `--json` holds each job record, but neither prints E, G or the relative energies. (Spec section 4, "Use by local agents": every operation in the interface has a command.) Suggestion: add the comparison to `qcw sets show`, with the same columns and gas-phase label. Fixed in 14f3e74: `qcw sets show` prints the same ranking, sentence and table as the set page.
3. **Method names are written in two ways.** The form says "r2SCAN-3c", while the set table, the job pages and the job list say "r2scan-3c/def2-mtzvpp". Suggestion: use the form's spelling everywhere a person reads it. Fixed in d37ec93: every list and page a person reads writes the method as the form does ("r2SCAN-3c"); files keep the input's spelling.
4. **Every molecule block repeats the full set of controls.** Each added molecule brings its own PubChem notice, file reader and sketcher button, so three isomers fill a long page, and there is no way to paste a list of SMILES strings or names. Suggestion: offer a compact list mode (one row per molecule: name and SMILES) for job sets, with the notice shown once. Fixed in 8892eab: a list mode takes one molecule per line as a name and a SMILES string, with the PubChem notice shown once.
5. **The link back to the set is labelled "open the set".** On a job page the set appears as "Job set: open the set" without its name. Suggestion: show the set's name as the link, for example "Job set: C2H4O isomers". Fixed in 2a98eb1: the job page names the set as the link ("Part of job set: C2H4O isomers").
