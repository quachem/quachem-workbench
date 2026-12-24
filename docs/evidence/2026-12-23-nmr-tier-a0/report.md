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

## Run

- Profile: workstation.
- Compute window, from the jobs' own times: 2026-12-23T22:44:44.455266+00:00 to 2026-12-23T23:43:19.646013+00:00.
- Total job time: 638 s across 24 jobs.
- Sessions of the suite that wrote these results:
  - 2026-12-23T23:44:09.722591+00:00 to 2026-12-23T23:44:13.311858+00:00: 0 jobs run, 24 reused.
- Engine image digest: `environment:annotated-types=0.8.0,argcomplete=3.8.0,ase=3.30.0,attrs=26.1.0,basis_set_exchange=0.12,contourpy=1.4.0,cycler=0.12.1,fonttools=4.69.1,geometric=1.1.1,h5py=3.16.0,hatchling=1.33.0,iniconfig=2.3.1,jsonschema=4.26.0,jsonschema-specifications=2025.9.1,kiwisolver=1.5.1,matplotlib=3.11.2,networkx=3.7,numpy=2.2.6,packaging=26.4,pathspec=1.1.1,pillow=13.0.0,pluggy=1.7.0,pydantic=2.14.4,pydantic_core=2.50.5,pygments=2.21.0,pyparsing=3.3.3,pyscf=2.15.1,pyscf-dispersion=1.7.0,pyscf-properties=0.1.0,pytest=9.2.0,python-dateutil=4.0.0,referencing=0.37.0,regex=2026.11.19,rpds-py=2026.9.1,scipy=1.18.1,setuptools=84.2.1,six=1.17.0,spglib=2.8.0,tomlkit=0.15.3,trove-classifiers=2026.9.21.13,typing-inspection=0.4.5,typing_extensions=4.16.0,tzdata=2026.6,unidecode=1.4.0 + sha256:e73eb6d0e5578871c73a43d9ec7eb1a9ad16589956c56ff57f59f4c81c4dfa90`.
- Engine `environment:annotated-types=0.8.0,argcomplete=3.8.0,ase=3.30.0,attrs=26.1.0,basis_set_exchange=0.12,contourpy=1.4.0,cycler=0.12.1,fonttools=4.69.1,geometric=1.1.1,h5py=3.16.0,hatchling=1.33.0,iniconfig=2.3.1,jsonschema=4.26.0,jsonschema-specifications=2025.9.1,kiwisolver=1.5.1,matplotlib=3.11.2,networkx=3.7,numpy=2.2.6,packaging=26.4,pathspec=1.1.1,pillow=13.0.0,pluggy=1.7.0,pydantic=2.14.4,pydantic_core=2.50.5,pygments=2.21.0,pyparsing=3.3.3,pyscf=2.15.1,pyscf-dispersion=1.7.0,pyscf-properties=0.1.0,pytest=9.2.0,python-dateutil=4.0.0,referencing=0.37.0,regex=2026.11.19,rpds-py=2026.9.1,scipy=1.18.1,setuptools=84.2.1,six=1.17.0,spglib=2.8.0,tomlkit=0.15.3,trove-classifiers=2026.9.21.13,typing-inspection=0.4.5,typing_extensions=4.16.0,tzdata=2026.6,unidecode=1.4.0`: the venv <home>/scratch/qcw-pbc-env after module load CCconfig gentoo/2023 gcccore/.12.3 gcc/12.3 hwloc/2.9.1 ucx/1.14.1 libfabric/1.18.0 pmix/4.2.4 ucc/1.2.0 openmpi/4.1.5 flexiblas/3.3.1 imkl/2023.2.0 StdEnv/2023 mii/1.1.2, Python 3.12.16.
- Engine `sha256:e73eb6d0e5578871c73a43d9ec7eb1a9ad16589956c56ff57f59f4c81c4dfa90`: the engine image qcw-engine-test:qmmm (sha256:e73eb6d0e5578871c73a43d9ec7eb1a9ad16589956c56ff57f59f4c81c4dfa90).
- Workbench version: 0.8.0.
- Engine packages: basis-set-exchange 0.12, geometric 1.1.1, numpy 2.2.6, pyscf 2.15.1, pyscf-dispersion 1.7.0, pyscf-properties 0.1.0, scipy 1.18.1.
- Compute target: validation-batch.
- GPU: NVIDIA GeForce RTX 3070 (compute capability 8.6), launch mode normal.

## Reference data

