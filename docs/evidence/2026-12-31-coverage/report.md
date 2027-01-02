# Validation report (coverage profile)

## Failed sections and findings

No section failed with an error.

Findings for review; they leave the exit code at 0:

- Tier A1/B r2scan-3c/own basis, HEAVY28: reaction 19 is left out of the A1 comparison. The results page prints X.XX in place of a value.
- Tier A1/B pbe0-d3bj/def2-qzvp, PA26: outside the A1 tolerance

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

- Profile: coverage.
- Compute window, from the jobs' own times: 2027-01-01T05:16:50.023546+00:00 to 2027-01-02T01:32:41.090973+00:00.
- Total job time: 113693 s across 630 jobs.
- Wall-clock time from the first job's start to the last job's end: 72951 s.
- Sessions of the suite that wrote these results:
  - 2027-01-02T01:48:32.824130+00:00 to 2027-01-02T01:48:34.327170+00:00: 0 jobs run, 630 reused.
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
| PA26 | adiabatic proton affinities | 26 of 26 | W1-F12, W2-F12 or CCSD(T)/CBS | L. Goerigk et al., Phys. Chem. Chem. Phys. 2017, 19, 32184, https://doi.org/10.1039/C7CP04913G |
| HEAVY28 | non-covalent interaction energies between heavy-element hydrides | 28 of 28 | CCSD(T)/CBS | S. Grimme, J. Antony, S. Ehrlich and H. Krieg, J. Chem. Phys. 2010, 132, 154104, https://doi.org/10.1063/1.3382344 |

## Tier A1: reproduction of published GMTKN55 results

