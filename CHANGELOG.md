# Changelog

Each release has one entry, newest first, written from its GitHub release notes. The steps for a release are in [RELEASING.md](RELEASING.md).

## 0.12.0 (early preview)

Quachem Workbench 0.12.0 publishes the UV-Vis validation report and adds the barriers of a reaction set to its download for a paper. You can keep your engine image from 0.11.0. Update with `uv tool upgrade quachem`. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.12.0).

### UV-Vis spectra are validated for full TDDFT

- We compared 78 excited states of small molecules with published TDDFT values. The largest differences were 0.009 eV in energy and 0.0045 in oscillator strength.
- Against the best theoretical estimates, singlet valence states are off by 0.29 to 0.31 eV on average with ωB97X-3c, CAM-B3LYP, PBE0 and B3LYP. Triplet states come out 0.3 to 0.5 eV too low.
- Against the measured spectra of 30 dyes, with CAM-B3LYP, the average error is 0.65 eV in the gas phase and 0.37 eV with the solvent model.
- Jobs at the levels the report covers no longer carry the "unvalidated" note. The Tamm-Dancoff approximation and other basis sets still do.
- Evidence: `docs/evidence/2026-12-31-uv-vis-validation`.

### Barriers in the download for a paper

- A reaction set's download now has `barriers.csv`, with the forward, reverse and reaction energies in kJ/mol. Its `METHODS.md` says how the barriers were computed and cites the sources.
- An NMR set's `METHODS.md` says how the conformers were found.

### Also fixed

- The methods text of a job set left out transition states, relaxed scans and NMR shieldings. **If you copied the methods text of such a set into a manuscript, copy it again.**

## 0.11.0 (early preview)

Quachem Workbench 0.11.0 lets a cluster's operators install PySCF once for every Quachem user. It needs a new engine image if you run jobs in the image: run `qcw engine build`. Update with `uv tool upgrade quachem`. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.11.0).

### One PySCF for a whole cluster

- Operators can install PySCF 2.15 and the engine's other packages as a module named `quachem-engine`. They get a [list of the packages](cluster-module/packages.md), files that pin each one by its checksum, a module file and an optional script. A dry run of the script prints every package and command. They can also use their own tools. The [instructions](cluster-module/README.md) are short.
- The workbench finds the module when you connect. It proposes it first when you set up a cluster from its address, and you can choose it for an existing cluster on the Targets page or with `qcw targets set hpc --setup module`. You then install nothing yourself.
- A cluster without the module works as before, with its own Python and PySCF.
- We installed the module on a university cluster and ran a water molecule with r2SCAN-3c through it. The energy matched the engine image's to 4e-14 Eh. Evidence: `docs/evidence/2026-12-31-shared-module`.
- The module's GPU packages are untested. QM/MM jobs and crystals need the engine image or an environment of your own.

### Also fixed

- When a cluster's accounting records arrive late, a job that has just ended is shown as unknown and checked again for five minutes. Before, the workbench reported straight away that it could not tell how the job ended.

## 0.10.1 (early preview)

Quachem Workbench 0.10.1 fixes UV-Vis spectra that could leave out the lowest state. It needs a new engine image: run `qcw engine build`. Update with `uv tool upgrade quachem`. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.10.1).

### Please check your UV-Vis results

**In versions 0.9.0 to 0.10.0, a UV-Vis job could leave out the lowest excited state, with no warning, when the ground state was just barely unstable for the chosen method. If you ran UV-Vis jobs with those versions, run again any result you rely on.**

- We found it in one job: the triplet states of nitrosomethane with PBE0. It can affect full TDDFT, the default, and TDHF, on a CPU or a GPU. The Tamm-Dancoff approximation is not affected.
- Such a job now stops and says that the ground state is unstable. For triplet states it suggests the Tamm-Dancoff approximation.
- Ten other validation jobs that ran with the old check gave the same energies with the new one. Evidence: `docs/evidence/2026-12-31-uv-vis-near-instability`.

### Also fixed

- Validation jobs that label each state's symmetry could list the same state several times. Other jobs are not affected.

## 0.10.0 (early preview)

Quachem Workbench 0.10.0 sets up a Slurm cluster from its address, computes reaction barriers in the browser, and adds crystals and slabs (periodic DFT). It needs a new engine image: run `qcw engine build`. Update with `uv tool upgrade quachem`. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.10.0).

### Set up a cluster from its address

- You can set up a Slurm cluster from its address. Enter the address and your user name, sign in, and the workbench proposes the account, partition, folder, time limit, memory and GPUs, with a reason for each. You can change any of them before you save the cluster.
- The workbench looks at the cluster with commands that only read. When one gives no answer, it tries another way and goes on.
- You can try the settings with a short test job (1 CPU, 2 minutes). You see its script first, and the workbench submits it only when you press the button.
- When something is missing, the workbench writes a short text that you can send to the cluster's support. It leaves out your user name, home folder and addresses.
- On the command line, use `qcw targets discover start hpc --host hpc.example.org --user you`.
- We ran the whole setup on one university cluster: sign-in, checks, test job, the cluster's own PySCF, and a real water calculation. Other clusters are untested. Evidence: `docs/evidence/2026-12-30-cluster-setup`.
- Jobs now find the cluster's modules on clusters whose batch jobs start without the `module` command. Before, a job that used the cluster's own Python failed there.

### Transition states and barriers in the browser

- You can compute a barrier from jobs that have already finished: choose "Compute a barrier from finished jobs" on the project page, or run `qcw sets reaction-create`.
- The New job form has a "Reaction barrier" mode. You give each molecule a role, and the app submits the reactants, the products and the transition-state guess as one set.
- In the 3D editor, `rc 1, 3` marks a reaction coordinate. "Scan this coordinate" and "Use as transition-state guess" fill in the New job form.
- The Transition state tab shows the search, the imaginary mode's motion and the reaction path with its ends. The Scan tab shows one- and two-coordinate scans, and starts a search from the point you choose. The IR tab can show the motion of any vibration.
- The set page shows each molecule's state, the energy diagram and the barrier table with a CSV download, or says why there is no barrier.
- Downloaded reaction paths, scans and vibration animations now say so when they hold stand-in values from the demonstration target.
- Transition-state searches and relaxed scans are unvalidated. Please check your work.

### Crystals and slabs (periodic DFT)

