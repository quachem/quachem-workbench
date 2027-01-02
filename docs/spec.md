# Specification

This specification was approved on 2026-11-23, and changes to it are made by pull request.

## 1. Name

The application is Quachem Workbench, its repository is `quachem/quachem-workbench`, and its command is `qcw`. Its Python distribution is `quachem`. The module `qchem_workbench` and other code identifiers keep the earlier working name until Plan 7 renames them.

A check on 2026-11-23 found these clashes with the working names:

- `qchem-workbench` is free on PyPI, but a GitHub repository `angzeli/qchem_workbench` (MIT licence, created June 2026) describes a PySCF-based quantum-chemistry toolkit.
- `qcw` is taken on PyPI by an unrelated quantum-circuits package, so `uvx qcw` runs that package, and `uvx --from quachem qcw` runs the workbench.
- "Q-Chem" is the name of a commercial quantum-chemistry package.

The working names are therefore not published to PyPI.

## 2. Users and their jobs

The first version serves experimental chemists first and computational chemists second. The graphical interface and the defaults are designed for experimentalists, who run occasional calculations and will not learn an engine's input syntax. The same declarative input files and job records give computational chemists a scriptable route.

The first version supports five jobs:

1. **Check a structure by IR.** A synthetic chemist draws or imports a candidate product, optimises it, computes vibrational frequencies, and compares the scaled predicted IR spectrum with the peaks they measured.
2. **Rank isomers by energy.** A chemist enters several isomers, tautomers or conformers, optimises each, and gets a table of relative energies (electronic, and Gibbs free energy when frequencies are computed) in kJ/mol. This job requires the data model to group related jobs into a set.
3. **Geometry and properties for a paper.** A chemist optimises a molecule and exports the coordinates, the energy, the dipole moment and the frontier orbital energies, together with a generated methods paragraph that states the engine version, method, basis set and settings.
4. **Scripted batch runs.** A computational chemist runs one declarative input over a set of molecules from the command line and gets machine-readable results, each with full provenance.
5. **Check a structure by UV-Vis.** A chemist adds a UV-Vis step to a job, optionally in the solvent of their measurement, and compares the predicted spectrum with the bands or the spectrum they measured, with a methods paragraph that states the width, any energy shift and the phase.

A chemist can also check a structure by NMR: compute 1H and 13C shifts for one structure, or for several candidate structures with a conformer search, and compare them with the shifts they measured (decisions: `docs/decisions.md`, "NMR shifts, groups and conformers" and "NMR sets").

A researcher, or an agent working for them, can also run their own PySCF script as a job, with the same queues, approvals, targets and provenance as a preset calculation (design: `docs/superpowers/specs/2026-12-03-custom-script-jobs-design.md`; decisions: `docs/decisions.md`, "Script jobs").

Four jobs concern crystals and surfaces (design: `docs/superpowers/specs/2026-12-08-periodic-dft-design.md`; decisions: `docs/decisions.md`, "Periodic calculations"): relax a crystal and get its lattice, band gap, density of states and band structure; relax a surface with an adsorbate and get the adsorption energy; compare polymorphs by energy per formula unit; and fit an equation of state to get the equilibrium volume and the bulk modulus (`docs/superpowers/specs/2027-01-01-equation-of-state-design.md`).

## 3. Delivery and compute

The workbench is a local web app: a Python package that a researcher installs on their own computer, which serves a browser interface on a local address. Molecules and results stay on the researcher's machine and their own compute accounts.

Every calculation is a self-contained job bundle, made up of the declarative input and a reference to a pinned container image that holds the engine and the workbench's runner. The runner always executes inside that container. An executor moves the bundle to the compute and returns the results. The first version has three executors:

- **Local:** the researcher's own machine, using an NVIDIA GPU when one is available and the CPU otherwise.
- **SSH:** a remote workstation reached over SSH.
- **Slurm over SSH:** a cluster where the workbench writes a batch script, submits it with `sbatch`, polls the job and copies the results back. By default the job runs with the cluster's own Python and PySCF modules and no container: the workbench sets up `~/quachem/env` with the researcher's consent and copies its runner as plain files to `~/quachem/runner/<version>/` (docs/decisions.md, "Cluster software on Slurm"). A cluster's operators can install the engine's packages once as the module `quachem-engine`, which the workbench finds and proposes first (cluster-module/README.md). Where the researcher chooses the engine image, clusters run it with Apptainer, or with Pyxis and enroot (`srun --container-image`) where the site offers no Apptainer.

The app contains no code specific to one site. A later version can be packaged as an Open OnDemand app for clusters that host it.