Tolerances (Spec section 6, tier A1 (provisional until a chemist's review)): 0.1 kcal/mol per reaction, and each subset's MAD within 0.02 kcal/mol of the published MAD.

| Method/basis | Subset | Reactions within tolerance | Published MAD (kcal/mol) | Workbench MAD (kcal/mol) | Largest page-reference difference (kcal/mol) | Result |
|---|---|---|---|---|---|---|
| r2scan-3c/own basis | PA26 | 26 of 26 | 1.92 | 1.92 | 0.000 | pass |
| r2scan-3c/own basis | HEAVY28 | 27 of 27 (1 excluded) | 0.28 | 0.29 | 0.000 | pass |
| pbe0-d3bj/def2-qzvp | PA26 | 24 of 26 | 2.88 | 2.84 | 0.000 | FAIL |
| pbe0-d3bj/def2-qzvp | HEAVY28 | 28 of 28 | 0.31 | 0.31 | 0.000 | pass |

The published value of a reaction is the subset's .res reference value plus the results page's deviation, because the pages measure their deviations from the .res values, and the workbench MAD is taken against the .res values. The last numeric column shows how far the page's "Ref." column is from the .res values.

- r2scan-3c/own basis, HEAVY28: reaction 19 is left out of tier A1 and stays in tier B. The results page prints X.XX in place of a value.

## Tier B: method error against GMTKN55 reference values

Deviations are the workbench's reaction energy minus the reference, in kcal/mol (1 kcal/mol = 4.184 kJ/mol). Tier B has no pass or fail threshold.

### r2scan-3c/own basis

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| PA26 | 26 | 1.17 | 1.92 | 2.67 | 7.86 |
| HEAVY28 | 28 | -0.18 | 0.28 | 0.32 | 0.64 |
| all | 54 | 0.47 | 1.07 | 1.87 | 7.86 |

Pooled MAD: 4.47 kJ/mol.

### wb97x-3c/own basis

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| PA26 | 26 | 1.72 | 2.42 | 3.30 | 6.87 |
| HEAVY28 | 28 | -0.16 | 0.25 | 0.30 | 0.74 |
| all | 54 | 0.75 | 1.30 | 2.30 | 6.87 |

Pooled MAD: 5.42 kJ/mol.

### pbe0-d3bj/def2-qzvp

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| PA26 | 26 | 2.75 | 2.84 | 3.38 | 8.00 |
| HEAVY28 | 28 | 0.31 | 0.31 | 0.40 | 0.84 |
| all | 54 | 1.48 | 1.53 | 2.36 | 8.00 |

Pooled MAD: 6.39 kJ/mol.

### b3lyp-d3bj/def2-tzvp

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| PA26 | 26 | 2.69 | 2.79 | 3.56 | 9.07 |
| HEAVY28 | 28 | 0.46 | 0.46 | 0.55 | 1.32 |
| all | 54 | 1.53 | 1.59 | 2.50 | 9.07 |

Pooled MAD: 6.63 kJ/mol.

### pbe0-d3bj/def2-tzvp

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| PA26 | 26 | 2.59 | 2.72 | 3.27 | 7.92 |
| HEAVY28 | 28 | 0.39 | 0.39 | 0.52 | 1.37 |
| all | 54 | 1.45 | 1.51 | 2.30 | 7.92 |

Pooled MAD: 6.33 kJ/mol.

### wb97x-v/def2-tzvp

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| PA26 | 26 | 2.42 | 2.44 | 3.07 | 6.69 |
| HEAVY28 | 28 | 0.00 | 0.26 | 0.36 | 0.99 |
| all | 54 | 1.17 | 1.31 | 2.15 | 6.69 |

Pooled MAD: 5.47 kJ/mol.

### hf/def2-tzvp

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| PA26 | 26 | 6.14 | 6.44 | 7.60 | 13.92 |
| HEAVY28 | 28 | -1.90 | 1.90 | 1.98 | 2.91 |
| all | 54 | 1.97 | 4.08 | 5.46 | 13.92 |

Pooled MAD: 17.09 kJ/mol.

## Appendix: every compared value

### PA26, r2scan-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | p2 p2p | 167.200 | 168.056 | 0.856 | 168.06 |
| 2 | p4 p4p | 192.900 | 197.537 | 4.637 | 197.53 |
| 3 | p6 p6p | 209.200 | 215.496 | 6.296 | 215.49 |
| 4 | p8 p8p | 219.200 | 227.062 | 7.862 | 227.05 |
| 5 | nh3 nh3p | 211.900 | 211.605 | -0.295 | 211.60 |
| 6 | h2o h2op | 171.400 | 171.759 | 0.359 | 171.76 |
| 7 | c2h2 c2h2p | 157.400 | 158.656 | 1.256 | 158.66 |
| 8 | sih4 sih4p | 156.900 | 155.365 | -1.535 | 155.37 |
| 9 | ph3 ph3p | 192.800 | 191.294 | -1.506 | 191.30 |
| 10 | h2s h2sp | 174.300 | 173.272 | -1.028 | 173.28 |
| 11 | hcl hclp | 137.800 | 135.483 | -2.317 | 135.49 |
| 12 | h2 h2p | 106.200 | 105.666 | -0.534 | 105.67 |
| 13 | c2f6 c2f6p | 120.800 | 123.835 | 3.035 | 123.82 |
| 14 | ethanol ethanolp | 191.900 | 192.106 | 0.206 | 192.12 |
| 15 | ch3cooh ch3coohp | 190.900 | 192.045 | 1.145 | 192.05 |
| 16 | gly glyp | 218.200 | 218.318 | 0.118 | 218.32 |
| 17 | phenol phenolp | 200.400 | 203.361 | 2.961 | 203.36 |
| 18 | ass assp | 210.200 | 212.018 | 1.818 | 212.03 |
| 19 | ch2s ch2sp | 188.300 | 187.469 | -0.831 | 187.47 |
| 20 | si2h6 si2h6p | 181.900 | 180.173 | -1.727 | 180.17 |
| 21 | cys cysp | 221.300 | 221.433 | 0.133 | 221.43 |
| 22 | phosphapyrrol phosphapyrrolp | 219.600 | 222.912 | 3.312 | 222.91 |
| 23 | A Ap | 192.900 | 195.457 | 2.557 | 195.45 |
| 24 | T Tp | 210.700 | 211.760 | 1.060 | 211.76 |
| 25 | G Gp | 236.000 | 237.774 | 1.774 | 237.78 |
| 26 | C Cp | 235.100 | 235.925 | 0.825 | 235.93 |

### HEAVY28, r2scan-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | bih3_2 bih3 | 1.160 | 0.718 | -0.442 | 0.73 |
| 2 | bih3_h2o bih3 h2o | 2.490 | 2.799 | 0.309 | 2.86 |
| 3 | bih3_h2s bih3 h2s | 1.360 | 1.057 | -0.303 | 1.07 |
| 4 | bih3_hcl bih3 hcl | 0.770 | 0.426 | -0.344 | 0.44 |
| 5 | bih3_hbr bih3 hbr | 0.980 | 0.624 | -0.356 | 0.65 |
| 6 | bih3_hi bih3 hi | 1.300 | 0.888 | -0.412 | 0.91 |
| 7 | bih3_nh3 bih3 nh3 | 0.600 | 0.461 | -0.139 | 0.47 |
| 8 | pbh4_2 pbh4 | 1.250 | 0.870 | -0.380 | 0.87 |
| 9 | pbh4_bih3 pbh4 bih3 | 0.550 | 0.120 | -0.430 | 0.12 |
| 10 | pbh4_h2o pbh4 h2o | 0.360 | 0.134 | -0.226 | 0.14 |
| 11 | pbh4_hcl pbh4 hcl | 0.750 | 0.525 | -0.225 | 0.53 |
| 12 | pbh4_hbr pbh4 hbr | 0.930 | 0.632 | -0.298 | 0.64 |
| 13 | pbh4_hi pbh4 hi | 1.180 | 0.715 | -0.465 | 0.73 |
| 14 | pbh4_teh2 pbh4 teh2 | 0.650 | 0.223 | -0.427 | 0.23 |
| 15 | sbh3_2 sbh3 | 1.280 | 0.933 | -0.347 | 0.95 |
| 16 | sbh3_h2o sbh3 h2o | 1.570 | 1.377 | -0.193 | 1.40 |
| 17 | sbh3_h2s sbh3 h2s | 1.060 | 0.807 | -0.253 | 0.81 |
| 18 | sbh3_hcl sbh3 hcl | 2.020 | 2.002 | -0.018 | 2.02 |
| 19 | sbh3_hbr sbh3 hbr | 1.890 | 1.876 | -0.014 | n/a (excluded from A1) |
| 20 | sbh3_hi sbh3 hi | 1.490 | 1.488 | -0.002 | 1.51 |
| 21 | sbh3_nh3 sbh3 nh3 | 2.840 | 3.115 | 0.275 | 3.16 |
| 22 | teh2_2 teh2 | 0.520 | 0.058 | -0.462 | 0.07 |
| 23 | teh2_h2o teh2 h2o | 0.680 | 0.726 | 0.046 | 0.74 |
| 24 | teh2_h2s teh2 h2s | 0.480 | 0.190 | -0.290 | 0.19 |
| 25 | teh2_hcl teh2 hcl | 1.230 | 1.326 | 0.096 | 1.35 |
| 26 | teh2_hbr teh2 hbr | 1.220 | 1.082 | -0.138 | 1.12 |
| 27 | teh2_hi teh2 hi | 0.800 | 0.585 | -0.215 | 0.60 |
| 28 | teh2_nh3 teh2 nh3 | 3.350 | 3.990 | 0.640 | 4.05 |

### PA26, wb97x-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | p2 p2p | 167.200 | 171.198 | 3.998 | n/a |
| 2 | p4 p4p | 192.900 | 199.568 | 6.668 | n/a |
| 3 | p6 p6p | 209.200 | 215.953 | 6.753 | n/a |
| 4 | p8 p8p | 219.200 | 226.074 | 6.874 | n/a |
| 5 | nh3 nh3p | 211.900 | 213.861 | 1.961 | n/a |
| 6 | h2o h2op | 171.400 | 172.689 | 1.289 | n/a |
| 7 | c2h2 c2h2p | 157.400 | 161.137 | 3.737 | n/a |
| 8 | sih4 sih4p | 156.900 | 157.397 | 0.497 | n/a |
| 9 | ph3 ph3p | 192.800 | 193.638 | 0.838 | n/a |
| 10 | h2s h2sp | 174.300 | 176.260 | 1.960 | n/a |
| 11 | hcl hclp | 137.800 | 137.881 | 0.081 | n/a |
| 12 | h2 h2p | 106.200 | 101.596 | -4.604 | n/a |
| 13 | c2f6 c2f6p | 120.800 | 116.842 | -3.958 | n/a |
| 14 | ethanol ethanolp | 191.900 | 192.478 | 0.578 | n/a |
| 15 | ch3cooh ch3coohp | 190.900 | 191.601 | 0.701 | n/a |
| 16 | gly glyp | 218.200 | 218.603 | 0.403 | n/a |
| 17 | phenol phenolp | 200.400 | 204.295 | 3.895 | n/a |
| 18 | ass assp | 210.200 | 209.952 | -0.248 | n/a |
| 19 | ch2s ch2sp | 188.300 | 190.370 | 2.070 | n/a |
| 20 | si2h6 si2h6p | 181.900 | 182.429 | 0.529 | n/a |
| 21 | cys cysp | 221.300 | 221.617 | 0.317 | n/a |
| 22 | phosphapyrrol phosphapyrrolp | 219.600 | 225.983 | 6.383 | n/a |
| 23 | A Ap | 192.900 | 194.325 | 1.425 | n/a |
| 24 | T Tp | 210.700 | 210.378 | -0.322 | n/a |
| 25 | G Gp | 236.000 | 237.354 | 1.354 | n/a |
| 26 | C Cp | 235.100 | 236.634 | 1.534 | n/a |

### HEAVY28, wb97x-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | bih3_2 bih3 | 1.160 | 1.029 | -0.131 | n/a |
| 2 | bih3_h2o bih3 h2o | 2.490 | 3.145 | 0.655 | n/a |
| 3 | bih3_h2s bih3 h2s | 1.360 | 1.297 | -0.063 | n/a |
| 4 | bih3_hcl bih3 hcl | 0.770 | 0.663 | -0.107 | n/a |
| 5 | bih3_hbr bih3 hbr | 0.980 | 0.782 | -0.198 | n/a |
| 6 | bih3_hi bih3 hi | 1.300 | 1.008 | -0.292 | n/a |
| 7 | bih3_nh3 bih3 nh3 | 0.600 | 0.692 | 0.092 | n/a |
| 8 | pbh4_2 pbh4 | 1.250 | 0.988 | -0.262 | n/a |
| 9 | pbh4_bih3 pbh4 bih3 | 0.550 | 0.402 | -0.148 | n/a |
| 10 | pbh4_h2o pbh4 h2o | 0.360 | 0.147 | -0.213 | n/a |
| 11 | pbh4_hcl pbh4 hcl | 0.750 | 0.434 | -0.316 | n/a |
| 12 | pbh4_hbr pbh4 hbr | 0.930 | 0.416 | -0.514 | n/a |
| 13 | pbh4_hi pbh4 hi | 1.180 | 0.443 | -0.737 | n/a |
| 14 | pbh4_teh2 pbh4 teh2 | 0.650 | 0.418 | -0.232 | n/a |
| 15 | sbh3_2 sbh3 | 1.280 | 0.917 | -0.363 | n/a |
| 16 | sbh3_h2o sbh3 h2o | 1.570 | 1.584 | 0.014 | n/a |
| 17 | sbh3_h2s sbh3 h2s | 1.060 | 0.944 | -0.116 | n/a |
| 18 | sbh3_hcl sbh3 hcl | 2.020 | 1.991 | -0.029 | n/a |
| 19 | sbh3_hbr sbh3 hbr | 1.890 | 1.718 | -0.172 | n/a |
| 20 | sbh3_hi sbh3 hi | 1.490 | 1.149 | -0.341 | n/a |
| 21 | sbh3_nh3 sbh3 nh3 | 2.840 | 3.254 | 0.414 | n/a |
| 22 | teh2_2 teh2 | 0.520 | 0.251 | -0.269 | n/a |
| 23 | teh2_h2o teh2 h2o | 0.680 | 0.488 | -0.192 | n/a |
| 24 | teh2_h2s teh2 h2s | 0.480 | 0.378 | -0.102 | n/a |
| 25 | teh2_hcl teh2 hcl | 1.230 | 1.029 | -0.201 | n/a |
| 26 | teh2_hbr teh2 hbr | 1.220 | 0.901 | -0.319 | n/a |
| 27 | teh2_hi teh2 hi | 0.800 | 0.445 | -0.355 | n/a |
| 28 | teh2_nh3 teh2 nh3 | 3.350 | 3.494 | 0.144 | n/a |

### PA26, pbe0-d3bj/def2-qzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | p2 p2p | 167.200 | 170.828 | 3.628 | 170.85 |
| 2 | p4 p4p | 192.900 | 198.551 | 5.651 | 198.56 |
| 3 | p6 p6p | 209.200 | 216.047 | 6.847 | 216.06 |
| 4 | p8 p8p | 219.200 | 227.197 | 7.997 | 227.20 |
| 5 | nh3 nh3p | 211.900 | 213.435 | 1.535 | 213.45 |
| 6 | h2o h2op | 171.400 | 173.502 | 2.102 | 173.57 |
| 7 | c2h2 c2h2p | 157.400 | 161.209 | 3.809 | 161.23 |
| 8 | sih4 sih4p | 156.900 | 157.461 | 0.561 | 157.59 |
| 9 | ph3 ph3p | 192.800 | 193.422 | 0.622 | 193.48 |
| 10 | h2s h2sp | 174.300 | 175.850 | 1.550 | 175.94 |
| 11 | hcl hclp | 137.800 | 139.629 | 1.829 | 139.72 |
| 12 | h2 h2p | 106.200 | 106.992 | 0.792 | 107.23 |
| 13 | c2f6 c2f6p | 120.800 | 123.937 | 3.137 | 123.97 |
| 14 | ethanol ethanolp | 191.900 | 193.386 | 1.486 | 193.43 |
| 15 | ch3cooh ch3coohp | 190.900 | 194.156 | 3.256 | 194.21 |
| 16 | gly glyp | 218.200 | 219.905 | 1.705 | 219.91 |
| 17 | phenol phenolp | 200.400 | 204.048 | 3.648 | 204.02 |
| 18 | ass assp | 210.200 | 214.914 | 4.714 | 214.94 |
| 19 | ch2s ch2sp | 188.300 | 190.526 | 2.226 | 190.60 |
| 20 | si2h6 si2h6p | 181.900 | 180.767 | -1.133 | 180.74 |
| 21 | cys cysp | 221.300 | 222.593 | 1.293 | 222.61 |
| 22 | phosphapyrrol phosphapyrrolp | 219.600 | 221.836 | 2.236 | 221.82 |
| 23 | A Ap | 192.900 | 194.889 | 1.989 | 194.90 |
| 24 | T Tp | 210.700 | 213.897 | 3.197 | 213.94 |
| 25 | G Gp | 236.000 | 239.781 | 3.781 | 239.80 |
| 26 | C Cp | 235.100 | 238.254 | 3.154 | 238.27 |

### HEAVY28, pbe0-d3bj/def2-qzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | bih3_2 bih3 | 1.160 | 1.425 | 0.265 | 1.42 |
| 2 | bih3_h2o bih3 h2o | 2.490 | 2.841 | 0.351 | 2.83 |
| 3 | bih3_h2s bih3 h2s | 1.360 | 1.523 | 0.163 | 1.52 |
| 4 | bih3_hcl bih3 hcl | 0.770 | 0.879 | 0.109 | 0.88 |
| 5 | bih3_hbr bih3 hbr | 0.980 | 1.112 | 0.132 | 1.11 |
| 6 | bih3_hi bih3 hi | 1.300 | 1.552 | 0.252 | 1.55 |
| 7 | bih3_nh3 bih3 nh3 | 0.600 | 0.888 | 0.288 | 0.89 |
| 8 | pbh4_2 pbh4 | 1.250 | 1.382 | 0.132 | 1.38 |
| 9 | pbh4_bih3 pbh4 bih3 | 0.550 | 0.803 | 0.253 | 0.80 |
| 10 | pbh4_h2o pbh4 h2o | 0.360 | 0.420 | 0.060 | 0.42 |
| 11 | pbh4_hcl pbh4 hcl | 0.750 | 0.770 | 0.020 | 0.77 |
| 12 | pbh4_hbr pbh4 hbr | 0.930 | 0.946 | 0.016 | 0.94 |
| 13 | pbh4_hi pbh4 hi | 1.180 | 1.199 | 0.019 | 1.20 |
| 14 | pbh4_teh2 pbh4 teh2 | 0.650 | 0.852 | 0.202 | 0.85 |
| 15 | sbh3_2 sbh3 | 1.280 | 1.601 | 0.321 | 1.60 |
| 16 | sbh3_h2o sbh3 h2o | 1.570 | 2.119 | 0.549 | 2.13 |
| 17 | sbh3_h2s sbh3 h2s | 1.060 | 1.498 | 0.438 | 1.51 |
| 18 | sbh3_hcl sbh3 hcl | 2.020 | 2.838 | 0.818 | 2.85 |
| 19 | sbh3_hbr sbh3 hbr | 1.890 | 2.731 | 0.841 | 2.74 |
| 20 | sbh3_hi sbh3 hi | 1.490 | 2.293 | 0.803 | 2.30 |
| 21 | sbh3_nh3 sbh3 nh3 | 2.840 | 3.512 | 0.672 | 3.50 |
| 22 | teh2_2 teh2 | 0.520 | 0.759 | 0.239 | 0.76 |
| 23 | teh2_h2o teh2 h2o | 0.680 | 0.816 | 0.136 | 0.81 |
| 24 | teh2_h2s teh2 h2s | 0.480 | 0.606 | 0.126 | 0.60 |
| 25 | teh2_hcl teh2 hcl | 1.230 | 1.402 | 0.172 | 1.41 |
| 26 | teh2_hbr teh2 hbr | 1.220 | 1.376 | 0.156 | 1.38 |
| 27 | teh2_hi teh2 hi | 0.800 | 1.103 | 0.303 | 1.11 |
| 28 | teh2_nh3 teh2 nh3 | 3.350 | 4.090 | 0.740 | 4.07 |

### PA26, b3lyp-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | p2 p2p | 167.200 | 168.563 | 1.363 | n/a |
| 2 | p4 p4p | 192.900 | 199.013 | 6.113 | n/a |
| 3 | p6 p6p | 209.200 | 216.885 | 7.685 | n/a |
| 4 | p8 p8p | 219.200 | 228.269 | 9.069 | n/a |
| 5 | nh3 nh3p | 211.900 | 212.634 | 0.734 | n/a |
| 6 | h2o h2op | 171.400 | 172.598 | 1.198 | n/a |
| 7 | c2h2 c2h2p | 157.400 | 158.886 | 1.486 | n/a |
| 8 | sih4 sih4p | 156.900 | 158.023 | 1.123 | n/a |
| 9 | ph3 ph3p | 192.800 | 193.823 | 1.023 | n/a |
| 10 | h2s h2sp | 174.300 | 175.950 | 1.650 | n/a |
| 11 | hcl hclp | 137.800 | 138.949 | 1.149 | n/a |
| 12 | h2 h2p | 106.200 | 104.820 | -1.380 | n/a |
| 13 | c2f6 c2f6p | 120.800 | 123.786 | 2.986 | n/a |
| 14 | ethanol ethanolp | 191.900 | 192.472 | 0.572 | n/a |
| 15 | ch3cooh ch3coohp | 190.900 | 191.892 | 0.992 | n/a |
| 16 | gly glyp | 218.200 | 219.231 | 1.031 | n/a |
| 17 | phenol phenolp | 200.400 | 204.786 | 4.386 | n/a |
| 18 | ass assp | 210.200 | 213.403 | 3.203 | n/a |
| 19 | ch2s ch2sp | 188.300 | 190.541 | 2.241 | n/a |
| 20 | si2h6 si2h6p | 181.900 | 185.380 | 3.480 | n/a |
| 21 | cys cysp | 221.300 | 222.529 | 1.229 | n/a |
| 22 | phosphapyrrol phosphapyrrolp | 219.600 | 225.150 | 5.550 | n/a |
| 23 | A Ap | 192.900 | 197.254 | 4.354 | n/a |
| 24 | T Tp | 210.700 | 212.413 | 1.713 | n/a |
| 25 | G Gp | 236.000 | 239.926 | 3.926 | n/a |
| 26 | C Cp | 235.100 | 238.127 | 3.027 | n/a |

### HEAVY28, b3lyp-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | bih3_2 bih3 | 1.160 | 1.766 | 0.606 | n/a |
| 2 | bih3_h2o bih3 h2o | 2.490 | 3.451 | 0.961 | n/a |
| 3 | bih3_h2s bih3 h2s | 1.360 | 1.817 | 0.457 | n/a |
| 4 | bih3_hcl bih3 hcl | 0.770 | 1.082 | 0.312 | n/a |
| 5 | bih3_hbr bih3 hbr | 0.980 | 1.306 | 0.326 | n/a |
| 6 | bih3_hi bih3 hi | 1.300 | 1.690 | 0.390 | n/a |
| 7 | bih3_nh3 bih3 nh3 | 0.600 | 1.043 | 0.443 | n/a |
| 8 | pbh4_2 pbh4 | 1.250 | 1.610 | 0.360 | n/a |
| 9 | pbh4_bih3 pbh4 bih3 | 0.550 | 0.888 | 0.338 | n/a |
| 10 | pbh4_h2o pbh4 h2o | 0.360 | 0.353 | -0.007 | n/a |
| 11 | pbh4_hcl pbh4 hcl | 0.750 | 0.895 | 0.145 | n/a |
| 12 | pbh4_hbr pbh4 hbr | 0.930 | 1.098 | 0.168 | n/a |
| 13 | pbh4_hi pbh4 hi | 1.180 | 1.360 | 0.180 | n/a |
| 14 | pbh4_teh2 pbh4 teh2 | 0.650 | 0.956 | 0.306 | n/a |
| 15 | sbh3_2 sbh3 | 1.280 | 1.860 | 0.580 | n/a |
| 16 | sbh3_h2o sbh3 h2o | 1.570 | 1.983 | 0.413 | n/a |
| 17 | sbh3_h2s sbh3 h2s | 1.060 | 1.414 | 0.354 | n/a |
| 18 | sbh3_hcl sbh3 hcl | 2.020 | 2.713 | 0.693 | n/a |
| 19 | sbh3_hbr sbh3 hbr | 1.890 | 2.592 | 0.702 | n/a |
| 20 | sbh3_hi sbh3 hi | 1.490 | 2.135 | 0.645 | n/a |
| 21 | sbh3_nh3 sbh3 nh3 | 2.840 | 4.030 | 1.190 | n/a |
| 22 | teh2_2 teh2 | 0.520 | 0.838 | 0.318 | n/a |
| 23 | teh2_h2o teh2 h2o | 0.680 | 1.005 | 0.325 | n/a |
| 24 | teh2_h2s teh2 h2s | 0.480 | 0.715 | 0.235 | n/a |
| 25 | teh2_hcl teh2 hcl | 1.230 | 1.713 | 0.483 | n/a |
| 26 | teh2_hbr teh2 hbr | 1.220 | 1.606 | 0.386 | n/a |
| 27 | teh2_hi teh2 hi | 0.800 | 1.117 | 0.317 | n/a |
| 28 | teh2_nh3 teh2 nh3 | 3.350 | 4.665 | 1.315 | n/a |

### PA26, pbe0-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | p2 p2p | 167.200 | 170.545 | 3.345 | n/a |
| 2 | p4 p4p | 192.900 | 198.409 | 5.509 | n/a |
| 3 | p6 p6p | 209.200 | 215.946 | 6.746 | n/a |
| 4 | p8 p8p | 219.200 | 227.125 | 7.925 | n/a |
| 5 | nh3 nh3p | 211.900 | 214.068 | 2.168 | n/a |
| 6 | h2o h2op | 171.400 | 174.164 | 2.764 | n/a |
| 7 | c2h2 c2h2p | 157.400 | 160.881 | 3.481 | n/a |
| 8 | sih4 sih4p | 156.900 | 156.969 | 0.069 | n/a |
| 9 | ph3 ph3p | 192.800 | 193.182 | 0.382 | n/a |
| 10 | h2s h2sp | 174.300 | 175.946 | 1.646 | n/a |
| 11 | hcl hclp | 137.800 | 139.438 | 1.638 | n/a |
| 12 | h2 h2p | 106.200 | 106.687 | 0.487 | n/a |
| 13 | c2f6 c2f6p | 120.800 | 122.856 | 2.056 | n/a |
| 14 | ethanol ethanolp | 191.900 | 192.907 | 1.007 | n/a |
| 15 | ch3cooh ch3coohp | 190.900 | 193.309 | 2.409 | n/a |
| 16 | gly glyp | 218.200 | 220.029 | 1.829 | n/a |
| 17 | phenol phenolp | 200.400 | 204.196 | 3.796 | n/a |
| 18 | ass assp | 210.200 | 214.143 | 3.943 | n/a |
| 19 | ch2s ch2sp | 188.300 | 190.278 | 1.978 | n/a |
| 20 | si2h6 si2h6p | 181.900 | 180.179 | -1.721 | n/a |
| 21 | cys cysp | 221.300 | 222.485 | 1.185 | n/a |
| 22 | phosphapyrrol phosphapyrrolp | 219.600 | 222.049 | 2.449 | n/a |
| 23 | A Ap | 192.900 | 195.276 | 2.376 | n/a |
| 24 | T Tp | 210.700 | 213.180 | 2.480 | n/a |
| 25 | G Gp | 236.000 | 240.013 | 4.013 | n/a |
| 26 | C Cp | 235.100 | 238.396 | 3.296 | n/a |

### HEAVY28, pbe0-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | bih3_2 bih3 | 1.160 | 1.401 | 0.241 | n/a |
| 2 | bih3_h2o bih3 h2o | 2.490 | 3.281 | 0.791 | n/a |
| 3 | bih3_h2s bih3 h2s | 1.360 | 1.564 | 0.204 | n/a |
| 4 | bih3_hcl bih3 hcl | 0.770 | 0.937 | 0.167 | n/a |
| 5 | bih3_hbr bih3 hbr | 0.980 | 1.119 | 0.139 | n/a |
| 6 | bih3_hi bih3 hi | 1.300 | 1.502 | 0.202 | n/a |
| 7 | bih3_nh3 bih3 nh3 | 0.600 | 1.067 | 0.467 | n/a |
| 8 | pbh4_2 pbh4 | 1.250 | 1.379 | 0.129 | n/a |
| 9 | pbh4_bih3 pbh4 bih3 | 0.550 | 0.803 | 0.253 | n/a |
| 10 | pbh4_h2o pbh4 h2o | 0.360 | 0.529 | 0.169 | n/a |
| 11 | pbh4_hcl pbh4 hcl | 0.750 | 0.821 | 0.071 | n/a |
| 12 | pbh4_hbr pbh4 hbr | 0.930 | 0.955 | 0.025 | n/a |
| 13 | pbh4_hi pbh4 hi | 1.180 | 1.132 | -0.048 | n/a |
| 14 | pbh4_teh2 pbh4 teh2 | 0.650 | 0.850 | 0.200 | n/a |
| 15 | sbh3_2 sbh3 | 1.280 | 1.580 | 0.300 | n/a |
| 16 | sbh3_h2o sbh3 h2o | 1.570 | 2.110 | 0.540 | n/a |
| 17 | sbh3_h2s sbh3 h2s | 1.060 | 1.511 | 0.451 | n/a |
| 18 | sbh3_hcl sbh3 hcl | 2.020 | 2.860 | 0.840 | n/a |
| 19 | sbh3_hbr sbh3 hbr | 1.890 | 2.732 | 0.842 | n/a |
| 20 | sbh3_hi sbh3 hi | 1.490 | 2.261 | 0.771 | n/a |
| 21 | sbh3_nh3 sbh3 nh3 | 2.840 | 4.098 | 1.258 | n/a |
| 22 | teh2_2 teh2 | 0.520 | 0.711 | 0.191 | n/a |
| 23 | teh2_h2o teh2 h2o | 0.680 | 0.993 | 0.313 | n/a |
| 24 | teh2_h2s teh2 h2s | 0.480 | 0.647 | 0.167 | n/a |
| 25 | teh2_hcl teh2 hcl | 1.230 | 1.571 | 0.341 | n/a |
| 26 | teh2_hbr teh2 hbr | 1.220 | 1.443 | 0.223 | n/a |
| 27 | teh2_hi teh2 hi | 0.800 | 1.115 | 0.315 | n/a |
| 28 | teh2_nh3 teh2 nh3 | 3.350 | 4.721 | 1.371 | n/a |

### PA26, wb97x-v/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | p2 p2p | 167.200 | 171.315 | 4.115 | n/a |
| 2 | p4 p4p | 192.900 | 198.980 | 6.080 | n/a |
| 3 | p6 p6p | 209.200 | 215.636 | 6.436 | n/a |
| 4 | p8 p8p | 219.200 | 225.888 | 6.688 | n/a |
| 5 | nh3 nh3p | 211.900 | 213.431 | 1.531 | n/a |
| 6 | h2o h2op | 171.400 | 173.540 | 2.140 | n/a |
| 7 | c2h2 c2h2p | 157.400 | 161.119 | 3.719 | n/a |
| 8 | sih4 sih4p | 156.900 | 157.014 | 0.114 | n/a |
| 9 | ph3 ph3p | 192.800 | 195.109 | 2.309 | n/a |
| 10 | h2s h2sp | 174.300 | 176.017 | 1.717 | n/a |
| 11 | hcl hclp | 137.800 | 139.125 | 1.325 | n/a |
| 12 | h2 h2p | 106.200 | 105.931 | -0.269 | n/a |
| 13 | c2f6 c2f6p | 120.800 | 121.940 | 1.140 | n/a |
| 14 | ethanol ethanolp | 191.900 | 192.576 | 0.676 | n/a |
| 15 | ch3cooh ch3coohp | 190.900 | 192.335 | 1.435 | n/a |
| 16 | gly glyp | 218.200 | 219.171 | 0.971 | n/a |
| 17 | phenol phenolp | 200.400 | 204.883 | 4.483 | n/a |
| 18 | ass assp | 210.200 | 211.279 | 1.079 | n/a |
| 19 | ch2s ch2sp | 188.300 | 190.877 | 2.577 | n/a |
| 20 | si2h6 si2h6p | 181.900 | 181.954 | 0.054 | n/a |
| 21 | cys cysp | 221.300 | 222.224 | 0.924 | n/a |
| 22 | phosphapyrrol phosphapyrrolp | 219.600 | 222.548 | 2.948 | n/a |
| 23 | A Ap | 192.900 | 196.726 | 3.826 | n/a |
| 24 | T Tp | 210.700 | 211.797 | 1.097 | n/a |
| 25 | G Gp | 236.000 | 238.828 | 2.828 | n/a |
| 26 | C Cp | 235.100 | 238.009 | 2.909 | n/a |

### HEAVY28, wb97x-v/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | bih3_2 bih3 | 1.160 | 0.844 | -0.316 | n/a |
| 2 | bih3_h2o bih3 h2o | 2.490 | 3.375 | 0.885 | n/a |
| 3 | bih3_h2s bih3 h2s | 1.360 | 1.232 | -0.128 | n/a |
| 4 | bih3_hcl bih3 hcl | 0.770 | 0.694 | -0.076 | n/a |
| 5 | bih3_hbr bih3 hbr | 0.980 | 0.811 | -0.169 | n/a |
| 6 | bih3_hi bih3 hi | 1.300 | 1.022 | -0.278 | n/a |
| 7 | bih3_nh3 bih3 nh3 | 0.600 | 0.772 | 0.172 | n/a |
| 8 | pbh4_2 pbh4 | 1.250 | 1.096 | -0.154 | n/a |
| 9 | pbh4_bih3 pbh4 bih3 | 0.550 | 0.296 | -0.254 | n/a |
| 10 | pbh4_h2o pbh4 h2o | 0.360 | 0.429 | 0.069 | n/a |
| 11 | pbh4_hcl pbh4 hcl | 0.750 | 0.682 | -0.068 | n/a |
| 12 | pbh4_hbr pbh4 hbr | 0.930 | 0.750 | -0.180 | n/a |
| 13 | pbh4_hi pbh4 hi | 1.180 | 0.812 | -0.368 | n/a |
| 14 | pbh4_teh2 pbh4 teh2 | 0.650 | 0.400 | -0.250 | n/a |
| 15 | sbh3_2 sbh3 | 1.280 | 1.036 | -0.244 | n/a |
| 16 | sbh3_h2o sbh3 h2o | 1.570 | 1.741 | 0.171 | n/a |
| 17 | sbh3_h2s sbh3 h2s | 1.060 | 0.958 | -0.102 | n/a |
| 18 | sbh3_hcl sbh3 hcl | 2.020 | 2.078 | 0.058 | n/a |
| 19 | sbh3_hbr sbh3 hbr | 1.890 | 1.816 | -0.074 | n/a |
| 20 | sbh3_hi sbh3 hi | 1.490 | 1.182 | -0.308 | n/a |
| 21 | sbh3_nh3 sbh3 nh3 | 2.840 | 3.829 | 0.989 | n/a |
| 22 | teh2_2 teh2 | 0.520 | 0.201 | -0.319 | n/a |
| 23 | teh2_h2o teh2 h2o | 0.680 | 0.883 | 0.203 | n/a |
| 24 | teh2_h2s teh2 h2s | 0.480 | 0.401 | -0.079 | n/a |
| 25 | teh2_hcl teh2 hcl | 1.230 | 1.404 | 0.174 | n/a |
| 26 | teh2_hbr teh2 hbr | 1.220 | 1.238 | 0.018 | n/a |
| 27 | teh2_hi teh2 hi | 0.800 | 0.581 | -0.219 | n/a |
| 28 | teh2_nh3 teh2 nh3 | 3.350 | 4.276 | 0.926 | n/a |

### PA26, hf/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | p2 p2p | 167.200 | 175.156 | 7.956 | n/a |
| 2 | p4 p4p | 192.900 | 206.393 | 13.493 | n/a |
| 3 | p6 p6p | 209.200 | 223.000 | 13.800 | n/a |
| 4 | p8 p8p | 219.200 | 233.120 | 13.920 | n/a |
| 5 | nh3 nh3p | 211.900 | 216.127 | 4.227 | n/a |
| 6 | h2o h2op | 171.400 | 175.780 | 4.380 | n/a |
| 7 | c2h2 c2h2p | 157.400 | 162.916 | 5.516 | n/a |
| 8 | sih4 sih4p | 156.900 | 156.747 | -0.153 | n/a |
| 9 | ph3 ph3p | 192.800 | 200.680 | 7.880 | n/a |
| 10 | h2s h2sp | 174.300 | 176.574 | 2.274 | n/a |
| 11 | hcl hclp | 137.800 | 137.200 | -0.600 | n/a |
| 12 | h2 h2p | 106.200 | 104.175 | -2.025 | n/a |
| 13 | c2f6 c2f6p | 120.800 | 119.671 | -1.129 | n/a |
| 14 | ethanol ethanolp | 191.900 | 196.242 | 4.342 | n/a |
| 15 | ch3cooh ch3coohp | 190.900 | 196.855 | 5.955 | n/a |
| 16 | gly glyp | 218.200 | 221.815 | 3.615 | n/a |
| 17 | phenol phenolp | 200.400 | 211.345 | 10.945 | n/a |
| 18 | ass assp | 210.200 | 214.736 | 4.536 | n/a |
| 19 | ch2s ch2sp | 188.300 | 194.261 | 5.961 | n/a |
| 20 | si2h6 si2h6p | 181.900 | 188.306 | 6.406 | n/a |
| 21 | cys cysp | 221.300 | 227.542 | 6.242 | n/a |
| 22 | phosphapyrrol phosphapyrrolp | 219.600 | 233.175 | 13.575 | n/a |
| 23 | A Ap | 192.900 | 203.280 | 10.380 | n/a |
| 24 | T Tp | 210.700 | 214.996 | 4.296 | n/a |
| 25 | G Gp | 236.000 | 242.120 | 6.120 | n/a |
| 26 | C Cp | 235.100 | 242.781 | 7.681 | n/a |

### HEAVY28, hf/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | bih3_2 bih3 | 1.160 | -1.458 | -2.618 | n/a |
| 2 | bih3_h2o bih3 h2o | 2.490 | 1.353 | -1.137 | n/a |
| 3 | bih3_h2s bih3 h2s | 1.360 | -0.895 | -2.255 | n/a |
| 4 | bih3_hcl bih3 hcl | 0.770 | -0.824 | -1.594 | n/a |
| 5 | bih3_hbr bih3 hbr | 0.980 | -1.022 | -2.002 | n/a |
| 6 | bih3_hi bih3 hi | 1.300 | -1.541 | -2.841 | n/a |
| 7 | bih3_nh3 bih3 nh3 | 0.600 | -0.624 | -1.224 | n/a |
| 8 | pbh4_2 pbh4 | 1.250 | -1.298 | -2.548 | n/a |
| 9 | pbh4_bih3 pbh4 bih3 | 0.550 | -1.137 | -1.687 | n/a |
| 10 | pbh4_h2o pbh4 h2o | 0.360 | -0.523 | -0.883 | n/a |
| 11 | pbh4_hcl pbh4 hcl | 0.750 | -0.825 | -1.575 | n/a |
| 12 | pbh4_hbr pbh4 hbr | 0.930 | -1.023 | -1.953 | n/a |
| 13 | pbh4_hi pbh4 hi | 1.180 | -1.725 | -2.905 | n/a |
| 14 | pbh4_teh2 pbh4 teh2 | 0.650 | -1.074 | -1.724 | n/a |
| 15 | sbh3_2 sbh3 | 1.280 | -1.586 | -2.866 | n/a |
| 16 | sbh3_h2o sbh3 h2o | 1.570 | 0.180 | -1.390 | n/a |
| 17 | sbh3_h2s sbh3 h2s | 1.060 | -0.614 | -1.674 | n/a |
| 18 | sbh3_hcl sbh3 hcl | 2.020 | -0.137 | -2.157 | n/a |
| 19 | sbh3_hbr sbh3 hbr | 1.890 | -0.482 | -2.372 | n/a |
| 20 | sbh3_hi sbh3 hi | 1.490 | -1.316 | -2.806 | n/a |
| 21 | sbh3_nh3 sbh3 nh3 | 2.840 | 1.416 | -1.424 | n/a |
| 22 | teh2_2 teh2 | 0.520 | -1.350 | -1.870 | n/a |
| 23 | teh2_h2o teh2 h2o | 0.680 | -0.420 | -1.100 | n/a |
| 24 | teh2_h2s teh2 h2s | 0.480 | -0.874 | -1.354 | n/a |
| 25 | teh2_hcl teh2 hcl | 1.230 | -0.419 | -1.649 | n/a |
| 26 | teh2_hbr teh2 hbr | 1.220 | -0.672 | -1.892 | n/a |
| 27 | teh2_hi teh2 hi | 0.800 | -1.119 | -1.919 | n/a |
| 28 | teh2_nh3 teh2 nh3 | 3.350 | 1.603 | -1.747 | n/a |
