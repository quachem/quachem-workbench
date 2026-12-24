# Task 18 notes: state labels and the QUESTDB frames

These notes are for the evidence README that Task 19 writes.

## The label check

Tier B names each computed state by its irreducible representation and pairs it with QUESTDB's states of the same spin and representation. In C2v and D2h the names of the B representations depend on which axis is called x, y or z, so the engine names them in the axis convention of R. S. Mulliken (J. Chem. Phys. 23, 1997 (1955), recommendations 5a and 5b), which QUESTDB's labels follow. The convention fixes the frame from the structure alone: in C2v, z lies along the C2 axis and x perpendicular to the molecular plane; in planar D2h, x lies perpendicular to the plane and z along the in-plane axis through the most atoms or, if that does not decide, cutting the most bonds. Mulliken's report states that its recommendations do not fix the B labels of nonplanar C2v and D2h molecules and leaves them to an explicit statement of the axes (recommendation 4), so for them the workbench takes the symmetry plane with the most non-hydrogen atoms, then the most bonds, as the molecular plane. That rule is a provisional workbench choice. It counts atoms and then bonds as recommendation 5d does for the reflection planes of a nonplanar C4v or C6v molecule, but no recommendation states it, and it was written after the probe below had shown the frames of diazirine and difluorodiazirine. `validation/symmetry_labels.py` works the frame out from the structure, so a label does not depend on how a structure's coordinates are oriented. Several of QUESTDB's XYZ files are not in Mulliken's frame: ethylene's has the C=C bond along y, and tetrazine lies in the xz plane.

The engine test `tests/engine/test_engine_state_labels.py` (CAM-B3LYP/def2-SVP, 4 singlets) checks the label of the lowest computed singlet against QUESTDB's: A2 for formaldehyde, B1 for pyridine, B1u for ethylene (the ππ* state, which def2-SVP puts below the Rydberg state) and B3u for tetrazine. In the coordinates' frame the ethylene and tetrazine labels would both be B2u.

## The probe of every C2v and D2h molecule

