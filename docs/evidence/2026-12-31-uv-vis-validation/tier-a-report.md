# Validation report (workstation-a-only profile)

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

- Profile: workstation-a-only.
- Compute window, from the jobs' own times: 2026-12-24T16:50:26.852521+00:00 to 2026-12-25T00:06:52.666466+00:00.
- Total job time: 14463 s across 150 jobs.
- Wall-clock time from the first job's start to the last job's end: 26186 s.
- Sessions of the suite that wrote these results:
  - 2026-12-31T04:45:44.243187+00:00 to 2026-12-31T04:45:44.508766+00:00: 0 jobs run, 150 reused.
- Engine image digest: `environment:annotated-types=0.8.0,argcomplete=3.8.0,ase=3.30.0,attrs=26.1.0,basis_set_exchange=0.12,contourpy=1.4.0,cycler=0.12.1,fonttools=4.69.1,geometric=1.1.1,h5py=3.16.0,hatchling=1.33.0,iniconfig=2.3.1,jsonschema=4.26.0,jsonschema-specifications=2025.9.1,kiwisolver=1.5.1,matplotlib=3.11.2,networkx=3.7,numpy=2.2.6,packaging=26.4,pathspec=1.1.1,pillow=13.0.0,pluggy=1.7.0,pydantic=2.14.4,pydantic_core=2.50.5,pygments=2.21.0,pyparsing=3.3.3,pyscf=2.15.1,pyscf-dispersion=1.7.0,pyscf-properties=0.1.0,pytest=9.2.0,python-dateutil=4.0.0,referencing=0.37.0,regex=2026.11.19,rpds-py=2026.9.1,scipy=1.18.1,setuptools=84.2.1,six=1.17.0,spglib=2.8.0,tomlkit=0.15.3,trove-classifiers=2026.9.21.13,typing-inspection=0.4.5,typing_extensions=4.16.0,tzdata=2026.6,unidecode=1.4.0 + sha256:6ab3c5995d4bd88dc790298fbb7f0faf3792482de19b9ba6a9a3305eff54ad4f`.
- Engine `environment:annotated-types=0.8.0,argcomplete=3.8.0,ase=3.30.0,attrs=26.1.0,basis_set_exchange=0.12,contourpy=1.4.0,cycler=0.12.1,fonttools=4.69.1,geometric=1.1.1,h5py=3.16.0,hatchling=1.33.0,iniconfig=2.3.1,jsonschema=4.26.0,jsonschema-specifications=2025.9.1,kiwisolver=1.5.1,matplotlib=3.11.2,networkx=3.7,numpy=2.2.6,packaging=26.4,pathspec=1.1.1,pillow=13.0.0,pluggy=1.7.0,pydantic=2.14.4,pydantic_core=2.50.5,pygments=2.21.0,pyparsing=3.3.3,pyscf=2.15.1,pyscf-dispersion=1.7.0,pyscf-properties=0.1.0,pytest=9.2.0,python-dateutil=4.0.0,referencing=0.37.0,regex=2026.11.19,rpds-py=2026.9.1,scipy=1.18.1,setuptools=84.2.1,six=1.17.0,spglib=2.8.0,tomlkit=0.15.3,trove-classifiers=2026.9.21.13,typing-inspection=0.4.5,typing_extensions=4.16.0,tzdata=2026.6,unidecode=1.4.0`: the venv <home>/qcw-env after module load CCconfig gentoo/2023 gcccore/.12.3 gcc/12.3 hwloc/2.9.1 ucx/1.14.1 libfabric/1.18.0 pmix/4.2.4 ucc/1.2.0 openmpi/4.1.5 flexiblas/3.3.1 imkl/2023.2.0 StdEnv/2023 mii/1.1.2, Python 3.12.16.
- Engine `sha256:6ab3c5995d4bd88dc790298fbb7f0faf3792482de19b9ba6a9a3305eff54ad4f`: the engine image ghcr.io/quachem/engine:0.9.0-gpu (sha256:6ab3c5995d4bd88dc790298fbb7f0faf3792482de19b9ba6a9a3305eff54ad4f).
- Workbench version: 0.9.2.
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

## UV-Vis, tier A0: CPU against GPU

Tier A0 runs every job on the CPU and on the GPU and compares them. It is the evidence that a tier run on either device gives the same states.