- You can compute a crystal or a slab from a CIF, POSCAR or extended XYZ file, from the 3D editor or from a job file: its energy, band gap and density of states, its relaxed atoms or cell, its band structure, and an optional HSE06 or PBE0 band gap. The default is PBE-D3(BJ) with GTH pseudopotentials (provisional). Guide: `docs/guides/crystals.md`. Example: `examples/silicon.toml`. Tests, on the CPU: `tests/engine/test_engine_periodic_scf.py`, `test_engine_periodic_forces.py`, `test_engine_periodic_relax.py`, `test_engine_periodic_bands.py`, `test_engine_periodic_run.py`.
- Job sets compare polymorphs, and one slab with an adsorbate gives an adsorption energy. Tests: `tests/unit/test_periodic_sets.py`, `tests/unit/test_api_periodic.py`.
- The app shows the size of a job before you submit it, and warns when it is too large for a CPU. A job that has too little memory stops at once and says how much it needs. Tests: `tests/unit/test_periodic_cost.py`.
- Crystals of nonmetals (without helium and neon), lithium, magnesium, aluminium and zinc run on the GPU when the target has one. It gives the CPU's results in fourteen test cases. Tests: `tests/engine/test_engine_periodic_gpu.py`, `tests/unit/test_periodic_gpu.py`.
- Commands: `qcw periodic check`, `qcw jobs crystal`, and `qcw jobs spectrum --kind bands` or `dos`.

### Fixes

- `qcw run` reports finished QM/MM and preparation jobs, and a project's archive writes the methods paragraphs of QM/MM results.
- The New job form for proteins no longer starts on a target that computes stand-in values.

### What does not work yet

- Periodic DFT is unvalidated. Please check your work.
- Crystals with helium, neon or any other metal run on the CPU only. The app cannot estimate the memory or the time of a GPU job.
- On the CPU, small crystals of light, soft elements such as silicon take minutes to hours. A single point took 8 hours for magnesium oxide (2 atoms) and 10 hours for quartz (9 atoms) on 8 threads, and larger oxides and most molecular crystals are not practical yet.

## 0.9.2 (early preview)

Quachem Workbench 0.9.2 makes predicted 13C NMR shifts much more accurate at the four methods we checked. It uses the same engine image as 0.9.0. Update with `uv tool upgrade quachem`. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.9.2).

### Please check 13C NMR shifts from 0.9.0 and 0.9.1

**In 0.9.0 and 0.9.1, NMR shifts were by default taken directly against TMS computed at the same level, with no error size. Compared with the measured shifts of the DELTA50 set, those 13C shifts were 5 to 9 ppm off on average, depending on the method. If you relied on 13C shifts from these versions, look at them again.**

- At the four levels we checked, the app now converts shieldings with a line fitted to DELTA50's measured shifts: r2SCAN-3c structures with B3LYP/pcSseg-2 (the default), B3LYP/pcSseg-1, PBE0/pcSseg-2 or CAM-B3LYP/pcSseg-2. The leave-one-out RMSD is 0.12 to 0.14 ppm for 1H and 1.8 to 2.1 ppm for 13C, measured on the 50 molecules the line was fitted to. The fitted line is provisional.
- Stored jobs at those levels show new shifts, because the conversion is applied when a job is opened. The NMR tab, `qcw jobs nmr-shifts`, the CSV and JCAMP-DX downloads and the methods paragraph say which conversion produced the numbers, and give the fitted line's error. The conversion menu still offers TMS.
- At other levels, 13C shifts are still taken against TMS, and the app now warns that this was 5 to 9 ppm off on average in this comparison.
- NMR shifts are still unvalidated. DELTA50's independent probe set is not transcribed, and a chemist has not reviewed the results. Evidence: `docs/evidence/2026-12-24-nmr-delta50`. The validation status page will show these results in a later release.

## 0.9.1 (early preview)

You can now install Quachem Workbench with one command: `uv tool install quachem`. You no longer need Git, Node.js or the source code. It uses the same engine image as 0.9.0, so there is nothing new to download if you already have that one. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.9.1).

- The app is published on [PyPI](https://pypi.org/project/quachem/) as `quachem`, with the browser interface built in. The command is still `qcw`, and you still need Docker to run calculations on your own computer.
- `uv tool upgrade quachem` installs a newer release.
- `qcw --version` prints the version.
- If you run the workbench from its source code, `uv sync --extra app` works as before, and your projects and settings do not change.
- Each package is installed and started on Linux and Windows before it is published. Test: `scripts/package_smoke.py`.

## 0.9.0 (early preview)

Quachem Workbench 0.9.0 fixes UV-Vis spectra computed on a GPU, and adds NMR shifts, transition states and barriers, QM/MM on proteins, a 3D editor for proteins and crystals, and saving a job as a PySCF script. It needs a new engine image: run `qcw engine build`. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.9.0).

### Please check your GPU UV-Vis results

**In versions 0.3.0 to 0.8.0, a UV-Vis spectrum computed on a GPU could leave out excited states, with no warning. If you ran UV-Vis jobs on a GPU with those versions, run them again for molecules with symmetry, and for any other result you rely on.**

