# Task 18 notes: state labels and the QUESTDB frames

These notes are for the evidence README that Task 19 writes.

## The label check

Tier B names each computed state by its irreducible representation and pairs it with QUESTDB's states of the same spin and representation. In C2v and D2h the names of the B representations depend on which axis is called x, y or z, so the engine names them in the axis convention of R. S. Mulliken (J. Chem. Phys. 23, 1997 (1955), recommendations 5a and 5b), which QUESTDB's labels follow. The convention fixes the frame from the structure alone: in C2v, z lies along the C2 axis and x perpendicular to the molecular plane; in planar D2h, x lies perpendicular to the plane and z along the in-plane axis through the most atoms or, if that does not decide, cutting the most bonds. Mulliken's report leaves nonplanar molecules to an explicit statement of the axes, so for them the workbench takes the symmetry plane with the most non-hydrogen atoms, then the most bonds, as the molecular plane (provisional). `validation/symmetry_labels.py` works the frame out from the structure, so a label does not depend on how a structure's coordinates are oriented. Several of QUESTDB's XYZ files are not in Mulliken's frame: ethylene's has the C=C bond along y, and tetrazine lies in the xz plane.

The engine test `tests/engine/test_engine_state_labels.py` (CAM-B3LYP/def2-SVP, 4 singlets) checks the label of the lowest computed singlet against QUESTDB's: A2 for formaldehyde, B1 for pyridine, B1u for ethylene (the ππ* state, which def2-SVP puts below the Rydberg state) and B3u for tetrazine. In the coordinates' frame the ethylene and tetrazine labels would both be B2u.

## The probe of every C2v and D2h molecule

`label-frames.py` paired CAM-B3LYP/def2-SVPD states (TDA, 14 per spin, on the GPU) with QUESTDB's valence states under every relabelling of the B representations, starting from labels in the frame of each structure's coordinates (the labelling of commit 7c7b724, before the engine used Mulliken's frame). `label-frames.txt` holds the output. The probe serves as a check of the convention and does not choose any molecule's frame.

`mulliken-frames.py` sets the relabelling that takes each structure's coordinates to Mulliken's frame beside the relabelling the probe fitted best; `mulliken-frames.txt` holds the output. For each probed molecule:

- Agrees with the probe, with the coordinates already in Mulliken's frame: borole, CCl2, CF2, cyclopentadiene, cyclopentadienethione, cyclopentadienone, cyclopropene, cyclopropenethione, cyclopropenone, formaldehyde, furan, methylenecyclopropene, pyrazine, pyridazine, pyridine, pyrimidine, pyrrole, SiCl2, silylidene, streptocyanine C1, streptocyanine C3 and thiophene.
- Agrees with the probe, with the coordinates in another frame: diazirine (B1 and B2 swapped; probe MAD 0.28 eV against 1.42 eV in the coordinates' frame), difluorodiazirine (swapped; 0.26 against 2.01 eV), pyridinium (swapped; 0.44 against 1.05 eV), ethylene (B1u and B2u swapped; 0.30 against 4.26 eV) and tetrazine (B2u and B3u swapped; 0.29 against 1.25 eV with one state unmatched).
- The probe fits both frames equally, because the compared valence states are A1 or A2: acetone, carbonic acid, carbonyl fluoride, diazomethane, isobutene, ketene, thioacetone and thioformaldehyde. The rule keeps their coordinates' frame.
- The probe has no valence state to compare: water and hydrogen sulfide (Rydberg states only). The rule keeps their coordinates' frame.
- The rule does not fix the frame: cyclobutadiene, because no atom lies on either in-plane axis and each axis cuts two bonds. The probe fits its coordinates' frame and one other equally well (0.35 eV), which cannot settle the choice either. Tier B leaves cyclobutadiene out through `[excluded]` in `src/qchem_workbench/validation/data/uvvis_quest.toml`, and the report gives the reason.

So the rule agrees with the probe for all 27 molecules whose frame it fixes and the probe can tell apart.

## Smoke run

The smoke profile's uv-vis tier ran on the local RTX 3070 on 2026-12-02 in image `sha256:b003f338ee19...` (`qcw-engine:0.4.0`), with an isolated data folder. Tier A0 passed with the same differences as Task 17's run. Tier B ran formaldehyde with CAM-B3LYP/def2-TZVP in two jobs (singlets and triplets) and paired all 14 states. The MSD was +0.26 eV for the valence singlets, −0.55 eV for the valence triplets and +1.09 eV for the Rydberg states, which def2-TZVP describes poorly without diffuse functions. The total job time was 139 s for 6 jobs.

After the labels moved to Mulliken's frame and tier B jobs began asking for states up to 1.5 eV above the highest QUESTDB estimate, the same profile ran again on 2026-12-02 in image `sha256:1288f04822e0...` (`qcw-engine:0.4.0`) with a fresh runs folder. Tier A0 passed with the same differences (3.3e-6 and 9.9e-7 eV), and tier B gave the same pairs and deviations, with no state unmatched or not reached. The total job time rose to 303 s for 6 jobs, because the tier B jobs compute more states to reach the higher energy.