Tolerances (Design 2026-11-28 section 2.8 (provisional until a pilot run and a chemist's review)): 0.0001 eV per state energy and 0.0001 per oscillator strength between the CPU and the GPU.

Each job computes 5 singlet states by TDDFT in def2-svp (a method that defines its own basis keeps it), in the gas phase and in ethanol (IEF-PCM). Geometries are the QUESTDB CC3(Full)/aug-cc-pVTZ structures. States are compared in energy order.

| Molecule | Method | Phase | Largest energy difference (eV) | Largest oscillator strength difference | Result |
|---|---|---|---|---|---|
| formaldehyde | cam-b3lyp | gas | 3.3e-06 | 1.5e-07 | pass |
| ethylene | cam-b3lyp | gas | 3.0e-06 | 1.4e-06 | pass |
| pyridine | cam-b3lyp | gas | 2.3e-06 | 4.3e-07 | pass |
| acetone | cam-b3lyp | gas | 2.0e-05 | 2.9e-06 | pass |
| water | cam-b3lyp | gas | 3.0e-05 | 1.2e-06 | pass |
| benzene | cam-b3lyp | gas | 2.4e-06 | 1.3e-06 | pass |
| formaldehyde | cam-b3lyp | ethanol | 9.9e-07 | 1.1e-07 | pass |
| ethylene | cam-b3lyp | ethanol | 2.9e-06 | 3.1e-07 | pass |
| pyridine | cam-b3lyp | ethanol | 1.1e-05 | 2.6e-06 | pass |
| acetone | cam-b3lyp | ethanol | 8.4e-06 | 1.2e-06 | pass |
| water | cam-b3lyp | ethanol | 1.2e-05 | 7.4e-07 | pass |
| benzene | cam-b3lyp | ethanol | 2.8e-06 | 4.4e-06 | pass |
| formaldehyde | pbe0 | gas | 1.1e-06 | 4.5e-08 | pass |
| ethylene | pbe0 | gas | 8.5e-07 | 1.4e-07 | pass |
| pyridine | pbe0 | gas | 1.8e-05 | 9.9e-07 | pass |
| acetone | pbe0 | gas | 4.0e-05 | 9.3e-07 | pass |
| water | pbe0 | gas | 6.0e-06 | 2.7e-07 | pass |
| benzene | pbe0 | gas | 1.8e-07 | 7.8e-06 | pass |
| formaldehyde | pbe0 | ethanol | 2.0e-05 | 1.5e-06 | pass |
| ethylene | pbe0 | ethanol | 1.3e-06 | 1.4e-07 | pass |
| pyridine | pbe0 | ethanol | 9.9e-06 | 9.1e-07 | pass |
| acetone | pbe0 | ethanol | 1.9e-05 | 8.3e-07 | pass |
| water | pbe0 | ethanol | 4.1e-06 | 2.3e-07 | pass |
| benzene | pbe0 | ethanol | 2.4e-06 | 5.2e-06 | pass |
| formaldehyde | b3lyp | gas | 7.0e-06 | 1.8e-07 | pass |
| ethylene | b3lyp | gas | 1.8e-05 | 3.5e-08 | pass |
| pyridine | b3lyp | gas | 1.6e-05 | 2.6e-06 | pass |
| acetone | b3lyp | gas | 2.0e-05 | 1.1e-06 | pass |
| water | b3lyp | gas | 6.4e-06 | 2.8e-07 | pass |
| benzene | b3lyp | gas | 2.7e-06 | 1.4e-07 | pass |
| formaldehyde | b3lyp | ethanol | 3.3e-05 | 1.6e-06 | pass |
| ethylene | b3lyp | ethanol | 1.8e-05 | 7.4e-07 | pass |
| pyridine | b3lyp | ethanol | 1.2e-05 | 3.8e-07 | pass |
| acetone | b3lyp | ethanol | 2.6e-05 | 5.7e-06 | pass |
| water | b3lyp | ethanol | 3.8e-06 | 2.2e-07 | pass |
| benzene | b3lyp | ethanol | 5.4e-06 | 8.9e-06 | pass |
| formaldehyde | wb97x-3c | gas | 1.8e-05 | 2.1e-06 | pass |
| ethylene | wb97x-3c | gas | 1.4e-06 | 2.7e-07 | pass |
| pyridine | wb97x-3c | gas | 3.0e-05 | 2.4e-06 | pass |
| acetone | wb97x-3c | gas | 2.3e-05 | 7.7e-07 | pass |
| water | wb97x-3c | gas | 1.5e-05 | 4.6e-07 | pass |
| benzene | wb97x-3c | gas | 3.3e-06 | 4.6e-06 | pass |
| formaldehyde | wb97x-3c | ethanol | 1.6e-05 | 9.2e-07 | pass |
| ethylene | wb97x-3c | ethanol | 2.7e-06 | 2.1e-07 | pass |
| pyridine | wb97x-3c | ethanol | 3.5e-05 | 4.5e-06 | pass |
| acetone | wb97x-3c | ethanol | 3.1e-05 | 7.8e-07 | pass |
| water | wb97x-3c | ethanol | 2.8e-05 | 4.9e-07 | pass |
| benzene | wb97x-3c | ethanol | 3.2e-05 | 6.6e-06 | pass |
| formaldehyde | hf | gas | 7.3e-06 | 4.7e-07 | pass |
| ethylene | hf | gas | 1.6e-06 | 1.1e-07 | pass |
| pyridine | hf | gas | 7.6e-06 | 1.8e-06 | pass |
| acetone | hf | gas | 3.6e-05 | 8.1e-07 | pass |
| water | hf | gas | 1.5e-05 | 1.1e-06 | pass |
| benzene | hf | gas | 2.0e-06 | 5.7e-06 | pass |
| formaldehyde | hf | ethanol | 3.9e-06 | 1.3e-08 | pass |
| ethylene | hf | ethanol | 1.8e-06 | 7.7e-08 | pass |
| pyridine | hf | ethanol | 8.5e-06 | 7.8e-07 | pass |
| acetone | hf | ethanol | 1.2e-05 | 4.6e-07 | pass |
| water | hf | ethanol | 1.2e-05 | 1.0e-06 | pass |
| benzene | hf | ethanol | 1.8e-06 | 1.8e-06 | pass |

## UV-Vis, tier A1: published TDDFT excitations

Tier A1 ran on the GPU, as each job's provenance records.

The reference is Sarkar et al., J. Chem. Theory Comput. 2021, 17, 1117-1132: TDDFT excitation energies and length-gauge oscillator strengths for B3LYP, PBE0 and CAM-B3LYP in aug-cc-pvtz, computed with Gaussian 16 at the QUESTDB geometries (recorded as provenance only).

Tolerances (Design 2026-11-28 section 2.8 (provisional until a pilot run and a chemist's review)): 0.02 eV per state energy and 0.005 per oscillator strength.

A reference state that names its irreducible representation is matched to the computed singlet state of the same representation and the same position in energy order within it. The position is QUESTDB's, unless the method places a state of the same representation and another character below it that the reference does not list; the data file then gives the position in the method's own order with the reason, and the state's table says so. A reference state without a representation is matched to the computed singlet state of the same position in energy order, so a state that the workbench orders differently from the reference shows as a difference.

The reference computed its excitations with Gaussian 16 and a frozen core, and the workbench correlates all electrons: PySCF's TDDFT classes accept frozen orbitals on the CPU, GPU4PySCF 1.9.2 has no such option, and the UV-Vis step passes none, so freezing the core would need an engine change. The reference also used Gaussian's ultrafine grid, and the workbench uses its default integration grid. The size of these differences is not yet measured; the first run that has reference data measures it.

| Molecule | Method | Largest energy difference (eV) | Largest oscillator strength difference | Result |
|---|---|---|---|---|
| formaldehyde | b3lyp | 0.002 | 0.0006 | pass |
| formaldehyde | pbe0 | 0.001 | 0.0004 | pass |
| formaldehyde | cam-b3lyp | 0.009 | 0.0003 | pass |
| ethylene | b3lyp | 0.001 | 0.0001 | pass |
| ethylene | pbe0 | 0.000 | 0.0001 | pass |
| ethylene | cam-b3lyp | 0.001 | 0.0002 | pass |
| ketene | b3lyp | 0.000 | 0.0001 | pass |
| ketene | pbe0 | 0.000 | 0.0004 | pass |
| ketene | cam-b3lyp | 0.001 | 0.0002 | pass |
| diazomethane | b3lyp | 0.001 | 0.0002 | pass |
| diazomethane | pbe0 | 0.001 | 0.0005 | pass |
| diazomethane | cam-b3lyp | 0.001 | 0.0004 | pass |
| diazirine | b3lyp | 0.002 | 0.0005 | pass |
| diazirine | pbe0 | 0.001 | 0.0004 | pass |
| diazirine | cam-b3lyp | 0.002 | 0.0004 | pass |
| cf2 | b3lyp | 0.006 | 0.0005 | pass |
| cf2 | pbe0 | 0.006 | 0.0004 | pass |
| cf2 | cam-b3lyp | 0.005 | 0.0006 | pass |
| silylidene | b3lyp | 0.004 | 0.0001 | pass |
| silylidene | pbe0 | 0.005 | 0.0001 | pass |
| silylidene | cam-b3lyp | 0.005 | 0.0003 | pass |
| cyclopropene | b3lyp | 0.001 | 0.0002 | pass |
| cyclopropene | pbe0 | 0.000 | 0.0010 | pass |
| cyclopropene | cam-b3lyp | 0.001 | 0.0001 | pass |
| thioformaldehyde | b3lyp | 0.001 | 0.0045 | pass |
| thioformaldehyde | pbe0 | 0.001 | 0.0004 | pass |
| thioformaldehyde | cam-b3lyp | 0.002 | 0.0005 | pass |
| hcf | b3lyp | 0.002 | 0.0005 | pass |
| hcf | pbe0 | 0.002 | 0.0001 | pass |
| hcf | cam-b3lyp | 0.002 | 0.0002 | pass |

### formaldehyde, b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 2A1 n-3p (Rydberg) | 7.305 | 7.305 | 0.0380 | 0.0376 | pass |
| 2 3A1 pi-pi* (valence) | 9.178 | 9.176 | 0.1020 | 0.1014 | pass |
| 1 1A2 n-pi* (valence) | 3.918 | 3.917 | 0.0000 | 0.0000 | pass |
| 2 2B2 n-3p (Rydberg) | 7.471 | 7.471 | 0.0260 | 0.0257 | pass |

### formaldehyde, pbe0

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 2A1 n-3p (Rydberg) | 7.565 | 7.565 | 0.0380 | 0.0382 | pass |
| 2 3A1 pi-pi* (valence) | 9.345 | 9.344 | 0.1200 | 0.1196 | pass |
| 1 1A2 n-pi* (valence) | 3.926 | 3.926 | 0.0000 | 0.0000 | pass |
| 1 1B2 n-3s (Rydberg) | 6.734 | 6.734 | 0.0250 | 0.0252 | pass |
| 2 2B2 n-3p (Rydberg) | 7.700 | 7.700 | 0.0260 | 0.0264 | pass |

### formaldehyde, cam-b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 2A1 n-3p (Rydberg) | 7.777 | 7.777 | 0.0450 | 0.0449 | pass |
| 2 3A1 pi-pi* (valence) | 9.328 | 9.328 | 0.1250 | 0.1250 | pass |
| 1 1A2 n-pi* (valence) | 3.914 | 3.914 | 0.0000 | 0.0000 | pass |
| 1 1B2 n-3s (Rydberg) | 6.885 | 6.885 | 0.0190 | 0.0189 | pass |
| 2 2B2 n-3p (Rydberg) | 7.750 | 7.759 | 0.0360 | 0.0363 | pass |

### ethylene, b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 1B1u pi-pi* (valence) | 7.385 | 7.385 | 0.3190 | 0.3190 | pass |
| 1 1B3u pi-3s (Rydberg) | 6.628 | 6.627 | 0.0630 | 0.0629 | pass |

### ethylene, pbe0

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 1B3u pi-3s (Rydberg) | 6.878 | 6.878 | 0.0650 | 0.0651 | pass |

### ethylene, cam-b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 1B1u pi-pi* (valence) | 7.462 | 7.461 | 0.3420 | 0.3420 | pass |
| 1 1B3u pi-3s (Rydberg) | 6.933 | 6.933 | 0.0710 | 0.0708 | pass |

### ketene, b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 2A1 pi-pi* (valence) | 7.001 | 7.001 | 0.1070 | 0.1069 | pass |
| 1 1A2 pi-pi* (valence) | 3.877 | 3.877 | 0.0000 | 0.0000 | pass |
| 2 2A2 pi-3p (Rydberg) | 6.592 | 6.592 | 0.0000 | 0.0000 | pass |
| 1 1B1 pi-3s (Rydberg) | 5.622 | 5.622 | 0.0320 | 0.0321 | pass |

### ketene, pbe0

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 2A1 pi-pi* (valence) | 7.179 | 7.179 | 0.1150 | 0.1147 | pass |
| 1 1A2 pi-pi* (valence) | 3.934 | 3.934 | 0.0000 | 0.0000 | pass |
| 2 2A2 pi-3p (Rydberg) | 6.839 | 6.839 | 0.0000 | 0.0000 | pass |
| 1 1B1 pi-3s (Rydberg) | 5.852 | 5.852 | 0.0340 | 0.0336 | pass |

### ketene, cam-b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 2A1 pi-pi* (valence) | 7.183 | 7.183 | 0.1310 | 0.1308 | pass |
| 1 1A2 pi-pi* (valence) | 3.881 | 3.881 | 0.0000 | 0.0000 | pass |
| 2 2A2 pi-3p (Rydberg) | 6.926 | 6.927 | 0.0000 | 0.0000 | pass |
| 1 1B1 pi-3s (Rydberg) | 5.855 | 5.854 | 0.0330 | 0.0332 | pass |

### diazomethane, b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 2A1 pi-pi* (valence) | 5.769 | 5.768 | 0.1870 | 0.1868 | pass |
| 1 1A2 pi-pi* (valence) | 2.997 | 2.997 | 0.0000 | 0.0000 | pass |
| 1 1B1 pi-3s (Rydberg) | 5.157 | 5.156 | 0.0160 | 0.0162 | pass |

### diazomethane, pbe0

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 2A1 pi-pi* (valence) | 5.898 | 5.898 | 0.1950 | 0.1952 | pass |
| 1 1A2 pi-pi* (valence) | 3.035 | 3.035 | 0.0000 | 0.0000 | pass |
| 1 1B1 pi-3s (Rydberg) | 5.356 | 5.355 | 0.0170 | 0.0165 | pass |

### diazomethane, cam-b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 2A1 pi-pi* (valence) | 5.826 | 5.825 | 0.2120 | 0.2116 | pass |
| 1 1A2 pi-pi* (valence) | 2.972 | 2.972 | 0.0000 | 0.0000 | pass |
| 1 1B1 pi-3s (Rydberg) | 5.343 | 5.342 | 0.0150 | 0.0153 | pass |

### diazirine, b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 2A1 n-3p (Rydberg) | 7.521 | 7.521 | 0.1030 | 0.1030 | pass |
| 1 1A2 sigma-pi* (valence) | 7.145 | 7.143 | 0.0000 | 0.0000 | pass |
| 1 1B1 n-pi* (valence) | 3.891 | 3.891 | 0.0020 | 0.0015 | pass |
| 1 1B2 n-3s (Rydberg) | 6.781 | 6.780 | 0.0000 | 0.0000 | pass |

### diazirine, pbe0

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 1A2 sigma-pi* (valence) | 7.193 | 7.192 | 0.0000 | 0.0000 | pass |
| 1 1B1 n-pi* (valence) | 3.941 | 3.940 | 0.0010 | 0.0014 | pass |
| 1 1B2 n-3s (Rydberg) | 7.005 | 7.004 | 0.0020 | 0.0019 | pass |

### diazirine, cam-b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 2A1 n-3p (Rydberg) | 7.800 | 7.800 | 0.1190 | 0.1187 | pass |
| 1 1A2 sigma-pi* (valence) | 7.207 | 7.205 | 0.0000 | 0.0000 | pass |
| 1 1B1 n-pi* (valence) | 3.887 | 3.886 | 0.0020 | 0.0016 | pass |
| 1 1B2 n-3s (Rydberg) | 7.125 | 7.125 | 0.0050 | 0.0047 | pass |

### cf2, b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 1B1 n-pi* (valence) | 4.790 | 4.784 | 0.0330 | 0.0325 | pass |

### cf2, pbe0

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 1B1 n-pi* (valence) | 4.779 | 4.773 | 0.0320 | 0.0324 | pass |

### cf2, cam-b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 1B1 n-pi* (valence) | 4.773 | 4.768 | 0.0330 | 0.0324 | pass |

### silylidene, b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 1A2 pi-pi* (valence) | 2.176 | 2.175 | 0.0000 | 0.0000 | pass |
| 1 1B2 n-pi* (valence) | 3.795 | 3.791 | 0.0350 | 0.0349 | pass |

### silylidene, pbe0

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 1A2 pi-pi* (valence) | 2.240 | 2.239 | 0.0000 | 0.0000 | pass |
| 1 1B2 n-pi* (valence) | 3.793 | 3.788 | 0.0360 | 0.0359 | pass |

### silylidene, cam-b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 1A2 pi-pi* (valence) | 2.223 | 2.222 | 0.0000 | 0.0000 | pass |
| 1 1B2 n-pi* (valence) | 3.808 | 3.803 | 0.0360 | 0.0363 | pass |

### cyclopropene, b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 1B1 sigma-pi* (valence) | 6.363 | 6.362 | 0.0040 | 0.0042 | pass |
| 1 1B2 pi-pi* (valence) | 6.151 | 6.150 | 0.0640 | 0.0641 | pass |

1B1 sigma-pi* (valence) is matched to computed B1 state 2: B3LYP places a pi-3s Rydberg B1 state (HOMO to LUMO+1, a diffuse virtual orbital) below the sigma-pi* state (HOMO-1 to LUMO, the compact pi* orbital); QUESTDB and the reference list only the sigma-pi* state, so it is the second B1 state of this method (docs/evidence/2026-12-09-uv-vis-davidson-space)

### cyclopropene, pbe0

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 1B1 sigma-pi* (valence) | 6.462 | 6.462 | 0.0040 | 0.0030 | pass |
| 1 1B2 pi-pi* (valence) | 6.252 | 6.252 | 0.0660 | 0.0658 | pass |

1B1 sigma-pi* (valence) is matched to computed B1 state 2: PBE0 places a pi-3s Rydberg B1 state (HOMO to LUMO+1, a diffuse virtual orbital) below the sigma-pi* state (HOMO-1 to LUMO, the compact pi* orbital); QUESTDB and the reference list only the sigma-pi* state, so it is the second B1 state of this method (docs/evidence/2026-12-09-uv-vis-davidson-space)

### cyclopropene, cam-b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 1B1 sigma-pi* (valence) | 6.457 | 6.456 | 0.0010 | 0.0009 | pass |
| 1 1B2 pi-pi* (valence) | 6.267 | 6.266 | 0.0720 | 0.0719 | pass |

### thioformaldehyde, b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 2A1 pi-pi* (valence) | 6.206 | 6.206 | 0.1030 | 0.1075 | pass |
| 1 1A2 n-pi* (valence) | 2.194 | 2.193 | 0.0000 | 0.0000 | pass |
| 1 1B2 n-3s (Rydberg); Tables S6 and S12 print B1 | 5.394 | 5.394 | 0.0050 | 0.0050 | pass |

### thioformaldehyde, pbe0

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 2A1 pi-pi* (valence) | 6.289 | 6.288 | 0.1870 | 0.1870 | pass |
| 1 1A2 n-pi* (valence) | 2.215 | 2.215 | 0.0000 | 0.0000 | pass |
| 1 1B2 n-3s (Rydberg); Tables S6 and S12 print B1 | 5.647 | 5.647 | 0.0060 | 0.0064 | pass |

### thioformaldehyde, cam-b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 2A1 pi-pi* (valence) | 6.188 | 6.186 | 0.1990 | 0.1985 | pass |
| 1 1A2 n-pi* (valence) | 2.182 | 2.181 | 0.0000 | 0.0000 | pass |
| 1 1B2 n-3s (Rydberg); Tables S6 and S12 print B1 | 5.784 | 5.784 | 0.0140 | 0.0139 | pass |

### hcf, b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 1A'' n-pi* (valence) | 2.265 | 2.263 | 0.0060 | 0.0055 | pass |

### hcf, pbe0

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 1A'' n-pi* (valence) | 2.207 | 2.205 | 0.0050 | 0.0051 | pass |

### hcf, cam-b3lyp

| State | Reference (eV) | Workbench (eV) | Reference f | Workbench f | Result |
|---|---|---|---|---|---|
| 1 1A'' n-pi* (valence) | 2.193 | 2.191 | 0.0050 | 0.0052 | pass |

## UV-Vis, tier B: QUESTDB theoretical best estimates

No tier B molecule ran in this profile.

## Appendix: every compared value