- Benzene's brightest band was missing when a job reported five states. Dark states were missing from benzene and naphthalene at several numbers of states, so asking for more states does not make a spectrum safe.
- At the default of ten reported states, nothing was missing in the structures we tested: benzene, two slightly distorted benzenes, naphthalene and 1-phenylethanol. These few tests do not prove that other molecules are safe.
- We found the fault in full TDDFT, the default. The Tamm-Dancoff approximation lost nothing in two benzene jobs, and no state was missing in 569 jobs computed on a CPU.
- The app now shows a note on each stored spectrum that could be affected, on the job page, in `qcw jobs result` and in the download for a paper.
- The cause is a GPU4PySCF setting, reported as [pyscf/gpu4pyscf#1105](https://github.com/pyscf/gpu4pyscf/issues/1105). Evidence: `docs/evidence/2026-12-09-uv-vis-davidson-space`. Tests: `tests/engine/test_engine_excited_gpu.py`.

### What changed

**NMR shifts**

- A job can compute 1H and 13C shifts at its final structure, with B3LYP, PBE0, CAM-B3LYP or Hartree-Fock. The workbench runs the TMS reference for you and averages equivalent atoms. Tests: `tests/engine/test_engine_nmr.py`, `tests/unit/test_nmr_shifts.py`.
- An NMR set averages the conformers of each candidate structure and ranks the candidates against your measured shifts. Tests: `tests/unit/test_nmr_sets.py`.
- For six small molecules, B3LYP and PBE0 shieldings on the GPU and the CPU agree within 1.5e-4 ppm (`docs/evidence/2026-12-23-nmr-tier-a0`).
- Each result records the commit of pyscf-properties, the code that computes the shieldings, and shifts are only taken against a reference from the same commit.

**Transition states and barriers**

- A transition-state job finds a saddle point from your structure, checks that it has one imaginary frequency, and follows the reaction path to both ends. Tests: `tests/engine/test_engine_ts.py`, `tests/engine/test_engine_irc.py`.
- A relaxed scan steps up to two bonds, angles or dihedrals, and its highest point can start a transition-state search. Tests: `tests/engine/test_engine_scan.py`.
- A reaction set gives forward and reverse barriers, rates and an energy diagram. Tests: `tests/unit/test_reaction_sets.py`.

**QM/MM on proteins**

- A QM/MM job computes a region of a protein with DFT and the rest with the Amber force fields, as a single point or an optimisation. Tests: `tests/engine/test_engine_qmmm_total.py`, `tests/engine/test_engine_qmmm_run_bundle.py`.
- A preparation job adds missing atoms, protonation states, hydrogens and water to a PDB or mmCIF file. Guide: `docs/guides/qmmm.md`. Tests: `tests/engine/test_engine_prepare_protein.py`.
- PBE0-D3(0) is offered for comparison with published QM/MM work.

**3D editor**

- The editor opens proteins and crystals from PDB, mmCIF, CIF, POSCAR and extended XYZ files, and the New job form fetches a PDB entry by its ID. Tests: `tests/unit/structio/`.
- For proteins, you can add hydrogens, choose a quantum region, and add a ligand from SMILES or a sketch, then move and turn it and check its contacts. Tests: `tests/unit/editor/test_ligand.py`, `tests/unit/editor/test_qmregion.py`.
- For crystals, you can find the space group, build supercells and surface slabs, and show the neighbouring cells. Tests: `tests/unit/editor/test_crystal_commands.py`.

**Save a job as a PySCF script**

- You can save a finished calculation as a plain PySCF script, change it, and run it anywhere or as your own script job. The script shows every setting the job used and prints its numbers beside the job's. Tests: `tests/engine/test_engine_saved_script.py`.

**Clusters and computers**

- A cluster whose own PySCF is too old for r2SCAN-3c, ωB97X-3c or UV-Vis can now be set up with uv, which installs the engine's PySCF in your home folder (`qcw targets setup-env --with uv`). It runs on the CPU only. An r2SCAN-3c water energy from this setup matched the engine image's within 3e-14 Eh (`docs/evidence/2026-12-21-uv-setup-cluster`).
- Several GPU jobs can share one GPU (`qcw targets set local --jobs-per-gpu 3`).
- The engine images include one for NVIDIA GH200 nodes.
- The app fits a phone-width screen.

**UV-Vis**

- Excited states that do not converge are run again with more iterations, and the result records each retry. Tests: `tests/unit/test_runner_excited.py`.
- The validation results so far, and what still has to run, are in `docs/evidence/2026-11-28-uv-vis-validation`.

### Behaviour changes

- Results are written at schema version 3 and job sets at version 2. The app still reads the earlier versions.
- Each job in the output of `qcw run --json` has a `task` field.
- Copying the workbench's files to a cluster a second time no longer fails on systems whose login shell runs a logout script, such as Ubuntu.

### Fixes

- Some UV-Vis jobs no longer stop with "the ground state is unstable" when it is stable, as happened with diazirine and tetrazine. Evidence: `docs/evidence/2026-12-08-cluster-uv-vis`.
- The `docker run` line in a script job's download for a paper can now write its files on Linux, and gives a GPU script the GPU. Tests: `tests/unit/test_paper_downloads.py`.
- Several `qcw run --out` commands started at once for a new project folder no longer fail when another one creates it first.

### Upgrading

- Run `qcw engine build`, which downloads engine image 0.9.0. Release 0.8.0 used engine image 0.7.0.

### What is not in this release

- NMR shifts, transition-state searches, relaxed scans, QM/MM and UV-Vis spectra are unvalidated, and so are the editor's protonation, quantum regions, active-site models, space groups and slabs. Please check your work. `docs/validation-status.md` lists what is planned for each capability.
- The GH200 image has not run on a GH200 yet.
- A quantum region with a high-spin transition metal may not converge: an iron(II) test failed on both the CPU and the GPU. The app warns you before you submit one.
- Calculations on crystals (periodic DFT) are planned. The editor builds and saves crystals today.
- Chemistry defaults stay provisional until a chemist has reviewed them.

## 0.8.0 (early preview)

Quachem Workbench 0.8.0 runs jobs on a Slurm cluster with the cluster's own Python and PySCF, so clusters no longer need our engine image. It needs a new engine image on your own computer: run `qcw engine build`. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.8.0).

### What changed

- Clusters no longer need the engine image. A Slurm target runs each job as an ordinary sbatch script with the cluster's own Python and PySCF modules, and this is the default for new Slurm targets; the engine image is opt-in. After you connect, the workbench checks the cluster, proposes the commands that set up `~/quachem/env` from the site's wheel collection or PyPI, and runs them over your login if you say yes. You can also run them yourself, or name an environment you already have (the targets page, or `qcw targets setup-env` and `qcw targets check-env`). Guide: `docs/guides/cluster-software.md`. Tests: `tests/unit/test_cluster_software.py`, `tests/unit/test_cluster_software_executor.py` and `tests/slurm_cluster/test_cluster_software.py`.
- A water optimisation and frequencies on a university cluster's own PySCF 2.14.0 matched the engine image's result to 9e-14 Eh, and the frequencies to 0.04 cm⁻¹ (`docs/evidence/2026-12-12-cluster-software-check`).
- Results from the cluster's own software record the modules, the environment, the Python version and every package version, and carry the note "Results from the cluster's PySCF <version> are unvalidated. Please check your work."
- The job page has "View job script" for jobs on SSH and Slurm targets, and `qcw jobs job-script` prints the script.
- The runner applies its PySCF Krylov fix at run time, so the same fix runs in the engine image and on a cluster's PySCF 2.15.1. Tests: `tests/engine/test_engine_pyscf_patch.py`.
- A new CI job runs the CPU engine tests outside the image with PySCF 2.14.0, the oldest version the runner supports (`scripts/venv-engine-tests.sh`).

### Behaviour changes

- `qcw targets add-slurm` defaults to `--runtime cluster`; pass `--runtime apptainer` or `--runtime enroot` for the engine image.
- r2SCAN-3c runs on the GPU only where GPU4PySCF carries the engine image's gcp patch; elsewhere it runs on the CPU, and the result says why.
- On a cluster whose PySCF is older than 2.15, r2SCAN-3c, ωB97X-3c and UV-Vis spectra are refused when you submit, with the reason, because PySCF 2.14 has no 3c methods and gives different UV-Vis triplet energies. Choose B3LYP-D3(BJ), PBE0-D3(BJ), ωB97X-V or Hartree-Fock there. IR intensities on PySCF 2.14 are less precise than on 2.15.1, while the frequencies agree.

### Upgrading

- Run `qcw engine build`, which downloads engine image 0.7.0; release 0.7.0 used engine image 0.6.0 (`tests/invariants/test_engine_version.py`).

### What is not in this release

- The UV-Vis fixes and validation in progress are on the `uv-vis` branch. UV-Vis results stay unvalidated, and the chemistry defaults stay provisional until a chemist has reviewed them.

### How it was tested

- The host tests on Ubuntu, Windows and macOS, the interface tests, the engine tests in the engine images on amd64 and arm64, the CPU engine tests at the PySCF 2.14.0 floor, and the Slurm test cluster, which set up a venv from PyPI and ran a water single point in cluster-software mode.
- The manual check on a university Slurm cluster: the setup the workbench proposes there, its environment check, the runner's files and a water optimisation and frequencies on the CPU.

## 0.7.0 (early preview)

Quachem Workbench 0.7.0 runs your own PySCF scripts as jobs, runs r2SCAN-3c on the GPU, limits each GPU job to a share of the GPU's memory, and publishes the engine images for x86-64 and arm64 on the GitHub Container Registry. It needs a new engine image: run `qcw engine build`. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.7.0).

### What changed

- You can run your own PySCF script as a job from the New job form, a job file's `[script]` table or `POST /submissions`. It runs with no network, a read-only job folder and a time limit, and its result carries the note "Your own scripts are unvalidated. Please check your work." Guide: `docs/guides/script-jobs.md`. Tests: `tests/unit/test_runner_script.py`, `tests/unit/test_api_scripts.py` and `tests/unit/test_cli_scripts.py`.
- Every script an agent submits waits for your approval, which shows the whole script, and Settings or an administrator's policy file can change that or switch script jobs off. Tests: `tests/unit/test_script_approval.py` and `tests/unit/test_script_switch.py`.
- `qcw jobs result`, `qcw jobs files`, `qcw jobs script` and `qcw scripts templates` read a script job's values, files and script, and the starter templates.
- r2SCAN-3c, the default method, runs on the GPU, and its GPU and CPU energies agree to 2e-11 hartree on water and aspirin. Tests: `tests/engine/test_engine_r2scan3c_gpu.py`.
- Each GPU job uses at most a share of the GPU's memory, by default 6 GB of an 8 GB card on the local target, and you can set the share with `qcw targets set NAME --gpu-memory GB` or on the targets page. Tests: `tests/unit/test_gpu_memory.py` and `tests/engine/test_engine_gpu_memory.py`.
- The engine runs on arm64 as well as x86-64, so Apple silicon Macs run jobs on the CPU. GPU jobs still need an NVIDIA GPU on x86-64. Tests: the CPU engine tests on GitHub's amd64 and arm64 runners.
- The engine comes as four layered images (cpu, gpu, cpu-full and gpu-full), and each result records which one computed it. Tests: `tests/engine/test_engine_image.py` and `tests/unit/test_job_layers.py`.
- Each release publishes the engine images on the GitHub Container Registry, and `qcw engine build` downloads the one for this computer by digest (`--from-source` builds it locally). Tests: `tests/unit/test_release_images.py` and `tests/unit/test_engine_build_pull.py`.
- Remote targets download the engine image from the registry where they can, and upload it from this computer where they cannot. Tests: `tests/unit/test_remote_images.py`.
- Every package in the engine images, base-image packages included, has a pinned source link, listed in `container/engine/licenses/SOURCES-index.md`. Tests: `tests/unit/test_engine_sources.py` and the installed-package check in `.github/workflows/engine-image.yml`.

### Behaviour changes

- In non-interactive mode, `qcw run` and `qcw jobs wait` exit 9 when every job they follow waits for approval, and `--wait-for-approval` keeps waiting. Tests: `tests/unit/test_cli_run.py`.
- `qcw open` and `POST /auth/browser-code` refuse a request with an actor label, because the workbench window is the researcher's own. Tests: `tests/unit/test_pages.py` and `tests/unit/test_cli_admin.py`.

### Fixes

- A job that its target gave a GPU but that ran on the CPU carries a warning with the reason. Tests: `tests/unit/test_device.py` and `tests/unit/test_runner_run.py`.
- An upgraded workbench no longer keeps running the old engine image that an early settings file named. Tests: `tests/unit/test_settings.py`.

### Upgrading

- Run `qcw engine build`, which downloads engine image 0.6.0; release 0.6.0 used engine image 0.5.0 (`tests/invariants/test_engine_version.py`).

### What is not in this release

- The UV-Vis fixes and validation in progress are on the `uv-vis` branch and are not part of this release. UV-Vis results stay unvalidated, and the chemistry defaults stay provisional until a chemist has reviewed them.

### How it was tested

- CI passed on Ubuntu, Windows and macOS for each merged pull request (#46, #50, #51, #53 and #54).

## 0.6.0 (early preview)

Quachem Workbench 0.6.0 runs every feature that the validation suite has not yet checked with a note that says so, accepts closed-shell molecules with transition metals, and publishes a GPU benchmark. It needs a new engine image: run `qcw engine build`. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.6.0).

### What changed

- A job that uses a capability the validation suite has not yet checked, such as UV-Vis spectra, thermochemistry, an ion or a basis set other than the method's default, carries the note "<Feature> is unvalidated. Please check your work." The note appears on the New job form, the approval screen, the job page, the result's warnings, the paper summary and the command line, and `docs/validation-status.md` lists every capability with its status. Tests: `tests/unit/test_validation_status.py`, `tests/unit/test_api_contract.py`, `web/app/src/submit/unvalidated.test.ts` and `web/app/src/api/mock/mockApi.test.ts`.
- `qcw unvalidated <job file>` lists the notes of a job input without submitting it, and `POST /validation-status/check` does the same through the API. Tests: `tests/unit/test_validation_status.py`.
- Closed-shell molecules with transition metals or lanthanides are accepted, with the note "Metals are unvalidated. Please check your work." Open-shell molecules are still refused. Tests: `tests/unit/test_molecule.py` and `tests/unit/test_validation_status.py`.
- The validation suite has a queued tier for molecules of 33 to 205 atoms (GMTKN55 PCONF21 and MCONF, L7 and S30L), which no profile runs yet, and a job on a molecule of more than 36 atoms carries a note. Tests: `tests/unit/test_validation_large.py`, `tests/unit/test_validation_status.py` and `tests/validation/test_sources_and_fetch.py`.
- A GPU benchmark ran six pyridine UV-Vis jobs in 1082.8 s on an RTX 3070, 387.1 s on a rented A100 and 308.5 s on a rented H100, and valinomycin (168 atoms, ωB97X-3c) in 438 s with 3 GB of GPU memory on the H100. Evidence: `docs/evidence/2026-12-08-gpu-benchmarks/`.
- The chemistry review in `docs/chemist-review.md` is a short list of 48 checks, which you can answer through the form at quachem.org/check or the chemistry review issue form, which now asks which checks you are answering.

### Fixes

- On Windows, `qcw project create --path`, `qcw project register` and `qcw settings set --projects-root` refuse a folder with no drive letter, such as `/qcw/projects`, instead of placing it at the root of the current drive. Tests: `tests/unit/test_cli_service.py`.
- A host test of cluster reconnection that failed now and then on Linux now waits until the reconnect has finished. The product code was not at fault. Tests: `tests/unit/test_hub.py`, which passed 400 runs on Linux and 200 on Windows.

### Upgrading

- Run `qcw engine build`. The engine image changes from 0.4.0 to 0.5.0 because its inputs changed: the molecule checks no longer refuse transition metals (`tests/invariants/test_engine_version.py`). The build takes about half an hour.

### What is not in this release

- The UV-Vis results are not yet validated against published reference data, and the chemistry defaults stay provisional until a chemist has reviewed them.

### How it was tested

- CI passed on Ubuntu, Windows and macOS for each merged pull request (#35 to #45).
- The full host suite passes on Windows: 4040 passed and 61 skipped (the skips need a Slurm test cluster, Docker, a Linux shell, POSIX permission bits, symbolic links or the validation extra).
- The web suites pass: 1125 tests in the interface and 81 in the 3D editor, and the interface passes its typecheck.

## 0.5.0 (early preview)

Quachem Workbench 0.5.0 gives the app its name, logo and a new design, runs Slurm jobs on clusters that use Pyxis and enroot, adds zoom and pan to the spectrum charts, and fixes slow cluster sign-ins and job memory on Slurm. It needs a new engine image: run `qcw engine build`. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.5.0).

### What changed

- The app shows the name Quachem Workbench and its logo, and the command line, exports, job scripts, notifications and methods paragraph use the name. Tests: `tests/unit/test_jobscript.py`, `tests/unit/test_notify.py` and `tests/unit/test_methods_text.py`.
- The interface has a new design: a grey palette, colour-blind-safe chart colours on every chart, and controls with depth. Lists use the workbench's own select, and start times use its own date and time picker, where you choose "As soon as possible" or "At a set time". Tests: `web/app/src/ui/tokens.test.ts`, `web/app/src/app/appearance.test.ts` and `web/app/src/components/ui/date-time-picker.test.tsx`.
- A bell lists login prompts and jobs waiting for approval, and each new login prompt opens as a dialog. You can approve or reject a waiting job on its page or from its row in the job lists. Tests: `web/app/src/app/NotificationBell.test.tsx`, `web/app/src/screens/JobScreen.test.tsx` and `web/app/src/screens/JobsScreen.test.tsx`.
- A queued job's Schedule panel shows its start time, priority and place in the queue, and its controls apply at once. Tests: `web/app/src/screens/JobScreen.test.tsx` and `web/app/src/screens/SetScreen.test.tsx`.
- An optimisation shows a plain verdict, the remaining force against the convergence limit, and a chart of the energy at each step in kJ/mol. Tests: `web/app/src/results/OptimisationSteps.test.tsx`.
- Slurm targets can run the engine with Pyxis and enroot (`qcw targets add-slurm --runtime enroot`, or the targets form). The workbench builds the engine image as a squashfs file in a Slurm job and runs each job with `srun --container-image`. Manual check 10 ran the real engine this way on a cluster and matched the local energies. Tests: `tests/unit/test_remote_images.py`, `tests/unit/test_jobscript.py`, `tests/unit/test_cli_remote.py`, `tests/slurm_cluster/test_slurm_cluster.py` and `docs/evidence/plan-3-manual-checks.md`.
- On the IR, UV-Vis and job set charts, you can drag along the axis, zoom to a range, and reset the zoom, or type the limits. Tests: `web/app/src/ui/chart.test.tsx` and `web/app/src/sets/SetSpectra.test.tsx`.
- The New job form has numbered sections with a summary column, and it can create a project. The job file it writes is unchanged. Tests: `web/app/src/screens/SubmitScreen.test.tsx` and `web/app/src/submit/summary.test.ts`.
- The 3D editor lists each chemistry problem with buttons that select its atoms and apply its fix. In a source checkout, `qcw start` rebuilds an out-of-date interface. Tests: `tests/unit/editor/test_chemistry.py` and `tests/unit/test_interface_build.py`.

### Fixes

- A sign-in to a cluster that takes longer than 30 seconds, such as a CILogon login, no longer fails with a timeout. Tests: `tests/unit/test_remote_session.py`.
- A Slurm job whose step ran out of memory now fails with the out-of-memory message. The automation guard script is now version 3; reinstall it to get this while you are logged out. Tests: `tests/unit/test_slurm_parsing.py` and `tests/unit/test_slurm_executor.py`.
- The engine sets PySCF's `max_memory` to 75% (provisional) of the memory the job can use and records it in the result's provenance. Tests: `tests/unit/test_runner_memory.py`.
- New Slurm targets ask for 16G per job (provisional) instead of the cluster's default, which can be 500 MB. `qcw targets set <target> --mem` changes it. Tests: `tests/unit/test_cli_remote.py` and `web/app/src/screens/RemoteTargets.test.tsx`.
- Long pages no longer show a second scrollbar, and the copy button stays inside one-line copy blocks. Tests: `web/app/src/ui/CopyButton.test.tsx`.

### Upgrading

- Run `qcw engine build`. The engine image changes from 0.3.0 to 0.4.0 because its inputs changed: the job memory module and the spectrum file's origin line (`tests/invariants/test_engine_version.py`). The build takes about half an hour.

### What is not in this release

- The UV-Vis results are not yet validated against published reference data, and the chemistry defaults stay provisional until a chemist has reviewed them.

### How it was tested

- CI passed on Ubuntu, Windows and macOS for each merged pull request (#19 to #30 and #33).
- The full host suite passes on Windows: 4003 passed and 61 skipped (the skips need a Slurm test cluster, Docker, a Linux shell, POSIX permission bits, symbolic links or the validation extra).
- The web suites pass: 1121 tests in the interface and 81 in the 3D editor. The interface passes its typecheck and bundle check, and the screenshot suite (`npm run screens`) renders every main screen in both themes.

## 0.4.0 (early preview)

Quachem Workbench 0.4.0 adds the UV-Vis interface: a UV-Vis spectrum tab on the job page and a UV-Vis step in the New job form. It also fixes two bugs, one of which lets a stale save overwrite a newer one in releases up to 0.3.0. The UV-Vis results are not yet validated against reference data. The engine inputs are unchanged since 0.3.0, so `ENGINE_VERSION` stays 0.3.0 and this release needs no `qcw engine build` if you built the 0.3.0 engine. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.4.0).

### What changed

- A job with excited states has a "UV-Vis spectrum" tab. It draws the broadened spectrum against nm, eV or cm⁻¹ with a stick for each state, and a state table is linked to the chart: focusing a row highlights its stick, and the row of the state under the crosshair is highlighted. The legend states the broadening width and any shift. Tests: `web/app/src/results/UvVisView.test.tsx` and `web/app/src/chem/uvvis.test.ts`.
- You can enter measured bands, or load a measured spectrum as a JCAMP-DX file (nm, µm or cm⁻¹ axes, with absorbance, molar absorptivity or log ε) or as two columns. The tab pairs each measured band with the nearest computed state that is strong enough to see, and you can apply a shift that the legend and the methods paragraph state. Tests: `web/app/src/results/UvVisView.test.tsx`, `web/app/src/chem/uvvis.test.ts` and `web/app/src/chem/uvvisExport.test.ts`.
- The tab states whether the computed spectrum is for the gas phase or for a solvent, and offers the spectrum as CSV and JCAMP-DX and the states as CSV. The band list, width, axis and shift are saved with the job. Tests: `web/app/src/results/UvVisView.test.tsx` and `web/app/src/invariants/invariants.test.tsx`.
- The files that the browser writes are identical, byte for byte, to the files that the service writes. Both sides read the shared fixture `tests/fixtures/uvvis-export.json`, which the service generates. Tests: `tests/unit/test_spectrum_files.py` (service) and `web/app/src/chem/uvvisExport.fixture.test.ts` (browser).
- The New job form has a UV-Vis step with the method, the basis set, the number of states or the shortest wavelength, the spin, the approximation and the solvent of the measurement, and it writes the step to the job file. The defaults and their provisional marks come from `GET /methods`. Tests: `web/app/src/submit/UvVisStep.test.tsx`, `web/app/src/screens/SubmitScreen.test.tsx` and `tests/unit/test_api.py` (the methods route).
- The job page, the jobs list, job sets and `qcw jobs show` name the UV-Vis step through one field of the job, `uv_vis_display`, for example "UV-Vis, 10 singlet states, CAM-B3LYP/def2-TZVP". The approvals page and the target queue use the same label. Tests: `tests/unit/test_api.py` and `tests/unit/test_api_sets.py` (the field and the set summary), `web/app/src/format/labels.test.ts` and `web/app/src/screens/JobList.test.tsx` (the labels), and `tests/unit/test_cli_jobs.py` (`qcw jobs show`).

### Fixes

- Two saves of a job's IR or UV-Vis data within one clock tick received the same timestamp, so a stale save from another window or from the command line could overwrite a newer save. The store now stamps each save under its lock, later than the previous save, and refuses a stale one. This bug is in 0.3.0 and earlier releases. Tests: `tests/unit/test_annotations.py`.
- Every form field's accessible name included its hint text. The label now holds only the label, and the hint is linked as the field's description. Tests: `web/app/src/submit/UvVisStep.test.tsx`, `web/app/src/screens/SubmitScreen.test.tsx`, `web/app/src/screens/AddTargetDialog.test.tsx`, `web/app/src/screens/RemoteTargets.test.tsx` and `web/app/src/invariants/invariants.test.tsx`, which find each field by its label alone.

### What is not in this release

- The UV-Vis results are not yet validated against published reference data. The validation tiers are in progress, and the chemistry defaults stay provisional until a chemist has reviewed them.
- The app shell does not yet fit phone-width screens. This is planned as Task 44 of the UX pass.

### Upgrading

- The engine image stays at version 0.3.0 because the engine inputs are unchanged since 0.3.0 (`tests/invariants/test_engine_version.py`). If you built `qcw-engine:0.3.0`, no rebuild is needed. If you have not built it yet, run `qcw engine build`.

### How it was tested

- Host tests and web tests are listed above. The full host suite passes: 3926 passed and 57 skipped (the skips need a Slurm test cluster, Docker, a Linux shell, POSIX permission bits or symbolic links, which this Windows host run does not have). The web suite passes: 1018 passed in 89 files.
- The interface passes its typecheck, and the screenshot suite (`npm run screens`) renders every main screen in both themes.

## 0.3.0 (early preview)

Quachem Workbench 0.3.0 adds UV-Vis (excited-state) calculations to the engine, with the files and commands to export the spectra. The interface has no UV-Vis tab yet, and the UV-Vis results are not yet validated against reference data. Both come in later releases. This release needs a new engine image: run `qcw engine build`. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.3.0).

