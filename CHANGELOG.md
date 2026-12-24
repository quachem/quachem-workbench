# Changelog

Each release has one entry, newest first, written from its GitHub release notes. The steps for a release are in [RELEASING.md](RELEASING.md).

## Unreleased

### What changed

- Protein files without helix and strand records, and QM/MM protein systems, get their helices and strands from the backbone hydrogen bonds (Kabsch and Sander's definition), and the editor says so. Tests: `tests/unit/structio/test_secondary.py`.
- The 3D editor adds a ligand from SMILES (the toolbar's Add a ligand, or `ligand`) or from a sketch (Sketch a ligand in the editor dialog) near the selection, with the fewest close contacts, and `clashes` reports contacts after a move. `pivot` turns a ligand or any selection as a rigid body, with Alt and the arrow keys or an Alt-drag. A ligand keeps its atoms, bonds and charge when the protein is protonated afterwards. Tests: `tests/unit/editor/test_ligand.py`, `test_ligand_workflow.py`.
- NMR chemical shifts. A `[calculation.nmr]` step computes GIAO shielding tensors of every atom at the job's final structure, with B3LYP in pcSseg-2 by default (provisional); PBE0, CAM-B3LYP and Hartree-Fock are offered, and r2SCAN-3c, ωB97X-3c and ωB97X-V are refused with their reasons. B3LYP and PBE0 shieldings run on the GPU, where they agree with the CPU to 2.4e-4 ppm (`docs/evidence/2026-11-28-nmr-gpu-agreement`); CAM-B3LYP and Hartree-Fock run on the CPU. The step converges its own SCF to 1e-10 hartree and 1e-6 in the orbital gradient, because looser tolerances move shieldings by 1e-2 ppm (`docs/evidence/2026-11-28-nmr-probe`). Tests: `tests/unit/test_nmr_resolve.py`, `tests/unit/test_result_nmr.py`, `tests/engine/test_engine_nmr.py`.
- 1H and 13C shifts are taken against TMS optimised and computed at the same levels. The service submits a TMS reference job in a project named "NMR references" the first time a level is used and reuses it after. Equivalent atoms are averaged, methyl hydrogens always and diastereotopic atoms kept apart, and you can merge or split groups. Tests: `tests/unit/test_nmr_shifts.py`, `tests/unit/test_nmr_references.py`, `tests/unit/test_nmr_equivalence.py`, `tests/unit/test_api_nmr.py`.
- NMR sets: several candidate structures, each with conformers from an RDKit conformer search, Boltzmann-averaged and ranked against your measured shifts. Tests: `tests/unit/test_conformers.py`, `tests/unit/test_nmr_sets.py`, `tests/unit/test_api_nmr_sets.py`.
- Measured shifts, group changes and the conversion are saved with each job and set, and shifts export as CSV and JCAMP-DX peak tables.
- The interface: the New job form's NMR option, with a conformer search that submits an NMR set; the job page's NMR shifts tab, with a stick spectrum, the groups beside the structure with atom numbers, merges and splits, measured shifts typed or loaded from JCAMP-DX, TopSpin or CSV peak lists, the pairing and the exports; and the set page's NMR section with each conformer's weight and the candidates' ranking. Tests: `web/app/src/results/NmrView.test.tsx`, `web/app/src/sets/NmrSetView.test.tsx`, `web/app/src/submit/NmrStep.test.tsx`.
- Commands: `qcw jobs nmr-shifts`, `nmr-measured`, `nmr-export` and `nmr-reference`, and `qcw sets nmr-submit` (with `--dry-run`), `nmr-shifts` and `nmr-measured`. Examples: `examples/nmr-2-butanol.toml` and `examples/nmr-candidates.toml`. Tests: `tests/unit/test_cli_nmr.py`.
- Transition-state searches. A `ts` job searches for a saddle point from your structure with geomeTRIC, starting from the analytic Hessian, checks that it has one imaginary frequency, follows the reaction path (IRC) to both ends and optimises them. HF/def2-SVP on HCN to HNC finds the saddle point at −92.72140066 hartree with 1199.7i cm⁻¹, and its IRC ends at HCN and HNC. Tests: `tests/engine/test_engine_ts.py`, `tests/engine/test_engine_irc.py`.
- Save as script. The workbench saves a finished calculation as the plain PySCF script that runs it again, with every setting the job used on its own line. The script prints each number beside the job's own, and its header says how to install the versions the job used. The Export tab downloads it or opens it as a script job, `qcw jobs script JOB --out run.py` writes it, and the download for a paper includes it. The workbench gives the reason for a job it cannot save, such as a QM/MM job. Tests: `tests/unit/test_saved_script.py`, `tests/unit/test_saved_script_offers.py`; `tests/engine/test_engine_saved_script.py` runs each kind of script and compares its numbers with the job's.
- Relaxed scans of one or two bond lengths, angles or dihedrals (`scan` jobs), whose highest point starts a transition-state search. Tests: `tests/engine/test_engine_scan.py`, `tests/unit/test_api_ts.py`.
- Reaction sets: a reactant, a transition-state guess and a product from one job file, with forward and reverse barriers (E, E+ZPE, H, G in RRHO or quasi-RRHO), the 1 atm or 1 mol/L standard state, Eyring rates with an optional Wigner correction, an energy diagram, and a check that the IRC connects the transition state to the reactant and product. Tests: `tests/unit/test_reaction_sets.py`, `tests/unit/test_api_reaction_sets.py`.
- The job page has Transition state and Scan tabs, with the imaginary mode animated and the IRC path with a slider; a reaction set's page has its barrier table and diagram; the New job form offers both tasks.
- Commands: `qcw jobs ts`, `irc`, `mode`, `scan` and `scan-guess`, and `qcw sets reaction-submit`, `barrier` and `reaction-choices`. Examples: `examples/ts-hcn.toml`, `examples/scan-water.toml` and `examples/ts-hcn-isomerisation.toml`.
- The 3D editor opens proteins and crystals. It reads PDB, mmCIF, crystallographic CIF, POSCAR and extended XYZ with gemmi and its own code, fetches PDB entries by ID from the New job form or with `qcw edit fetch`, and saves as XYZ, the structure record, SDF, PDB, mmCIF, CIF in P 1, POSCAR or extended XYZ. Tests: `tests/unit/structio/`.
- Structure record version 2 keeps atom names, residues, B-factors, named groups and a lattice; a record without them keeps its version-1 hash. Tests: `tests/unit/test_record_v2.py`, `tests/invariants/test_editor_record_invariants.py`.
- Proteins in the editor: residue and class selections, named groups, cartoons, hydrogens and protonation states with PDB2PQR and PROPKA (`protonate`), a quantum region checked by the QM/MM job's own rules and saved as a QM/MM setup (`qmregion`), and an active-site model with capped bonds (`cluster`). Tests: `tests/unit/editor/test_residue_selection.py`, `test_protonate.py`, `test_qmregion.py`.
- Crystals in the editor: the unit cell and its images, bonds across cell faces, `cell`, `wrap`, `spacegroup` (spglib), `primitive`, `conventional`, `supercell`, `slab` and `kpoints`. Tests: `tests/unit/editor/test_crystal_commands.py`, `tests/unit/structio/test_crystal_files.py`.
- `conformers` adds RDKit conformers to the scene, and Use all structures submits a scene as a job set. Proteins and crystals chosen in the New job form open in the 3D editor.
- The viewer draws atoms and bonds as instanced meshes and sends only changed structures, for structures up to the editor's 20,000 atoms. The editor's scale on large structures has not been measured yet.
- The app fits a phone-width screen. Below 768 px a Sections button opens the section list, the header shows the worst connection state with a count of the others, and the result and set tables scroll sideways inside their own box, so the page keeps the window's width. Tests: `web/app/src/app/Layout.test.tsx`, `web/app/e2e/narrow.spec.ts`.
- An arm64 gpu engine image for NVIDIA GH200 nodes. The image builds GPU4PySCF 1.9.2 and the patched Libxc from source for compute capability 9.0, with the same pinned sources and patches as amd64, and the workbench chooses it for an arm64 target with NVIDIA GPUs. CI builds it on GitHub's arm64 runner and checks it without a GPU, including that Libxc never calls `cudaMallocManaged`. Tests: `tests/engine/test_engine_image.py`, `tests/unit/test_elf_calls.py`, `tests/unit/test_gpuprobe.py`.
- The validation suite has UV-Vis tiers against Sarkar et al. 2021, QUESTDB and the measured band maxima of Jacquemin et al. 2009, and a tier that compares the GPU with the CPU. `docs/evidence/2026-11-28-uv-vis-validation` gives each tier's result and what still has to run. Tests: `tests/validation/test_uvvis_tiers.py`, `tests/validation/test_quest.py`.
- When a UV-Vis state does not converge, the step runs that spin again with three times the iterations and, if needed, five more states. The result records each retry, and its warnings say how it ended. Tests: `tests/unit/test_runner_excited.py`, `tests/unit/test_methods_text.py`.
- Several GPU jobs can share one GPU: `qcw targets set local --jobs-per-gpu 3`, or "GPU jobs per GPU" on the targets page. The default share of the GPU's memory is divided among them. Tests: `tests/unit/test_scheduler.py`, `tests/unit/test_manager_tick.py`, `tests/unit/test_gpu_memory.py`.
- Every UV-Vis setting has a plain name in the interface, the command line and the paper summary, and the Provenance tab lists the step's settings. Tests: `tests/unit/test_setting_labels.py`, `web/app/src/screens/JobScreen.test.tsx`.
- `python -m qchem_workbench.validation run` takes `--parallel N`, `--target NAME` and `--devices LIST`, and `--uv-vis-tiers` picks UV-Vis tiers in `run`, `plan` and `gather`. Tests: `tests/validation/test_parallel.py`, `tests/validation/test_batch.py`.
- When an image build on a cluster fails, the workbench copies the end of its output to your computer and names the copy. Tests: `tests/unit/test_remote_images.py`.

### Behaviour changes

- Results are written at schema version 3 and job-set records at version 2; the readers accept the earlier versions.

### Fixes

- **UV-Vis spectra computed on a GPU could miss absorption bands, with no warning. If you ran UV-Vis jobs on a GPU with versions 0.3.0 to 0.8.0, please run them again for molecules with symmetry, and for any other molecule whose result you rely on.** The cause is a GPU4PySCF setting, present from its version 1.7.0, that makes its solver follow only the states it was asked for. The workbench and the scripts it saves now set it themselves.
  - A bright band was lost only in benzene with five states reported. With B3LYP/def2-SVP the GPU spectrum left out the pair of states at 7.33 eV (f = 0.593 each) and listed dark states in their place. PBE0 and CAM-B3LYP lost the pair too.
  - Dark states were lost in benzene and naphthalene at several numbers of states, including benzene with 15 reported, so asking for more states does not make a spectrum safe.
  - At the default of ten reported states, nothing was lost in the structures we tested: benzene, benzene with its atoms moved by up to 0.005 and 0.05 Å, naphthalene and 1-phenylethanol. Every loss we found was in a symmetric molecule. These few tests do not prove that other molecules are safe.
  - The fault was found in full TDDFT, the default. In the Tamm-Dancoff approximation, benzene lost nothing in the two jobs we tested.
  - CPU results showed no missing states in 569 saved jobs on 65 molecules.
  - The app now shows a note on a stored full-TDDFT GPU spectrum made before this version, on the job page, in `qcw jobs result` and in the download for a paper.
  - Evidence: `docs/evidence/2026-12-09-uv-vis-davidson-space`. Tests: `tests/engine/test_engine_excited_gpu.py`, `tests/unit/test_runner_excited.py`, `tests/unit/test_methods_text.py`, `tests/unit/test_paper.py`.
- Some UV-Vis jobs no longer stop with "the ground state is unstable" when the ground state is stable. It happened with diazirine (B3LYP and Hartree-Fock) and tetrazine (Hartree-Fock) in def2-TZVP on the CPU. Evidence: `docs/evidence/2026-12-08-cluster-uv-vis`. Tests: `tests/unit/test_runner_excited.py`.
- Several `qcw run --out` commands that start at once for a new project folder no longer fail when another one creates the project first. Tests: `tests/unit/test_cli.py`.
- The `docker run` line in a script job's download for a paper runs the container as you, so on Linux the script can write into your folder. It also gives a GPU script the GPU and the launch mode the job used, and applies the engine's PySCF fix. Tests: `tests/unit/test_paper_downloads.py`.

### What is not in this release

- The arm64 gpu image has not run a GPU job on a GH200 yet, so GH200 results are unvalidated. Please check your work. On arm64, a GPU below compute capability 9.0 runs jobs on the CPU.
- NMR shifts are unvalidated. The NMR validation tiers beyond the GPU-against-CPU check are planned.
- Protonation, quantum-region cuts, cluster models, space groups and slabs in the editor are unvalidated. Please check your work. Building a sketched ligand into an open protein scene is planned.
- Transition-state searches, relaxed scans and barriers are unvalidated; the barrier validation tiers are planned. Interpolation between a reactant and a product is not offered, because geomeTRIC's nudged elastic band did not converge in our test (`docs/evidence/2026-11-28-ts-probe`). Open-shell transition states are not supported.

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
