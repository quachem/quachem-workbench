# Validation report (workstation profile)

## Failed sections and findings

No section failed with an error.

Every workbench value below was computed by the workbench's runner, either through the workbench service and its local executor in the engine image or one job at a time in the Python environment the run section names, as each job's provenance records. Reference values come from the sources cited under Reference data.

Provisional choices, for the chemist collaborator's review:

- Tier A0, A1 and C tolerances are those of spec section 6, provisional until a chemist's review.
- Tier C uses fundamentals of grades A to C, observed in the gas phase, and not marked as estimated or calculated (OC, CF, SF).
- Tier C pairs computed harmonic frequencies with fundamentals by frequency order, counting degeneracy; the per-mode tables below let a reader check each pair.
- Tier C counts each distinct fundamental once in the scale-factor fit.
- Each fitted scale factor, relative factor and tolerance is provisional until the chemist collaborator reviews it.
- CCCBDB geometry comments are classified as equilibrium, vibrationally averaged, substitution, mass-dependent or not stated; only comments that say re or equilibrium count as equilibrium structures.
- UV-Vis tier A0 and A1 tolerances are those of design 2026-11-28 section 2.8, provisional until a pilot run and a chemist's review.
- UV-Vis tier B counts the triplet states of a molecule as not computed, and not as an error, when its triplet job stops because the restricted ground state (RHF or RKS) is unstable toward triplets, for any method; the report lists these molecules by method.
- UV-Vis tier B asks for one and a half times as many states of each spin as it pairs with QUESTDB, plus two, and for more when needed to reach 1.5 eV above the highest QUESTDB estimate, leaves genuine double excitations unpaired, counts PD states as a kind of their own, and takes the molecular plane of a nonplanar C2v or D2h molecule as the symmetry plane with the most non-hydrogen atoms, then the most bonds. Mulliken's report leaves such molecules to an explicit statement of the axes, so this rule is the workbench's; it was written after the label probe had shown diazirine and difluorodiazirine, so the probe's agreement for nonplanar molecules is consistency and not an independent check.

## Run

- Profile: workstation.
- Compute window, from the jobs' own times: 2026-12-23T22:44:44.455266+00:00 to 2026-12-24T10:37:47.127269+00:00.
- Total job time: 77456 s across 228 jobs.
- Wall-clock time from the first job's start to the last job's end: 42783 s.
- Sessions of the suite that wrote these results:
  - 2026-12-24T10:45:44.781539+00:00 to 2026-12-24T10:45:47.881138+00:00: 0 jobs run, 228 reused.
