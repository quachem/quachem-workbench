# Task 18 notes: state labels and the QUESTDB frames

These notes are for the evidence README that Task 19 writes.

## The label check

Tier B names each computed state by its irreducible representation in the frame of the QUESTDB structure and pairs it with QUESTDB's states of the same spin and representation. That assumes QUESTDB names each molecule's states in the frame of its XYZ file.

The engine test `tests/engine/test_engine_state_labels.py` (CAM-B3LYP/def2-SVP, 4 singlets, on 2026-12-02 in the engine-test image of this branch) gave the label QUESTDB gives for the lowest singlet of formaldehyde (A2) and of pyridine (B1). For ethylene, def2-SVP puts the ππ* valence state lowest, and the step labels it B2u where QUESTDB says ¹B₁u: `ethylene.xyz` has the C=C bond along y, and QUESTDB's labels place it along z. The ethylene case is a strict expected failure in that test.

## The probe of every C2v and D2h molecule

`label-frames.py` paired CAM-B3LYP/def2-SVPD states (TDA, 14 per spin, on the GPU) with QUESTDB's valence states under every relabelling of the B representations. `label-frames.txt` holds the output. The coordinates' frame fits best for every C2v and D2h molecule except five, for which another frame lowers the mean absolute deviation by more than 0.5 eV:

- diazirine (C2v): 1.42 eV in the coordinates' frame, 0.28 eV with B1 and B2 swapped.
- difluorodiazirine (C2v): 2.01 eV against 0.26 eV with B1 and B2 swapped.
- pyridinium (C2v): 1.05 eV against 0.44 eV with B1 and B2 swapped.
- ethylene (D2h): 4.26 eV against 0.30 eV with another axis assignment.
- tetrazine (D2h): 1.25 eV with one state unmatched, against 0.29 eV with another axis assignment.

Pyrazine and cyclobutadiene (D2h) fit their coordinates' frame, so the problem belongs to individual molecules and not to a point group. Tier B leaves the five molecules out through `[excluded]` in `src/qchem_workbench/validation/data/uvvis_quest.toml`, and the report lists them with the reason. A map from each structure's frame to its labels' frame should come from an independent source, such as the axis conventions in the QUEST papers, because a map fitted to TDDFT results would bias the comparison.

The probe could not check two molecules and does not need to check another eight. Water and hydrogen sulfide have only Rydberg states in QUESTDB. For acetone, carbonic acid, carbonyl fluoride, diazomethane, isobutene, ketene, thioacetone and thioformaldehyde both frames fit equally, because their compared valence states are A1 or A2, whose names do not depend on the axes.

## Smoke run

The smoke profile's uv-vis tier ran on the local RTX 3070 on 2026-12-02 in image `sha256:b003f338ee19...` (`qcw-engine:0.4.0`), with an isolated data folder. Tier A0 passed with the same differences as Task 17's run. Tier B ran formaldehyde with CAM-B3LYP/def2-TZVP in two jobs (singlets and triplets) and paired all 14 states. The MSD was +0.26 eV for the valence singlets, −0.55 eV for the valence triplets and +1.09 eV for the Rydberg states, which def2-TZVP describes poorly without diffuse functions. The total job time was 139 s for 6 jobs.