The workbench has its own thin executor layer, built on asyncssh. The reasons and sources are recorded in [decisions.md](decisions.md#executor-layer-built-on-asyncssh). Each executor implements submit, status, cancel, stage-in and stage-out. A job's state only moves forward (queued, running, then completed, failed or cancelled), following the state model of PSI/J.

The workbench holds one authenticated SSH connection per compute target. On clusters that require multi-factor authentication, the app passes the login prompt (for example Duo) into the browser interface, so the researcher approves once per session. This works on Windows, macOS and Linux because it does not rely on OpenSSH connection multiplexing.

A dropped connection is a normal event. Jobs keep running on the cluster, and when the app reconnects it reconciles each job's state from Slurm's accounting records (`sacct`).

The app polls only the researcher's own jobs (`squeue -u $USER`, `sacct -j`), no more often than every two minutes, and backs off while nothing changes. Slurm's email notifications are offered as well, for researchers who want them.

**Alliance rules (read from docs.alliancecan.ca on 2026-11-23).** These rules shape how the app connects to Alliance clusters:

- Every new SSH connection asks for a second factor. The [Multifactor authentication page](https://docs.alliancecan.ca/wiki/Multifactor_authentication) recommends reusing one authenticated connection (OpenSSH `ControlMaster`, with `ControlPersist 10m` as its example) to reduce prompts. It states no maximum duration. It also says MFA "is mandatory" and "exceptions can only be granted for automation purposes."
- The [Running jobs page](https://docs.alliancecan.ca/wiki/Running_jobs) (last edited 11 November 2026) says: "Do not run sq or squeue from a script or program at high frequency (e.g. every few seconds)."
- The [Automation page](https://docs.alliancecan.ca/wiki/Automation_in_the_context_of_multifactor_authentication) (last edited 27 August 2026) says that "an automated workflow which involves some outside machine connecting to a cluster without human intervention" must use an automation node (`robot.<cluster>.alliancecan.ca`). Access to an automation node is by request to support, with SSH keys restricted by `restrict`, `from=` (a fixed public IP range at least as narrow as x.y.z.*) and `command=`. Alliance's provided Slurm wrapper allows `squeue`, `scancel`, `sbatch`, `scontrol` and `sq`, and does not list `sacct`. The page states that automation nodes "are not suitable for usage of AI agents."

The app's design follows the MFA page: the researcher authenticates once and the app reuses that connection, opening no new unattended connections. Version 1 supports unattended automation hosts. A Slurm target can name a second, unattended host with its own restricted SSH key, and the app uses it for polling, submission and file transfer when no interactive connection is open. This serves a researcher whose machine has a fixed public IP, such as a lab workstation running overnight batches. The feature is generic configuration, so it adds no site-specific code. For Alliance clusters, this host is the cluster's automation node. The app ships:

- a command whitelist script for `command=` that allows exactly the commands the app runs: `sbatch`, `squeue`, `sacct`, `scancel`, `scontrol` and the file transfers to and from the job folder;
- a setup guide for Alliance automation nodes, covering key generation, the three key restrictions, the IPv4 and IPv6 address mismatch the Automation page describes, and the request text to send to support.

Alliance states that automation nodes are not suitable for AI agents, so a job that carries an agent actor label never uses an automation host. The agent guide tells agents to set that label. A target whose interactive connection is closed holds such a job until the researcher reconnects, and states why. The app cannot detect an agent that does not label itself, and the spec records that as a documented limit.

The design assumes that Alliance accepts holding that connection open for many hours. If a cluster closes long-held connections, the existing behaviour applies: jobs keep running, the interface shows the target as disconnected, and the researcher reconnects with one approval.

Interface requirements for connection state:

- The interface always shows each compute target's connection state with colour, an icon and a text label, and a tooltip explains what happens next. One idea is a navigation bar that changes colour and icon; the exact design is settled with the interface.
- While a target is disconnected, its jobs show their last known state with the time it was last checked and a prompt to reconnect. The app never marks a job as failed because the connection dropped.

### Starting the workbench

A researcher gets into the workbench in one of three ways, each with its own purpose:

- **`qcw start`** is the everyday way in. It runs the service in the foreground of the researcher's terminal, through the same code as `qcw service run`, and opens the browser signed in once the service answers, as `qcw open` does. It then prints one line for each event as it happens: a job submitted, started, finished (with its energy, and NOT A MINIMUM where that applies), failed or cancelled, a job waiting for approval, approved or rejected, a target connecting, dropping or reconnecting, and the service stopping. Each line starts with the local time and names the job in plain words; an error gives the first line of its reason, and the full detail is written to `logs/activity.log` in the data folder. The lines come from the service's event stream, the same live updates the interface receives. Ctrl+C stops the service. When jobs are queued, scheduled or running, the first Ctrl+C says what a stop does to them (running jobs continue in their containers and are checked at the next start, running jobs on the demonstration target end with the service and are recorded as failed at the next start, and queued and scheduled jobs wait until the next start), and a second Ctrl+C within 5 seconds stops the service. If a service already runs for the data folder, `qcw start` says so, opens the browser and follows that service's activity, and Ctrl+C then stops only the following. `--no-browser` skips the browser, and `--demo` adds the stub demonstration target, as on `qcw service start`.
- **`qcw open`** opens the browser signed in. When the service is not running, it first starts it in the background, through the same start path as `qcw service start`, and prints one line saying so. It reads nothing from the terminal, so a Start-menu shortcut can run it.
- **Start at login** (`qcw service install`) runs the service in the background whenever the researcher logs in, for a computer that keeps a schedule overnight or runs jobs that outlast a terminal session. `qcw open` then only opens the browser, and `qcw start` follows the running service.

`qcw start` is for people. Agents and scripts start the service with `qcw service start` and use the `--json` commands. While a job runs, `qcw start` also prints its stage (the SCF on the starting structure, the optimisation, the SCF on the optimised structure, the Hessian and the IR intensities) and its optimisation steps with each step's energy, energy change and largest gradient. A stage change prints at once, and a job prints at most one step line every 30 seconds. The job page and the Jobs list show the same progress, and `qcw jobs show --json` carries it as `progress`; [decisions.md](decisions.md#live-progress-of-running-jobs) records the format and the throttling.

## 4. Architecture

The architecture has these parts:

- **Server and interface.** The back end is a Python application (FastAPI), because the engine is Python. The browser interface is built with Vite, React and TypeScript, and is shipped as a static bundle inside the Python package and served by the same process, so a researcher installs and runs one program. Next.js was considered and rejected because its server features need a Node.js runtime beside Python, and its static export handles the per-user URL paths of Open OnDemand awkwardly.
- **Molecule name lookup.** A researcher can look up a molecule by name through PubChem. The interface shows a visible notice that the name is sent to PubChem, and a setting lets the researcher turn lookup off. SMILES strings and structure files are handled entirely offline.
- **Molecule input and editing.** A researcher gets a molecule in by a 2D sketch (Ketcher), a name lookup, a SMILES string or a structure file, and RDKit generates a 3D structure from it. A full 3D editor is part of version 1; the researcher opens it when 3D work is useful. Because no permissively licensed browser 3D editor exists, the workbench builds its own on three.js, a WebGL rendering library. Each edit is a command applied to a molecule model kept separate from rendering, which provides undo and redo, and RDKit on the server checks each edit's chemistry (for example valence). Version 1 supports:
  - adding, deleting and changing atoms, and adding, deleting and changing the order of bonds;
  - setting a bond length, bond angle or dihedral angle to an exact value, or by dragging;
  - rotating part of the molecule around a single bond, for building conformers;
  - attaching common groups from a fragment list;
  - dragging atoms freely in 3D space;
  - scenes with several molecules;
  - symmetry tools: detecting a molecule's point group, symmetrising a structure, and building symmetric structures;
  - a fast force-field clean-up of the geometry;
  - undo and redo.

  The researcher can do all of this from the keyboard; see "Keyboard and commands in the 3D editor" below.
- **Storage.** Each project is a folder on disk holding human-readable input files, results as JSON, and the raw engine output. A SQLite database serves only as a search index that the app can rebuild from the folders. All storage access goes through one storage interface, so a shared or synchronised store can be added later without changing the rest of the app. To keep later synchronisation straightforward, every job and result has a globally unique identifier, and results are immutable once written: a re-run creates a new result.
- **Users.** Version 1 serves one researcher per installation, with no accounts or logins.
- **Sharing.** Version 1 exports a project as a self-contained archive (inputs, results, provenance and the generated methods paragraph) that works with whatever a group already uses to share files. Synchronisation between installations and a hosted sync service are deferred; see the open questions.

### Keyboard and commands in the 3D editor

Every editor operation can be done with the mouse, with hotkeys or with typed commands, and all three call the same undoable edit commands. Where existing tools agree on a name, key or syntax, the workbench uses it, so researchers do not relearn habits. Where they disagree, the workbench accepts both forms, and it adopts a convention only when the convention also makes sense for small-molecule editing.

The conventions come from two sources:

- **PyMOL and UCSF ChimeraX** for command names and selections, because many students learn molecular graphics through them.
- **Avogadro** for drawing hotkeys, because it is the common open-source molecule editor.

**Command line.** The app docks a command line under the viewer.

- Typing a command name starts the command. If arguments are missing, the app prompts for each one, for example "pick first atom or type an index". The researcher answers each prompt by clicking in the viewer or by typing, and Enter accepts a prompt's default.
- Escape cancels the current command, and Enter on an empty line repeats the last command. Aliases are short names for commands.
- The command line offers autocomplete and keeps a history, which the researcher can browse with the up and down arrows.
- Every command has a full name and a short alias, for example `rotate` and `ro`.
- `help <command>` shows the command's syntax and an example.

**Command vocabulary.** The table below is drafted from the tools' documentation. Before implementation, each name and its syntax are checked against that documentation, and the usability study tests the result.

| Operation | Workbench command | Accepted aliases and their source |
|---|---|---|
| Select atoms | `select` | PyMOL and ChimeraX `select` |
| Show, hide, display style | `show`, `hide`, `style` | PyMOL `show`/`hide`, ChimeraX `style` |
| Colour | `color` (also `colour`) | PyMOL and ChimeraX `color` |
| Measure or set a distance | `distance` | PyMOL `distance`, ChimeraX `distance` and `bond length` |
| Measure or set an angle | `angle` | PyMOL and ChimeraX `angle` |
| Measure or set a dihedral | `dihedral` | ChimeraX `torsion`, PyMOL `dihedral` and `set_dihedral` |
| Add or remove a bond | `bond`, `unbond` | PyMOL `bond`/`unbond`, ChimeraX `bond`/`~bond` |
| Delete atoms | `delete` | PyMOL `remove`, ChimeraX `delete` |
| Add hydrogens | `addh` | ChimeraX `addh`, PyMOL `h_add` |
| Attach a fragment | `fragment` | PyMOL `fuse` |
| Force-field clean-up | `clean` | PyMOL `clean`, ChimeraX `minimize` |
| View control | `view`, `zoom`, `center`, `turn` | PyMOL `zoom`/`center`/`orient`, ChimeraX `view`/`turn` |
| Undo and redo | `undo`, `redo` | both tools |

Operations that these viewers lack, such as changing an element, building a symmetric structure, detecting a point group and managing a multi-molecule scene, get workbench commands in the same style (`element`, `symmetrize`, `pointgroup`, `scene`).

**Selections.** Selections use PyMOL's word-based selection language, for example `elem O`, `index 1-5`, `within 3 of sele` and `not hydrogen`, because it reads plainly and is widely taught. Bare atom indices and the selection made by clicking in the viewer also work anywhere a command expects atoms. Residue, chain, class and secondary-structure keywords (`resn`, `resi`, `chain`, `name`, `byres`, `protein`, `solvent`, `organic`, `backbone`, `ss` and others) work for structures that carry residues, and a named group (`group site, byres within 6 of resn HEM`) works as a selection.

**Proteins, crystals and conformers.** The editor opens PDB, mmCIF, crystallographic CIF, POSCAR and extended XYZ files and fetches PDB entries from the RCSB by ID. For proteins it draws cartoons, lists chains, ligands and titratable residues, adds hydrogens and protonation states with PDB2PQR and PROPKA (`protonate`), cuts a quantum region with the QM/MM job's own rules and writes its QM/MM setup (`qmregion`), and makes an active-site cluster model (`cluster`). It assigns helices and strands from the backbone when a file has no records, and adds a ligand from SMILES or a sketch near the selection with a check for close contacts (`ligand`, `clashes`). For crystals it draws the unit cell and its periodic images and sets the lattice, wraps atoms, finds the space group, converts cells, builds supercells and slabs and shows the k-point mesh of a spacing (`cell`, `wrap`, `spacegroup`, `primitive`, `conventional`, `supercell`, `slab`, `kpoints`, `images`). `conformers` adds conformers to the scene, and Use all structures submits a scene as a job set. Every structure saves as XYZ, the structure record, SDF, PDB, mmCIF, CIF, POSCAR or extended XYZ.

**Hotkeys.** In the Draw tool, typing an element symbol sets the element, and the number keys `1`, `2` and `3` set the bond order, as in Avogadro. In every other tool, typing goes to the command line. The command line always shows which of these two behaviours is active.

Shortcuts that are standard across desktop software keep their usual meaning: Ctrl+Z and Ctrl+Shift+Z (or Ctrl+Y) for undo and redo, Ctrl+A to select all, Delete to delete the selection, and Escape to cancel. Pressing `?` shows every hotkey, and the researcher can rebind any of them.

**Command log.** The app writes every edit to a readable command log, including edits made with the mouse or hotkeys. The researcher can copy, save or replay the log. A structure's log is stored with its provenance, so its full editing history can be read and repeated.

**Keyboard-only use.** Every editor operation, including picking atoms, can be completed without a mouse. This also serves researchers who rely on the keyboard for accessibility.

### Scheduling

Researchers can schedule runs, for example overnight. Version 1 supports:

- a queue for each compute target with a concurrency limit, reordering and priorities;
- a delayed start time for a job or job set;
- run windows for a target (for example, the local GPU only between 8 pm and 7 am);
- dependencies between jobs and between job sets;
- desktop notifications, and optional email, when a job or job set finishes or fails.

On Slurm targets the workbench passes delayed starts to Slurm (`sbatch --begin`), so the cluster starts the job even while the researcher's computer is off. For local and SSH targets, a background service that is part of the workbench keeps the schedule: it runs without the browser open, starts with the computer, and prevents sleep while jobs are queued or running. A job whose start time passed while the computer was off starts when the service resumes, and the interface states why it started late.

### Components

The workbench is one Python package plus one container image.

| Component | Runs in | Responsibility |
|---|---|---|
| `core` | app and container | Data models, the declarative input format and its validation, and the defaults resolver that expands every unspecified setting into an explicit value. |
| `runner` | container only | Executes one job bundle with PySCF or GPU4PySCF, or runs a script job's script as a child process, and writes the result and raw engine output to the bundle's output folder. It makes no network calls. |
| `executors` | app | Local, SSH and Slurm-over-SSH executors behind one interface (submit, status, cancel, stage-in, stage-out). |
| `jobs` | app | The job state machine, queues, schedules, run windows and dependencies, polling, and reconciliation after reconnecting. |
| `service` | app | The background service that hosts `jobs` and `api`, runs without the browser open, starts with the computer, prevents sleep while jobs are queued or running, and sends notifications. |
| `storage` | app | Project folders on disk and the rebuildable SQLite index, behind one storage interface. |
| `chem` | app | RDKit-based services that do not need the engine: SMILES and file import, 3D embedding, force-field clean-up, edit validation, point-group detection and symmetrisation, and the PubChem client. |
| `api` | app | A FastAPI HTTP API for the interface and the command line, with live job updates pushed to the browser. TypeScript types for the interface are generated from the API's OpenAPI schema. |
| `web` | browser | The Vite, React and TypeScript interface, including the three.js 3D editor and the result views (spectra, energy tables, orbitals). |
| `cli` | app | The command-line route for job 4 and for local agents (see "Use by local agents"). It covers every operation the interface offers and calls the same `api` as the interface. |
| `validation` | separate suite | Downloads reference data, runs the validation tiers through the normal executors, and produces the published report. |

The local executor runs the container with Docker or Podman. On Windows that requires Docker Desktop with WSL2, because PySCF does not run natively on Windows.

### Use by local agents

A researcher can have an agent on their own machine run the whole app for them, for example Claude Code, Claude Desktop or OpenAI's Codex. These agents can run shell commands, so they use the workbench command line. Version 1 has no MCP server and no built-in assistant, so the app adds no new way in beyond the command line and the local API it already has.

The command line is built so an agent can use it reliably:

- **Full coverage.** Every operation in the interface has a command: molecule import and editing (through the 3D editor's command language), job submission, scheduling, status, cancellation, results, provenance and export.
- **Machine-readable output.** Every command accepts `--json` and returns output that follows a published schema. Exit codes are documented and stable.
- **Two modes, one command line.** The command line has a non-interactive mode and an interactive mode, with the same commands, options and JSON output in both. A command runs in non-interactive mode when an actor label is set (`QCW_ACTOR` or `--actor`, which the agent guide tells agents to set), when `--no-input` is given or `QCW_NO_INPUT` holds a true value, when the output is JSON, or when standard input or standard output is not an interactive console. In that mode it never asks a question: it uses the safe default, or it stops with a documented exit code and a message that names the option to pass. A command that needs a missing input fails with an error that names the missing option. A command runs in interactive mode only when none of those conditions holds, which means a person is at a console, and it may then ask before a consequential action, such as restarting a running service whose code comes from another folder.
- **Self-description.** Each command's `--help` lists its options with an example. A built-in agent guide, printed by one command, covers the common workflows: build a molecule, run an optimisation then frequencies, compare isomers, schedule a batch overnight and export for a thesis.

Agents get the same safeguards as people:

- **Authentication stays with the researcher.** Password and Duo prompts appear in the workbench window and as a desktop notification, and never on the command line. A command that is waiting for authentication reports that it is waiting and what for.
- **Approval for compute.** Jobs submitted from the command line wait for the researcher's approval in the interface when they exceed limits the researcher sets in settings, such as cluster jobs or estimated run time. This protects against mistakes. An agent with full shell access could change those settings itself, which is a documented limit. Every script job that an agent submits waits for approval while the setting for agent scripts is on, its default; only the researcher's browser session can turn that setting off, and an administrator's policy file can require it.
- **Recorded actor.** Every edit and job records which route made it (interface or command line) and, when the caller supplies one, an actor label such as the agent's name. The methods paragraph and the export state when an agent submitted the work.
- **Same chemistry checks.** Command-line output includes the same warnings, provisional-default labels and "not a minimum" markings as the interface.
- **Data handling notice.** The agent guide states that a cloud-hosted agent sends the molecules and results it reads to its model provider, so researchers with unpublished or restricted work can choose a local model.

### Data model

All records are versioned JSON validated by schemas generated from the Python models. Every record has a globally unique identifier.

- **Project:** a named folder that holds molecules, jobs, job sets and results.
- **Molecule:** an immutable structure (elements, 3D coordinates, charge, spin multiplicity and optional bonds) with a content hash. Structure record version 2 adds optional atom names, residues, B-factors, named groups and a lattice with its periodic directions; the lattice joins the content hash, and the rest does not. Editing a molecule creates a new molecule that records its parent, so a result always points at the exact structure it used.
- **Calculation:** the method, basis set, task (single point, optimisation, frequencies, or optimisation then frequencies) and settings, and optionally a property step that runs after the task at its final structure. The UV-Vis step (`[calculation.uv_vis]`) is the first property step; it resolves its own method, basis and settings, each with its source. The declarative input file states a calculation and one or more molecules.
- **Script job:** the researcher's own PySCF script with its name, text and SHA-256, its input files with their sizes and SHA-256, the device and a time limit. The job record carries the script text, and the input files are written once into the job folder.
- **Job:** one calculation on one molecule, or one script job with at most one molecule, sent to one compute target. It holds its state history, each entry timestamped, and its state only moves forward.
- **Protein system:** a `ProteinSystem` record for QM/MM: every atom with its residue (the force field's template name), chain and coordinates, the bonds with their orders, the ligands with their formal charges, bond orders and Sage van der Waals parameters, the force field (Amber ff14SB or ff19SB with TIP3P, or the researcher's Amber topology with its SHA-256), the protonation table and where the system came from. A protein preparation job writes one from a PDB or mmCIF file.
- **QM/MM setup:** a `QmmmSetup` record that names a protein system by its content hash, the quantum atoms, their charge and multiplicity and, optionally, the movable atoms. A QM/MM job holds one setup and the quantum region's calculation, and its result (`kind = "qmmm"`) records the energy and its parts, the boundary, the partition hash and the force field's files with their SHA-256 (docs/guides/qmmm.md).
- **Periodic structure:** a `PeriodicStructure` record of a crystal, or of a slab with vacuum along c: the lattice vectors, the periodic directions, the elements and coordinates, and the atoms that stay fixed, with a content hash. A periodic job holds one, with its resolved settings. Its result has kind `periodic`: the energy per cell, the final structure, forces, stress, band edges, density of states, band path, hybrid band-gap step and relaxation steps.
- **Job set:** a named group of jobs, such as the isomers of job 2 or the molecules of a batch run, with the comparison it produces. An NMR set's record also names each job's candidate structure and conformer.
- **NMR step:** an optional `[calculation.nmr]` sub-table that computes GIAO shielding tensors at the job's final structure. The service keeps TMS reference jobs at each level in a project named "NMR references" and converts shieldings to shifts with them (`docs/decisions.md`, "NMR references").
- **Result:** the outputs of one job (energies, geometry, frequencies and intensities, dipole moment about the centre of mass, orbital energies, thermochemistry, convergence information, the `excited_states` block of a UV-Vis step with each state's energy, oscillator strength, orbital pairs, convergence flag, any retries and the phase of the step, and the NMR shielding tensors of every atom when the job has an NMR step) plus its provenance, which records each step's resolved settings. A script job's result is a separate record with `kind = "script"`: the script's exit code, the energies, structures and values it reported through `qcw_script`, the files it wrote with their sizes and SHA-256, and warnings for reports the runner could not read. A result is never modified after it is written.

### Provenance

Every result records enough to reproduce it: the workbench version; the PySCF, GPU4PySCF, Libxc and other engine package versions; the container image digest, or for a job on a cluster's own software the environment record (the modules, the environment, the interpreter, the Python version and every installed package with its version); whether it ran on GPU or CPU, with the GPU model and driver version; the fully resolved settings, including every default that was applied; the hash of the input molecule; the compute target's name (never credentials); and start and end times. A result of an optimisation also lists each optimisation step with its energy and gradient norms, whether or not the optimisation converged; nothing in the result depends on the progress file `output/progress.jsonl`. The generated methods paragraph and the citation list are built from these fields and from whether the result includes thermochemistry, so the paragraph states thermochemical corrections only for a result that has them. A script result records instead the SHA-256 of the script and of each input file, every Python package installed in the image with its version, the Python version, the time limit and that the job had no network, beside the image, engine versions, patches, device, target, route, actor and times; it carries the label "Computed by your script", and its methods sentence names the script and its hash, never a workbench method.

### Chemistry defaults

Every default is provisional until the chemist collaborator reviews it, and each records its source in the code and in this table.

| Setting | Proposed default | Source |
|---|---|---|
| Method for optimisation and frequencies | r2SCAN-3c | Grimme et al., J. Chem. Phys. 2021, 154, 064103: a composite method designed for accurate geometries and energies at low cost; supported by PySCF and GPU4PySCF. |
| Other options offered | ωB97X-3c (in its own vDZP basis), ωB97X-V/def2-TZVP, B3LYP-D3(BJ)/def2-TZVP, PBE0-D3(BJ)/def2-TZVP, PBE0-D3(0)/def2-TZVP (for comparison with published QM/MM work), HF/def2-TZVP. Each method carries plain-language caveat notes, which the interface and `qcw methods` show wherever a researcher chooses a method. ωB97X-V (Mardirossian and Head-Gordon, Phys. Chem. Chem. Phys. 2014, 16, 9904) is offered for researchers with a GPU. PySCF 2.15.1 has no CPU gradient for it (probe 3), so its optimisations and frequencies need a usable NVIDIA GPU, and its single points also run on the CPU. Without a GPU, the app refuses those tasks with that explanation and suggests ωB97X-3c. | B3LYP-D3(BJ) and PBE0-D3(BJ) are benchmarked in GMTKN55 and covered by published frequency scale factors. ωB97X-3c (Müller, Hansen and Grimme, J. Chem. Phys. 2023, 158, 014103) is the range-separated hybrid option. It combines the ωB97X-V functional, without its VV10 term, with D4 dispersion in the vDZP basis. It replaces earlier proposals: PySCF does not implement ωB97X-D3, and its `wb97x-d3bj` pairs the 2008 ωB97X functional with D3(BJ) parameters that the dispersion library lists without a source. The published ωB97X-D3(BJ) (Najibi and Goerigk, J. Chem. Theory Comput. 2018, 14, 5725) is instead built on ωB97X-V's functional. |
| Device for each method | Every method, r2SCAN-3c and ωB97X-3c included, runs on the GPU where it is available. For ωB97X-3c on water, the engine probe found these CPU-against-GPU differences: energies 9e-13 hartree, gradients 4e-7 hartree/bohr, and frequencies 0.2 cm⁻¹. | Engine probe of 2026-11-23: GPU4PySCF 1.9.2 raises "Only wb97x-3c is supported" for r2SCAN-3c. The engine image backports the upstream fix (pyscf/gpu4pyscf#1032, not yet released), and r2SCAN-3c energies then agree with the CPU to 2e-11 hartree (docs/decisions.md). The runner enables a method on the GPU only when the GPU-against-CPU engine tests pass for the pinned engine version. |
| DFT integration grid | PySCF grid level 3 for every task, except that r2SCAN-3c frequency and opt+freq jobs use level 5 for the whole job. A grid level set in the job input always takes precedence, and the methods paragraph reports the level that was used. | Level 3 is the PySCF 2.15.1 default (`dft.gen_grid.Grids.level`). For r2SCAN-3c, PySCF 2.15.1 warns in `pyscf/hessian/rks.py` (`_check_mgga_grids`) that a meta-GGA Hessian below level 5 may be unreliable: "MGGA Hessian is sensitive to dft grids. grids.level {grids.level} may not be dense enough." The code records level 5 as `MethodSpec.hessian_grid_level`. On water on the CPU, level 5 took 47.9 s for a frequency job against 24.9 s at level 3, and 72.6 s against 37.7 s for opt+freq. The analytic IR tensors then differ from finite differences by less (spec section 9). |
| Stationary-point check for frequencies | Every frequency job, and the frequency step of opt+freq, computes the nuclear gradient at the Hessian's geometry from the converged SCF that the Hessian uses, on the same integration grid, and records it in the result in hartree/bohr. When the RMS or the largest per-atom gradient norm is not below the optimiser's thresholds, which are read from the resolved `opt_convergence` setting (3e-4 and 4.5e-4 hartree/bohr by default), the result carries a plain-language warning. That warning says the structure is not at a stationary point for this method and grid, says the frequencies may be unreliable and the thermochemistry was not computed, and suggests re-optimising with the same method and grid level. The result keeps its frequencies, intensities and gradient, is never marked a minimum, and has no thermochemistry, because rigid-rotor harmonic-oscillator thermochemistry assumes a stationary minimum. Thermochemistry is reported only for a minimum: no imaginary frequency and a residual gradient below the thresholds. `qcw run` prints the warning, and `--json` lists it under `warnings`. | Harmonic analysis assumes a stationary point on the surface the Hessian comes from, and the r2SCAN-3c frequency grid (level 5) differs from the optimisation grid (level 3). The choice of a warning over a failure, and the rule that thermochemistry follows `is_minimum`, are both provisional until the chemist collaborator reviews them. The RMS and maximum follow geomeTRIC 1.1.1's own convergence test (`OptObject.calcGradNorm`, per-atom norms), so the thresholds mean the same as in an optimisation. On water with r2SCAN-3c on the CPU, the gradient took 0.33 s against 3.06 s for the SCF and 14.6 s for the Hessian (docs/evidence/2026-11-23-residual-gradient). The water fixture optimised at level 3 has a level-5 residual gradient of 2.9e-5 hartree/bohr RMS, about a tenth of the threshold (docs/decisions.md). |
| Symmetry number for thermochemistry | The point group and rotational symmetry number are found within 0.01 bohr (5.29e-3 Å): the runner finds every symmetry operation that maps the structure onto itself within that distance, symmetrises the structure, names its point group with PySCF and counts its proper rotations, and the RRHO entropy and Gibbs energy use that symmetry number. The result records the point group and symmetry number with the thermochemistry. A distortion smaller than about the tolerance is treated as symmetric, and the job input can set `symmetry_tolerance_bohr`. When the symmetry number cannot be determined, for example for a nearly linear structure, the result keeps its frequencies, has no thermochemistry, and carries a warning that suggests setting `symmetry_tolerance_bohr`. | NWChem's default atom-equivalence threshold for automatic symmetry detection (`autosym`, default 1d-2 in atomic units; `threquiv` in `src/geom/geom_input.F`). PySCF 2.15.1's own detection works at 1e-5 bohr, so a structure with the rounding noise of an imported file loses its symmetry number, which puts R T ln σ into G (1.47 kcal/mol for methane). Measurements and the alternatives considered are in docs/decisions.md. |
| Frequency scale factor | The workbench's own fitted factor for each method, with published factors shown beside it | Validation tier C. |
| B3LYP variant | PySCF `b3lyp`, which the engine probe showed resolves to Libxc functional 402 (`HYB_GGA_XC_B3LYP`, the VWN-RPA variant, identical to PySCF's `b3lypg`). Provenance names the variant; `b3lyp5` (VWN5) is available for reproducing results from codes that use it. | PySCF documentation; engine probe of 2026-11-23. |
| Molecule size target | Up to about 50 atoms on an 8 GB GPU | Provisional until benchmarked on the development machine. |
| UV-Vis method and basis | CAM-B3LYP/def2-TZVP; PBE0, B3LYP, ωB97X-3c (screening) and Hartree-Fock offered, a dispersion-corrected ground-state method resolving to its base functional. r2SCAN-3c is refused for the step (a meta-GGA without exact exchange, slowest and least reliable in the 2026-11-27 probe) and ωB97X-V too (PySCF 2.15.1 cannot build its VV10 response on the CPU, so the CPU-against-GPU test cannot run). | Yanai, Tew and Handy, Chem. Phys. Lett. 2004, 393, 51; design 2026-11-28 section 2.2; `core/methods.py` (`UV_VIS_METHODS`, `UV_VIS_REFUSED`). |
| UV-Vis approximation and states | Full TDDFT (TDHF for Hartree-Fock), TDA offered; 10 singlet states reported, 3 more computed, raised up to 50 when `min_wavelength_nm` is set; `spin` may be `"triplet"` or `"both"`; convergence 1e-5 and 100 iterations; grid level 3; length-gauge oscillator strengths. An unconverged reported state fails the job, and an unstable restricted ground state fails it with `ground_state_unstable`. | Design section 2.3; PySCF 2.15.1 defaults (`tdscf_rhf_TDA_conv_tol`, `tdscf_rhf_TDA_max_cycle`, `dft.gen_grid.Grids.level`); `docs/decisions.md`, "A failed UV-Vis step". |
| UV-Vis solvent | Gas phase unless the job names a solvent; then IEF-PCM with equilibrium solvation for the step's SCF and non-equilibrium solvation for the excitations, ε and n from the engines' solvent table, modified Bondi radii × 1.2, Lebedev order 29 and SWIG discretisation. | Cancès, Mennucci and Tomasi, J. Chem. Phys. 1997, 107, 3032; Cossi and Barone, J. Chem. Phys. 2000, 112, 2427; Lange and Herbert, J. Chem. Phys. 2010, 133, 244111; PySCF 2.15.1 and GPU4PySCF 1.9.2 defaults; `docs/decisions.md`, "UV-Vis step: solvent, model and device rules". |
| UV-Vis device | The step chooses its own device: the GPU only for a method whose GPU-against-CPU engine tests pass at the pinned versions (1e-4 eV and 1e-4 in oscillator strength), with a separate test for PCM, and otherwise the CPU. All five offered methods pass in the gas phase and in PCM. | `core/methods.py` (`gpu_source`); `docs/evidence/2026-11-28-uv-vis-gpu-agreement`. |
| UV-Vis display | Gaussian broadening of 0.3 eV FWHM on the energy axis, 190 to 800 nm, ε from f = 4.318999 × 10⁻⁹ ∫ε dν̃, a labelled uniform shift of 0 eV by default, measured bands paired with states of f ≥ 0.01, orbital pairs listed at weight ≥ 0.1, and a charge-transfer warning for B3LYP and PBE0 states with Λ below 0.3. | `docs/decisions.md`, "UV-Vis display defaults"; Hilborn, Am. J. Phys. 1982, 50, 982; Peach, Benfield, Helgaker and Tozer, J. Chem. Phys. 2008, 128, 044118. |
| QM/MM | ωB97X-3c for the quantum region; RCD boundary charges (Z1 offered); hydrogen link atoms at 0.714 of the cut bond; whole residues within 5 Å move; at most 150 quantum and 500 movable atoms; Amber ff14SB with TIP3P; preparation at pH 7.0 with an 8 Å water layer and a 41.84 kJ/mol/Å² restraint | `core/defaults.py` (`QMMM_DEFAULTS`), `core/prepare.py` and docs/chemist-review.md, items F1 to F5. |
| Periodic DFT | PBE-D3(BJ) with GTH-PBE pseudopotentials and DZVP-MOLOPT-SR; k-point density 25 Å, at most 12 points per direction; the plane-wave cutoff that PySCF estimates, or a tested share of it; forces below 0.023 eV/Å and stress below 0.1 GPa; HSE06 for the band-gap step at 12.5 Å; smearing off, Fermi-Dirac 0.01 hartree when on; at most 200 atoms | `core/defaults.py` (`PERIODIC_DEFAULTS`) and docs/chemist-review.md, items H1 to H6. |
| Equation of state | Seven volumes from 94% to 106% of the crystal's, one k-mesh, the cell's shape held fixed, atoms relaxed only when symmetry leaves them free | `core/eos_sets.py` (`EOS_DEFAULTS`) and docs/chemist-review.md, item H7. |
| NMR step | B3LYP in pcSseg-2 with GIAO, grid level 3, exact Coulomb and exchange, gas phase; PBE0, CAM-B3LYP and Hartree-Fock offered; r2SCAN-3c, ωB97X-3c and ωB97X-V refused with their reasons. Shifts for 1H and 13C against TMS at the same levels, or the workbench's regression fitted against DELTA50. | Lodewyk, Siebert and Tantillo, Chem. Rev. 2012, 112, 1839; Jensen, J. Chem. Theory Comput. 2015, 11, 132; `docs/decisions.md`, "NMR shifts, groups and conformers". |
| NMR conformer search | RDKit ETKDGv3, 50, 200 or 300 embeddings by rotatable bonds, MMFF94, a 25 kJ/mol window and at most 20 conformers; Boltzmann weights from Gibbs energies when every conformer is a minimum with frequencies | Ebejer, Morris and Deane 2012; CREST's defaults (Pracht, Bohle and Grimme 2020); `docs/decisions.md`, "NMR sets". |

### Error handling

The runner and the job manager handle the failures that real use will meet:

- **SCF or optimisation fails to converge:** the job fails with the reason, the last energies, and suggested next steps; partial output is kept.
- **An optimisation ends at a structure with imaginary frequencies:** the result is marked "not a minimum" and the interface explains what that means. It is never shown as a normal optimised structure.
- **A frequency job runs at a structure that is not a stationary point:** the result records the residual gradient, carries a warning that the frequencies may be unreliable, is not marked a minimum, and has no thermochemistry (see the chemistry defaults table).
- **The GPU runs out of memory:** the job fails with a clear message that names the job's share of the GPU's memory, and offers to raise the share, re-run on the CPU or use another target.
- **The GPU lacks a required capability:** before running DFT on a GPU, the runner checks the GPU's capabilities and uses a safe mode or the CPU, recording the choice in provenance. See section 9 for the capability this check covers.
- **The connection to a target drops, or the app restarts:** jobs keep running and their state is reconciled when the app reconnects or restarts.
- **A cluster job is killed by the scheduler (time or memory limit):** the job fails with the scheduler's reason, read from `sacct`.

## 5. First-version scope

Version 1 includes the five jobs in section 2, the full molecule input and 3D editing in section 4, and the three executors in section 3, for closed-shell organic molecules in the gas phase with the methods in section 4's defaults table.

Version 1.0 also includes UV-Vis spectra, NMR chemical shifts and transition-state searches (the design is in `docs/superpowers/specs/2026-11-28-spectroscopy-and-transition-states-design.md`). Version 1.0 also runs the researcher's own PySCF scripts as jobs. UV-Vis spectra and script jobs are built. NMR shieldings and shifts are built. Transition-state searches, relaxed scans and reaction sets are built (the plan `docs/superpowers/plans/2026-11-28-transition-states.md` lists what remains). QM/MM single points and optimisations of proteins, with protein preparation, are built and unvalidated; open-shell quantum regions and metals are allowed there, with the note "Metals are unvalidated. Please check your work." Each ships when it works, with its validation tier queued, and the workbench marks its results as unvalidated until that tier's report is published (section 6, "Validation status"). Version 1 leaves out open-shell systems. It accepts closed-shell molecules with metals and marks them as unvalidated. Molecular dynamics, docking and proteins come after version 1.0.

Periodic DFT for crystals and slabs is built, with the limits listed in `docs/guides/crystals.md`. It runs on the GPU for the elements and settings that a comparison with the CPU covers, and otherwise on the CPU, which is practical for small crystals of soft elements and not yet for most oxides. Its validation tiers are written, with one case run so far.

Solvent models for ground-state calculations are planned for version 1.1, after the validation pipeline exists and can be extended with solvation reference data (the decision of 2026-11-23 stands for them). The UV-Vis step offers IEF-PCM now, which is marked as unvalidated, because measured UV-Vis spectra are almost always recorded in solution. Every ground-state result is a gas-phase value, and the interface, exported results and generated methods paragraph state the phase of each calculation: the ground state in the gas phase, and a UV-Vis step in the gas phase or in a named continuum solvent. This matters most for job 2, because the relative stability of tautomers can change between the gas phase and solution.

## 6. Verification, validation and evaluation

The plan has three layers:

- **Verification** checks that the software does what it says, including a test that the workbench reproduces a direct PySCF call exactly for the same molecule and settings.
- **Validation** checks that the numbers are scientifically right, first against published calculations with the same method (a tight tolerance) and then against experimental data from NIST CCCBDB (measuring and reporting each method's error).
- **Evaluation** checks that the workbench is useful to master's and PhD students, through task-based usability sessions built on the five jobs, with success thresholds set before testing.

### Validation tiers (tolerances provisional until a chemist's review)

The smoke profile ran end to end on 2026-11-24 (`docs/evidence/2026-11-24-validation-smoke`), and the first full workstation run on 2026-11-27 and 28 (`docs/evidence/2026-11-28-validation-workstation`).

Research sources are recorded in [decisions.md](decisions.md#validation-reference-data).

- **Tier A0, pipeline correctness against open engines.** PySCF on the CPU and GPU4PySCF on the GPU, with identical settings, agree on about ten small organic molecules to 1e-6 hartree in total energy, 1e-5 hartree/bohr in gradient and 0.5 cm⁻¹ in harmonic frequencies. Hartree-Fock energies reproduce reference values from Psi4's test suite (LGPL-3.0, explicit settings) to 1e-6 hartree, after the nuclear-repulsion energy matches to 1e-8 hartree. DFT energies agree with Psi4 to 5e-5 hartree, a tolerance based on GPU4PySCF's own published comparison with Psi4.
- **Tier A1, reproduction of published DFT relative energies.** The workbench reproduces published GMTKN55 per-reaction results for the same functional, basis and geometry to 0.10 kcal/mol per reaction, and each subset's mean absolute deviation to within 0.02 kcal/mol. Validation may use published reference data whatever code produced it, with sources cited. The project never runs Gaussian.
- **Tier B, method error against high-level theory (job 2).** For the GMTKN55 isomer and conformer subsets ISO34, TAUT15, ACONF, SCONF, BUT14DIOL and Amino20x4 (about 225 reactions, all closed-shell neutral organics of 50 atoms or fewer), the report states each method's mean deviation, mean absolute deviation and root-mean-square deviation from the reference values. This tier has no pass or fail threshold; it tells users how far to trust energy rankings.
- **Tiers A1 and B on cations and heavier elements (profile `coverage`).** GMTKN55 PA26 has 26 proton affinities, and HEAVY28 has 28 weak interactions of heavier hydrides. They were run from 2026-12-31 to 2027-01-01 (`docs/evidence/2026-12-31-coverage`).
- **Tiers A1 and B on barrier heights (profile `barriers`, [published](evidence/2026-12-31-ts-barriers/README.md)).** The closed-shell reactions of GMTKN55 BHPERI, BH76, BHDIV10, BHROT27, PX13, WCPT18 and INV24.
- **The transition-state search tier (profile `ts-search`, running).** It starts searches from saddle points displaced by random noise or along the reaction mode, and reports how many return to the same saddle point, and how many failures one restart with a new Hessian recovers.
- **Tier B on larger molecules (running and queued).** So far, the published tiers cover molecules of up to 36 atoms. The profile `conformers` runs the first two sets below, and no profile runs L7 and S30L yet: GMTKN55 PCONF21 (18 peptide conformer energies, 37 to 43 atoms) and MCONF (51 melatonin conformer energies, 33 atoms); L7, seven dispersion-bound complexes of 48 to 112 atoms with QCISD(T)/CBS or CCSD(T)/CBS interaction energies (Sedlak et al., J. Chem. Theory Comput. 2013, 9, 3364); and S30L, thirty host–guest complexes of 69 to 205 atoms, charges −1 to +4, with empirical gas-phase association energies (Sure and Grimme, J. Chem. Theory Comput. 2015, 11, 3785). These runs suit a data-centre GPU ([decisions.md](decisions.md#large-molecule-validation-is-queued)).
- **Tiers A1 and B on metals (profiles `metals` and `metals-a1`, queued).** Tier B reports each method's deviations from the DLPNO-CCSD(T)/CBS reference energies of MOR41, 41 closed-shell metal-organic reactions of systems of up to 120 atoms (Dohm et al., J. Chem. Theory Comput. 2018, 14, 2596). Tier A1 reproduces the paper's def2-QZVPP values for PBE0-D3(BJ) and ωB97X-V to 0.15 kcal/mol on the 30 reactions of systems of up to 60 atoms, and shows those for B3LYP-D3(BJ) without scoring them ([decisions.md](decisions.md#metals-are-compared-on-mor41)).
- **Tiers Q0 to Q2, QM/MM (queued).** Q0 checks the embedding against a direct PySCF call, Psi4's `extern1` value (reproduced to 1.75e-7 hartree; docs/evidence/2026-12-08-qmmm-probe) and finite differences; Q1 compares side-chain deprotonation energies with full DFT for each boundary scheme; Q2 reproduces the published ComQum and ORCA results for carmofur in the SARS-CoV-2 main protease (Sun and Ryde, J. Chem. Theory Comput. 2025, 21, 7711) within 4 kJ/mol. Q1 and Q2 need a rented data-centre GPU (docs/superpowers/plans/2026-12-08-qmmm.md, Tasks 29 to 32).
- **Crystal tiers (the small profile is running).** Tier A0 compares the CPU and the GPU, the runner and a direct PySCF call, forces and stress with finite differences, and k-mesh convergence. Tier A1 reproduces all-electron PBE equations of state (Bosoni et al. 2024). Tier B compares band gaps with experiment (Borlido et al. 2019). Tier C compares lattice constants (Hao et al. 2012) and molecular crystals (the revised X23 set, Dolgonos, Hoja and Boese 2019).
- **NMR tiers (planned).** Tier A0 compares GPU and CPU shieldings to 1e-3 ppm. Tiers A1 and B use Teale et al. 2013's published DFT and CCSD(T) shieldings, once the developer has the paper's full text. Tier C fits the workbench's own regressions against DELTA50's measured shifts and reports their out-of-sample errors. Published scaling factors are not offered, because none found so far was fitted at a level the workbench runs.
- **Tier C, comparison with experiment (jobs 1 and 3).** Scaled harmonic frequencies are compared with the gas-phase fundamentals in T. Shimanouchi, Tables of Molecular Vibrational Frequencies, Consolidated Volume I, NSRDS-NBS 39 (National Bureau of Standards, 1972), for 20 to 30 small organic molecules. The workbench fits its own frequency scale factor for each default method against those fundamentals and reports it beside published factors. Geometries and dipole moments are compared with NIST CCCBDB experimental values, recording whether each reference geometry is an equilibrium or a vibrationally averaged structure. Entropies and infrared intensities are compared with CCCBDB's measured values. The profile `heavier-elements` runs the same comparison on 18 molecules with B, Si, P, Ge, As, Br, Sb and I, and the app takes no scale factor from it.

- **UV-Vis tiers (job 5).** Tier A0 compares the GPU with the CPU for each UV-Vis method on six QUESTDB geometries, five singlet states in def2-SVP, in the gas phase and in ethanol, to 1e-4 eV per state energy and 1e-4 per oscillator strength. Tier A1 reproduces the TD-DFT excitation energies and oscillator strengths that Sarkar, Boggio-Pasqua, Loos and Jacquemin published for B3LYP, PBE0 and CAM-B3LYP in aug-cc-pVTZ (J. Chem. Theory Comput. 2021, 17, 1117; computed by the authors with Gaussian 16 at the QUESTDB geometries) to 0.02 eV and 0.005, for ten molecules from the paper's supporting information (Tables S6 and S12). Tier B reports each method's MSD, MAD and RMSD from QUESTDB's theoretical best estimates (Véril et al., WIREs Comput. Mol. Sci. 2021, 11, e1517, at a pinned commit) for the 65 closed-shell molecules of up to six non-hydrogen atoms with abelian point groups, of which it compares 64 (cyclobutadiene is left out because the axis convention does not fix its state labels), by kind of state, for each UV-Vis method in def2-TZVP, the basis set the workbench offers (ωB97X-3c in its own vDZP), with no pass or fail; the optional profile `uv-vis-b-all-bases` adds def2-TZVPD. Tier C compares the lowest bright state (f ≥ 0.1) of the default step, in the gas phase and in the solvent of the measurement, with measured band maxima in solution from the experimental set of Jacquemin, Wathelet, Perpète and Adamo (J. Chem. Theory Comput. 2009, 5, 2420), with no pass or fail, for 30 dyes of six families from the paper's supporting information. Tolerances and rules are provisional, and `docs/evidence/2026-11-28-uv-vis-validation` holds the results.

The validation suite downloads reference files from their original sources when it runs, where a source offers them, and records a checksum and citation for each file. It commits the transcribed extracts it needs, such as selected values from printed tables, each with its citation. In the app, researchers import whatever reference data they choose, such as their own measured spectra or downloaded files.

The specification must state which variant of each functional the workbench uses. For example, PySCF's "B3LYP" follows the Libxc definition unless the VWN5 variant is selected, and reproducing published B3LYP numbers requires matching the variant the original code used.

### Validation status

Validation does not gate a feature (`docs/principles.md`). The registry in `core/validation_status.py` records, for each capability (a method in a basis set, a computed property such as thermochemistry, the UV-Vis step, a solvent model, a class of elements, charged molecules and a job type), its status, its tier and reference data, and the evidence for a validated one. A capability counts as validated only when a published validation report compares it with reference data. The service works out a job's unvalidated capabilities from its inputs when it is submitted and records them in the job record. The API returns them with the job, the result's summary lists their notes among its warnings, the New job form, the approval screen and the job page show the notes, and `qcw` prints them. Each note reads "<Feature> is unvalidated. Please check your work." [validation-status.md](validation-status.md) is written from the registry.

### Test infrastructure

Published validation results come from the local GPU, from a rented cloud GPU and from a standard Slurm cluster, and the validation report states the engine image digest of every run.

The Slurm executor is tested against a containerised Slurm cluster (a controller and a compute node in Docker, reached over SSH) on the development machine and in continuous integration, so every change is tested against real `sbatch`, `squeue` and `sacct` behaviour. Testing on a production cluster follows through the chemist collaborator or study participants who hold Alliance accounts.

### User testing and recruitment

The plan runs a pilot with one or two people, then rounds of five or six graduate students and postdocs, fixing problems between rounds. Testers use the local web app on a machine prepared in advance with a configured compute account.

## 7. Test strategy and invariants

Tests cover what looking cannot: numerical results, data handling, job state and security. Each test is named for one behaviour and its outcome, uses visible fixtures with literal expected values, and runs at one of these levels:

| Level | What it covers | When it runs |
|---|---|---|
| Unit | Data models, input parsing and defaults, the job state machine, Slurm output parsing against recorded real outputs, provenance and methods-paragraph generation, every 3D edit command, and the command-line parser, its aliases and its selection language (Vitest in the interface) | Every commit |
| Engine | The runner against direct PySCF calls on small molecules (CPU), and GPU-against-CPU agreement where a suitable GPU is present | Every commit (CPU); GPU runs on the development machine and before each release |
| Integration | The SSH and Slurm executors against a containerised SSH server and Slurm cluster, including dropped connections and scheduler kills | Every commit in continuous integration |
| End to end | A small set of browser tests (Playwright) for submitting a job, watching it complete, seeing disconnected-state handling, and completing each 3D editor operation from the keyboard alone | Every commit |
| Validation | The tiers in section 6 | Before each release; the report is published |

Page layout and wording are checked by eye.

### Invariants

The invariants suite holds one test per guarantee, named in plain English:

- A result is never modified after it is written.
- Every result records the image digest or the environment record, the engine versions and every resolved setting.
- The same job bundle run twice on the same image produces the same energy to 1e-8 hartree.
- A job's state only moves forward.
- A dropped connection never marks a job as failed.
- After a restart, every job that was running is reconciled before the interface shows its state as current.
- A job's displayed state always shows when it was last confirmed.
- A scheduled job never starts before its start time, outside its target's run window, or before its dependencies have completed.
- A job whose dependency failed never starts, and it shows which dependency failed.
- A target never runs more jobs at once than its concurrency limit.
- Credentials and authentication prompts are never written to disk, logs or results.
- An optimisation that ends with imaginary frequencies is never presented as a minimum.
- A frequency result always records the residual gradient at its geometry.
- A structure that is not at a stationary point is never presented as a minimum.
- Thermochemistry is reported only for a result that is a minimum.
- Every result exported or shown states the phase of each of its calculations: the ground state is a gas-phase value, and an excited-states step is a gas-phase or a named continuum-solvent value. A QM/MM result is computed in its protein environment.
- Every excited-states result records the structure it was computed at, and that structure is the result's final structure.
- A completed result never shows excited states that did not converge, and no spectrum is drawn for them.
- Every UV-Vis methods paragraph, every UV-Vis spectrum shown and every UV-Vis spectrum exported states its broadening width and any energy shift.
- No UV-Vis file is written for a result without finished excited states.
- Every UV-Vis method records its source, citations, caveats and GPU evidence, and every ground-state method either maps to a UV-Vis method or says why not.
- A periodic result is never labelled as a gas-phase value.
- Every periodic result records its pseudopotential, k-mesh, plane-wave mesh and density-fitting scheme.
- A smeared result always carries the note that metals are unvalidated.
- A periodic job set never compares results computed with different methods, basis sets, pseudopotentials or k-point densities.
- Every volume of an equation of state is computed with the same settings and the same k-mesh.
- A QM/MM energy difference is shown only between jobs that share a partition.
- Every QM/MM result records its force-field files' SHA-256, its boundary scheme and its quantum atoms.
- A QM/MM job never starts with a setup that its own checks refuse.
- Every QM/MM result from a prepared, unequilibrated structure carries the minimised-structure warning.
- Every chemistry default records its source.
- Deleting the search index loses no data: the app rebuilds it from the project folders.
- The runner makes no network calls.
- Molecule names are sent to PubChem only when name lookup is enabled.
- Every 3D editor operation can be completed from the keyboard alone.
- Replaying a structure's command log reproduces the same structure.
- Every edit, whether made with the mouse, a hotkey or a typed command, appears in the command log.
- Every operation in the interface has a command-line equivalent.
- No command waits for input when an agent, a script or a process without a console runs it. A command runs in non-interactive mode when `QCW_ACTOR` or `--actor` sets an actor label, when `--no-input` or a true `QCW_NO_INPUT` is given, when the output is JSON, or when standard input or standard output is not an interactive console (on Windows, a console). In that mode it uses the safe default or stops with a message that names the option to pass. Only in interactive mode, with a person at a console, may a command ask, and an answer that cannot be read counts as no.
- Every `--json` output validates against its published schema.
- Authentication prompts never appear on the command line.
- A command-line job above the researcher's approval limits never starts before the researcher approves it.
- Every edit and job records the route that made it.
- A job with an agent actor label never runs through an automation host.
- The app runs only whitelisted commands on an automation host.
- A script submitted with an actor label never starts before the researcher approves it.
- An agent-labelled request can never switch off the approval of scripts.
- An agent-labelled request can never sign in a browser session.
- While script jobs are switched off, no script job is accepted or started.
- A script job's download serves only the files its result lists and never follows a link.
- A script result is always shown with the label Computed by your script.
- A script job's energies never appear in a job set's energy ranking.

## 8. Licences

The project is licensed under Apache-2.0. Findings and sources are recorded in [decisions.md](decisions.md#dependency-licences).

Consequences already reflected in this specification:

- The project publishes its container definitions (Dockerfile and Apptainer definition) and built engine images on GHCR, which carry NVIDIA's terms beside the project's licence ([decisions.md](decisions.md#published-engine-images-on-ghcr)).
- Every result records the container image digest, because NVIDIA deletes base-image tags six months after end of life.
- The PubChem client limits itself to PubChem's published request rate, respects its throttling header, caches lookups and attributes PubChem.
- The build generates a third-party licence manifest for the Python and JavaScript bundles, and the repository carries a NOTICE file and a citation list for PySCF, Libxc, XCFun, GPU4PySCF and the chosen viewer and editor.

## 9. Development environment

**Verified on 2026-11-23** by running it. The README records the same setup once the code exists.

**Machine:** Windows 11 with an NVIDIA GeForce RTX 3070 (8 GB, compute capability 8.6, driver 610.88), WSL2 with Ubuntu, and Docker Desktop 29.5.2. The host has no C compiler, so all engine work runs in containers.

**Engine container (verified working):** base image `nvidia/cuda:12.6.3-devel-ubuntu24.04` (digest `sha256:392c0df7b577ecae17a17f6ba7f2009c217bb4422f8431c053ae9af61a8c148a`), Python 3.12, and the version set that GPU4PySCF's own `requirements.txt` pins: `gpu4pyscf-cuda12x==1.9.2`, `cupy-cuda12x==13.4.1`, `cutensor-cu12==2.2.0`, `gpu4pyscf-libxc-cuda12x==0.9.0`, `pyscf==2.14.0`. The `devel` base is needed because CuPy 13 compiles kernels at run time and needs the CUDA headers. Letting pip choose the latest CuPy and cuTENSOR produced a mismatched pair, which GPU4PySCF's README warns against.

**Engine version set for version 1 (probed on 2026-11-23).** PySCF 2.14.0 predates the composite 3c methods, which PySCF added in 2.15.0, so the engine moves to this set: `pyscf==2.15.1`, `gpu4pyscf-cuda12x==1.9.2`, `gpu4pyscf-libxc-cuda12x==0.9.0`, `cupy-cuda12x==13.4.1`, `cutensor-cu12==2.2.0`, `pyscf-dispersion==1.7.0`, `basis-set-exchange==0.12`, `geometric==1.1.1`, and `pyscf-properties` from GitHub commit `4eee5a430fb47eca5962f36fdcaf75c2b87e7ede`, because the PyPI release 0.1.0 lacks the infrared module. The probe on water, run in the container above with synchronous launches, showed:

- On the CPU, r2SCAN-3c gives energies, gradients, Hessians, harmonic frequencies, thermochemistry, dipole moments and geomeTRIC optimisations. `dft3c` sets its own basis (def2-mTZVPP), so the molecule must be built without one.
- On the GPU, GPU4PySCF 1.9.2 does not support r2SCAN-3c (see the chemistry defaults table).
- On both devices, B3LYP-D3(BJ) and PBE0-D3(BJ) run, and CPU and GPU energies agree to about 1e-11 hartree with def2-SVP. ωB97X-3c gives energies, gradients and Hessians on both devices (probe 4).
- ωB97X-V runs on the GPU with gradients and Hessians. PySCF 2.15.1 raises `NotImplementedError` for its CPU gradient (probe 3).
- IR intensities agree between the CPU (`pyscf.prop.infrared`) and the GPU (`gpu4pyscf.properties.ir`) to within 0.1 km/mol for B3LYP-D3(BJ)/def2-TZVP. Production intensities use neither of these functions now. The workbench computes them on both devices from its own dipole derivatives, which reuse the orbital response of the Hessian, because pyscf-properties' `Infrared` builds a second Hessian without density fitting and GPU4PySCF 1.9.2's `eval_ir_freq_intensity` assigns wrong masses to atoms with effective core potentials (docs/decisions.md).

**IR intensity limits (measured on 2026-11-23).** The analytic Hessians and dipole derivatives in PySCF 2.15.1 and GPU4PySCF 1.9.2 omit the response of the integration grid to nuclear motion, which is the usual analytic approximation. For r2SCAN-3c water, the analytic atomic polar tensors differ from central differences of the dipole by up to 2.2e-3 au at grid level 3, 8.6e-4 au at level 5 and 2.8e-4 au at level 7. Finite differences on a grid held fixed at the reference geometry agree with the analytic tensors to 7e-6 au at level 3 and 6.9e-6 au at level 5, so the omitted grid response accounts for the whole gap. r2SCAN-3c frequency jobs therefore run at grid level 5 by default (section 4, chemistry defaults table). At level 5 the water intensities are 77.261, 4.161 and 54.808 km/mol analytically, against 77.232, 4.157 and 54.792 km/mol from differences, a difference of up to 0.03 km/mol (at level 3 it was 0.06 km/mol). The same check gives 1.8e-5 au for ωB97X-3c, 9e-6 au for PBE and 2e-6 au for B3LYP-D3(BJ)/def2-SVP. On the GPU, GPU4PySCF 1.9.2 gives ωB97X-3c tensors that differ from finite differences by 6.1e-5 au (0.02 km/mol), a gap in its DFT response in the vDZP basis. The gap does not shrink with a finer grid: it grew from 6.1e-5 au at level 3 to 9.7e-5 au at level 5. The engine tests assert bounds of 1.2e-3 au for r2SCAN-3c at level 5, 2e-5 au for r2SCAN-3c against differences on a frozen grid, and 1e-4 au for ωB97X-3c on the GPU at its default level 3. The 1e-4 au GPU bound has little margin at level 5, so it needs review if ωB97X-3c frequency jobs move to a finer grid. docs/decisions.md records the experiments.

**GPU capability finding.** Under Docker Desktop and WSL2, the GPU reports `concurrentManagedAccess = 0`, so the CPU cannot touch CUDA managed memory while a GPU kernel runs. The GPU build of Libxc in GPU4PySCF allocates managed memory (`cudaMallocManaged` appears in its library), and every DFT functional tested (LDA, PBE, PBE0, B3LYP, r2SCAN) crashed with a segmentation fault. A standalone CuPy test reproduced the same crash. Hartree-Fock on the GPU, which does not use Libxc, ran correctly.

Running with synchronous kernel launches (`CUDA_LAUNCH_BLOCKING=1`) avoided the crash, with these measured results (B3LYP, GPU against CPU in the same container):

| Molecule and basis | Basis functions | GPU time | CPU time | Energy difference |
|---|---|---|---|---|
| Water, def2-TZVP | 43 | 22.6 s (includes one-time kernel compilation) | 1.2 s | 3.8e-13 hartree |
| Caffeine, def2-SVP | 246 | 60 s | 120 s | 5.5e-9 hartree |
| Caffeine, def2-TZVP | 494 | 289 s | 998 s | 3.4e-10 hartree |

GPU memory use for caffeine was under 300 MB. Consequences for the design:

- The runner checks `concurrentManagedAccess` before GPU DFT. Where it is missing (Windows through WSL2), the runner uses synchronous launches unless the engine image's patch record (`/opt/qcw/engine-patches.json`) says that its Libxc carries the host-memory patch and the installed library matches the record. The engine image builds that patched Libxc, so its GPU jobs run with normal launches everywhere (amended 2026-11-26; see docs/decisions.md, "The engine image builds Libxc with the host-memory patch"). The runner records the launch mode and the patches in provenance. The GPU-against-CPU engine tests cover both modes.
- The crash was reported upstream on 2026-11-23 as [pyscf/gpu4pyscf#1067](https://github.com/pyscf/gpu4pyscf/issues/1067), with the minimal reproduction. If a fix is released, the runner keeps the check and drops synchronous mode only for versions that the engine tests show are fixed.
- Speed claims come only from benchmarks. The speed-up measured here (about 2 to 3.5 times) is limited by synchronous launches and by the RTX 3070's double-precision rate; native Linux and data-centre GPUs are benchmarked separately.

**GPU memory limit of the IR intensities.** On the GPU, the workbench computes dipole derivatives from the orbital response of the Hessian (`_gpu_dipole_derivatives` in `runner/frequencies.py`), and it keeps the whole response `mo1` (one array per atom, each of size 3 × number of orbitals × number of occupied orbitals) on the device at once. A large molecule can therefore run out of GPU memory in the frequency step, and the job then fails with `gpu_out_of_memory` and suggests the CPU or a larger GPU. Processing the response atom by atom would lower the peak; it is not done in version 1.

**Engine image of record (run on 2026-11-23).** The engine image is defined by `container/engine/Dockerfile` with `requirements.lock`. The image built from them, `qcw-engine:0.1.0.dev0`, has the ID `sha256:f62fb39f885d19a40bd56ec0ea3d7c1fd5f856bf5825f47d819dea0e9013ecd2` (built after the Plan 1 final review fixes). On the RTX 3070 described above, the host unit and invariant tests (268 passed, 1 skipped), the engine tests (88 passed) and the Docker integration test (1 passed) all passed, and the runner uses synchronous launches there because `concurrentManagedAccess` is 0, as `qcw engine info` reports. A B3LYP-D3(BJ)/def2-SVP opt-freq job on water ran on the GPU through `qcw run` and ended at a minimum. The commands, the test-image ID and the end-to-end `qcw run` results are in [docs/evidence/plan-1-test-run.md](evidence/plan-1-test-run.md).

**Service, HTTP API and command line (run on 2026-11-25).** On the machine above, the host unit and invariant tests (1054 passed, 5 skipped) and the Docker integration tests (7 passed) passed at Plan 2b's close-out. They include a run of `qcw run` through a real service and the engine container, and a separate service process started with `--demo` that the command line drove through a stand-in job, an event-stream wait, a cancel and a clean stop. A script showed the following, with no person involved:

- the login autostart value was written and removed;
- the service reported that it kept the computer awake while a job was queued or running, and that sleep was allowed afterwards;
- a `qcw open` sign-in link worked once, and its file was deleted after use.

300 stand-in jobs took 44.8 s from submission to all finished with the service's 5-second scheduler pass, and 18.2 s with a 0.05-second pass, of which about 6 s was writing and syncing the 1200 job events. The commands, timings and image IDs are in [docs/evidence/plan-2b-test-run.md](evidence/plan-2b-test-run.md). The checks that need a person (a sign-in after sign-out, `powercfg /requests`, a notification banner, sleep and wake, boot mode and a reboot), and the macOS and Linux checks, are listed in [docs/evidence/plan-2b-manual-checks.md](evidence/plan-2b-manual-checks.md); as of 2026-11-29 none of them has a recorded result. The host tests run on Windows, macOS and Linux in continuous integration, but they do not cover these checks.

## Open questions

| Question |
|---|
| Can a university Slurm cluster serve as the real-cluster test target for the SSH and Slurm executors? Known on 2026-11-23 for the candidate cluster: SSH with public key or keyboard-interactive login, Open OnDemand, Slurm, and GPUs below compute capability 7.0. Released GPU4PySCF wheels are built for compute capability 7.0 and later (its `pypi_wheel.yml`), so that cluster would run CPU jobs only. Checked on 2026-11-23:
<br>- Login is keyboard-interactive and assigns a generated username (for example `clg_…`).
<br>- Each SSH login starts a Slurm job for a login container, so a held connection holds that job.
<br>- `sacct` accounting works.
<br>Still unknown: whether automated test jobs are allowed. |
| Where do validation runs too large for the RTX 3070 run, if no university cluster is available? |
| Could a university Open OnDemand site later host the workbench? |
| Does the usability study need research ethics board approval at the testers' university? |
| Who will act as the chemist collaborator? |
| How do research groups share calculation results today, and would they use sync between installations or a hosted sync service? Ask in the usability-study interviews. |
| Is a paid hosted sync service part of the project's future, and what data-residency and institutional rules would it face? Decide after the study. |
| Version 1 excludes the d-block elements of groups 3 to 12, so it rejects zinc, cadmium and mercury (`core/elements.py`). Their common compounds are closed-shell d¹⁰ species, and IUPAC's definition of a transition element (an atom with an incomplete d sub-shell, or that can give cations with one) does not cover them. Should version 1 accept Zn, Cd and Hg, and with which methods and basis sets (def2 basis sets use effective core potentials for Cd and Hg)? |
| Geometry optimiser: geomeTRIC (often preferred for robustness, but its licence adds a non-OSI "Non-AI" clause) or pyberny (MPL-2.0)? Ask the chemist collaborator which converges more reliably. |