- cccbdb: NIST Computational Chemistry Comparison and Benchmark Database, NIST Standard Reference Database Number 101, Release 22, May 2022, R. D. Johnson III (ed.), https://doi.org/10.18434/T47C7Z. Terms: The site offers no bulk download. The suite reads two pages per molecule at run time, at most one request every 15 seconds, and keeps the pages only in its local cache. (https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications)
- delta50: R. D. Cohen, J. S. Wood, Y.-H. Lam, A. V. Buevich, E. C. Sherer, M. Reibarkh, R. T. Williamson and G. E. Martin, DELTA50: A Highly Accurate Database of Experimental 1H and 13C NMR Chemical Shifts Applied to DFT Benchmarking, Molecules 2023, 28, 2449, https://doi.org/10.3390/molecules28062449 (experimental shifts only). Terms: CC BY 4.0 (MDPI). The measured shifts and their assignments are transcribed into validation/data/nmr_delta50.toml with this citation; the suite downloads the supporting information at run time to check the transcription. The paper's computed values are not used. (https://www.mdpi.com/1420-3049/28/6/2449)
- gmtkn55: L. Goerigk, A. Hansen, C. Bauer, S. Ehrlich, A. Najibi and S. Grimme, Phys. Chem. Chem. Phys. 2017, 19, 32184-32215, https://doi.org/10.1039/C7CP04913G. Terms: No licence or terms of use stated on the GMTKN55 pages (checked 2026-11-24). Downloaded at run time and cited; not redistributed. (https://www.chemie.uni-bonn.de/grimme/de/software/gmtkn/gmtkn55)
- jacquemin2009: D. Jacquemin, V. Wathelet, E. A. Perpète and C. Adamo, Extensive TD-DFT Benchmark: Singlet-Excited States of Organic Molecules, J. Chem. Theory Comput. 2009, 5, 2420-2435, https://doi.org/10.1021/ct900298e (experimental values with their primary references). Terms: Experimental band maxima and solvents transcribed into validation/data/uvvis_experiment.toml with this citation and each value's primary reference; the paper's TD-DFT values are not used. (https://doi.org/10.1021/ct900298e)
- l7: R. Sedlak, T. Janowski, M. Pitoňák, J. Řezáč, P. Pulay and P. Hobza, Accuracy of Quantum Chemical Methods for Large Noncovalent Complexes, J. Chem. Theory Comput. 2013, 9, 3364-3374, https://doi.org/10.1021/ct400036b; structures and reference energies from BEGDB dataset 40, http://www.begdb.org/index.php?action=oneDataset&id=40. Terms: BEGDB's terms state that its data were released by their authors free of all copyright restrictions and may be redistributed only with full reference to the original work. The suite downloads the structures at run time; the reference energies are transcribed into validation/data/l7.toml with this citation. (http://www.begdb.org/index.php?action=license)
- psi4: D. G. A. Smith et al., Psi4 1.4: Open-source software for high-throughput quantum chemistry, J. Chem. Phys. 2020, 152, 184108, https://doi.org/10.1063/5.0006002; test files from psi4/psi4 at tag v1.10 (commit f2492db10de56b30b188239bdc6b4cfbc4a23bd5). Terms: LGPL-3.0 (COPYING.LESSER at the pinned commit). The input and output files are downloaded at run time and not redistributed; the molecular geometries of the four test inputs are copied into a0.toml, with this citation, as small factual inputs under the LGPL-3.0. (https://github.com/psi4/psi4/blob/f2492db10de56b30b188239bdc6b4cfbc4a23bd5/COPYING.LESSER)
- quest: M. Véril, A. Scemama, M. Caffarel, F. Lipparini, M. Boggio-Pasqua, D. Jacquemin and P.-F. Loos, QUESTDB: A database of highly accurate excitation energies for the electronic structure community, WIREs Comput. Mol. Sci. 2021, 11, e1517, https://doi.org/10.1002/wcms.1517; data from github.com/pfloos/QUESTDB at commit dc2ce7b5b26f9763c808cd06d7abd3de06974b6f. Terms: CC-BY-SA-4.0 (LICENSE at the pinned commit). The suite downloads the JSON and XYZ files at run time from the pinned commit and does not redistribute them; reports cite QUESTDB. (https://github.com/pfloos/QUESTDB/blob/dc2ce7b5b26f9763c808cd06d7abd3de06974b6f/LICENSE)
- s30l: R. Sure and S. Grimme, Comprehensive Benchmark of Association (Free) Energies of Realistic Host-Guest Complexes, J. Chem. Theory Comput. 2015, 11, 3785-3801, https://doi.org/10.1021/acs.jctc.5b00296; geometries and reference energies from github.com/grimme-lab/benchmark-S30L at commit 71dadff95584512c864e6b2c3d8d09ea676a6b9d. Terms: The repository states no licence (checked 2026-12-08). Downloaded at run time from the pinned commit and cited; not redistributed. The publisher's supporting information refuses automated downloads. (https://github.com/grimme-lab/benchmark-S30L/tree/71dadff95584512c864e6b2c3d8d09ea676a6b9d)
- sarkar2021: R. Sarkar, M. Boggio-Pasqua, P.-F. Loos and D. Jacquemin, Benchmarking TD-DFT and Wave Function Methods for Oscillator Strengths and Excited-State Dipole Moments, J. Chem. Theory Comput. 2021, 17, 1117-1132, https://doi.org/10.1021/acs.jctc.0c01228 (TD-DFT values computed by the authors with Gaussian 16, Revision A.03, in aug-cc-pVTZ at CC3/aug-cc-pVTZ geometries, which QUESTDB also holds). Terms: Published values transcribed into validation/data/uvvis_sarkar_a1.toml with this citation; the paper is not redistributed. (https://doi.org/10.1021/acs.jctc.0c01228)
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

## Appendix: every compared value