- Engine image digest: `environment:annotated-types=0.8.0,argcomplete=3.8.0,ase=3.30.0,attrs=26.1.0,basis_set_exchange=0.12,contourpy=1.4.0,cycler=0.12.1,fonttools=4.69.1,geometric=1.1.1,h5py=3.16.0,hatchling=1.33.0,iniconfig=2.3.1,jsonschema=4.26.0,jsonschema-specifications=2025.9.1,kiwisolver=1.5.1,matplotlib=3.11.2,networkx=3.7,numpy=2.2.6,packaging=26.4,pathspec=1.1.1,pillow=13.0.0,pluggy=1.7.0,pydantic=2.14.4,pydantic_core=2.50.5,pygments=2.21.0,pyparsing=3.3.3,pyscf=2.15.1,pyscf-dispersion=1.7.0,pyscf-properties=0.1.0,pytest=9.2.0,python-dateutil=4.0.0,referencing=0.37.0,regex=2026.11.19,rpds-py=2026.9.1,scipy=1.18.1,setuptools=84.2.1,six=1.17.0,spglib=2.8.0,tomlkit=0.15.3,trove-classifiers=2026.9.21.13,typing-inspection=0.4.5,typing_extensions=4.16.0,tzdata=2026.6,unidecode=1.4.0 + sha256:e73eb6d0e5578871c73a43d9ec7eb1a9ad16589956c56ff57f59f4c81c4dfa90`.
- Engine `environment:annotated-types=0.8.0,argcomplete=3.8.0,ase=3.30.0,attrs=26.1.0,basis_set_exchange=0.12,contourpy=1.4.0,cycler=0.12.1,fonttools=4.69.1,geometric=1.1.1,h5py=3.16.0,hatchling=1.33.0,iniconfig=2.3.1,jsonschema=4.26.0,jsonschema-specifications=2025.9.1,kiwisolver=1.5.1,matplotlib=3.11.2,networkx=3.7,numpy=2.2.6,packaging=26.4,pathspec=1.1.1,pillow=13.0.0,pluggy=1.7.0,pydantic=2.14.4,pydantic_core=2.50.5,pygments=2.21.0,pyparsing=3.3.3,pyscf=2.15.1,pyscf-dispersion=1.7.0,pyscf-properties=0.1.0,pytest=9.2.0,python-dateutil=4.0.0,referencing=0.37.0,regex=2026.11.19,rpds-py=2026.9.1,scipy=1.18.1,setuptools=84.2.1,six=1.17.0,spglib=2.8.0,tomlkit=0.15.3,trove-classifiers=2026.9.21.13,typing-inspection=0.4.5,typing_extensions=4.16.0,tzdata=2026.6,unidecode=1.4.0`: a Python venv on a university cluster, <home>/scratch/qcw-pbc-env after loading the cluster's modules, Python 3.12.16.
- Engine `sha256:e73eb6d0e5578871c73a43d9ec7eb1a9ad16589956c56ff57f59f4c81c4dfa90`: the engine image qcw-engine-test:qmmm (sha256:e73eb6d0e5578871c73a43d9ec7eb1a9ad16589956c56ff57f59f4c81c4dfa90).
- 61 jobs ran before the runner recorded package commits; their pyscf-properties commit 4eee5a430fb47eca5962f36fdcaf75c2b87e7ede was supplied by hand from container/engine/requirements.lock, from which the environment was installed and which pins pyscf-properties to this commit's archive (the tier C jobs that ran after the runner recorded commits, in the same environment, record the same commit). It applies to the jobs that ran there before that: the tier C stage 1 optimisations and the tier A0 CPU jobs.
- Workbench version: 0.8.0.
- Engine packages: basis-set-exchange 0.12, geometric 1.1.1, numpy 2.2.6, pyscf 2.15.1, pyscf-dispersion 1.7.0, pyscf-properties 0.1.0, scipy 1.18.1.
- Compute target: validation-batch.
- GPU: NVIDIA GeForce RTX 3070 (compute capability 8.6), launch mode normal.

## Reference data

