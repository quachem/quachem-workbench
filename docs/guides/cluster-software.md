# How Quachem runs on your cluster

Quachem Workbench runs jobs on a Slurm cluster with the cluster's own Python and PySCF. Nothing is installed for other users, and no container image is needed.

1. Quachem connects to the cluster over SSH as you, with your normal login.
2. It uses the cluster's own Python and PySCF modules. Everything it adds goes into one folder in your home directory, `~/quachem`, and nothing is installed for other users.
3. For each job it writes an ordinary Slurm script, submits it with `sbatch`, and reads the results back when the job ends. You can open the script from the job page.
4. Every result records the cluster's modules and package versions.

## Set up a cluster target

Add the target on the targets page, or with the command line:

`qcw targets add-slurm hpc --host hpc.example.org --user you --root /home/you/scratch/qcw --partition compute`

The cluster's own software is the default (`--runtime cluster`). Connect with `qcw targets connect hpc --wait 300` or the Connect button. The workbench then checks the cluster: its module system, its `python` modules, whether pip uses a site wheel collection, and whether `~/quachem/env` exists.

If the environment does not exist yet, the targets page shows the commands it proposes and asks: "Quachem would like to launch these modules in your home folder on the cluster. Do you want that? You can also run them manually."

- **Yes** runs the commands over your login and shows their output as they run.
- **Show the commands** lists them. To run them yourself, open a terminal with `ssh you@hpc.example.org`, paste them, and then click **Check again**.
- **Use an existing environment** takes the modules to load and the path of a venv or conda environment you already have.

On a cluster with a site wheel collection, the setup loads the newest `python` module from 3.12 up for which the collection has every package it installs. On a university cluster in December 2026 that was Python 3.13, because the site had no dftd4 wheel for 3.14. The commands look like this:

```sh
module load python/3.13.2 scipy-stack
python3 -m venv ~/quachem/env
source ~/quachem/env/bin/activate
pip install --no-index pyscf geometric pyscf-dispersion pydantic basis-set-exchange dftd4
```

A target whose jobs ask for GPUs also gets `pip install --no-index gpu4pyscf cupy`. Without a wheel collection, pip installs from PyPI, and the packages with compiled code must come as wheels, so nothing is compiled on the cluster.

The command line does the same: `qcw targets setup-env hpc --show` prints the commands, `qcw targets setup-env hpc` asks and then runs them, and `qcw targets check-env hpc` checks again. To use your own environment, run `qcw targets set hpc --module python/3.12.4 --module scipy-stack --environment /project/you/envs/pyscf`, then `qcw targets check-env hpc`.

When the check passes, the target reads, for example, "Ready: cluster software, PySCF 2.14.0, GPU4PySCF 1.8.0."

## What runs where

- The runner needs Python 3.12 or later, PySCF 2.14.0 or later and, for GPU jobs, GPU4PySCF 1.8.0 or later. The setup picks the newest `python` module from 3.12 up.
- r2SCAN-3c and ωB97X-3c, the composite 3c methods, need PySCF 2.15 or later. On PySCF 2.14, which a university cluster's wheel collection held in December 2026, choose another method, such as B3LYP-D3(BJ). The workbench refuses such a job when you submit it, with the reason, and the target lists the limit.
- UV-Vis spectra need PySCF 2.15 or later too: on PySCF 2.14 the triplet excitation energies of the UV-Vis step differ by electronvolts, and PCM cannot set a solvent by name.
- On PySCF 2.14, IR intensities are less precise: for B3LYP-D3(BJ)/def2-SVP water the dipole derivatives differ from finite differences by 1.9e-4 au, against 2e-5 au on PySCF 2.15.1. The frequencies agree.
- r2SCAN-3c runs on the GPU only with a patch that the engine image carries, so on the cluster's own GPU4PySCF it runs on the CPU, and the result says why.
- Results from the cluster's PySCF carry the note "Results from the cluster's PySCF 2.14.0 are unvalidated. Please check your work." until the validation suite has run on that version.
- Your own scripts run as ordinary cluster jobs under your account. The engine image's limits (no network, a read-only job folder) do not apply here. Scripts that an agent submits still wait for your approval.

## When something is missing

Each problem stops the job before the calculation and names its cause:

- a module that does not load: "The cluster's PySCF could not be loaded: module python/3.12 could not be loaded."
- an environment that does not exist or cannot be activated;
- runner files that are missing or changed (the workbench copies them again at the next submission);
- a package the runner needs that is not installed, or one below its minimum version.

## For cluster administrators

Quachem Workbench is an open-source quantum-chemistry workbench. A researcher runs it on their own computer, and it reaches your cluster over SSH as that researcher.

- **What it installs.** Nothing system-wide. It writes only to the researcher's home directory: `~/quachem/env` (a venv made from your Python and PySCF modules, or one the researcher names), and `~/quachem/runner/<version>/`, the workbench's job runner as plain Python files with a `SHA256SUMS` file. Job folders go under the folder the researcher chooses, for example `/home/you/scratch/qcw/jobs/<job id>`, and the workbench never deletes them.
- **How jobs run.** Each job is an ordinary sbatch script, with no container. It loads the modules, activates the environment, checks the runner's files against `SHA256SUMS`, and runs `python -m qchem_workbench.runner` on the job folder.
- **How the queue is polled.** One process on the researcher's computer checks all their jobs with one `squeue -u <user>`, then `sacct` for the jobs that left the queue, no more often than every two minutes, and less often while nothing changes. A dropped connection never resubmits a job.

A job script looks like this (shortened):

```sh
#!/bin/bash
#SBATCH --job-name=qcw-0f8fad5b-d9cb-469f-a165-70867728950e
#SBATCH --output=/home/you/scratch/qcw/jobs/0f8fad5b-d9cb-469f-a165-70867728950e/qcw-state/slurm-%j.out
#SBATCH --chdir=/home/you/scratch/qcw/jobs/0f8fad5b-d9cb-469f-a165-70867728950e
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --no-requeue
#SBATCH --cpus-per-task=8
#SBATCH --time=24:00:00
#SBATCH --mem=16G
#SBATCH --partition=compute
JOB=/home/you/scratch/qcw/jobs/0f8fad5b-d9cb-469f-a165-70867728950e
STATE="$JOB/qcw-state"
module load python/3.12.4
module load scipy-stack
. /home/you/quachem/env/bin/activate
(cd /home/you/quachem/runner/0.8.0 && sha256sum -c --quiet --status SHA256SUMS)
export PYTHONPATH=/home/you/quachem/runner/0.8.0
export OMP_NUM_THREADS=8 MKL_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8
export CUPY_CACHE_DIR="$JOB/cupy-cache"
python -m qchem_workbench.runner.envcheck "$STATE/env_error"
python -m qchem_workbench.runner "$JOB"
echo "$?" > "$STATE/exit_code"
```

The full script also records when the job started and ended, and stops with its own exit code (91 to 95) and a one-line reason in `qcw-state/env_error` when a step fails. The researcher can open the exact script from the job page or with `qcw jobs job-script <job id>`.

## Documented limits

- A cluster whose newest Python is 3.11 or older gets no setup commands, and the target says why.
- The workbench installs nothing system-wide and writes no Spack or EasyBuild recipes.
- A conda environment needs the module that provides `conda` in the target's modules.
- The design is in `docs/superpowers/specs/2026-12-11-cluster-software-design.md`, and the decisions are in `docs/decisions.md`, "Cluster software on Slurm".