### What changed

- A job file can ask for excited states in a `[calculation.uv_vis]` section. The engine runs TDDFT, TDA (Tamm-Dancoff), TDHF or CIS on the CPU or the GPU, for singlets, triplets or both, in the gas phase or in an IEF-PCM solvent with non-equilibrium excitations. The defaults are CAM-B3LYP/def2-TZVP full TDDFT for 10 singlet states, with 3 extra states computed so that a state is not missed at the edge. The functionals are CAM-B3LYP, PBE0, B3LYP, ωB97X-3c and Hartree-Fock, and the step refuses r2SCAN-3c and ωB97X-V and says why.
- The result records each state's energy, wavelength, oscillator strength, transition dipole, main orbital pairs and convergence, and the Λ diagnostic of Peach et al. for each state, which flags charge-transfer character. The result schema is now version 2.
- The UV-Vis step runs after the ground-state task at the final structure. When the reference state is unstable for the spin the step computes, the step fails with `ground_state_unstable` and the job keeps the ground-state results. The job page, the summary, the command line, the paper ZIP and the project archive show those results. A job set's comparison does not rank such a job and states why.
- The API serves a job's spectrum at `GET /jobs/{id}/spectrum` as CSV or JCAMP-DX, for UV-Vis and for IR, and saves a job's measured UV-Vis bands, trace, broadening width and energy shift. The default broadening is 0.3 eV (full width at half maximum).
- The command line has `qcw jobs spectrum` to write a spectrum as CSV or JCAMP-DX, and `qcw jobs uv-vis-bands` to list or save measured bands, the width and the shift. `qcw methods` and `GET /methods` list the UV-Vis methods and solvents.
- The methods paragraph of a job and of a job set states the UV-Vis method, basis set, solvent model, broadening width and any shift, cites the sources, and warns about charge-transfer states, missing short-wavelength bands and structures that are not minima. The paper ZIP includes the UV-Vis files.
- The demo (`qcw start --demo`) has a UV-Vis job with illustrative bands, which are labelled as invented for the demo, and a job whose UV-Vis step failed.