- cccbdb: NIST Computational Chemistry Comparison and Benchmark Database, NIST Standard Reference Database Number 101, Release 22, May 2022, R. D. Johnson III (ed.), https://doi.org/10.18434/T47C7Z. Terms: The site offers no bulk download. The suite reads two pages per molecule at run time, at most one request every 15 seconds, and keeps the pages only in its local cache. (https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications)
- delta50: R. D. Cohen, J. S. Wood, Y.-H. Lam, A. V. Buevich, E. C. Sherer, M. Reibarkh, R. T. Williamson and G. E. Martin, DELTA50: A Highly Accurate Database of Experimental 1H and 13C NMR Chemical Shifts Applied to DFT Benchmarking, Molecules 2023, 28, 2449, https://doi.org/10.3390/molecules28062449 (experimental shifts only). Terms: CC BY 4.0 (MDPI). The measured shifts and their assignments are transcribed into validation/data/nmr_delta50.toml with this citation; the suite downloads the supporting information at run time to check the transcription. The paper's computed values are not used. (https://www.mdpi.com/1420-3049/28/6/2449)
- gmtkn55: L. Goerigk, A. Hansen, C. Bauer, S. Ehrlich, A. Najibi and S. Grimme, Phys. Chem. Chem. Phys. 2017, 19, 32184-32215, https://doi.org/10.1039/C7CP04913G. Terms: No licence or terms of use stated on the GMTKN55 pages (checked 2026-11-24). Downloaded at run time and cited; not redistributed. (https://www.chemie.uni-bonn.de/grimme/de/software/gmtkn/gmtkn55)
- jacquemin2009: D. Jacquemin, V. Wathelet, E. A. Perpète and C. Adamo, Extensive TD-DFT Benchmark: Singlet-Excited States of Organic Molecules, J. Chem. Theory Comput. 2009, 5, 2420-2435, https://doi.org/10.1021/ct900298e (experimental values with their primary references). Terms: Experimental band maxima and solvents from the supporting information's Experiment columns transcribed into validation/data/uvvis_experiment.toml with this citation and each value's primary reference; the paper's TD-DFT values are not used, and the paper and its supporting information are not redistributed. (https://pubs.acs.org/doi/suppl/10.1021/ct900298e)
- l7: R. Sedlak, T. Janowski, M. Pitoňák, J. Řezáč, P. Pulay and P. Hobza, Accuracy of Quantum Chemical Methods for Large Noncovalent Complexes, J. Chem. Theory Comput. 2013, 9, 3364-3374, https://doi.org/10.1021/ct400036b; structures and reference energies from BEGDB dataset 40, http://www.begdb.org/index.php?action=oneDataset&id=40. Terms: BEGDB's terms state that its data were released by their authors free of all copyright restrictions and may be redistributed only with full reference to the original work. The suite downloads the structures at run time; the reference energies are transcribed into validation/data/l7.toml with this citation. (http://www.begdb.org/index.php?action=license)
- psi4: D. G. A. Smith et al., Psi4 1.4: Open-source software for high-throughput quantum chemistry, J. Chem. Phys. 2020, 152, 184108, https://doi.org/10.1063/5.0006002; test files from psi4/psi4 at tag v1.10 (commit f2492db10de56b30b188239bdc6b4cfbc4a23bd5). Terms: LGPL-3.0 (COPYING.LESSER at the pinned commit). The input and output files are downloaded at run time and not redistributed; the molecular geometries of the four test inputs are copied into a0.toml, with this citation, as small factual inputs under the LGPL-3.0. (https://github.com/psi4/psi4/blob/f2492db10de56b30b188239bdc6b4cfbc4a23bd5/COPYING.LESSER)
- quest: M. Véril, A. Scemama, M. Caffarel, F. Lipparini, M. Boggio-Pasqua, D. Jacquemin and P.-F. Loos, QUESTDB: A database of highly accurate excitation energies for the electronic structure community, WIREs Comput. Mol. Sci. 2021, 11, e1517, https://doi.org/10.1002/wcms.1517; data from github.com/pfloos/QUESTDB at commit dc2ce7b5b26f9763c808cd06d7abd3de06974b6f. Terms: CC-BY-SA-4.0 (LICENSE at the pinned commit). The suite downloads the JSON and XYZ files at run time from the pinned commit and does not redistribute them; reports cite QUESTDB. (https://github.com/pfloos/QUESTDB/blob/dc2ce7b5b26f9763c808cd06d7abd3de06974b6f/LICENSE)
- s30l: R. Sure and S. Grimme, Comprehensive Benchmark of Association (Free) Energies of Realistic Host-Guest Complexes, J. Chem. Theory Comput. 2015, 11, 3785-3801, https://doi.org/10.1021/acs.jctc.5b00296; geometries and reference energies from github.com/grimme-lab/benchmark-S30L at commit 71dadff95584512c864e6b2c3d8d09ea676a6b9d. Terms: The repository states no licence (checked 2026-12-08). Downloaded at run time from the pinned commit and cited; not redistributed. The publisher's supporting information refuses automated downloads. (https://github.com/grimme-lab/benchmark-S30L/tree/71dadff95584512c864e6b2c3d8d09ea676a6b9d)
- sarkar2021: R. Sarkar, M. Boggio-Pasqua, P.-F. Loos and D. Jacquemin, Benchmarking TD-DFT and Wave Function Methods for Oscillator Strengths and Excited-State Dipole Moments, J. Chem. Theory Comput. 2021, 17, 1117-1132, https://doi.org/10.1021/acs.jctc.0c01228 (TD-DFT values computed by the authors with Gaussian 16, Revision A.03, in aug-cc-pVTZ at CC3/aug-cc-pVTZ geometries, which QUESTDB also holds). Terms: Published values from supporting-information Tables S6 and S12 transcribed into validation/data/uvvis_sarkar_a1.toml with this citation; the paper and its supporting information are not redistributed. (https://pubs.acs.org/doi/suppl/10.1021/acs.jctc.0c01228)
- shimanouchi: T. Shimanouchi, Tables of Molecular Vibrational Frequencies, Consolidated Volume I, NSRDS-NBS 39 (National Bureau of Standards, Washington, 1972), https://nvlpubs.nist.gov/nistpubs/Legacy/NSRDS/nbsnsrds39.pdf. Terms: The PDF's title page states: copyright 1972 by the Secretary of Commerce on behalf of the United States Government. The suite downloads the PDF at run time to check its committed, cited transcription. (https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications)
- teale2013: A. M. Teale, O. B. Lutnæs, T. Helgaker, D. J. Tozer and J. Gauss, Benchmarking density-functional theory calculations of NMR shielding constants and spin-rotation constants using accurate coupled-cluster calculations, J. Chem. Phys. 2013, 138, 024111, https://doi.org/10.1063/1.4773016. Terms: Published shieldings and geometries are to be transcribed into validation/data/nmr_teale2013.toml with this citation; the paper and its supporting information are not redistributed. (https://doi.org/10.1063/1.4773016)