`label-frames.py` paired CAM-B3LYP/def2-SVPD states (TDA, 14 per spin, on the GPU) with QUESTDB's valence states under every relabelling of the B representations, starting from labels in the frame of each structure's coordinates (the labelling of commit 7c7b724, before the engine used Mulliken's frame). `label-frames.txt` holds the output. For planar molecules the probe is an independent check, because Mulliken's recommendations 5a and 5b fix their frames without it. For nonplanar molecules it is not, because the workbench's nonplanar rule was written after the probe had shown the frames of diazirine and difluorodiazirine.

`mulliken-frames.py` sets the relabelling that takes each structure's coordinates to Mulliken's frame beside the relabelling the probe fitted best; `mulliken-frames.txt` holds the output, and each of its lines names the rule that fixes the frame (Mulliken 5a or 5b, or the workbench's nonplanar rule). For each probed molecule:

- Agrees with the probe, with the coordinates already in Mulliken's frame: borole, CCl2, CF2, cyclopentadiene, cyclopentadienethione, cyclopentadienone, cyclopropene, cyclopropenethione, cyclopropenone, formaldehyde, furan, methylenecyclopropene, pyrazine, pyridazine, pyridine, pyrimidine, pyrrole, SiCl2, silylidene, streptocyanine C1, streptocyanine C3 and thiophene.
- Agrees with the probe, with the coordinates in another frame: diazirine (B1 and B2 swapped; probe MAD 0.28 eV against 1.42 eV in the coordinates' frame), difluorodiazirine (swapped; 0.26 against 2.01 eV), pyridinium (swapped; 0.44 against 1.05 eV), ethylene (B1u and B2u swapped; 0.30 against 4.26 eV) and tetrazine (B2u and B3u swapped; 0.29 against 1.25 eV with one state unmatched).
- The probe fits both frames equally, because the compared valence states are A1 or A2: acetone, carbonic acid, carbonyl fluoride, diazomethane, isobutene, ketene, thioacetone and thioformaldehyde. The rule keeps their coordinates' frame.
- The probe has no valence state to compare: water and hydrogen sulfide (Rydberg states only). The rule keeps their coordinates' frame.
- The rule does not fix the frame: cyclobutadiene, because no atom lies on either in-plane axis and each axis cuts two bonds. The probe fits its coordinates' frame and one other equally well (0.35 eV), which cannot settle the choice either. Tier B leaves cyclobutadiene out through `[excluded]` in `src/qchem_workbench/validation/data/uvvis_quest.toml`, and the report gives the reason.

So the rules agree with the probe for all 27 molecules whose frame they fix and the probe can tell apart. For the 23 planar molecules among them, Mulliken's recommendations fix the frame, and those 23 agreements are independent checks. The other 4 (cyclopentadiene, cyclopropene, diazirine and difluorodiazirine) are nonplanar, and the workbench rule fixes their frame; because that rule was written after the probe, those 4 agreements show consistency and are not independent checks. Cyclopentadiene, cyclopropene and diazirine have all their non-hydrogen atoms in one symmetry plane, so any reading of the molecular plane as the plane of the non-hydrogen atoms gives the same frame; difluorodiazirine has three non-hydrogen atoms in each plane, and only the bond count decides it.

## Smoke run

The smoke profile's uv-vis tier ran on the local RTX 3070 on 2026-12-02 in image `sha256:b003f338ee19...` (`qcw-engine:0.4.0`), with an isolated data folder. Tier A0 passed with the same differences as Task 17's run. Tier B ran formaldehyde with CAM-B3LYP/def2-TZVP in two jobs (singlets and triplets) and paired all 14 states. The MSD was +0.26 eV for the valence singlets, −0.55 eV for the valence triplets and +1.09 eV for the Rydberg states, which def2-TZVP describes poorly without diffuse functions. The total job time was 139 s for 6 jobs.

After the labels moved to Mulliken's frame and tier B jobs began asking for states up to 1.5 eV above the highest QUESTDB estimate, the same profile ran again on 2026-12-02 in image `sha256:1288f04822e0...` (`qcw-engine:0.4.0`) with a fresh runs folder. Tier A0 passed with the same differences (3.3e-6 and 9.9e-7 eV), and tier B gave the same pairs and deviations, with no state unmatched or not reached. The total job time rose to 303 s for 6 jobs, because the tier B jobs compute more states to reach the higher energy.

## Pilot timing of tier B (plan Task 18, Step 5a)

The workstation profile's tier B ran for four molecules on the local RTX 3070 on 2026-12-03, in image `sha256:8d18c527d1ffb2bf6e953acdce2294ae41722854e106b591d5dcff50a7e3befb` (`qcw-engine:0.4.0`), with the new option `--uv-vis-b-only formaldehyde,pyridine,tetrazine,pyrazine` (it keeps the profile's methods and bases and leaves out the other UV-Vis tiers) and an isolated data folder. The molecules span the set: formaldehyde (4 atoms, 14 reference states), pyridine and tetrazine (6 heavy atoms, 22 and 16 reference states) and pyrazine (6 heavy atoms, 24 reference states, 8 of them Rydberg). Every tier B method ran in def2-TZVP and def2-TZVPD (ωB97X-3c once, in its own basis), for singlets and triplets: 72 jobs, 66 completed and 6 stopped with `ground_state_unstable`. The six are Hartree-Fock triplet jobs for pyridine, pyrazine and tetrazine, which the report records as not computed.

Job time is the difference of `finished_at` and `started_at` in each result's provenance. The whole run took 2.77 hours, 11 per cent more than the sum of the job times (2.49 hours) because of the time between jobs.

| Molecule | Jobs | Job time (hours) | Highest state count computed (reported) |
|---|---|---|---|
| formaldehyde | 18 | 0.19 | 32 (14) |
| tetrazine | 18 | 0.56 | 38 (19) |
| pyrazine | 18 | 0.80 | 53 (38) |
| pyridine | 18 | 0.94 | 52 (32) |

Each job's time and state counts (computed and reported) are in pilot-tier-b-timing.json; the largest single jobs were CAM-B3LYP/def2-TZVPD singlets of pyridine (521 s, 52 states computed) and pyrazine (450 s, 53 states computed). By method and basis the 72 jobs took, in minutes: CAM-B3LYP 17.9 (TZVP) and 36.1 (TZVPD), B3LYP 18.8 and 22.0, PBE0 9.7 and 21.5, Hartree-Fock 6.8 and 9.1, ωB97X-3c 7.4. def2-TZVPD accounts for 59 per cent of the time.

**Estimate for the 64 included molecules.** The four molecules average 0.62 hours of job time. Scaled to 64 molecules that is about 40 hours of job time and, with the 11 per cent between jobs, about 44 hours of running time. If the set were all formaldehyde-sized or all pyridine-sized, the figure would be 12 or 60 hours, so the estimate rests on the pilot's mix of sizes, which was chosen by hand and not by the set's distribution. At 10 to 12 hours a night the full run needs four nights.

**Proposed split.** The suite reuses a finished job (the job folder is keyed by its input, the workbench version and the image), so a run that stops resumes where it stopped, and the full run can be started on four consecutive evenings and stopped each morning with Ctrl+C. A cleaner split by content needs a way to choose the bases from the command line, which does not exist. Two parts of about 18 hours (def2-TZVP and ωB97X-3c, 41 per cent) and 26 hours (def2-TZVPD, 59 per cent) would fit that option, and a trimmed workstation profile that drops def2-TZVPD for Hartree-Fock and B3LYP would save about 4 hours. The profile was not changed.

**Tetrazine with full TDDFT and symmetry on the GPU.** The jobs completed. CAM-B3LYP/def2-TZVP singlets with `validation_symmetry` ran in 181 s on the GPU with full TDDFT (not TDA), computed 19 states and labelled them (B3u, Au, B1g, Au, B2u, B2g, B2g, B3u for the first eight), and the B3LYP, PBE0 and Hartree-Fock singlets completed too. The PySCF 2.15.1 failure in its symmetry-sector solver therefore affects only the CPU solver.

## Timing on a rented A100 (2026-12-04)

Six of pyridine's tier B jobs and one tier A0 CPU job ran on a rented Lambda 1x A100 SXM4 40 GB (30 vCPUs) in image `sha256:1b1ab36f…` (`qcw-engine:0.4.0`); `cloud-timing-a100.json` holds each job's times. The bundles came from the suite's own job definitions and ran with the local executor's `docker run` command, and each job computed the same number of states as in the pilot. Job time is `finished_at` minus `started_at` in each result's provenance.

The six GPU jobs took 387 s on the A100 against 1083 s on the RTX 3070, which is 2.8 times faster. The largest job, CAM-B3LYP/def2-TZVPD singlets, took 150 s against 521 s (3.5 times), and the small jobs ran 1.5 to 2.6 times faster. The tier A0 CPU job (pyridine, CAM-B3LYP/def2-SVP, gas phase) took 111 s on the 30 vCPUs, while on the local computer the same job had not finished after 13 minutes.

Applied to the pilot's mix of job sizes, tier B would take about 15 hours on this instance instead of 44, or about $30 at $1.99 per hour. Tier A0's CPU jobs would take under 2 hours, so tiers A0 and A1 together would take about 2 hours. These are estimates from seven jobs on one molecule. The test cost about $0.66 (20 minutes from launch to termination).