### What is not in this release

- The interface has no UV-Vis tab. You can configure, run and export UV-Vis jobs from a job file, the API and the command line.
- The UV-Vis results are not yet validated against published reference data. The chemistry defaults (the CAM-B3LYP/def2-TZVP method and basis set, the 0.3 eV broadening width, the three extra states and the stability thresholds) are provisional until a chemist has reviewed them.

### Upgrading

- The engine image version changed from 0.2.0 to 0.3.0. Run `qcw engine build` to build `qcw-engine:0.3.0`, which takes about half an hour. Remote targets name their copies by image ID, so they need the new image before they run UV-Vis jobs.

### How it was tested

- Host tests: `tests/unit/test_uvvis_resolve.py` (defaults and refusals), `tests/unit/test_spectrum.py` and `tests/unit/test_spectrum_files.py` (broadening, unit conversion and the CSV and JCAMP-DX files), `tests/unit/test_spectrum_match.py` (matching measured bands to states), `tests/unit/test_result_excited_states.py` (the result record) and `tests/unit/test_runner_excited.py` (the step's place in a job, and a failed step that keeps the ground-state results). The full host suite passes: 3910 passed and 30 skipped.
- Engine tests, run inside the engine image: `tests/engine/test_engine_excited.py` checks the step against direct PySCF calculations, including the Λ diagnostic. `tests/engine/test_engine_excited_gpu.py` compares the GPU with the CPU for each method, for singlets and triplets, in the gas phase and in IEF-PCM ethanol. The 117 cases agree within 1e-4 eV in energy and 1e-4 in oscillator strength, and the GPU is enabled only for the combinations that agree. The record is in [`docs/evidence/2026-11-28-uv-vis-gpu-agreement`](https://github.com/quachem/quachem-workbench/tree/v0.3.0/docs/evidence/2026-11-28-uv-vis-gpu-agreement).
- `tests/engine/test_engine_excited_stability.py` checks that the step detects an unstable ground state (for example the Hartree-Fock triplets of ethylene and pyridine, and stretched H2) on both devices and fails with `ground_state_unstable`. The probes and the full engine run (397 passed and 1 expected failure) are in [`docs/evidence/2026-12-01-uv-vis-stability`](https://github.com/quachem/quachem-workbench/tree/v0.3.0/docs/evidence/2026-12-01-uv-vis-stability) and the GPU agreement record. The check sees only the directions that the TD solve reaches, which is a documented limit.

## 0.2.3 (early preview)

Quachem Workbench 0.2.3 changes wording only: the docs, plans and chemist review packet say "the developer" where they said "the project lead". The engine and the app behave as in 0.2.2, and no engine rebuild is needed. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.2.3).

## 0.2.2 (early preview)

Quachem Workbench 0.2.2 changes documentation only. The engine and the app behave as in 0.2.1. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.2.2).

### Documentation

- The chemist review packet is now a request for review. The items that benefit most from a chemist's review are labelled "Priority". The page is at https://quachem.org/docs/chemistry-review/.
- The decision record states the resources that the engine image-build job uses.

### Upgrading

- No engine rebuild is needed.

## 0.2.1 (early preview)

Quachem Workbench 0.2.1 lets the validation suite fetch the corrected GMTKN55 pages again, and gives the engine image its own version so that this release needs no new engine build. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.2.1).