## NMR, tier A0: GPU against CPU

Tolerance (NMR plan, Global Constraints (provisional; the probe of 2026-11-27 found 2.2e-4 ppm or less)): 0.001 ppm in the isotropic shielding of every atom.

| Molecule | Method/basis | Largest difference (ppm) | Result |
|---|---|---|---|
| methane | b3lyp/pcsseg-1 | 7.5e-05 | PASS |
| ethylene | b3lyp/pcsseg-1 | 6.6e-05 | PASS |
| benzene | b3lyp/pcsseg-1 | 1.5e-04 | PASS |
| acetone | b3lyp/pcsseg-1 | 3.0e-05 | PASS |
| acetonitrile | b3lyp/pcsseg-1 | 3.0e-05 | PASS |
| methanol | b3lyp/pcsseg-1 | 2.6e-05 | PASS |
| methane | pbe0/pcsseg-1 | 1.3e-04 | PASS |
| ethylene | pbe0/pcsseg-1 | 8.7e-05 | PASS |
| benzene | pbe0/pcsseg-1 | 1.2e-04 | PASS |
| acetone | pbe0/pcsseg-1 | 2.4e-05 | PASS |
| acetonitrile | pbe0/pcsseg-1 | 1.7e-05 | PASS |
| methanol | pbe0/pcsseg-1 | 9.3e-06 | PASS |

Tiers A1 and B against Teale et al. 2013 are not run yet (docs/decisions.md, "NMR references and their programs").

## NMR, tier C: DELTA50 measured shifts

Structures: r2scan-3c optimisations from the lowest force-field conformer of the workbench's conformer search. Levels (NMR plan, Task 25: the default level and three others at r2SCAN-3c structures; workbench choice, provisional): b3lyp/pcsseg-2, b3lyp/pcsseg-1, pbe0/pcsseg-2, cam-b3lyp/pcsseg-2. 50 compounds, of which 0 are in the probe set.

The measured shifts are in CDCl3 and the computed shieldings are gas-phase, so the fitted line absorbs part of the solvent effect. DELTA50 reports probe-set RMSDs of 0.07 to 0.19 ppm for 1H and 0.5 to 2.9 ppm for 13C with its best methods (PCM chloroform, linear scaling). The paper's own computed values are not used. There is no pass or fail.

| Level | Nucleus | n | Slope | Intercept (ppm) | RMSD (ppm) | Leave-one-out RMSD | Probe RMSD | TMS RMSD (benchmark) |
|---|---|---|---|---|---|---|---|---|
| b3lyp/pcsseg-2 | H | 114 | -1.0405 | 31.683 | 0.128 | 0.130 | n/a | 0.179 |
| b3lyp/pcsseg-2 | C | 143 | -1.0571 | 177.718 | 2.039 | 2.072 | n/a | 8.706 |
| b3lyp/pcsseg-1 | H | 114 | -1.0225 | 31.713 | 0.140 | 0.142 | n/a | 0.163 |
| b3lyp/pcsseg-1 | C | 143 | -1.0258 | 177.791 | 2.032 | 2.069 | n/a | 5.613 |
| pbe0/pcsseg-2 | H | 114 | -1.0591 | 31.603 | 0.130 | 0.132 | n/a | 0.218 |
| pbe0/pcsseg-2 | C | 143 | -1.0596 | 183.299 | 1.798 | 1.831 | n/a | 8.272 |
| cam-b3lyp/pcsseg-2 | H | 114 | -1.0547 | 31.673 | 0.121 | 0.123 | n/a | 0.205 |
| cam-b3lyp/pcsseg-2 | C | 143 | -1.0875 | 182.498 | 1.802 | 1.836 | n/a | 10.475 |

Errors in ppm (predicted minus measured), over the benchmark shifts: with the fitted line (in sample), with the line fitted without each shift (leave one out), and against the computed TMS.

