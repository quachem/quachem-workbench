# Validation report (barriers profile)

## Failed sections and findings

**1 section(s) failed with an error.** The results for these are missing or incomplete:

- Tier A1/B r2scan-3c/own basis, INV24/PCl3_TS: the PCl3_TS job failed: scf_not_converged: The SCF did not converge in 100 cycles.

Findings for review; they leave the exit code at 0:

- Tier A1/B r2scan-3c/own basis, PX13: outside the A1 tolerance
- Tier A1/B r2scan-3c/own basis, INV24: incomplete (failed systems): The subset is incomplete, so its MAD is not compared.
- Tier A1/B pbe0-d3bj/def2-qzvp, WCPT18: outside the A1 tolerance
- Tier A1/B pbe0-d3bj/def2-qzvpd, BH76: outside the A1 tolerance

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

- Profile: barriers.
- Compute window, from the jobs' own times: 2027-01-01T05:16:49.539178+00:00 to 2027-01-02T05:12:37.559726+00:00.
- Total job time: 456634 s across 1510 jobs.
- Wall-clock time from the first job's start to the last job's end: 86148 s.
- Sessions of the suite that wrote these results:
  - 2027-01-02T01:29:22.792496+00:00 to 2027-01-02T01:29:26.452278+00:00: 0 jobs run, 1509 reused.
  - 2027-01-02T05:14:39.658631+00:00 to 2027-01-02T05:14:44.211837+00:00: 0 jobs run, 1510 reused.
- Engine image digest: `environment:annotated-types=0.8.0,argcomplete=3.8.0,ase=3.30.0,attrs=26.1.0,basis_set_exchange=0.12,contourpy=1.4.0,cycler=0.12.1,fonttools=4.69.1,geometric=1.1.1,h5py=3.16.0,hatchling=1.33.0,iniconfig=2.3.1,jsonschema=4.26.0,jsonschema-specifications=2025.9.1,kiwisolver=1.5.1,matplotlib=3.11.2,networkx=3.7,numpy=2.2.6,packaging=26.4,pathspec=1.1.1,pillow=13.0.0,pluggy=1.7.0,pydantic=2.14.4,pydantic_core=2.50.5,pygments=2.21.0,pyparsing=3.3.3,pyscf=2.15.1,pyscf-dispersion=1.7.0,pyscf-properties=0.1.0,pytest=9.2.0,python-dateutil=4.0.0,referencing=0.37.0,regex=2026.11.19,rpds-py=2026.9.1,scipy=1.18.1,setuptools=84.2.1,six=1.17.0,spglib=2.8.0,tomlkit=0.15.3,trove-classifiers=2026.9.21.13,typing-inspection=0.4.5,typing_extensions=4.16.0,tzdata=2026.6,unidecode=1.4.0`.
- Engine `environment:annotated-types=0.8.0,argcomplete=3.8.0,ase=3.30.0,attrs=26.1.0,basis_set_exchange=0.12,contourpy=1.4.0,cycler=0.12.1,fonttools=4.69.1,geometric=1.1.1,h5py=3.16.0,hatchling=1.33.0,iniconfig=2.3.1,jsonschema=4.26.0,jsonschema-specifications=2025.9.1,kiwisolver=1.5.1,matplotlib=3.11.2,networkx=3.7,numpy=2.2.6,packaging=26.4,pathspec=1.1.1,pillow=13.0.0,pluggy=1.7.0,pydantic=2.14.4,pydantic_core=2.50.5,pygments=2.21.0,pyparsing=3.3.3,pyscf=2.15.1,pyscf-dispersion=1.7.0,pyscf-properties=0.1.0,pytest=9.2.0,python-dateutil=4.0.0,referencing=0.37.0,regex=2026.11.19,rpds-py=2026.9.1,scipy=1.18.1,setuptools=84.2.1,six=1.17.0,spglib=2.8.0,tomlkit=0.15.3,trove-classifiers=2026.9.21.13,typing-inspection=0.4.5,typing_extensions=4.16.0,tzdata=2026.6,unidecode=1.4.0`: the venv <home>/scratch/qcw-pbc-env after module load CCconfig gentoo/2023 gcccore/.12.3 gcc/12.3 hwloc/2.9.1 ucx/1.14.1 libfabric/1.18.0 pmix/4.2.4 ucc/1.2.0 openmpi/4.1.5 flexiblas/3.3.1 imkl/2023.2.0 StdEnv/2023, Python 3.12.16.
- Workbench version: 0.12.0.
- Engine packages: ase 3.30.0, basis-set-exchange 0.12, geometric 1.1.1, numpy 2.2.6, pyscf 2.15.1, pyscf-dispersion 1.7.0, pyscf-properties 0.1.0, scipy 1.18.1, spglib 2.8.0.
- Compute target: validation-batch.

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

## GMTKN55 subsets

The workbench computes closed-shell molecules, so a reaction with an open-shell system is left out.

| Subset | What it holds | Reactions computed | Reference level | Source |
|---|---|---|---|---|
| BHPERI | barriers of pericyclic reactions | 26 of 26 | W1-F12 or W2-F12 | A. Karton and L. Goerigk, J. Comput. Chem. 2015, 36, 622, https://doi.org/10.1002/jcc.23837 |
| BH76 | barriers of hydrogen transfer, heavy-atom transfer, nucleophilic substitution, unimolecular and association reactions | 20 of 76 | not stated in the .res file | Y. Zhao, B. J. Lynch and D. G. Truhlar, J. Phys. Chem. A 2004, 108, 2715, https://doi.org/10.1021/jp049908s; Y. Zhao, N. González-García and D. G. Truhlar, J. Phys. Chem. A 2005, 109, 2012, https://doi.org/10.1021/jp045141s |
| BHDIV10 | diverse reaction barriers | 10 of 10 | W2-F12, and W1-F12 for reactions 3 and 7 | L. Goerigk et al., Phys. Chem. Chem. Phys. 2017, 19, 32184, https://doi.org/10.1039/C7CP04913G |
| BHROT27 | barriers of rotation around single bonds | 27 of 27 | W2-F12 or W1-F12 | L. Goerigk et al., Phys. Chem. Chem. Phys. 2017, 19, 32184, https://doi.org/10.1039/C7CP04913G |
| PX13 | barriers of proton exchange in water, ammonia and hydrogen fluoride clusters | 13 of 13 | not stated in the .res file | A. Karton, R. J. O'Reilly, B. Chan and L. Radom, J. Chem. Theory Comput. 2012, 8, 3128, https://doi.org/10.1021/ct3004723 |
| WCPT18 | barriers of uncatalysed and water-catalysed proton transfer | 18 of 18 | W2.2 | A. Karton, R. J. O'Reilly and L. Radom, J. Phys. Chem. A 2012, 116, 4211, https://doi.org/10.1021/jp301499y |
| INV24 | inversion and racemisation barriers | 24 of 24 | W2-F12, W1-F12 or DLPNO-CCSD(T)/CBS | L. Goerigk and R. Sharma, Can. J. Chem. 2016, 94, 1133, https://doi.org/10.1139/cjc-2016-0290 |

## Tier A1: reproduction of published GMTKN55 results