### Fixes

- The GMTKN55 maintainers corrected the r2SCAN-3c ACONF and Amino20x4 results pages on 2026-11-30 after the project's report. The checksums that 0.2.0 pinned refused the corrected pages, so `validation fetch` failed. The suite now pins the corrected pages and fetches them again.
- The published validation run's tier A1 is rescored against the corrected pages, and Amino20x4 now passes 80 of 80 reactions. The rescored report is in [`docs/evidence/2026-11-28-validation-workstation/a1-rescored-2026-11-30/`](https://github.com/quachem/quachem-workbench/tree/v0.2.1/docs/evidence/2026-11-28-validation-workstation/a1-rescored-2026-11-30).

### Upgrading

- The engine image now has its own version, separate from the workbench version. The default image stays `qcw-engine:0.2.0`, so you do not need to run `qcw engine build` for this release, and the engine images already on your remote targets stay in use.

### For contributors

- An invariant test fails when the engine image's build inputs change without a new engine version, and RELEASING.md says when to bump it.
- CI caches the Slurm test cluster image, and the image build retries failed package downloads.
- `docs/principles.md` states the published-data rule more clearly: the project never runs Gaussian, and it uses published reference data from any program with a citation.

### How it was tested

- The host unit and invariant tests pass, and the engine-input hash is the same on Windows, Linux and the v0.2.0 tree.