| Level | Nucleus | n | MAE fit | Largest fit | MAE leave-one-out | Largest leave-one-out | MAE TMS | Largest TMS |
|---|---|---|---|---|---|---|---|---|
| b3lyp/pcsseg-2 | H | 114 | 0.092 | 0.489 | 0.094 | 0.495 | 0.137 | 0.521 |
| b3lyp/pcsseg-2 | C | 143 | 1.653 | 6.086 | 1.678 | 6.171 | 7.745 | 17.351 |
| b3lyp/pcsseg-1 | H | 114 | 0.106 | 0.385 | 0.107 | 0.389 | 0.128 | 0.468 |
| b3lyp/pcsseg-1 | C | 143 | 1.602 | 5.334 | 1.628 | 5.535 | 4.996 | 11.568 |
| pbe0/pcsseg-2 | H | 114 | 0.098 | 0.463 | 0.100 | 0.468 | 0.169 | 0.606 |
| pbe0/pcsseg-2 | C | 143 | 1.420 | 5.027 | 1.443 | 5.165 | 7.245 | 16.588 |
| cam-b3lyp/pcsseg-2 | H | 114 | 0.090 | 0.446 | 0.092 | 0.451 | 0.157 | 0.650 |
| cam-b3lyp/pcsseg-2 | C | 143 | 1.411 | 5.495 | 1.435 | 5.572 | 8.918 | 19.970 |

The five largest leave-one-out errors of each row:

- b3lyp/pcsseg-2 H: 3-butyn-2-one 3.21 ppm (-0.49); t-butylacetylene 2.07 ppm (-0.43); 1-2-pyrazine 7.49 ppm (-0.38); nitrobenzene 8.24 ppm (+0.30); maleic-anhydride 7.03 ppm (-0.29)
- b3lyp/pcsseg-2 C: isobutylene 142.45 ppm (+6.17); n-n-dimethylformamide 162.52 ppm (-4.59); cyclopent-2-en-1-one 210.57 ppm (-4.32); t-butylethylene 149.88 ppm (+4.25); acetonitrile 1.89 ppm (-4.24)
- b3lyp/pcsseg-1 H: 3-butyn-2-one 3.21 ppm (-0.39); 1-2-pyrazine 7.49 ppm (-0.38); isobutyronitrile 2.70 ppm (-0.34); isobutylene 4.66 ppm (+0.32); pyrimidine 7.34 ppm (-0.31)
- b3lyp/pcsseg-1 C: cyclopent-2-en-1-one 210.57 ppm (-5.54); norbornadiene 143.43 ppm (+5.05); n-n-dimethylacetamide 170.66 ppm (-5.02); fluorobenzene 162.86 ppm (+4.59); t-butylethylene 149.88 ppm (+4.43)
- pbe0/pcsseg-2 H: 3-butyn-2-one 3.21 ppm (-0.47); t-butylacetylene 2.07 ppm (-0.38); 1-2-pyrazine 7.49 ppm (-0.35); nitrobenzene 8.24 ppm (+0.29); t-butylethylene 5.86 ppm (+0.27)
- pbe0/pcsseg-2 C: cyclopent-2-en-1-one 210.57 ppm (-5.17); isobutylene 142.45 ppm (+5.10); n-n-dimethylacetamide 170.66 ppm (-4.63); n-n-dimethylformamide 162.52 ppm (-4.05); norbornadiene 143.43 ppm (+4.01)
- cam-b3lyp/pcsseg-2 H: 3-butyn-2-one 3.21 ppm (-0.45); nitrobenzene 8.24 ppm (+0.34); t-butylacetylene 2.07 ppm (-0.32); 1-2-pyrazine 7.49 ppm (-0.29); norbornadiene 6.76 ppm (+0.25)
- cam-b3lyp/pcsseg-2 C: isobutylene 142.45 ppm (+5.57); cyclopent-2-en-1-one 210.57 ppm (-4.81); cyclopentanone 220.72 ppm (-4.44); norbornadiene 143.43 ppm (+4.28); n-n-dimethylacetamide 35.20 ppm (-4.15)

- n-n-dimethylformamide: the measured shifts of atoms the SMILES cannot tell apart follow the computed geometry (no swap needed).
- n-n-dimethylacetamide: the measured shifts of atoms the SMILES cannot tell apart follow the computed geometry (no swap needed).
- 2-methyl-2-butene: the measured shifts of atoms the SMILES cannot tell apart follow the computed geometry (atoms 1 and 5 swapped).

The probe set is not transcribed, so the leave-one-out RMSD is the only out-of-fit error here. Each left-out shift's molecule still contributes its other shifts to the fit, so it is not an error on independent molecules.

## Appendix: every compared value