Tolerances (Spec section 6, tier A1 (provisional until a chemist's review)): 0.1 kcal/mol per reaction, and each subset's MAD within 0.02 kcal/mol of the published MAD.

| Method/basis | Subset | Reactions within tolerance | Published MAD (kcal/mol) | Workbench MAD (kcal/mol) | Largest page-reference difference (kcal/mol) | Result |
|---|---|---|---|---|---|---|
| r2scan-3c/own basis | BHPERI | 26 of 26 | 4.71 | 4.72 | 0.000 | pass |
| r2scan-3c/own basis | BH76 | 20 of 20 | 7.80 | 7.78 | 0.000 | pass |
| r2scan-3c/own basis | BHDIV10 | 10 of 10 | 5.19 | 5.20 | 0.000 | pass |
| r2scan-3c/own basis | BHROT27 | 27 of 27 | 0.60 | 0.60 | 0.000 | pass |
| r2scan-3c/own basis | PX13 | 12 of 13 | 6.51 | 6.49 | 0.000 | FAIL |
| r2scan-3c/own basis | WCPT18 | 18 of 18 | 4.41 | 4.42 | 0.000 | pass |
| r2scan-3c/own basis | INV24 | 21 of 23 | 1.64 | n/a | 0.000 | incomplete |
| pbe0-d3bj/def2-qzvp | BHPERI | 26 of 26 | 3.27 | 3.25 | 0.000 | pass |
| pbe0-d3bj/def2-qzvp | BH76 | 20 of 20 | 5.00 | 3.01 | 0.000 | pass |
| pbe0-d3bj/def2-qzvp | BHDIV10 | 10 of 10 | 4.81 | 4.79 | 0.000 | pass |
| pbe0-d3bj/def2-qzvp | BHROT27 | 27 of 27 | 0.58 | 0.58 | 0.000 | pass |
| pbe0-d3bj/def2-qzvp | PX13 | 13 of 13 | 6.55 | 6.56 | 0.000 | pass |
| pbe0-d3bj/def2-qzvp | WCPT18 | 18 of 18 | 4.33 | 4.37 | 0.000 | FAIL |
| pbe0-d3bj/def2-qzvpd | BH76 | 4 of 20 | 5.00 | 1.68 | 0.000 | FAIL |

The published value of a reaction is the subset's .res reference value plus the results page's deviation, because the pages measure their deviations from the .res values, and the workbench MAD is taken against the .res values. The last numeric column shows how far the page's "Ref." column is from the .res values.

- r2scan-3c/own basis, BH76: 56 of the subset's 76 reactions have an open-shell system. The published MAD covers open-shell reactions that the workbench does not compute, so it is not compared.
- pbe0-d3bj/def2-qzvp, BH76: 56 of the subset's 76 reactions have an open-shell system. The published MAD covers open-shell reactions that the workbench does not compute, so it is not compared.
- pbe0-d3bj/def2-qzvpd, BH76: 56 of the subset's 76 reactions have an open-shell system. The published MAD covers open-shell reactions that the workbench does not compute, so it is not compared.

## Tier B: method error against GMTKN55 reference values

Deviations are the workbench's reaction energy minus the reference, in kcal/mol (1 kcal/mol = 4.184 kJ/mol). Tier B has no pass or fail threshold.

### r2scan-3c/own basis

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| BHPERI | 26 | -4.72 | 4.72 | 4.98 | 7.20 |
| BH76 | 20 | -7.78 | 7.78 | 8.56 | 14.25 |
| BHDIV10 | 10 | -4.21 | 5.20 | 5.93 | 10.08 |
| BHROT27 | 27 | 0.60 | 0.60 | 0.82 | 1.76 |
| PX13 | 13 | -6.49 | 6.49 | 7.03 | 11.42 |
| WCPT18 | 18 | -4.42 | 4.42 | 5.29 | 11.19 |
| INV24 | 23 | 0.78 | 1.63 | 2.38 | 6.08 |
| all | 137 | -3.29 | 4.00 | 5.24 | 14.25 |

Pooled MAD: 16.72 kJ/mol.

Systems without a result: INV24/PCl3_TS.

### wb97x-3c/own basis

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| BHPERI | 26 | 2.57 | 2.57 | 3.27 | 10.55 |
| BH76 | 20 | -0.74 | 2.41 | 2.89 | 5.11 |
| BHDIV10 | 10 | 0.76 | 1.07 | 1.53 | 3.24 |
| BHROT27 | 27 | 0.28 | 0.52 | 0.70 | 1.47 |
| PX13 | 13 | -1.96 | 2.34 | 2.76 | 4.92 |
| WCPT18 | 18 | 0.70 | 1.81 | 2.58 | 8.42 |
| INV24 | 24 | 1.09 | 2.24 | 2.73 | 5.33 |
| all | 138 | 0.58 | 1.86 | 2.52 | 10.55 |

Pooled MAD: 7.78 kJ/mol.

### pbe0-d3bj/def2-qzvp

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| BHPERI | 26 | -3.01 | 3.25 | 3.51 | 5.88 |
| BH76 | 20 | -2.85 | 3.01 | 3.30 | 5.39 |
| BHDIV10 | 10 | -4.25 | 4.79 | 5.28 | 7.83 |
| BHROT27 | 27 | 0.55 | 0.58 | 0.77 | 1.46 |
| PX13 | 13 | -6.56 | 6.56 | 6.76 | 10.32 |
| WCPT18 | 18 | -4.37 | 4.37 | 5.07 | 9.88 |
| all | 114 | -2.87 | 3.27 | 4.07 | 10.32 |

Pooled MAD: 13.66 kJ/mol.

### b3lyp-d3bj/def2-tzvp

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| BHPERI | 26 | -1.16 | 1.33 | 1.62 | 3.87 |
| BH76 | 20 | -5.67 | 5.72 | 6.62 | 10.76 |
| BHDIV10 | 10 | -2.20 | 3.25 | 3.90 | 6.14 |
| BHROT27 | 27 | 0.45 | 0.49 | 0.65 | 1.57 |
| PX13 | 13 | -5.96 | 5.96 | 6.17 | 9.66 |
| WCPT18 | 18 | -3.20 | 3.33 | 4.21 | 7.85 |
| all | 114 | -2.53 | 2.91 | 4.11 | 10.76 |

Pooled MAD: 12.18 kJ/mol.

### pbe0-d3bj/def2-tzvp

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| BHPERI | 26 | -3.23 | 3.49 | 3.74 | 6.16 |
| BH76 | 20 | -4.29 | 4.56 | 5.16 | 8.93 |
| BHDIV10 | 10 | -4.26 | 4.79 | 5.26 | 7.68 |
| BHROT27 | 27 | 0.62 | 0.65 | 0.81 | 1.69 |
| PX13 | 13 | -7.92 | 7.92 | 8.20 | 13.01 |
| WCPT18 | 18 | -5.20 | 5.20 | 6.07 | 11.21 |
| all | 114 | -3.44 | 3.89 | 4.89 | 13.01 |

Pooled MAD: 16.29 kJ/mol.

### wb97x-v/def2-tzvp

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| BHPERI | 26 | 1.81 | 1.97 | 2.67 | 9.56 |
| BH76 | 20 | -2.07 | 2.68 | 3.55 | 6.91 |
| BHDIV10 | 10 | -0.11 | 0.92 | 1.18 | 2.43 |
| BHROT27 | 27 | 0.24 | 0.37 | 0.47 | 0.88 |
| PX13 | 13 | -3.96 | 3.96 | 4.35 | 6.78 |
| WCPT18 | 18 | -1.07 | 2.50 | 3.12 | 7.40 |
| all | 114 | -0.52 | 1.94 | 2.78 | 9.56 |

Pooled MAD: 8.10 kJ/mol.

### hf/def2-tzvp

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| BHPERI | 26 | 21.39 | 21.39 | 22.13 | 29.62 |
| BH76 | 20 | 6.15 | 6.37 | 8.29 | 19.09 |
| BHDIV10 | 10 | 13.58 | 13.68 | 15.92 | 30.82 |
| BHROT27 | 27 | 0.57 | 0.75 | 0.99 | 2.36 |
| PX13 | 13 | 17.27 | 17.27 | 17.63 | 24.47 |
| WCPT18 | 18 | 16.01 | 16.01 | 16.28 | 23.88 |
| all | 114 | 11.78 | 11.87 | 14.95 | 30.82 |

Pooled MAD: 49.66 kJ/mol.

### pbe0-d3bj/def2-qzvpd

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| BH76 | 20 | -1.58 | 1.68 | 2.04 | 4.61 |
| all | 20 | -1.58 | 1.68 | 2.04 | 4.61 |

Pooled MAD: 7.04 kJ/mol.

### b3lyp-d3bj/def2-tzvpd

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| BH76 | 20 | -2.83 | 2.88 | 3.11 | 4.71 |
| all | 20 | -2.83 | 2.88 | 3.11 | 4.71 |

Pooled MAD: 12.04 kJ/mol.

### pbe0-d3bj/def2-tzvpd

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| BH76 | 20 | -1.66 | 1.77 | 2.11 | 4.63 |
| all | 20 | -1.66 | 1.77 | 2.11 | 4.63 |

Pooled MAD: 7.39 kJ/mol.

### wb97x-v/def2-tzvpd

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| BH76 | 20 | 0.57 | 0.86 | 1.04 | 2.13 |
| all | 20 | 0.57 | 0.86 | 1.04 | 2.13 |

Pooled MAD: 3.58 kJ/mol.

### hf/def2-tzvpd

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| BH76 | 20 | 7.76 | 7.81 | 9.39 | 19.12 |
| all | 20 | 7.76 | 7.81 | 9.39 | 19.12 |

Pooled MAD: 32.69 kJ/mol.

## Appendix: every compared value

### BHPERI, r2scan-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | Cyclobutene TS1 | 35.300 | 34.163 | -1.137 | 34.15 |
| 2 | cis-1,3,5-Hexatriene TS2 | 30.800 | 27.022 | -3.778 | 27.02 |
| 3 | ortho-xylylene TS3 | 28.100 | 25.890 | -2.210 | 25.90 |
| 4 | 1,3-Pentadiene TS4 | 39.700 | 33.408 | -6.292 | 33.40 |
| 5 | 1,3-Cyclopentadiene TS5 | 28.300 | 24.887 | -3.413 | 24.89 |
| 6 | 1,5-Hexadiene TS6 | 35.800 | 28.790 | -7.010 | 28.80 |
| 7 | 1,3-Butadiene Ethylene TS7 | 22.300 | 15.097 | -7.203 | 15.11 |
| 8 | 1,3-Cyclopentadiene Ethylene TS8 | 18.000 | 11.805 | -6.195 | 11.81 |
| 9 | 1,3-Cyclopentadiene TS11 | 14.500 | 7.981 | -6.519 | 7.99 |
| 10 | Cis-triscyclopropacyclohexane TS9 | 26.400 | 23.593 | -2.807 | 23.59 |
| 11 | 13r_1 13_c2h4 13ts_1a | 27.600 | 21.840 | -5.760 | 21.86 |
| 12 | 13r_2 13_c2h4 13ts_2a | 20.000 | 15.357 | -4.643 | 15.37 |
| 13 | 13r_3 13_c2h4 13ts_3a | 13.800 | 10.191 | -3.609 | 10.21 |
| 14 | 13r_4 13_c2h4 13ts_4a | 11.800 | 6.734 | -5.066 | 6.75 |
| 15 | 13r_5 13_c2h4 13ts_5a | 6.500 | 3.345 | -3.155 | 3.35 |
| 16 | 13r_6 13_c2h4 13ts_6a | 4.700 | 2.156 | -2.544 | 2.17 |
| 17 | 13r_7 13_c2h4 13ts_7a | 13.100 | 8.026 | -5.074 | 8.03 |
| 18 | 13r_8 13_c2h4 13ts_8a | 5.900 | 1.638 | -4.262 | 1.65 |
| 19 | 13r_9 13_c2h4 13ts_9a | 0.500 | -2.883 | -3.383 | -2.88 |
| 20 | 02r 00r 02ts | 18.100 | 11.656 | -6.444 | 11.67 |
| 21 | 03r 00r 03ts | 16.600 | 9.573 | -7.027 | 9.59 |
| 22 | 04r 00r 04ts | 22.900 | 17.385 | -5.515 | 17.40 |
| 23 | 05r 00r 06ts | 27.800 | 22.845 | -4.955 | 22.84 |
| 24 | 07r 00r 07ts | 21.300 | 16.528 | -4.772 | 16.55 |
| 25 | 07r 00r 08ts | 21.600 | 16.368 | -5.232 | 16.38 |
| 26 | 09r 00r 09ts | 31.300 | 26.685 | -4.615 | 26.71 |

### BH76, r2scan-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 13 | f- ch3f fch3fts | -0.600 | -11.759 | -11.159 | -11.76 |
| 14 | ch3f f- fch3fts | -0.600 | -11.759 | -11.159 | -11.76 |
| 15 | fch3fcomp fch3fts | 13.400 | 6.520 | -6.880 | 6.53 |
| 16 | fch3fcomp fch3fts | 13.400 | 6.520 | -6.880 | 6.53 |
| 17 | cl- ch3cl clch3clts | 2.500 | -8.303 | -10.803 | -8.29 |
| 18 | ch3cl cl- clch3clts | 2.500 | -8.303 | -10.803 | -8.29 |
| 19 | clch3clcomp clch3clts | 13.500 | 5.203 | -8.297 | 5.22 |
| 20 | clch3clcomp clch3clts | 13.500 | 5.203 | -8.297 | 5.22 |
| 21 | f- ch3cl fch3clts | -12.300 | -26.554 | -14.254 | -26.54 |
| 22 | cl- ch3f fch3clts | 19.800 | 14.686 | -5.114 | 14.67 |
| 23 | fch3clcomp1 fch3clts | 3.500 | -3.882 | -7.382 | -3.87 |
| 24 | fch3clcomp2 fch3clts | 29.600 | 25.986 | -3.614 | 25.98 |
| 25 | oh- ch3f hoch3fts | -2.700 | -15.001 | -12.301 | -15.00 |
| 26 | ch3oh f- hoch3fts | 17.600 | 6.483 | -11.117 | 6.49 |
| 27 | hoch3fcomp2 hoch3fts | 11.000 | 1.869 | -9.131 | 1.88 |
| 28 | hoch3fcomp1 hoch3fts | 47.700 | 43.748 | -3.952 | 43.76 |
| 37 | hcn hcnts | 48.100 | 47.109 | -0.991 | 47.11 |
| 38 | hnc hcnts | 33.000 | 32.197 | -0.803 | 32.21 |
| 75 | C5H8 RKT22 | 39.700 | 33.401 | -6.299 | 33.41 |
| 76 | C5H8 RKT22 | 39.700 | 33.401 | -6.299 | 33.41 |

### BHDIV10, r2scan-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | ed1 ts1 | 25.650 | 18.342 | -7.308 | 18.35 |
| 2 | ed2 ts2 | 56.900 | 61.714 | 4.814 | 61.71 |
| 3 | ed3 ts3 | 36.530 | 29.348 | -7.182 | 29.38 |
| 4 | ed4 ts4 | 96.170 | 88.475 | -7.695 | 88.48 |
| 5 | ed5 ts5 | 15.940 | 10.417 | -5.523 | 10.42 |
| 6 | ed6 ts6 | 13.640 | 9.964 | -3.676 | 9.97 |
| 7 | ed7 ts7 | 27.490 | 25.866 | -1.624 | 25.87 |
| 8 | ed8 ts8 | 50.240 | 40.163 | -10.077 | 40.16 |
| 9 | ed9 ts9 | 65.840 | 61.884 | -3.956 | 61.90 |
| 10 | ed10 ts10 | 64.930 | 65.041 | 0.111 | 65.03 |

### BHROT27, r2scan-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | ethane_st ethane_ecl | 2.730 | 2.734 | 0.004 | 2.73 |
| 2 | tmethane_60 tmethane_0 | 7.010 | 7.445 | 0.435 | 7.43 |
| 3 | tmethane_60 tmethane_120 | 3.460 | 3.661 | 0.201 | 3.63 |
| 4 | tmethane_180 tmethane_120 | 3.720 | 3.753 | 0.033 | 3.75 |
| 5 | methanol_st methanol_ecl | 1.010 | 1.258 | 0.248 | 1.26 |
| 6 | methylamine_st methylamine_ecl | 2.280 | 2.798 | 0.518 | 2.80 |
| 7 | h2o2 h2o2_trans | 1.010 | 1.051 | 0.041 | 1.05 |
| 8 | h2o2 h2o2_cis | 7.170 | 7.266 | 0.096 | 7.27 |
| 9 | h2s2 h2s2_trans | 5.790 | 5.991 | 0.201 | 5.99 |
| 10 | h2s2 h2s2_cis | 8.030 | 8.045 | 0.015 | 8.04 |
| 11 | n2h4_st1 n2h4_ecl1 | 1.620 | 1.818 | 0.198 | 1.82 |
| 12 | n2h4_st1 n2h4_ecl2 | 8.410 | 8.466 | 0.056 | 8.46 |
| 13 | nh2oh_st1 nh2oh_ecl | 6.910 | 6.968 | 0.058 | 6.97 |
| 14 | nh2oh_st2 nh2oh_ecl | 2.680 | 2.905 | 0.225 | 2.91 |
| 15 | acetamide_RC acetamide_TS1 | 17.240 | 18.867 | 1.627 | 18.87 |
| 16 | acetamide_RC acetamide_TS2 | 14.520 | 16.132 | 1.612 | 16.13 |
| 17 | biphenyl biphenyl_TS | 2.100 | 2.520 | 0.420 | 2.52 |
| 18 | bifuran_anti bifuran_TS | 3.890 | 5.651 | 1.761 | 5.65 |
| 19 | bifuran_syn bifuran_TS | 2.090 | 3.835 | 1.745 | 3.84 |
| 20 | bithiophene_anti bithiophene_TS | 1.780 | 2.482 | 0.702 | 2.48 |
| 21 | bithiophene_syn bithiophene_TS | 1.390 | 2.228 | 0.838 | 2.23 |
| 22 | butadiene_strans butadiene_TS | 6.300 | 7.692 | 1.392 | 7.69 |
| 23 | butadiene_scis butadiene_TS | 3.350 | 4.066 | 0.716 | 4.06 |
| 24 | ethylthiourea_180 ethylthiourea_TS1 | 10.360 | 11.026 | 0.666 | 11.03 |
| 25 | ethylthiourea_0 ethylthiourea_TS1 | 10.240 | 11.065 | 0.825 | 11.06 |
| 26 | ethylthiourea_180 ethylthiourea_TS2 | 17.200 | 17.892 | 0.692 | 17.89 |
| 27 | ethylthiourea_0 ethylthiourea_TS2 | 17.080 | 17.931 | 0.851 | 17.92 |

### PX13, r2scan-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | nh3_2 nh3_2_ts | 59.300 | 57.849 | -1.451 | 57.85 |
| 2 | nh3_3 nh3_3_ts | 46.900 | 42.643 | -4.257 | 42.62 |
| 3 | nh3_4 nh3_4_ts | 48.400 | 44.845 | -3.555 | 44.58 |
| 4 | h2o_2 h2o_2_ts | 48.600 | 43.928 | -4.672 | 43.93 |
| 5 | h2o_3 h2o_3_ts | 29.800 | 24.239 | -5.561 | 24.24 |
| 6 | h2o_4 h2o_4_ts | 26.600 | 19.149 | -7.451 | 19.15 |
| 7 | h2o_5 h2o_5_ts | 30.100 | 20.555 | -9.545 | 20.55 |
| 8 | h2o_6 h2o_6_ts | 35.100 | 23.679 | -11.421 | 23.67 |
| 9 | hf_2 hf_2_ts | 42.300 | 36.853 | -5.447 | 36.85 |
| 10 | hf_3 hf_3_ts | 20.700 | 15.142 | -5.558 | 15.13 |
| 11 | hf_4 hf_4_ts | 14.700 | 7.707 | -6.993 | 7.72 |
| 12 | hf_5 hf_5_ts | 14.600 | 6.173 | -8.427 | 6.17 |
| 13 | hf_6 hf_6_ts | 16.600 | 6.589 | -10.011 | 6.58 |

### WCPT18, r2scan-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | reac1 ts1 | 36.760 | 35.599 | -1.161 | 35.60 |
| 2 | reac2 ts2 | 36.210 | 34.355 | -1.855 | 34.36 |
| 3 | reac3 ts3 | 60.950 | 57.305 | -3.645 | 57.31 |
| 4 | reac4 ts4 | 47.520 | 45.914 | -1.606 | 45.91 |
| 5 | reac5 ts5 | 65.680 | 62.736 | -2.944 | 62.75 |
| 6 | reac6 ts6 | 81.240 | 78.125 | -3.115 | 78.12 |
| 7 | reac7 ts7 | 32.000 | 31.232 | -0.768 | 31.24 |
| 8 | reac8 ts8 | 28.970 | 26.845 | -2.125 | 26.86 |
| 9 | reac9 ts9 | 58.800 | 54.464 | -4.336 | 54.48 |
| 10 | reac1 h2o ts1h2o | 5.400 | 1.397 | -4.003 | 1.40 |
| 11 | reac2 h2o ts2h2o | 2.680 | -1.686 | -4.366 | -1.68 |
| 12 | reac3 h2o ts3h2o | 28.780 | 20.248 | -8.532 | 20.26 |
| 13 | reac4 h2o ts4h2o | 8.680 | 6.326 | -2.354 | 6.32 |
| 14 | reac5 h2o ts5h2o | 33.890 | 26.684 | -7.206 | 26.69 |
| 15 | reac6 h2o ts6h2o | 59.630 | 48.443 | -11.187 | 48.45 |
| 16 | reac7 h2o ts7h2o | 5.830 | 1.054 | -4.776 | 1.06 |
| 17 | reac8 h2o ts8h2o | 3.540 | -2.270 | -5.810 | -2.26 |
| 18 | reac9 h2o ts9h2o | 33.220 | 23.531 | -9.689 | 23.55 |

### INV24, r2scan-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | H2O H2O_TS | 31.700 | 31.665 | -0.035 | 31.67 |
| 2 | H2S H2S_TS | 69.300 | 68.331 | -0.969 | 68.35 |
| 3 | SO2 SO2_TS | 60.600 | 65.429 | 4.829 | 65.45 |
| 4 | Ether Ether_TS | 37.000 | 37.146 | 0.146 | 37.13 |
| 5 | Thioether Thioether_TS | 74.200 | 72.960 | -1.240 | 72.95 |
| 6 | NMe3 NMe3_TS | 9.700 | 9.197 | -0.503 | 9.19 |
| 7 | NCl3 NCl3_TS | 18.900 | 24.980 | 6.080 | 24.92 |
| 8 | PMe3 PMe3_TS | 43.200 | 42.220 | -0.980 | 42.22 |
| 9 | PCl3 PCl3_TS | 79.700 | n/a | n/a | n/a |
| 10 | PH2Ph PH2Ph_TS | 31.200 | 29.773 | -1.427 | 29.77 |
| 11 | PPh3 PPh3_TS | 29.300 | 24.686 | -4.614 | 24.63 |
| 12 | Dibenzocycloheptene Dibenzocycloheptene_TS | 10.300 | 10.571 | 0.271 | 10.53 |
| 13 | Tetrahelicene Tetrahelicene_TS | 4.500 | 5.209 | 0.709 | 5.18 |
| 14 | Pentahelicene Pentahelicene_TS | 24.700 | 25.402 | 0.702 | 25.38 |
| 15 | Hexahelicene Hexahelicene_TS | 37.600 | 37.787 | 0.187 | 37.78 |
| 16 | Dibenzocarbazole Dibenzocarbazole_TS | 4.100 | 4.735 | 0.635 | 4.72 |
| 17 | Methinecyanine Methinecyanine_TS | 13.100 | 13.924 | 0.824 | 13.86 |
| 18 | Corannulene Corannulene_TS | 11.200 | 13.068 | 1.868 | 13.02 |
| 19 | BN_Corannulene BN_Corannulene_TS | 6.200 | 6.875 | 0.675 | 6.87 |
| 20 | Sumanene Sumanene_TS | 21.300 | 22.345 | 1.045 | 21.69 |
| 21 | Triazasumanene Triazasumanene_TS | 42.300 | 43.924 | 1.624 | 43.85 |
| 22 | BN_Sumanene BN_Sumanene_TS | 27.200 | 28.370 | 1.170 | 28.41 |
| 23 | Tetrabenzopyracylene Tetrabenzopyracylene_TS | 8.400 | 9.764 | 1.364 | 9.70 |
| 24 | Triindenotriphenylene Triindenotriphenylene_TS | 68.600 | 74.092 | 5.492 | 73.84 |

### BHPERI, wb97x-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | Cyclobutene TS1 | 35.300 | 39.903 | 4.603 | n/a |
| 2 | cis-1,3,5-Hexatriene TS2 | 30.800 | 31.612 | 0.812 | n/a |
| 3 | ortho-xylylene TS3 | 28.100 | 30.252 | 2.152 | n/a |
| 4 | 1,3-Pentadiene TS4 | 39.700 | 41.288 | 1.588 | n/a |
| 5 | 1,3-Cyclopentadiene TS5 | 28.300 | 28.753 | 0.453 | n/a |
| 6 | 1,5-Hexadiene TS6 | 35.800 | 41.008 | 5.208 | n/a |
| 7 | 1,3-Butadiene Ethylene TS7 | 22.300 | 24.384 | 2.084 | n/a |
| 8 | 1,3-Cyclopentadiene Ethylene TS8 | 18.000 | 20.484 | 2.484 | n/a |
| 9 | 1,3-Cyclopentadiene TS11 | 14.500 | 19.410 | 4.910 | n/a |
| 10 | Cis-triscyclopropacyclohexane TS9 | 26.400 | 36.949 | 10.549 | n/a |
| 11 | 13r_1 13_c2h4 13ts_1a | 27.600 | 28.718 | 1.118 | n/a |
| 12 | 13r_2 13_c2h4 13ts_2a | 20.000 | 21.492 | 1.492 | n/a |
| 13 | 13r_3 13_c2h4 13ts_3a | 13.800 | 16.182 | 2.382 | n/a |
| 14 | 13r_4 13_c2h4 13ts_4a | 11.800 | 14.827 | 3.027 | n/a |
| 15 | 13r_5 13_c2h4 13ts_5a | 6.500 | 8.405 | 1.905 | n/a |
| 16 | 13r_6 13_c2h4 13ts_6a | 4.700 | 7.489 | 2.789 | n/a |
| 17 | 13r_7 13_c2h4 13ts_7a | 13.100 | 13.960 | 0.860 | n/a |
| 18 | 13r_8 13_c2h4 13ts_8a | 5.900 | 6.526 | 0.626 | n/a |
| 19 | 13r_9 13_c2h4 13ts_9a | 0.500 | 0.572 | 0.072 | n/a |
| 20 | 02r 00r 02ts | 18.100 | 20.637 | 2.537 | n/a |
| 21 | 03r 00r 03ts | 16.600 | 19.320 | 2.720 | n/a |
| 22 | 04r 00r 04ts | 22.900 | 25.062 | 2.162 | n/a |
| 23 | 05r 00r 06ts | 27.800 | 30.240 | 2.440 | n/a |
| 24 | 07r 00r 07ts | 21.300 | 23.854 | 2.554 | n/a |
| 25 | 07r 00r 08ts | 21.600 | 24.176 | 2.576 | n/a |
| 26 | 09r 00r 09ts | 31.300 | 33.962 | 2.662 | n/a |

### BH76, wb97x-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 13 | f- ch3f fch3fts | -0.600 | -5.352 | -4.752 | n/a |
| 14 | ch3f f- fch3fts | -0.600 | -5.352 | -4.752 | n/a |
| 15 | fch3fcomp fch3fts | 13.400 | 12.062 | -1.338 | n/a |
| 16 | fch3fcomp fch3fts | 13.400 | 12.062 | -1.338 | n/a |
| 17 | cl- ch3cl clch3clts | 2.500 | 2.928 | 0.428 | n/a |
| 18 | ch3cl cl- clch3clts | 2.500 | 2.928 | 0.428 | n/a |
| 19 | clch3clcomp clch3clts | 13.500 | 14.082 | 0.582 | n/a |
| 20 | clch3clcomp clch3clts | 13.500 | 14.082 | 0.582 | n/a |
| 21 | f- ch3cl fch3clts | -12.300 | -17.414 | -5.114 | n/a |
| 22 | cl- ch3f fch3clts | 19.800 | 23.137 | 3.337 | n/a |
| 23 | fch3clcomp1 fch3clts | 3.500 | 1.719 | -1.781 | n/a |
| 24 | fch3clcomp2 fch3clts | 29.600 | 33.440 | 3.840 | n/a |
| 25 | oh- ch3f hoch3fts | -2.700 | -7.728 | -5.028 | n/a |
| 26 | ch3oh f- hoch3fts | 17.600 | 14.934 | -2.666 | n/a |
| 27 | hoch3fcomp2 hoch3fts | 11.000 | 9.269 | -1.731 | n/a |
| 28 | hoch3fcomp1 hoch3fts | 47.700 | 51.296 | 3.596 | n/a |
| 37 | hcn hcnts | 48.100 | 45.142 | -2.958 | n/a |
| 38 | hnc hcnts | 33.000 | 33.943 | 0.943 | n/a |
| 75 | C5H8 RKT22 | 39.700 | 41.201 | 1.501 | n/a |
| 76 | C5H8 RKT22 | 39.700 | 41.201 | 1.501 | n/a |

### BHDIV10, wb97x-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | ed1 ts1 | 25.650 | 25.776 | 0.126 | n/a |
| 2 | ed2 ts2 | 56.900 | 56.154 | -0.746 | n/a |
| 3 | ed3 ts3 | 36.530 | 37.356 | 0.826 | n/a |
| 4 | ed4 ts4 | 96.170 | 99.406 | 3.236 | n/a |
| 5 | ed5 ts5 | 15.940 | 16.281 | 0.341 | n/a |
| 6 | ed6 ts6 | 13.640 | 13.493 | -0.147 | n/a |
| 7 | ed7 ts7 | 27.490 | 27.391 | -0.099 | n/a |
| 8 | ed8 ts8 | 50.240 | 52.999 | 2.759 | n/a |
| 9 | ed9 ts9 | 65.840 | 67.735 | 1.895 | n/a |
| 10 | ed10 ts10 | 64.930 | 64.359 | -0.571 | n/a |

### BHROT27, wb97x-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | ethane_st ethane_ecl | 2.730 | 2.739 | 0.009 | n/a |
| 2 | tmethane_60 tmethane_0 | 7.010 | 7.280 | 0.270 | n/a |
| 3 | tmethane_60 tmethane_120 | 3.460 | 3.514 | 0.054 | n/a |
| 4 | tmethane_180 tmethane_120 | 3.720 | 3.662 | -0.058 | n/a |
| 5 | methanol_st methanol_ecl | 1.010 | 0.971 | -0.039 | n/a |
| 6 | methylamine_st methylamine_ecl | 2.280 | 2.353 | 0.073 | n/a |
| 7 | h2o2 h2o2_trans | 1.010 | 0.961 | -0.049 | n/a |
| 8 | h2o2 h2o2_cis | 7.170 | 7.639 | 0.469 | n/a |
| 9 | h2s2 h2s2_trans | 5.790 | 5.676 | -0.114 | n/a |
| 10 | h2s2 h2s2_cis | 8.030 | 7.847 | -0.183 | n/a |
| 11 | n2h4_st1 n2h4_ecl1 | 1.620 | 1.627 | 0.007 | n/a |
| 12 | n2h4_st1 n2h4_ecl2 | 8.410 | 9.768 | 1.358 | n/a |
| 13 | nh2oh_st1 nh2oh_ecl | 6.910 | 7.483 | 0.573 | n/a |
| 14 | nh2oh_st2 nh2oh_ecl | 2.680 | 2.997 | 0.317 | n/a |
| 15 | acetamide_RC acetamide_TS1 | 17.240 | 18.592 | 1.352 | n/a |
| 16 | acetamide_RC acetamide_TS2 | 14.520 | 15.140 | 0.620 | n/a |
| 17 | biphenyl biphenyl_TS | 2.100 | 2.914 | 0.814 | n/a |
| 18 | bifuran_anti bifuran_TS | 3.890 | 3.947 | 0.057 | n/a |
| 19 | bifuran_syn bifuran_TS | 2.090 | 2.090 | 0.000 | n/a |
| 20 | bithiophene_anti bithiophene_TS | 1.780 | 1.050 | -0.730 | n/a |
| 21 | bithiophene_syn bithiophene_TS | 1.390 | 0.509 | -0.881 | n/a |
| 22 | butadiene_strans butadiene_TS | 6.300 | 5.577 | -0.723 | n/a |
| 23 | butadiene_scis butadiene_TS | 3.350 | 2.880 | -0.470 | n/a |
| 24 | ethylthiourea_180 ethylthiourea_TS1 | 10.360 | 11.264 | 0.904 | n/a |
| 25 | ethylthiourea_0 ethylthiourea_TS1 | 10.240 | 11.369 | 1.129 | n/a |
| 26 | ethylthiourea_180 ethylthiourea_TS2 | 17.200 | 18.449 | 1.249 | n/a |
| 27 | ethylthiourea_0 ethylthiourea_TS2 | 17.080 | 18.554 | 1.474 | n/a |

### PX13, wb97x-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | nh3_2 nh3_2_ts | 59.300 | 60.780 | 1.480 | n/a |
| 2 | nh3_3 nh3_3_ts | 46.900 | 47.378 | 0.478 | n/a |
| 3 | nh3_4 nh3_4_ts | 48.400 | 48.875 | 0.475 | n/a |
| 4 | h2o_2 h2o_2_ts | 48.600 | 48.540 | -0.060 | n/a |
| 5 | h2o_3 h2o_3_ts | 29.800 | 28.276 | -1.524 | n/a |
| 6 | h2o_4 h2o_4_ts | 26.600 | 24.086 | -2.514 | n/a |
| 7 | h2o_5 h2o_5_ts | 30.100 | 26.758 | -3.342 | n/a |
| 8 | h2o_6 h2o_6_ts | 35.100 | 31.108 | -3.992 | n/a |
| 9 | hf_2 hf_2_ts | 42.300 | 40.625 | -1.675 | n/a |
| 10 | hf_3 hf_3_ts | 20.700 | 18.150 | -2.550 | n/a |
| 11 | hf_4 hf_4_ts | 14.700 | 11.414 | -3.286 | n/a |
| 12 | hf_5 hf_5_ts | 14.600 | 10.538 | -4.062 | n/a |
| 13 | hf_6 hf_6_ts | 16.600 | 11.677 | -4.923 | n/a |

### WCPT18, wb97x-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | reac1 ts1 | 36.760 | 37.975 | 1.215 | n/a |
| 2 | reac2 ts2 | 36.210 | 36.922 | 0.712 | n/a |
| 3 | reac3 ts3 | 60.950 | 60.951 | 0.001 | n/a |
| 4 | reac4 ts4 | 47.520 | 49.535 | 2.015 | n/a |
| 5 | reac5 ts5 | 65.680 | 68.112 | 2.432 | n/a |
| 6 | reac6 ts6 | 81.240 | 89.660 | 8.420 | n/a |
| 7 | reac7 ts7 | 32.000 | 35.005 | 3.005 | n/a |
| 8 | reac8 ts8 | 28.970 | 31.666 | 2.696 | n/a |
| 9 | reac9 ts9 | 58.800 | 60.943 | 2.143 | n/a |
| 10 | reac1 h2o ts1h2o | 5.400 | 3.897 | -1.503 | n/a |
| 11 | reac2 h2o ts2h2o | 2.680 | 0.847 | -1.833 | n/a |
| 12 | reac3 h2o ts3h2o | 28.780 | 26.256 | -2.524 | n/a |
| 13 | reac4 h2o ts4h2o | 8.680 | 8.370 | -0.310 | n/a |
| 14 | reac5 h2o ts5h2o | 33.890 | 32.557 | -1.333 | n/a |
| 15 | reac6 h2o ts6h2o | 59.630 | 58.705 | -0.925 | n/a |
| 16 | reac7 h2o ts7h2o | 5.830 | 5.607 | -0.223 | n/a |
| 17 | reac8 h2o ts8h2o | 3.540 | 2.702 | -0.838 | n/a |
| 18 | reac9 h2o ts9h2o | 33.220 | 32.756 | -0.464 | n/a |

### INV24, wb97x-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | H2O H2O_TS | 31.700 | 28.872 | -2.828 | n/a |
| 2 | H2S H2S_TS | 69.300 | 72.663 | 3.363 | n/a |
| 3 | SO2 SO2_TS | 60.600 | 65.108 | 4.508 | n/a |
| 4 | Ether Ether_TS | 37.000 | 33.615 | -3.385 | n/a |
| 5 | Thioether Thioether_TS | 74.200 | 78.378 | 4.178 | n/a |
| 6 | NMe3 NMe3_TS | 9.700 | 7.745 | -1.955 | n/a |
| 7 | NCl3 NCl3_TS | 18.900 | 13.571 | -5.329 | n/a |
| 8 | PMe3 PMe3_TS | 43.200 | 44.898 | 1.698 | n/a |
| 9 | PCl3 PCl3_TS | 79.700 | 84.720 | 5.020 | n/a |
| 10 | PH2Ph PH2Ph_TS | 31.200 | 33.990 | 2.790 | n/a |
| 11 | PPh3 PPh3_TS | 29.300 | 33.074 | 3.774 | n/a |
| 12 | Dibenzocycloheptene Dibenzocycloheptene_TS | 10.300 | 10.581 | 0.281 | n/a |
| 13 | Tetrahelicene Tetrahelicene_TS | 4.500 | 5.057 | 0.557 | n/a |
| 14 | Pentahelicene Pentahelicene_TS | 24.700 | 26.417 | 1.717 | n/a |
| 15 | Hexahelicene Hexahelicene_TS | 37.600 | 39.517 | 1.917 | n/a |
| 16 | Dibenzocarbazole Dibenzocarbazole_TS | 4.100 | 4.770 | 0.670 | n/a |
| 17 | Methinecyanine Methinecyanine_TS | 13.100 | 14.642 | 1.542 | n/a |
| 18 | Corannulene Corannulene_TS | 11.200 | 11.266 | 0.066 | n/a |
| 19 | BN_Corannulene BN_Corannulene_TS | 6.200 | 6.869 | 0.669 | n/a |
| 20 | Sumanene Sumanene_TS | 21.300 | 21.464 | 0.164 | n/a |
| 21 | Triazasumanene Triazasumanene_TS | 42.300 | 44.153 | 1.853 | n/a |
| 22 | BN_Sumanene BN_Sumanene_TS | 27.200 | 30.410 | 3.210 | n/a |
| 23 | Tetrabenzopyracylene Tetrabenzopyracylene_TS | 8.400 | 8.022 | -0.378 | n/a |
| 24 | Triindenotriphenylene Triindenotriphenylene_TS | 68.600 | 70.556 | 1.956 | n/a |

### BHPERI, pbe0-d3bj/def2-qzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | Cyclobutene TS1 | 35.300 | 36.675 | 1.375 | 36.67 |
| 2 | cis-1,3,5-Hexatriene TS2 | 30.800 | 27.565 | -3.235 | 27.50 |
| 3 | ortho-xylylene TS3 | 28.100 | 25.924 | -2.176 | 25.92 |
| 4 | 1,3-Pentadiene TS4 | 39.700 | 35.244 | -4.456 | 35.18 |
| 5 | 1,3-Cyclopentadiene TS5 | 28.300 | 24.510 | -3.790 | 24.45 |
| 6 | 1,5-Hexadiene TS6 | 35.800 | 32.500 | -3.300 | 32.46 |
| 7 | 1,3-Butadiene Ethylene TS7 | 22.300 | 16.561 | -5.739 | 16.51 |
| 8 | 1,3-Cyclopentadiene Ethylene TS8 | 18.000 | 13.451 | -4.549 | 13.44 |
| 9 | 1,3-Cyclopentadiene TS11 | 14.500 | 10.876 | -3.624 | 10.86 |
| 10 | Cis-triscyclopropacyclohexane TS9 | 26.400 | 28.123 | 1.723 | 28.08 |
| 11 | 13r_1 13_c2h4 13ts_1a | 27.600 | 24.741 | -2.859 | 24.67 |
| 12 | 13r_2 13_c2h4 13ts_2a | 20.000 | 17.179 | -2.821 | 17.12 |
| 13 | 13r_3 13_c2h4 13ts_3a | 13.800 | 12.249 | -1.551 | 12.19 |
| 14 | 13r_4 13_c2h4 13ts_4a | 11.800 | 11.032 | -0.768 | 10.99 |
| 15 | 13r_5 13_c2h4 13ts_5a | 6.500 | 4.894 | -1.606 | 4.87 |
| 16 | 13r_6 13_c2h4 13ts_6a | 4.700 | 3.423 | -1.277 | 3.40 |
| 17 | 13r_7 13_c2h4 13ts_7a | 13.100 | 9.768 | -3.332 | 9.72 |
| 18 | 13r_8 13_c2h4 13ts_8a | 5.900 | 2.565 | -3.335 | 2.55 |
| 19 | 13r_9 13_c2h4 13ts_9a | 0.500 | -2.192 | -2.692 | -2.22 |
| 20 | 02r 00r 02ts | 18.100 | 13.379 | -4.721 | 13.36 |
| 21 | 03r 00r 03ts | 16.600 | 10.724 | -5.876 | 10.73 |
| 22 | 04r 00r 04ts | 22.900 | 18.736 | -4.164 | 18.76 |
| 23 | 05r 00r 06ts | 27.800 | 24.382 | -3.418 | 24.39 |
| 24 | 07r 00r 07ts | 21.300 | 17.091 | -4.209 | 17.08 |
| 25 | 07r 00r 08ts | 21.600 | 17.191 | -4.409 | 17.18 |
| 26 | 09r 00r 09ts | 31.300 | 27.779 | -3.521 | 27.78 |

### BH76, pbe0-d3bj/def2-qzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 13 | f- ch3f fch3fts | -0.600 | -4.656 | -4.056 | -4.68 |
| 14 | ch3f f- fch3fts | -0.600 | -4.656 | -4.056 | -4.68 |
| 15 | fch3fcomp fch3fts | 13.400 | 11.004 | -2.396 | 10.98 |
| 16 | fch3fcomp fch3fts | 13.400 | 11.004 | -2.396 | 10.98 |
| 17 | cl- ch3cl clch3clts | 2.500 | -0.681 | -3.181 | -0.69 |
| 18 | ch3cl cl- clch3clts | 2.500 | -0.681 | -3.181 | -0.69 |
| 19 | clch3clcomp clch3clts | 13.500 | 10.772 | -2.728 | 10.75 |
| 20 | clch3clcomp clch3clts | 13.500 | 10.772 | -2.728 | 10.75 |
| 21 | f- ch3cl fch3clts | -12.300 | -17.486 | -5.186 | -17.51 |
| 22 | cl- ch3f fch3clts | 19.800 | 18.506 | -1.294 | 18.50 |
| 23 | fch3clcomp1 fch3clts | 3.500 | 1.021 | -2.479 | 1.00 |
| 24 | fch3clcomp2 fch3clts | 29.600 | 28.352 | -1.248 | 28.33 |
| 25 | oh- ch3f hoch3fts | -2.700 | -8.087 | -5.387 | -8.11 |
| 26 | ch3oh f- hoch3fts | 17.600 | 14.305 | -3.295 | 14.26 |
| 27 | hoch3fcomp2 hoch3fts | 11.000 | 7.167 | -3.833 | 7.13 |
| 28 | hoch3fcomp1 hoch3fts | 47.700 | 49.356 | 1.656 | 49.29 |
| 37 | hcn hcnts | 48.100 | 46.395 | -1.705 | 46.38 |
| 38 | hnc hcnts | 33.000 | 32.757 | -0.243 | 32.75 |
| 75 | C5H8 RKT22 | 39.700 | 35.097 | -4.603 | 35.05 |
| 76 | C5H8 RKT22 | 39.700 | 35.097 | -4.603 | 35.05 |

### BHDIV10, pbe0-d3bj/def2-qzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | ed1 ts1 | 25.650 | 22.367 | -3.283 | 22.40 |
| 2 | ed2 ts2 | 56.900 | 59.603 | 2.703 | 59.61 |
| 3 | ed3 ts3 | 36.530 | 31.849 | -4.681 | 31.83 |
| 4 | ed4 ts4 | 96.170 | 88.338 | -7.832 | 88.33 |
| 5 | ed5 ts5 | 15.940 | 8.347 | -7.593 | 8.35 |
| 6 | ed6 ts6 | 13.640 | 8.724 | -4.916 | 8.71 |
| 7 | ed7 ts7 | 27.490 | 23.480 | -4.010 | 23.45 |
| 8 | ed8 ts8 | 50.240 | 42.636 | -7.604 | 42.58 |
| 9 | ed9 ts9 | 65.840 | 61.257 | -4.583 | 61.23 |
| 10 | ed10 ts10 | 64.930 | 64.223 | -0.707 | 64.20 |

### BHROT27, pbe0-d3bj/def2-qzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | ethane_st ethane_ecl | 2.730 | 2.659 | -0.071 | 2.61 |
| 2 | tmethane_60 tmethane_0 | 7.010 | 7.002 | -0.008 | 6.98 |
| 3 | tmethane_60 tmethane_120 | 3.460 | 3.404 | -0.056 | 3.39 |
| 4 | tmethane_180 tmethane_120 | 3.720 | 3.591 | -0.129 | 3.59 |
| 5 | methanol_st methanol_ecl | 1.010 | 1.024 | 0.014 | 0.98 |
| 6 | methylamine_st methylamine_ecl | 2.280 | 2.530 | 0.250 | 2.51 |
| 7 | h2o2 h2o2_trans | 1.010 | 1.129 | 0.119 | 1.16 |
| 8 | h2o2 h2o2_cis | 7.170 | 7.341 | 0.171 | 7.33 |
| 9 | h2s2 h2s2_trans | 5.790 | 6.197 | 0.407 | 6.22 |
| 10 | h2s2 h2s2_cis | 8.030 | 8.514 | 0.484 | 8.50 |
| 11 | n2h4_st1 n2h4_ecl1 | 1.620 | 1.774 | 0.154 | 1.75 |
| 12 | n2h4_st1 n2h4_ecl2 | 8.410 | 9.006 | 0.596 | 9.00 |
| 13 | nh2oh_st1 nh2oh_ecl | 6.910 | 7.067 | 0.157 | 7.07 |
| 14 | nh2oh_st2 nh2oh_ecl | 2.680 | 3.015 | 0.335 | 2.99 |
| 15 | acetamide_RC acetamide_TS1 | 17.240 | 18.653 | 1.413 | 18.65 |
| 16 | acetamide_RC acetamide_TS2 | 14.520 | 15.939 | 1.419 | 15.94 |
| 17 | biphenyl biphenyl_TS | 2.100 | 2.017 | -0.083 | 2.00 |
| 18 | bifuran_anti bifuran_TS | 3.890 | 5.105 | 1.215 | 5.10 |
| 19 | bifuran_syn bifuran_TS | 2.090 | 3.555 | 1.465 | 3.56 |
| 20 | bithiophene_anti bithiophene_TS | 1.780 | 2.301 | 0.521 | 2.30 |
| 21 | bithiophene_syn bithiophene_TS | 1.390 | 1.884 | 0.494 | 1.89 |
| 22 | butadiene_strans butadiene_TS | 6.300 | 7.072 | 0.772 | 7.07 |
| 23 | butadiene_scis butadiene_TS | 3.350 | 3.700 | 0.350 | 3.71 |
| 24 | ethylthiourea_180 ethylthiourea_TS1 | 10.360 | 11.490 | 1.130 | 11.51 |
| 25 | ethylthiourea_0 ethylthiourea_TS1 | 10.240 | 11.673 | 1.433 | 11.67 |
| 26 | ethylthiourea_180 ethylthiourea_TS2 | 17.200 | 18.235 | 1.035 | 18.23 |
| 27 | ethylthiourea_0 ethylthiourea_TS2 | 17.080 | 18.418 | 1.338 | 18.40 |

### PX13, pbe0-d3bj/def2-qzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | nh3_2 nh3_2_ts | 59.300 | 55.138 | -4.162 | 55.15 |
| 2 | nh3_3 nh3_3_ts | 46.900 | 39.571 | -7.329 | 39.55 |
| 3 | nh3_4 nh3_4_ts | 48.400 | 41.141 | -7.259 | 41.10 |
| 4 | h2o_2 h2o_2_ts | 48.600 | 43.790 | -4.810 | 43.80 |
| 5 | h2o_3 h2o_3_ts | 29.800 | 23.637 | -6.163 | 23.64 |
| 6 | h2o_4 h2o_4_ts | 26.600 | 19.565 | -7.035 | 19.57 |
| 7 | h2o_5 h2o_5_ts | 30.100 | 21.433 | -8.667 | 21.45 |
| 8 | h2o_6 h2o_6_ts | 35.100 | 24.782 | -10.318 | 24.83 |
| 9 | hf_2 hf_2_ts | 42.300 | 37.471 | -4.829 | 37.49 |
| 10 | hf_3 hf_3_ts | 20.700 | 15.186 | -5.514 | 15.21 |
| 11 | hf_4 hf_4_ts | 14.700 | 9.156 | -5.544 | 9.19 |
| 12 | hf_5 hf_5_ts | 14.600 | 8.318 | -6.282 | 8.34 |
| 13 | hf_6 hf_6_ts | 16.600 | 9.204 | -7.396 | 9.22 |

### WCPT18, pbe0-d3bj/def2-qzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | reac1 ts1 | 36.760 | 35.491 | -1.269 | 35.50 |
| 2 | reac2 ts2 | 36.210 | 33.927 | -2.283 | 33.95 |
| 3 | reac3 ts3 | 60.950 | 57.593 | -3.357 | 57.61 |
| 4 | reac4 ts4 | 47.520 | 45.607 | -1.913 | 45.64 |
| 5 | reac5 ts5 | 65.680 | 63.233 | -2.447 | 63.28 |
| 6 | reac6 ts6 | 81.240 | 80.140 | -1.100 | 80.11 |
| 7 | reac7 ts7 | 32.000 | 30.878 | -1.122 | 30.88 |
| 8 | reac8 ts8 | 28.970 | 26.700 | -2.270 | 26.73 |
| 9 | reac9 ts9 | 58.800 | 55.045 | -3.755 | 55.05 |
| 10 | reac1 h2o ts1h2o | 5.400 | 0.518 | -4.882 | 0.58 |
| 11 | reac2 h2o ts2h2o | 2.680 | -3.070 | -5.750 | -3.00 |
| 12 | reac3 h2o ts3h2o | 28.780 | 20.981 | -7.799 | 21.04 |
| 13 | reac4 h2o ts4h2o | 8.680 | 4.190 | -4.490 | 4.28 |
| 14 | reac5 h2o ts5h2o | 33.890 | 27.546 | -6.344 | 27.61 |
| 15 | reac6 h2o ts6h2o | 59.630 | 49.749 | -9.881 | 49.78 |
| 16 | reac7 h2o ts7h2o | 5.830 | 0.516 | -5.314 | 0.55 |
| 17 | reac8 h2o ts8h2o | 3.540 | -2.876 | -6.416 | -2.82 |
| 18 | reac9 h2o ts9h2o | 33.220 | 24.992 | -8.228 | 25.02 |

### BHPERI, b3lyp-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | Cyclobutene TS1 | 35.300 | 32.787 | -2.513 | n/a |
| 2 | cis-1,3,5-Hexatriene TS2 | 30.800 | 29.119 | -1.681 | n/a |
| 3 | ortho-xylylene TS3 | 28.100 | 27.974 | -0.126 | n/a |
| 4 | 1,3-Pentadiene TS4 | 39.700 | 37.615 | -2.085 | n/a |
| 5 | 1,3-Cyclopentadiene TS5 | 28.300 | 27.595 | -0.705 | n/a |
| 6 | 1,5-Hexadiene TS6 | 35.800 | 33.447 | -2.353 | n/a |
| 7 | 1,3-Butadiene Ethylene TS7 | 22.300 | 19.336 | -2.964 | n/a |
| 8 | 1,3-Cyclopentadiene Ethylene TS8 | 18.000 | 16.730 | -1.270 | n/a |
| 9 | 1,3-Cyclopentadiene TS11 | 14.500 | 13.778 | -0.722 | n/a |
| 10 | Cis-triscyclopropacyclohexane TS9 | 26.400 | 22.532 | -3.868 | n/a |
| 11 | 13r_1 13_c2h4 13ts_1a | 27.600 | 25.544 | -2.056 | n/a |
| 12 | 13r_2 13_c2h4 13ts_2a | 20.000 | 18.313 | -1.687 | n/a |
| 13 | 13r_3 13_c2h4 13ts_3a | 13.800 | 13.740 | -0.060 | n/a |
| 14 | 13r_4 13_c2h4 13ts_4a | 11.800 | 11.410 | -0.390 | n/a |
| 15 | 13r_5 13_c2h4 13ts_5a | 6.500 | 5.870 | -0.630 | n/a |
| 16 | 13r_6 13_c2h4 13ts_6a | 4.700 | 5.020 | 0.320 | n/a |
| 17 | 13r_7 13_c2h4 13ts_7a | 13.100 | 11.542 | -1.558 | n/a |
| 18 | 13r_8 13_c2h4 13ts_8a | 5.900 | 4.374 | -1.526 | n/a |
| 19 | 13r_9 13_c2h4 13ts_9a | 0.500 | -0.598 | -1.098 | n/a |
| 20 | 02r 00r 02ts | 18.100 | 16.904 | -1.196 | n/a |
| 21 | 03r 00r 03ts | 16.600 | 14.547 | -2.053 | n/a |
| 22 | 04r 00r 04ts | 22.900 | 23.384 | 0.484 | n/a |
| 23 | 05r 00r 06ts | 27.800 | 28.986 | 1.186 | n/a |
| 24 | 07r 00r 07ts | 21.300 | 20.512 | -0.788 | n/a |
| 25 | 07r 00r 08ts | 21.600 | 20.600 | -1.000 | n/a |
| 26 | 09r 00r 09ts | 31.300 | 31.478 | 0.178 | n/a |

### BH76, b3lyp-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 13 | f- ch3f fch3fts | -0.600 | -10.139 | -9.539 | n/a |
| 14 | ch3f f- fch3fts | -0.600 | -10.139 | -9.539 | n/a |
| 15 | fch3fcomp fch3fts | 13.400 | 8.514 | -4.886 | n/a |
| 16 | fch3fcomp fch3fts | 13.400 | 8.514 | -4.886 | n/a |
| 17 | cl- ch3cl clch3clts | 2.500 | -5.719 | -8.219 | n/a |
| 18 | ch3cl cl- clch3clts | 2.500 | -5.719 | -8.219 | n/a |
| 19 | clch3clcomp clch3clts | 13.500 | 7.402 | -6.098 | n/a |
| 20 | clch3clcomp clch3clts | 13.500 | 7.402 | -6.098 | n/a |
| 21 | f- ch3cl fch3clts | -12.300 | -23.059 | -10.759 | n/a |
| 22 | cl- ch3f fch3clts | 19.800 | 14.765 | -5.035 | n/a |
| 23 | fch3clcomp1 fch3clts | 3.500 | -1.484 | -4.984 | n/a |
| 24 | fch3clcomp2 fch3clts | 29.600 | 26.325 | -3.275 | n/a |
| 25 | oh- ch3f hoch3fts | -2.700 | -13.452 | -10.752 | n/a |
| 26 | ch3oh f- hoch3fts | 17.600 | 8.404 | -9.196 | n/a |
| 27 | hoch3fcomp2 hoch3fts | 11.000 | 3.787 | -7.213 | n/a |
| 28 | hoch3fcomp1 hoch3fts | 47.700 | 47.033 | -0.667 | n/a |
| 37 | hcn hcnts | 48.100 | 47.698 | -0.402 | n/a |
| 38 | hnc hcnts | 33.000 | 33.558 | 0.558 | n/a |
| 75 | C5H8 RKT22 | 39.700 | 37.617 | -2.083 | n/a |
| 76 | C5H8 RKT22 | 39.700 | 37.617 | -2.083 | n/a |

### BHDIV10, b3lyp-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | ed1 ts1 | 25.650 | 19.508 | -6.142 | n/a |
| 2 | ed2 ts2 | 56.900 | 61.994 | 5.094 | n/a |
| 3 | ed3 ts3 | 36.530 | 31.393 | -5.137 | n/a |
| 4 | ed4 ts4 | 96.170 | 93.366 | -2.804 | n/a |
| 5 | ed5 ts5 | 15.940 | 11.787 | -4.153 | n/a |
| 6 | ed6 ts6 | 13.640 | 11.782 | -1.858 | n/a |
| 7 | ed7 ts7 | 27.490 | 27.611 | 0.121 | n/a |
| 8 | ed8 ts8 | 50.240 | 44.616 | -5.624 | n/a |
| 9 | ed9 ts9 | 65.840 | 64.608 | -1.232 | n/a |
| 10 | ed10 ts10 | 64.930 | 64.618 | -0.312 | n/a |

### BHROT27, b3lyp-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | ethane_st ethane_ecl | 2.730 | 2.666 | -0.064 | n/a |
| 2 | tmethane_60 tmethane_0 | 7.010 | 7.011 | 0.001 | n/a |
| 3 | tmethane_60 tmethane_120 | 3.460 | 3.504 | 0.044 | n/a |
| 4 | tmethane_180 tmethane_120 | 3.720 | 3.581 | -0.139 | n/a |
| 5 | methanol_st methanol_ecl | 1.010 | 1.106 | 0.096 | n/a |
| 6 | methylamine_st methylamine_ecl | 2.280 | 2.699 | 0.419 | n/a |
| 7 | h2o2 h2o2_trans | 1.010 | 0.853 | -0.157 | n/a |
| 8 | h2o2 h2o2_cis | 7.170 | 7.766 | 0.596 | n/a |
| 9 | h2s2 h2s2_trans | 5.790 | 5.950 | 0.160 | n/a |
| 10 | h2s2 h2s2_cis | 8.030 | 8.152 | 0.122 | n/a |
| 11 | n2h4_st1 n2h4_ecl1 | 1.620 | 1.682 | 0.062 | n/a |
| 12 | n2h4_st1 n2h4_ecl2 | 8.410 | 9.036 | 0.626 | n/a |
| 13 | nh2oh_st1 nh2oh_ecl | 6.910 | 7.353 | 0.443 | n/a |
| 14 | nh2oh_st2 nh2oh_ecl | 2.680 | 2.829 | 0.149 | n/a |
| 15 | acetamide_RC acetamide_TS1 | 17.240 | 18.807 | 1.567 | n/a |
| 16 | acetamide_RC acetamide_TS2 | 14.520 | 15.894 | 1.374 | n/a |
| 17 | biphenyl biphenyl_TS | 2.100 | 1.927 | -0.173 | n/a |
| 18 | bifuran_anti bifuran_TS | 3.890 | 5.110 | 1.220 | n/a |
| 19 | bifuran_syn bifuran_TS | 2.090 | 3.398 | 1.308 | n/a |
| 20 | bithiophene_anti bithiophene_TS | 1.780 | 2.226 | 0.446 | n/a |
| 21 | bithiophene_syn bithiophene_TS | 1.390 | 1.834 | 0.444 | n/a |
| 22 | butadiene_strans butadiene_TS | 6.300 | 7.144 | 0.844 | n/a |
| 23 | butadiene_scis butadiene_TS | 3.350 | 3.720 | 0.370 | n/a |
| 24 | ethylthiourea_180 ethylthiourea_TS1 | 10.360 | 10.865 | 0.505 | n/a |
| 25 | ethylthiourea_0 ethylthiourea_TS1 | 10.240 | 11.071 | 0.831 | n/a |
| 26 | ethylthiourea_180 ethylthiourea_TS2 | 17.200 | 17.508 | 0.308 | n/a |
| 27 | ethylthiourea_0 ethylthiourea_TS2 | 17.080 | 17.714 | 0.634 | n/a |

### PX13, b3lyp-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | nh3_2 nh3_2_ts | 59.300 | 56.083 | -3.217 | n/a |
| 2 | nh3_3 nh3_3_ts | 46.900 | 41.361 | -5.539 | n/a |
| 3 | nh3_4 nh3_4_ts | 48.400 | 42.638 | -5.762 | n/a |
| 4 | h2o_2 h2o_2_ts | 48.600 | 44.193 | -4.407 | n/a |
| 5 | h2o_3 h2o_3_ts | 29.800 | 24.717 | -5.083 | n/a |
| 6 | h2o_4 h2o_4_ts | 26.600 | 20.226 | -6.374 | n/a |
| 7 | h2o_5 h2o_5_ts | 30.100 | 22.040 | -8.060 | n/a |
| 8 | h2o_6 h2o_6_ts | 35.100 | 25.438 | -9.662 | n/a |
| 9 | hf_2 hf_2_ts | 42.300 | 37.300 | -5.000 | n/a |
| 10 | hf_3 hf_3_ts | 20.700 | 15.577 | -5.123 | n/a |
| 11 | hf_4 hf_4_ts | 14.700 | 9.290 | -5.410 | n/a |
| 12 | hf_5 hf_5_ts | 14.600 | 8.291 | -6.309 | n/a |
| 13 | hf_6 hf_6_ts | 16.600 | 9.069 | -7.531 | n/a |

### WCPT18, b3lyp-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | reac1 ts1 | 36.760 | 36.447 | -0.313 | n/a |
| 2 | reac2 ts2 | 36.210 | 34.782 | -1.428 | n/a |
| 3 | reac3 ts3 | 60.950 | 58.539 | -2.411 | n/a |
| 4 | reac4 ts4 | 47.520 | 46.981 | -0.539 | n/a |
| 5 | reac5 ts5 | 65.680 | 64.408 | -1.272 | n/a |
| 6 | reac6 ts6 | 81.240 | 81.409 | 0.169 | n/a |
| 7 | reac7 ts7 | 32.000 | 32.984 | 0.984 | n/a |
| 8 | reac8 ts8 | 28.970 | 28.745 | -0.225 | n/a |
| 9 | reac9 ts9 | 58.800 | 57.167 | -1.633 | n/a |
| 10 | reac1 h2o ts1h2o | 5.400 | 0.952 | -4.448 | n/a |
| 11 | reac2 h2o ts2h2o | 2.680 | -2.711 | -5.391 | n/a |
| 12 | reac3 h2o ts3h2o | 28.780 | 21.470 | -7.310 | n/a |
| 13 | reac4 h2o ts4h2o | 8.680 | 4.423 | -4.257 | n/a |
| 14 | reac5 h2o ts5h2o | 33.890 | 27.329 | -6.561 | n/a |
| 15 | reac6 h2o ts6h2o | 59.630 | 51.783 | -7.847 | n/a |
| 16 | reac7 h2o ts7h2o | 5.830 | 2.063 | -3.767 | n/a |
| 17 | reac8 h2o ts8h2o | 3.540 | -1.577 | -5.117 | n/a |
| 18 | reac9 h2o ts9h2o | 33.220 | 26.947 | -6.273 | n/a |

### BHPERI, pbe0-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | Cyclobutene TS1 | 35.300 | 36.741 | 1.441 | n/a |
| 2 | cis-1,3,5-Hexatriene TS2 | 30.800 | 27.514 | -3.286 | n/a |
| 3 | ortho-xylylene TS3 | 28.100 | 25.840 | -2.260 | n/a |
| 4 | 1,3-Pentadiene TS4 | 39.700 | 35.222 | -4.478 | n/a |
| 5 | 1,3-Cyclopentadiene TS5 | 28.300 | 24.672 | -3.628 | n/a |
| 6 | 1,5-Hexadiene TS6 | 35.800 | 32.413 | -3.387 | n/a |
| 7 | 1,3-Butadiene Ethylene TS7 | 22.300 | 16.308 | -5.992 | n/a |
| 8 | 1,3-Cyclopentadiene Ethylene TS8 | 18.000 | 13.128 | -4.872 | n/a |
| 9 | 1,3-Cyclopentadiene TS11 | 14.500 | 10.513 | -3.987 | n/a |
| 10 | Cis-triscyclopropacyclohexane TS9 | 26.400 | 28.360 | 1.960 | n/a |
| 11 | 13r_1 13_c2h4 13ts_1a | 27.600 | 24.814 | -2.786 | n/a |
| 12 | 13r_2 13_c2h4 13ts_2a | 20.000 | 17.016 | -2.984 | n/a |
| 13 | 13r_3 13_c2h4 13ts_3a | 13.800 | 12.073 | -1.727 | n/a |
| 14 | 13r_4 13_c2h4 13ts_4a | 11.800 | 10.809 | -0.991 | n/a |
| 15 | 13r_5 13_c2h4 13ts_5a | 6.500 | 4.613 | -1.887 | n/a |
| 16 | 13r_6 13_c2h4 13ts_6a | 4.700 | 3.247 | -1.453 | n/a |
| 17 | 13r_7 13_c2h4 13ts_7a | 13.100 | 9.291 | -3.809 | n/a |
| 18 | 13r_8 13_c2h4 13ts_8a | 5.900 | 1.757 | -4.143 | n/a |
| 19 | 13r_9 13_c2h4 13ts_9a | 0.500 | -2.657 | -3.157 | n/a |
| 20 | 02r 00r 02ts | 18.100 | 13.052 | -5.048 | n/a |
| 21 | 03r 00r 03ts | 16.600 | 10.440 | -6.160 | n/a |
| 22 | 04r 00r 04ts | 22.900 | 18.473 | -4.427 | n/a |
| 23 | 05r 00r 06ts | 27.800 | 23.918 | -3.882 | n/a |
| 24 | 07r 00r 07ts | 21.300 | 16.783 | -4.517 | n/a |
| 25 | 07r 00r 08ts | 21.600 | 16.945 | -4.655 | n/a |
| 26 | 09r 00r 09ts | 31.300 | 27.503 | -3.797 | n/a |

### BH76, pbe0-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 13 | f- ch3f fch3fts | -0.600 | -8.109 | -7.509 | n/a |
| 14 | ch3f f- fch3fts | -0.600 | -8.109 | -7.509 | n/a |
| 15 | fch3fcomp fch3fts | 13.400 | 9.962 | -3.438 | n/a |
| 16 | fch3fcomp fch3fts | 13.400 | 9.962 | -3.438 | n/a |
| 17 | cl- ch3cl clch3clts | 2.500 | -2.971 | -5.471 | n/a |
| 18 | ch3cl cl- clch3clts | 2.500 | -2.971 | -5.471 | n/a |
| 19 | clch3clcomp clch3clts | 13.500 | 9.811 | -3.689 | n/a |
| 20 | clch3clcomp clch3clts | 13.500 | 9.811 | -3.689 | n/a |
| 21 | f- ch3cl fch3clts | -12.300 | -21.228 | -8.928 | n/a |
| 22 | cl- ch3f fch3clts | 19.800 | 17.414 | -2.386 | n/a |
| 23 | fch3clcomp1 fch3clts | 3.500 | -0.160 | -3.660 | n/a |
| 24 | fch3clcomp2 fch3clts | 29.600 | 28.559 | -1.041 | n/a |
| 25 | oh- ch3f hoch3fts | -2.700 | -11.618 | -8.918 | n/a |
| 26 | ch3oh f- hoch3fts | 17.600 | 10.971 | -6.629 | n/a |
| 27 | hoch3fcomp2 hoch3fts | 11.000 | 5.195 | -5.805 | n/a |
| 28 | hoch3fcomp1 hoch3fts | 47.700 | 50.435 | 2.735 | n/a |
| 37 | hcn hcnts | 48.100 | 46.682 | -1.418 | n/a |
| 38 | hnc hcnts | 33.000 | 32.728 | -0.272 | n/a |
| 75 | C5H8 RKT22 | 39.700 | 35.077 | -4.623 | n/a |
| 76 | C5H8 RKT22 | 39.700 | 35.077 | -4.623 | n/a |

### BHDIV10, pbe0-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | ed1 ts1 | 25.650 | 21.720 | -3.930 | n/a |
| 2 | ed2 ts2 | 56.900 | 59.526 | 2.626 | n/a |
| 3 | ed3 ts3 | 36.530 | 31.864 | -4.666 | n/a |
| 4 | ed4 ts4 | 96.170 | 88.689 | -7.481 | n/a |
| 5 | ed5 ts5 | 15.940 | 8.437 | -7.503 | n/a |
| 6 | ed6 ts6 | 13.640 | 8.734 | -4.906 | n/a |
| 7 | ed7 ts7 | 27.490 | 23.421 | -4.069 | n/a |
| 8 | ed8 ts8 | 50.240 | 42.563 | -7.677 | n/a |
| 9 | ed9 ts9 | 65.840 | 61.278 | -4.562 | n/a |
| 10 | ed10 ts10 | 64.930 | 64.478 | -0.452 | n/a |

### BHROT27, pbe0-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | ethane_st ethane_ecl | 2.730 | 2.705 | -0.025 | n/a |
| 2 | tmethane_60 tmethane_0 | 7.010 | 7.003 | -0.007 | n/a |
| 3 | tmethane_60 tmethane_120 | 3.460 | 3.384 | -0.076 | n/a |
| 4 | tmethane_180 tmethane_120 | 3.720 | 3.556 | -0.164 | n/a |
| 5 | methanol_st methanol_ecl | 1.010 | 1.131 | 0.121 | n/a |
| 6 | methylamine_st methylamine_ecl | 2.280 | 2.789 | 0.509 | n/a |
| 7 | h2o2 h2o2_trans | 1.010 | 1.036 | 0.026 | n/a |
| 8 | h2o2 h2o2_cis | 7.170 | 7.985 | 0.815 | n/a |
| 9 | h2s2 h2s2_trans | 5.790 | 6.364 | 0.574 | n/a |
| 10 | h2s2 h2s2_cis | 8.030 | 8.791 | 0.761 | n/a |
| 11 | n2h4_st1 n2h4_ecl1 | 1.620 | 1.811 | 0.191 | n/a |
| 12 | n2h4_st1 n2h4_ecl2 | 8.410 | 9.379 | 0.969 | n/a |
| 13 | nh2oh_st1 nh2oh_ecl | 6.910 | 7.526 | 0.616 | n/a |
| 14 | nh2oh_st2 nh2oh_ecl | 2.680 | 3.079 | 0.399 | n/a |
| 15 | acetamide_RC acetamide_TS1 | 17.240 | 18.934 | 1.694 | n/a |
| 16 | acetamide_RC acetamide_TS2 | 14.520 | 16.006 | 1.486 | n/a |
| 17 | biphenyl biphenyl_TS | 2.100 | 2.027 | -0.073 | n/a |
| 18 | bifuran_anti bifuran_TS | 3.890 | 5.105 | 1.215 | n/a |
| 19 | bifuran_syn bifuran_TS | 2.090 | 3.526 | 1.436 | n/a |
| 20 | bithiophene_anti bithiophene_TS | 1.780 | 2.294 | 0.514 | n/a |
| 21 | bithiophene_syn bithiophene_TS | 1.390 | 1.867 | 0.477 | n/a |
| 22 | butadiene_strans butadiene_TS | 6.300 | 7.062 | 0.762 | n/a |
| 23 | butadiene_scis butadiene_TS | 3.350 | 3.668 | 0.318 | n/a |
| 24 | ethylthiourea_180 ethylthiourea_TS1 | 10.360 | 11.213 | 0.853 | n/a |
| 25 | ethylthiourea_0 ethylthiourea_TS1 | 10.240 | 11.521 | 1.281 | n/a |
| 26 | ethylthiourea_180 ethylthiourea_TS2 | 17.200 | 18.052 | 0.852 | n/a |
| 27 | ethylthiourea_0 ethylthiourea_TS2 | 17.080 | 18.360 | 1.280 | n/a |

### PX13, pbe0-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | nh3_2 nh3_2_ts | 59.300 | 54.706 | -4.594 | n/a |
| 2 | nh3_3 nh3_3_ts | 46.900 | 38.601 | -8.299 | n/a |
| 3 | nh3_4 nh3_4_ts | 48.400 | 40.460 | -7.940 | n/a |
| 4 | h2o_2 h2o_2_ts | 48.600 | 42.540 | -6.060 | n/a |
| 5 | h2o_3 h2o_3_ts | 29.800 | 22.419 | -7.381 | n/a |
| 6 | h2o_4 h2o_4_ts | 26.600 | 17.875 | -8.725 | n/a |
| 7 | h2o_5 h2o_5_ts | 30.100 | 19.272 | -10.828 | n/a |
| 8 | h2o_6 h2o_6_ts | 35.100 | 22.089 | -13.011 | n/a |
| 9 | hf_2 hf_2_ts | 42.300 | 36.342 | -5.958 | n/a |
| 10 | hf_3 hf_3_ts | 20.700 | 14.125 | -6.575 | n/a |
| 11 | hf_4 hf_4_ts | 14.700 | 7.984 | -6.716 | n/a |
| 12 | hf_5 hf_5_ts | 14.600 | 6.899 | -7.701 | n/a |
| 13 | hf_6 hf_6_ts | 16.600 | 7.429 | -9.171 | n/a |

### WCPT18, pbe0-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | reac1 ts1 | 36.760 | 35.074 | -1.686 | n/a |
| 2 | reac2 ts2 | 36.210 | 33.380 | -2.830 | n/a |
| 3 | reac3 ts3 | 60.950 | 56.921 | -4.029 | n/a |
| 4 | reac4 ts4 | 47.520 | 45.339 | -2.181 | n/a |
| 5 | reac5 ts5 | 65.680 | 62.769 | -2.911 | n/a |
| 6 | reac6 ts6 | 81.240 | 80.508 | -0.732 | n/a |
| 7 | reac7 ts7 | 32.000 | 30.912 | -1.088 | n/a |
| 8 | reac8 ts8 | 28.970 | 26.603 | -2.367 | n/a |
| 9 | reac9 ts9 | 58.800 | 54.938 | -3.862 | n/a |
| 10 | reac1 h2o ts1h2o | 5.400 | -1.066 | -6.466 | n/a |
| 11 | reac2 h2o ts2h2o | 2.680 | -4.852 | -7.532 | n/a |
| 12 | reac3 h2o ts3h2o | 28.780 | 18.977 | -9.803 | n/a |
| 13 | reac4 h2o ts4h2o | 8.680 | 3.129 | -5.551 | n/a |
| 14 | reac5 h2o ts5h2o | 33.890 | 26.086 | -7.804 | n/a |
| 15 | reac6 h2o ts6h2o | 59.630 | 48.424 | -11.206 | n/a |
| 16 | reac7 h2o ts7h2o | 5.830 | -0.548 | -6.378 | n/a |
| 17 | reac8 h2o ts8h2o | 3.540 | -4.222 | -7.762 | n/a |
| 18 | reac9 h2o ts9h2o | 33.220 | 23.866 | -9.354 | n/a |

### BHPERI, wb97x-v/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | Cyclobutene TS1 | 35.300 | 39.479 | 4.179 | n/a |
| 2 | cis-1,3,5-Hexatriene TS2 | 30.800 | 31.332 | 0.532 | n/a |
| 3 | ortho-xylylene TS3 | 28.100 | 29.891 | 1.791 | n/a |
| 4 | 1,3-Pentadiene TS4 | 39.700 | 40.392 | 0.692 | n/a |
| 5 | 1,3-Cyclopentadiene TS5 | 28.300 | 27.395 | -0.905 | n/a |
| 6 | 1,5-Hexadiene TS6 | 35.800 | 39.277 | 3.477 | n/a |
| 7 | 1,3-Butadiene Ethylene TS7 | 22.300 | 23.437 | 1.137 | n/a |
| 8 | 1,3-Cyclopentadiene Ethylene TS8 | 18.000 | 19.567 | 1.567 | n/a |
| 9 | 1,3-Cyclopentadiene TS11 | 14.500 | 17.883 | 3.383 | n/a |
| 10 | Cis-triscyclopropacyclohexane TS9 | 26.400 | 35.956 | 9.556 | n/a |
| 11 | 13r_1 13_c2h4 13ts_1a | 27.600 | 29.091 | 1.491 | n/a |
| 12 | 13r_2 13_c2h4 13ts_2a | 20.000 | 21.427 | 1.427 | n/a |
| 13 | 13r_3 13_c2h4 13ts_3a | 13.800 | 15.970 | 2.170 | n/a |
| 14 | 13r_4 13_c2h4 13ts_4a | 11.800 | 14.972 | 3.172 | n/a |
| 15 | 13r_5 13_c2h4 13ts_5a | 6.500 | 7.979 | 1.479 | n/a |
| 16 | 13r_6 13_c2h4 13ts_6a | 4.700 | 6.999 | 2.299 | n/a |
| 17 | 13r_7 13_c2h4 13ts_7a | 13.100 | 12.830 | -0.270 | n/a |
| 18 | 13r_8 13_c2h4 13ts_8a | 5.900 | 5.315 | -0.585 | n/a |
| 19 | 13r_9 13_c2h4 13ts_9a | 0.500 | 0.159 | -0.341 | n/a |
| 20 | 02r 00r 02ts | 18.100 | 19.620 | 1.520 | n/a |
| 21 | 03r 00r 03ts | 16.600 | 18.473 | 1.873 | n/a |
| 22 | 04r 00r 04ts | 22.900 | 23.702 | 0.802 | n/a |
| 23 | 05r 00r 06ts | 27.800 | 28.818 | 1.018 | n/a |
| 24 | 07r 00r 07ts | 21.300 | 23.300 | 2.000 | n/a |
| 25 | 07r 00r 08ts | 21.600 | 23.432 | 1.832 | n/a |
| 26 | 09r 00r 09ts | 31.300 | 33.064 | 1.764 | n/a |

### BH76, wb97x-v/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 13 | f- ch3f fch3fts | -0.600 | -7.149 | -6.549 | n/a |
| 14 | ch3f f- fch3fts | -0.600 | -7.149 | -6.549 | n/a |
| 15 | fch3fcomp fch3fts | 13.400 | 11.150 | -2.250 | n/a |
| 16 | fch3fcomp fch3fts | 13.400 | 11.150 | -2.250 | n/a |
| 17 | cl- ch3cl clch3clts | 2.500 | 0.847 | -1.653 | n/a |
| 18 | ch3cl cl- clch3clts | 2.500 | 0.847 | -1.653 | n/a |
| 19 | clch3clcomp clch3clts | 13.500 | 13.372 | -0.128 | n/a |
| 20 | clch3clcomp clch3clts | 13.500 | 13.372 | -0.128 | n/a |
| 21 | f- ch3cl fch3clts | -12.300 | -18.942 | -6.642 | n/a |
| 22 | cl- ch3f fch3clts | 19.800 | 20.045 | 0.245 | n/a |
| 23 | fch3clcomp1 fch3clts | 3.500 | 1.465 | -2.035 | n/a |
| 24 | fch3clcomp2 fch3clts | 29.600 | 31.402 | 1.802 | n/a |
| 25 | oh- ch3f hoch3fts | -2.700 | -9.609 | -6.909 | n/a |
| 26 | ch3oh f- hoch3fts | 17.600 | 12.340 | -5.260 | n/a |
| 27 | hoch3fcomp2 hoch3fts | 11.000 | 7.571 | -3.429 | n/a |
| 28 | hoch3fcomp1 hoch3fts | 47.700 | 50.469 | 2.769 | n/a |
| 37 | hcn hcnts | 48.100 | 46.186 | -1.914 | n/a |
| 38 | hnc hcnts | 33.000 | 32.895 | -0.105 | n/a |
| 75 | C5H8 RKT22 | 39.700 | 40.315 | 0.615 | n/a |
| 76 | C5H8 RKT22 | 39.700 | 40.315 | 0.615 | n/a |

### BHDIV10, wb97x-v/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | ed1 ts1 | 25.650 | 24.435 | -1.215 | n/a |
| 2 | ed2 ts2 | 56.900 | 56.977 | 0.077 | n/a |
| 3 | ed3 ts3 | 36.530 | 36.673 | 0.143 | n/a |
| 4 | ed4 ts4 | 96.170 | 97.056 | 0.886 | n/a |
| 5 | ed5 ts5 | 15.940 | 14.964 | -0.976 | n/a |
| 6 | ed6 ts6 | 13.640 | 12.522 | -1.118 | n/a |
| 7 | ed7 ts7 | 27.490 | 27.705 | 0.215 | n/a |
| 8 | ed8 ts8 | 50.240 | 52.667 | 2.427 | n/a |
| 9 | ed9 ts9 | 65.840 | 66.152 | 0.312 | n/a |
| 10 | ed10 ts10 | 64.930 | 63.074 | -1.856 | n/a |

### BHROT27, wb97x-v/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | ethane_st ethane_ecl | 2.730 | 2.623 | -0.107 | n/a |
| 2 | tmethane_60 tmethane_0 | 7.010 | 7.049 | 0.039 | n/a |
| 3 | tmethane_60 tmethane_120 | 3.460 | 3.481 | 0.021 | n/a |
| 4 | tmethane_180 tmethane_120 | 3.720 | 3.626 | -0.094 | n/a |
| 5 | methanol_st methanol_ecl | 1.010 | 1.096 | 0.086 | n/a |
| 6 | methylamine_st methylamine_ecl | 2.280 | 2.440 | 0.160 | n/a |
| 7 | h2o2 h2o2_trans | 1.010 | 0.998 | -0.012 | n/a |
| 8 | h2o2 h2o2_cis | 7.170 | 7.899 | 0.729 | n/a |
| 9 | h2s2 h2s2_trans | 5.790 | 6.317 | 0.527 | n/a |
| 10 | h2s2 h2s2_cis | 8.030 | 8.580 | 0.550 | n/a |
| 11 | n2h4_st1 n2h4_ecl1 | 1.620 | 1.667 | 0.047 | n/a |
| 12 | n2h4_st1 n2h4_ecl2 | 8.410 | 9.167 | 0.757 | n/a |
| 13 | nh2oh_st1 nh2oh_ecl | 6.910 | 7.472 | 0.562 | n/a |
| 14 | nh2oh_st2 nh2oh_ecl | 2.680 | 2.961 | 0.281 | n/a |
| 15 | acetamide_RC acetamide_TS1 | 17.240 | 18.061 | 0.821 | n/a |
| 16 | acetamide_RC acetamide_TS2 | 14.520 | 14.956 | 0.436 | n/a |
| 17 | biphenyl biphenyl_TS | 2.100 | 2.478 | 0.378 | n/a |
| 18 | bifuran_anti bifuran_TS | 3.890 | 3.852 | -0.038 | n/a |
| 19 | bifuran_syn bifuran_TS | 2.090 | 2.087 | -0.003 | n/a |
| 20 | bithiophene_anti bithiophene_TS | 1.780 | 1.482 | -0.298 | n/a |
| 21 | bithiophene_syn bithiophene_TS | 1.390 | 1.047 | -0.343 | n/a |
| 22 | butadiene_strans butadiene_TS | 6.300 | 5.720 | -0.580 | n/a |
| 23 | butadiene_scis butadiene_TS | 3.350 | 3.021 | -0.329 | n/a |
| 24 | ethylthiourea_180 ethylthiourea_TS1 | 10.360 | 10.930 | 0.570 | n/a |
| 25 | ethylthiourea_0 ethylthiourea_TS1 | 10.240 | 11.071 | 0.831 | n/a |
| 26 | ethylthiourea_180 ethylthiourea_TS2 | 17.200 | 17.821 | 0.621 | n/a |
| 27 | ethylthiourea_0 ethylthiourea_TS2 | 17.080 | 17.962 | 0.882 | n/a |

### PX13, wb97x-v/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | nh3_2 nh3_2_ts | 59.300 | 58.721 | -0.579 | n/a |
| 2 | nh3_3 nh3_3_ts | 46.900 | 44.993 | -1.907 | n/a |
| 3 | nh3_4 nh3_4_ts | 48.400 | 47.126 | -1.274 | n/a |
| 4 | h2o_2 h2o_2_ts | 48.600 | 45.551 | -3.049 | n/a |
| 5 | h2o_3 h2o_3_ts | 29.800 | 26.349 | -3.451 | n/a |
| 6 | h2o_4 h2o_4_ts | 26.600 | 22.232 | -4.368 | n/a |
| 7 | h2o_5 h2o_5_ts | 30.100 | 24.527 | -5.573 | n/a |
| 8 | h2o_6 h2o_6_ts | 35.100 | 28.321 | -6.779 | n/a |
| 9 | hf_2 hf_2_ts | 42.300 | 38.102 | -4.198 | n/a |
| 10 | hf_3 hf_3_ts | 20.700 | 16.388 | -4.312 | n/a |
| 11 | hf_4 hf_4_ts | 14.700 | 10.170 | -4.530 | n/a |
| 12 | hf_5 hf_5_ts | 14.600 | 9.371 | -5.229 | n/a |
| 13 | hf_6 hf_6_ts | 16.600 | 10.360 | -6.240 | n/a |

### WCPT18, wb97x-v/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | reac1 ts1 | 36.760 | 36.537 | -0.223 | n/a |
| 2 | reac2 ts2 | 36.210 | 35.538 | -0.672 | n/a |
| 3 | reac3 ts3 | 60.950 | 59.076 | -1.874 | n/a |
| 4 | reac4 ts4 | 47.520 | 47.989 | 0.469 | n/a |
| 5 | reac5 ts5 | 65.680 | 65.664 | -0.016 | n/a |
| 6 | reac6 ts6 | 81.240 | 88.637 | 7.397 | n/a |
| 7 | reac7 ts7 | 32.000 | 33.991 | 1.991 | n/a |
| 8 | reac8 ts8 | 28.970 | 30.742 | 1.772 | n/a |
| 9 | reac9 ts9 | 58.800 | 60.102 | 1.302 | n/a |
| 10 | reac1 h2o ts1h2o | 5.400 | 2.106 | -3.294 | n/a |
| 11 | reac2 h2o ts2h2o | 2.680 | -1.247 | -3.927 | n/a |
| 12 | reac3 h2o ts3h2o | 28.780 | 23.474 | -5.306 | n/a |
| 13 | reac4 h2o ts4h2o | 8.680 | 6.438 | -2.242 | n/a |
| 14 | reac5 h2o ts5h2o | 33.890 | 30.175 | -3.715 | n/a |
| 15 | reac6 h2o ts6h2o | 59.630 | 55.295 | -4.335 | n/a |
| 16 | reac7 h2o ts7h2o | 5.830 | 4.239 | -1.591 | n/a |
| 17 | reac8 h2o ts8h2o | 3.540 | 1.300 | -2.240 | n/a |
| 18 | reac9 h2o ts9h2o | 33.220 | 30.510 | -2.710 | n/a |

### BHPERI, hf/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | Cyclobutene TS1 | 35.300 | 44.685 | 9.385 | n/a |
| 2 | cis-1,3,5-Hexatriene TS2 | 30.800 | 46.879 | 16.079 | n/a |
| 3 | ortho-xylylene TS3 | 28.100 | 41.498 | 13.398 | n/a |
| 4 | 1,3-Pentadiene TS4 | 39.700 | 58.828 | 19.128 | n/a |
| 5 | 1,3-Cyclopentadiene TS5 | 28.300 | 36.048 | 7.748 | n/a |
| 6 | 1,5-Hexadiene TS6 | 35.800 | 59.006 | 23.206 | n/a |
| 7 | 1,3-Butadiene Ethylene TS7 | 22.300 | 48.141 | 25.841 | n/a |
| 8 | 1,3-Cyclopentadiene Ethylene TS8 | 18.000 | 43.001 | 25.001 | n/a |
| 9 | 1,3-Cyclopentadiene TS11 | 14.500 | 44.122 | 29.622 | n/a |
| 10 | Cis-triscyclopropacyclohexane TS9 | 26.400 | 42.285 | 15.885 | n/a |
| 11 | 13r_1 13_c2h4 13ts_1a | 27.600 | 53.548 | 25.948 | n/a |
| 12 | 13r_2 13_c2h4 13ts_2a | 20.000 | 44.446 | 24.446 | n/a |
| 13 | 13r_3 13_c2h4 13ts_3a | 13.800 | 36.705 | 22.905 | n/a |
| 14 | 13r_4 13_c2h4 13ts_4a | 11.800 | 36.489 | 24.689 | n/a |
| 15 | 13r_5 13_c2h4 13ts_5a | 6.500 | 25.747 | 19.247 | n/a |
| 16 | 13r_6 13_c2h4 13ts_6a | 4.700 | 25.050 | 20.350 | n/a |
| 17 | 13r_7 13_c2h4 13ts_7a | 13.100 | 32.806 | 19.706 | n/a |
| 18 | 13r_8 13_c2h4 13ts_8a | 5.900 | 23.992 | 18.092 | n/a |
| 19 | 13r_9 13_c2h4 13ts_9a | 0.500 | 14.779 | 14.279 | n/a |
| 20 | 02r 00r 02ts | 18.100 | 43.799 | 25.699 | n/a |
| 21 | 03r 00r 03ts | 16.600 | 44.536 | 27.936 | n/a |
| 22 | 04r 00r 04ts | 22.900 | 46.644 | 23.744 | n/a |
| 23 | 05r 00r 06ts | 27.800 | 52.147 | 24.347 | n/a |
| 24 | 07r 00r 07ts | 21.300 | 48.057 | 26.757 | n/a |
| 25 | 07r 00r 08ts | 21.600 | 48.217 | 26.617 | n/a |
| 26 | 09r 00r 09ts | 31.300 | 57.510 | 26.210 | n/a |

### BH76, hf/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 13 | f- ch3f fch3fts | -0.600 | 4.666 | 5.266 | n/a |
| 14 | ch3f f- fch3fts | -0.600 | 4.666 | 5.266 | n/a |
| 15 | fch3fcomp fch3fts | 13.400 | 18.809 | 5.409 | n/a |
| 16 | fch3fcomp fch3fts | 13.400 | 18.809 | 5.409 | n/a |
| 17 | cl- ch3cl clch3clts | 2.500 | 5.553 | 3.053 | n/a |
| 18 | ch3cl cl- clch3clts | 2.500 | 5.553 | 3.053 | n/a |
| 19 | clch3clcomp clch3clts | 13.500 | 15.537 | 2.037 | n/a |
| 20 | clch3clcomp clch3clts | 13.500 | 15.537 | 2.037 | n/a |
| 21 | f- ch3cl fch3clts | -12.300 | -13.557 | -1.257 | n/a |
| 22 | cl- ch3f fch3clts | 19.800 | 32.684 | 12.884 | n/a |
| 23 | fch3clcomp1 fch3clts | 3.500 | 2.915 | -0.585 | n/a |
| 24 | fch3clcomp2 fch3clts | 29.600 | 41.341 | 11.741 | n/a |
| 25 | oh- ch3f hoch3fts | -2.700 | 2.609 | 5.309 | n/a |
| 26 | ch3oh f- hoch3fts | 17.600 | 25.484 | 7.884 | n/a |
| 27 | hoch3fcomp2 hoch3fts | 11.000 | 16.437 | 5.437 | n/a |
| 28 | hoch3fcomp1 hoch3fts | 47.700 | 55.238 | 7.538 | n/a |
| 37 | hcn hcnts | 48.100 | 47.737 | -0.363 | n/a |
| 38 | hnc hcnts | 33.000 | 37.616 | 4.616 | n/a |
| 75 | C5H8 RKT22 | 39.700 | 58.794 | 19.094 | n/a |
| 76 | C5H8 RKT22 | 39.700 | 58.794 | 19.094 | n/a |

### BHDIV10, hf/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | ed1 ts1 | 25.650 | 35.113 | 9.463 | n/a |
| 2 | ed2 ts2 | 56.900 | 62.034 | 5.134 | n/a |
| 3 | ed3 ts3 | 36.530 | 46.650 | 10.120 | n/a |
| 4 | ed4 ts4 | 96.170 | 119.080 | 22.910 | n/a |
| 5 | ed5 ts5 | 15.940 | 29.174 | 13.234 | n/a |
| 6 | ed6 ts6 | 13.640 | 27.132 | 13.492 | n/a |
| 7 | ed7 ts7 | 27.490 | 43.481 | 15.991 | n/a |
| 8 | ed8 ts8 | 50.240 | 81.064 | 30.824 | n/a |
| 9 | ed9 ts9 | 65.840 | 80.940 | 15.100 | n/a |
| 10 | ed10 ts10 | 64.930 | 64.426 | -0.504 | n/a |

### BHROT27, hf/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | ethane_st ethane_ecl | 2.730 | 3.053 | 0.323 | n/a |
| 2 | tmethane_60 tmethane_0 | 7.010 | 7.551 | 0.541 | n/a |
| 3 | tmethane_60 tmethane_120 | 3.460 | 3.392 | -0.068 | n/a |
| 4 | tmethane_180 tmethane_120 | 3.720 | 3.642 | -0.078 | n/a |
| 5 | methanol_st methanol_ecl | 1.010 | 1.084 | 0.074 | n/a |
| 6 | methylamine_st methylamine_ecl | 2.280 | 2.286 | 0.006 | n/a |
| 7 | h2o2 h2o2_trans | 1.010 | 1.088 | 0.078 | n/a |
| 8 | h2o2 h2o2_cis | 7.170 | 8.094 | 0.924 | n/a |
| 9 | h2s2 h2s2_trans | 5.790 | 6.364 | 0.574 | n/a |
| 10 | h2s2 h2s2_cis | 8.030 | 8.509 | 0.479 | n/a |
| 11 | n2h4_st1 n2h4_ecl1 | 1.620 | 1.729 | 0.109 | n/a |
| 12 | n2h4_st1 n2h4_ecl2 | 8.410 | 9.848 | 1.438 | n/a |
| 13 | nh2oh_st1 nh2oh_ecl | 6.910 | 7.542 | 0.632 | n/a |
| 14 | nh2oh_st2 nh2oh_ecl | 2.680 | 3.257 | 0.577 | n/a |
| 15 | acetamide_RC acetamide_TS1 | 17.240 | 17.866 | 0.626 | n/a |
| 16 | acetamide_RC acetamide_TS2 | 14.520 | 14.551 | 0.031 | n/a |
| 17 | biphenyl biphenyl_TS | 2.100 | 2.943 | 0.843 | n/a |
| 18 | bifuran_anti bifuran_TS | 3.890 | 5.576 | 1.686 | n/a |
| 19 | bifuran_syn bifuran_TS | 2.090 | 3.297 | 1.207 | n/a |
| 20 | bithiophene_anti bithiophene_TS | 1.780 | 1.400 | -0.380 | n/a |
| 21 | bithiophene_syn bithiophene_TS | 1.390 | 0.572 | -0.818 | n/a |
| 22 | butadiene_strans butadiene_TS | 6.300 | 6.072 | -0.228 | n/a |
| 23 | butadiene_scis butadiene_TS | 3.350 | 2.531 | -0.819 | n/a |
| 24 | ethylthiourea_180 ethylthiourea_TS1 | 10.360 | 11.790 | 1.430 | n/a |
| 25 | ethylthiourea_0 ethylthiourea_TS1 | 10.240 | 12.388 | 2.148 | n/a |
| 26 | ethylthiourea_180 ethylthiourea_TS2 | 17.200 | 18.845 | 1.645 | n/a |
| 27 | ethylthiourea_0 ethylthiourea_TS2 | 17.080 | 19.443 | 2.363 | n/a |

### PX13, hf/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | nh3_2 nh3_2_ts | 59.300 | 74.529 | 15.229 | n/a |
| 2 | nh3_3 nh3_3_ts | 46.900 | 67.624 | 20.724 | n/a |
| 3 | nh3_4 nh3_4_ts | 48.400 | 69.422 | 21.022 | n/a |
| 4 | h2o_2 h2o_2_ts | 48.600 | 65.628 | 17.028 | n/a |
| 5 | h2o_3 h2o_3_ts | 29.800 | 47.236 | 17.436 | n/a |
| 6 | h2o_4 h2o_4_ts | 26.600 | 45.036 | 18.436 | n/a |
| 7 | h2o_5 h2o_5_ts | 30.100 | 51.326 | 21.226 | n/a |
| 8 | h2o_6 h2o_6_ts | 35.100 | 59.567 | 24.467 | n/a |
| 9 | hf_2 hf_2_ts | 42.300 | 57.699 | 15.399 | n/a |
| 10 | hf_3 hf_3_ts | 20.700 | 34.268 | 13.568 | n/a |
| 11 | hf_4 hf_4_ts | 14.700 | 27.082 | 12.382 | n/a |
| 12 | hf_5 hf_5_ts | 14.600 | 27.534 | 12.934 | n/a |
| 13 | hf_6 hf_6_ts | 16.600 | 31.248 | 14.648 | n/a |

### WCPT18, hf/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | reac1 ts1 | 36.760 | 50.074 | 13.314 | n/a |
| 2 | reac2 ts2 | 36.210 | 48.912 | 12.702 | n/a |
| 3 | reac3 ts3 | 60.950 | 74.453 | 13.503 | n/a |
| 4 | reac4 ts4 | 47.520 | 61.369 | 13.849 | n/a |
| 5 | reac5 ts5 | 65.680 | 80.077 | 14.397 | n/a |
| 6 | reac6 ts6 | 81.240 | 105.117 | 23.877 | n/a |
| 7 | reac7 ts7 | 32.000 | 47.186 | 15.186 | n/a |
| 8 | reac8 ts8 | 28.970 | 42.755 | 13.785 | n/a |
| 9 | reac9 ts9 | 58.800 | 74.973 | 16.173 | n/a |
| 10 | reac1 h2o ts1h2o | 5.400 | 19.527 | 14.127 | n/a |
| 11 | reac2 h2o ts2h2o | 2.680 | 17.307 | 14.627 | n/a |
| 12 | reac3 h2o ts3h2o | 28.780 | 46.264 | 17.484 | n/a |
| 13 | reac4 h2o ts4h2o | 8.680 | 23.042 | 14.362 | n/a |
| 14 | reac5 h2o ts5h2o | 33.890 | 51.327 | 17.437 | n/a |
| 15 | reac6 h2o ts6h2o | 59.630 | 82.246 | 22.616 | n/a |
| 16 | reac7 h2o ts7h2o | 5.830 | 21.720 | 15.890 | n/a |
| 17 | reac8 h2o ts8h2o | 3.540 | 20.451 | 16.911 | n/a |
| 18 | reac9 h2o ts9h2o | 33.220 | 51.073 | 17.853 | n/a |

### BH76, pbe0-d3bj/def2-qzvpd

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 13 | f- ch3f fch3fts | -0.600 | -1.160 | -0.560 | -4.68 |
| 14 | ch3f f- fch3fts | -0.600 | -1.160 | -0.560 | -4.68 |
| 15 | fch3fcomp fch3fts | 13.400 | 11.919 | -1.481 | 10.98 |
| 16 | fch3fcomp fch3fts | 13.400 | 11.919 | -1.481 | 10.98 |
| 17 | cl- ch3cl clch3clts | 2.500 | 0.489 | -2.011 | -0.69 |
| 18 | ch3cl cl- clch3clts | 2.500 | 0.489 | -2.011 | -0.69 |
| 19 | clch3clcomp clch3clts | 13.500 | 11.193 | -2.307 | 10.75 |
| 20 | clch3clcomp clch3clts | 13.500 | 11.193 | -2.307 | 10.75 |
| 21 | f- ch3cl fch3clts | -12.300 | -13.674 | -1.374 | -17.51 |
| 22 | cl- ch3f fch3clts | 19.800 | 18.726 | -1.074 | 18.50 |
| 23 | fch3clcomp1 fch3clts | 3.500 | 1.954 | -1.546 | 1.00 |
| 24 | fch3clcomp2 fch3clts | 29.600 | 27.870 | -1.730 | 28.33 |
| 25 | oh- ch3f hoch3fts | -2.700 | -3.625 | -0.925 | -8.11 |
| 26 | ch3oh f- hoch3fts | 17.600 | 17.449 | -0.151 | 14.26 |
| 27 | hoch3fcomp2 hoch3fts | 11.000 | 9.104 | -1.896 | 7.13 |
| 28 | hoch3fcomp1 hoch3fts | 47.700 | 48.671 | 0.971 | 49.29 |
| 37 | hcn hcnts | 48.100 | 46.319 | -1.781 | 46.38 |
| 38 | hnc hcnts | 33.000 | 32.745 | -0.255 | 32.75 |
| 75 | C5H8 RKT22 | 39.700 | 35.094 | -4.606 | 35.05 |
| 76 | C5H8 RKT22 | 39.700 | 35.094 | -4.606 | 35.05 |

### BH76, b3lyp-d3bj/def2-tzvpd

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 13 | f- ch3f fch3fts | -0.600 | -2.697 | -2.097 | n/a |
| 14 | ch3f f- fch3fts | -0.600 | -2.697 | -2.097 | n/a |
| 15 | fch3fcomp fch3fts | 13.400 | 10.351 | -3.049 | n/a |
| 16 | fch3fcomp fch3fts | 13.400 | 10.351 | -3.049 | n/a |
| 17 | cl- ch3cl clch3clts | 2.500 | -1.918 | -4.418 | n/a |
| 18 | ch3cl cl- clch3clts | 2.500 | -1.918 | -4.418 | n/a |
| 19 | clch3clcomp clch3clts | 13.500 | 8.790 | -4.710 | n/a |
| 20 | clch3clcomp clch3clts | 13.500 | 8.790 | -4.710 | n/a |
| 21 | f- ch3cl fch3clts | -12.300 | -15.059 | -2.759 | n/a |
| 22 | cl- ch3f fch3clts | 19.800 | 16.405 | -3.395 | n/a |
| 23 | fch3clcomp1 fch3clts | 3.500 | 0.545 | -2.955 | n/a |
| 24 | fch3clcomp2 fch3clts | 29.600 | 25.577 | -4.023 | n/a |
| 25 | oh- ch3f hoch3fts | -2.700 | -5.131 | -2.431 | n/a |
| 26 | ch3oh f- hoch3fts | 17.600 | 15.430 | -2.170 | n/a |
| 27 | hoch3fcomp2 hoch3fts | 11.000 | 7.583 | -3.417 | n/a |
| 28 | hoch3fcomp1 hoch3fts | 47.700 | 45.123 | -2.577 | n/a |
| 37 | hcn hcnts | 48.100 | 47.512 | -0.588 | n/a |
| 38 | hnc hcnts | 33.000 | 33.482 | 0.482 | n/a |
| 75 | C5H8 RKT22 | 39.700 | 37.605 | -2.095 | n/a |
| 76 | C5H8 RKT22 | 39.700 | 37.605 | -2.095 | n/a |

### BH76, pbe0-d3bj/def2-tzvpd

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 13 | f- ch3f fch3fts | -0.600 | -1.214 | -0.614 | n/a |
| 14 | ch3f f- fch3fts | -0.600 | -1.214 | -0.614 | n/a |
| 15 | fch3fcomp fch3fts | 13.400 | 11.814 | -1.586 | n/a |
| 16 | fch3fcomp fch3fts | 13.400 | 11.814 | -1.586 | n/a |
| 17 | cl- ch3cl clch3clts | 2.500 | 0.384 | -2.116 | n/a |
| 18 | ch3cl cl- clch3clts | 2.500 | 0.384 | -2.116 | n/a |
| 19 | clch3clcomp clch3clts | 13.500 | 11.111 | -2.389 | n/a |
| 20 | clch3clcomp clch3clts | 13.500 | 11.111 | -2.389 | n/a |
| 21 | f- ch3cl fch3clts | -12.300 | -13.740 | -1.440 | n/a |
| 22 | cl- ch3f fch3clts | 19.800 | 18.586 | -1.214 | n/a |
| 23 | fch3clcomp1 fch3clts | 3.500 | 1.884 | -1.616 | n/a |
| 24 | fch3clcomp2 fch3clts | 29.600 | 27.722 | -1.878 | n/a |
| 25 | oh- ch3f hoch3fts | -2.700 | -3.883 | -1.183 | n/a |
| 26 | ch3oh f- hoch3fts | 17.600 | 17.443 | -0.157 | n/a |
| 27 | hoch3fcomp2 hoch3fts | 11.000 | 8.823 | -2.177 | n/a |
| 28 | hoch3fcomp1 hoch3fts | 47.700 | 48.730 | 1.030 | n/a |
| 37 | hcn hcnts | 48.100 | 46.475 | -1.625 | n/a |
| 38 | hnc hcnts | 33.000 | 32.668 | -0.332 | n/a |
| 75 | C5H8 RKT22 | 39.700 | 35.067 | -4.633 | n/a |
| 76 | C5H8 RKT22 | 39.700 | 35.067 | -4.633 | n/a |

### BH76, wb97x-v/def2-tzvpd

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 13 | f- ch3f fch3fts | -0.600 | -0.126 | 0.474 | n/a |
| 14 | ch3f f- fch3fts | -0.600 | -0.126 | 0.474 | n/a |
| 15 | fch3fcomp fch3fts | 13.400 | 13.158 | -0.242 | n/a |
| 16 | fch3fcomp fch3fts | 13.400 | 13.158 | -0.242 | n/a |
| 17 | cl- ch3cl clch3clts | 2.500 | 4.232 | 1.732 | n/a |
| 18 | ch3cl cl- clch3clts | 2.500 | 4.232 | 1.732 | n/a |
| 19 | clch3clcomp clch3clts | 13.500 | 14.751 | 1.251 | n/a |
| 20 | clch3clcomp clch3clts | 13.500 | 14.751 | 1.251 | n/a |
| 21 | f- ch3cl fch3clts | -12.300 | -11.314 | 0.986 | n/a |
| 22 | cl- ch3f fch3clts | 19.800 | 20.883 | 1.083 | n/a |
| 23 | fch3clcomp1 fch3clts | 3.500 | 3.751 | 0.251 | n/a |
| 24 | fch3clcomp2 fch3clts | 29.600 | 30.262 | 0.662 | n/a |
| 25 | oh- ch3f hoch3fts | -2.700 | -2.204 | 0.496 | n/a |
| 26 | ch3oh f- hoch3fts | 17.600 | 19.139 | 1.539 | n/a |
| 27 | hoch3fcomp2 hoch3fts | 11.000 | 10.987 | -0.013 | n/a |
| 28 | hoch3fcomp1 hoch3fts | 47.700 | 48.781 | 1.081 | n/a |
| 37 | hcn hcnts | 48.100 | 45.973 | -2.127 | n/a |
| 38 | hnc hcnts | 33.000 | 32.791 | -0.209 | n/a |
| 75 | C5H8 RKT22 | 39.700 | 40.332 | 0.632 | n/a |
| 76 | C5H8 RKT22 | 39.700 | 40.332 | 0.632 | n/a |

### BH76, hf/def2-tzvpd

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 13 | f- ch3f fch3fts | -0.600 | 8.473 | 9.073 | n/a |
| 14 | ch3f f- fch3fts | -0.600 | 8.473 | 9.073 | n/a |
| 15 | fch3fcomp fch3fts | 13.400 | 20.003 | 6.603 | n/a |
| 16 | fch3fcomp fch3fts | 13.400 | 20.003 | 6.603 | n/a |
| 17 | cl- ch3cl clch3clts | 2.500 | 8.077 | 5.577 | n/a |
| 18 | ch3cl cl- clch3clts | 2.500 | 8.077 | 5.577 | n/a |
| 19 | clch3clcomp clch3clts | 13.500 | 16.550 | 3.050 | n/a |
| 20 | clch3clcomp clch3clts | 13.500 | 16.550 | 3.050 | n/a |
| 21 | f- ch3cl fch3clts | -12.300 | -9.846 | 2.454 | n/a |
| 22 | cl- ch3f fch3clts | 19.800 | 34.217 | 14.417 | n/a |
| 23 | fch3clcomp1 fch3clts | 3.500 | 4.036 | 0.536 | n/a |
| 24 | fch3clcomp2 fch3clts | 29.600 | 41.291 | 11.691 | n/a |
| 25 | oh- ch3f hoch3fts | -2.700 | 7.591 | 10.291 | n/a |
| 26 | ch3oh f- hoch3fts | 17.600 | 28.634 | 11.034 | n/a |
| 27 | hoch3fcomp2 hoch3fts | 11.000 | 18.845 | 7.845 | n/a |
| 28 | hoch3fcomp1 hoch3fts | 47.700 | 53.796 | 6.096 | n/a |
| 37 | hcn hcnts | 48.100 | 47.560 | -0.540 | n/a |
| 38 | hnc hcnts | 33.000 | 37.534 | 4.534 | n/a |
| 75 | C5H8 RKT22 | 39.700 | 58.816 | 19.116 | n/a |
| 76 | C5H8 RKT22 | 39.700 | 58.816 | 19.116 | n/a |