## 0.2.0 (early preview)

Quachem Workbench 0.2.0 makes the app easier to use, fixes CPU frequency jobs that could fail, and publishes the first full validation run. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.2.0).

### What changed

- A usability pass made 43 changes across the app. The molecule box checks SMILES strings and lists as you type and says what is wrong, and you can enter the molecules of a job set as a list. Tables open a row with one click.
- The New job form offers the supported basis sets with a coverage check, lets you pick the jobs a new job waits for, and adds and connects a remote target in a dialog.
- A job set shows as one row of the Jobs list. Its page ranks the isomers by energy with a chart and a warning for a structure that is not a minimum, overlays their IR spectra, and compares them with a measured spectrum or peak list.
- The 3D editor opens inside the app from New job and the Structure tab, and a job that uses an edited structure keeps the editor's command log in its provenance.
- You can download a job or a whole job set for a paper as one ZIP with structures, summaries, results, spectra and one methods paragraph.
- Each job held for approval gives its own reason, and you can approve a whole submission in one step.
- The IR tab starts from one rule for the scale factor: the factor you saved, else the workbench's fitted factor for the job's engine image, else a published factor, else 1. The paper ZIP uses the same factor and names its source.
- `qcw` notices a running service whose code folder is gone or has changed, and offers to restart it.
- The command line has an interactive mode for people and a non-interactive mode for agents and scripts. `--actor`, `--no-input` or `--json` selects the non-interactive mode, and every command accepts `--actor` and `--no-input` before or after its name.
- A job that meets a CUDA error while the GPU starts up now stops before its calculation with the failure reason `gpu_unavailable` and the CUDA message.

### Fixes

- CPU frequency jobs could fail with `LinAlgError: Singular matrix` in PySCF 2.15.1's per-root Krylov fallback. The engine image now carries a patch for it, which the project reported upstream as pyscf/pyscf#3688 with the fix in pyscf/pyscf#3689. Before the patch, the ethylene ωB97X-3c CPU frequency job failed in 6 of 8 attempts, and with it the job completed in 4 of 4 (`docs/evidence/2026-11-28-pyscf-cphf-patch/`).
- The validation suite read some published GMTKN55 values wrongly from the result pages. It now takes each value from the GMTKN55 reference plus the page's deviation and checks every page's reference column.
- Jobs on Linux workstations over SSH could start twice. The helper took its start lock with `mkdir`, and the uutils coreutils of Ubuntu 26.04 let several simultaneous `mkdir` calls succeed. The helper now takes the lock with the shell's exclusive file creation.

### Upgrading

- The default engine image is now `qcw-engine:0.2.0`, so run `qcw engine build` once. Docker reuses most of the earlier build.
- Saved projects and records keep schema version 1. New fields were added, and one existing field changed: when a structure holds separate molecules without a shared 3D frame, `qcw.molecule.v1` and the API's prepared structure give `molecule` and `xyz` as null and list each molecule under `fragments`. Version 0.1.0 joined such molecules into one overlapping structure.

### How it was tested

- Continuous integration runs the host tests on Ubuntu 26.04, Windows Server 2025 and macOS 26, and the Slurm and SSH executors against a containerised Slurm 23.11 cluster.
- The engine tests on the 0.2.0 image: 220 passed on an RTX 3070 under WSL2, with one expected failure: the ethylene ωB97X-3c C–H stretch differs by 1.07 cm⁻¹ between the CPU and the GPU, an open validation finding.
- The first full validation run (1601 jobs on one RTX 3070) is published at https://quachem.org/docs/validation-results/, with its records in `docs/evidence/2026-11-28-validation-workstation/`. Its tolerances stay provisional until a chemist reviews them.

## 0.1.0 (early preview)

Quachem Workbench 0.1.0 is the first public release, an early preview published so that chemists can try the workbench and check its chemistry. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.1.0).

### What 0.1.0 does

- Takes a molecule from a SMILES string, a structure file (XYZ, MOL, SDF or PDB), a PubChem name or the 2D sketcher.
- Offers DFT and Hartree–Fock methods through PySCF and GPU4PySCF, each with plain-language notes on its caveats, and marks every default as provisional until a chemist reviews it.
- Runs optimisations, frequency calculations and single points on an NVIDIA GPU or the CPU, and shows progress while a job runs.
- Runs jobs on your own computer, on a workstation over SSH, or on a university cluster that uses Slurm. The workbench writes and submits the cluster's job script, shows the login prompts in its own window, and copies the files back and forth.
- Shows the predicted IR spectrum beside measured peaks, ranks isomers by energy, and writes a methods paragraph with references for a paper.
- Exports structures, summaries, full results and whole projects, and keeps every project in a folder of readable files on your own computer.
- Has a command line, `qcw`, with JSON output for scripts and agents.

### How it was tested

- Continuous integration runs the host tests on Ubuntu 24.04, Windows Server 2025 and macOS 15, and the Slurm and SSH executors against a containerised Slurm 23.11 cluster.
- The engine tests passed on an RTX 3070 under WSL2 and on an A100, where GPU and CPU energies agreed to 7.4e-12 hartree or better (6.1e-9 hartree for ωB97X-V). The records are in `docs/evidence/`.
- The full validation run against GMTKN55 and the NIST Shimanouchi tables was in progress at the release, and its results will be published on quachem.org when it finishes.

### Installing

- This release installs from source, with the steps at https://quachem.org/docs/getting-started/ and `git clone --branch v0.1.0`. Only the Windows steps had been followed by hand at the release. An installer is planned for a later release.
- If you built an engine image from an earlier development checkout, run `qcw engine build` once, because the default image is now `qcw-engine:0.1.0`. Docker reuses most of the earlier build.
