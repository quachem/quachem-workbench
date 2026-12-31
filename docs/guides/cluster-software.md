# How Quachem runs on your cluster

Quachem Workbench runs jobs on a Slurm cluster with the cluster's own Python and PySCF. Nothing is installed for other users, and no container image is needed.

1. Quachem connects to the cluster over SSH as you, with your normal login.
2. It uses the cluster's own Python and PySCF modules. Everything it adds goes into one folder in your home directory, `~/quachem`, and nothing is installed for other users.
3. For each job it writes an ordinary Slurm script, submits it with `sbatch`, and reads the results back when the job ends. You can open the script from the job page.
4. Every result records the cluster's modules and package versions.

## Set up a cluster from its address

On the Targets page, press **Add a target** and choose **Slurm cluster: find the settings for me**, then enter a name, the cluster's address and your user name. After you sign in, the workbench looks at the login node with commands that only read, and proposes the settings with a reason for each. Change what you like, then choose **Save this cluster**. If you have several accounts, the workbench asks which one to charge.

**Show the test job** shows the script of a short job (1 CPU, 2 minutes). The workbench submits it only when you choose **Submit the test job**. It shows whether a job runs with these settings, which Python and PySCF the compute node has, whether the node reaches the internet, and its GPU. If Slurm refuses the job, you see Slurm's message and the next settings to try.

When something is missing, the workbench writes a text that you can send to the cluster's support.

On the command line:

```sh
qcw targets discover start hpc --host hpc.example.org --user you --wait 300
qcw targets discover test hpc --show
qcw targets discover test hpc
qcw targets discover accept hpc
```

`accept`, `test` and `show` take options such as `--account` and `--partition` for the settings you change. A setup is kept until you save or cancel it, or the workbench service stops.

## Set up a cluster target yourself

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
python3 -m venv --clear ~/quachem/env
source ~/quachem/env/bin/activate
pip install --no-index pyscf geometric pyscf-dispersion pydantic basis-set-exchange dftd4
```

A target whose jobs ask for GPUs also gets `pip install --no-index gpu4pyscf cupy`. Without a wheel collection, pip installs from PyPI, and the packages with compiled code must come as wheels, so nothing is compiled on the cluster.

The command line does the same: `qcw targets setup-env hpc --show` prints the commands, `qcw targets setup-env hpc` asks and then runs them, and `qcw targets check-env hpc` checks again. To use your own environment, run `qcw targets set hpc --module python/3.12.4 --module scipy-stack --environment /project/you/envs/pyscf`, then `qcw targets check-env hpc`.

When the check passes, the target reads, for example, "Ready: cluster software, PySCF 2.14.0, GPU4PySCF 1.8.0."

## Use the cluster's Quachem module

Some clusters may have a module named `quachem-engine`, which their operators installed for every user. It holds PySCF 2.15 and the other packages the engine needs, so you install nothing yourself. The workbench looks for it when you connect and proposes it first when you set up a cluster from its address. On an existing target, choose **Use the cluster's Quachem module**, or run:

`qcw targets set hpc --setup module`

This takes the newest version the last check found; `--engine-module quachem-engine/0.11.0` names another one. The target then reads, for example, "Ready: quachem-engine/0.11.0, Python 3.12.16, PySCF 2.15.1." The workbench still copies its job runner to `~/quachem/runner`.

If your cluster has no such module, you can send its support the [instructions for operators](../../cluster-module/README.md).

## Set up with uv instead

Many clusters provide PySCF 2.14, which cannot run r2SCAN-3c, ωB97X-3c or UV-Vis (see below). If the login node can reach github.com and pypi.org, you can choose the uv setup instead: `qcw targets setup-env hpc --with uv --show` saves the choice and prints the commands. The setup downloads uv, checks it against a pinned SHA-256, and uv then installs its own Python 3.12 and the engine image's exact package versions, each checked against the hash in the image's lock files. Everything goes into `~/quachem`, and no module is loaded. The commands look like this, shortened:

```sh
mkdir -p ~/quachem/bin
curl -fsSL -o ~/quachem/bin/uv-x86_64-unknown-linux-gnu.tar.gz https://github.com/astral-sh/uv/releases/download/0.13.15/uv-x86_64-unknown-linux-gnu.tar.gz
echo '0bfe1e13…  /home/you/quachem/bin/uv-x86_64-unknown-linux-gnu.tar.gz' | sha256sum -c -
tar -xzf ~/quachem/bin/uv-x86_64-unknown-linux-gnu.tar.gz -C ~/quachem/bin --strip-components=1
export UV_PYTHON_INSTALL_DIR=~/quachem/python UV_CACHE_DIR=~/quachem/cache UV_NO_CONFIG=1
~/quachem/bin/uv venv --managed-python --python 3.12 --clear ~/quachem/env
~/quachem/bin/uv pip install --python ~/quachem/env --require-hashes --no-deps -r ~/quachem/runner/<version>/locks/build.lock
~/quachem/bin/uv pip install --python ~/quachem/env --require-hashes --no-deps --no-build-isolation -r ~/quachem/runner/<version>/locks/requirements.lock
```

The setup uses about 900 MB and installs the CPU packages only, so it is refused for a target whose jobs ask for GPUs. It is also refused, with the reason, when the login node has no curl or wget or cannot reach either host. The target then reads "Ready: uv environment, Python 3.12.16, PySCF 2.15.1." To go back, run `qcw targets setup-env hpc --with cluster`. Results carry the note "Results from PySCF 2.15.1 installed with uv on the cluster are unvalidated. Please check your work."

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

- **What it installs.** Nothing system-wide. It writes only to the researcher's home directory: `~/quachem/env` (a venv made from your Python and PySCF modules, or one the researcher names; with the uv setup, a venv made by uv from its own Python in `~/quachem/python` and hash-checked packages from PyPI), and `~/quachem/runner/<version>/`, the workbench's job runner as plain Python files with a `SHA256SUMS` file. Job folders go under the folder the researcher chooses, for example `/home/you/scratch/qcw/jobs/<job id>`, and the workbench never deletes them.
- **One copy for everyone, if you want it.** You can install the engine's packages once as a module, and researchers then need no environment of their own. [cluster-module](../../cluster-module/README.md) has the package list, a module file and an optional script.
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
- The workbench installs nothing system-wide, and there are no Spack or EasyBuild recipes.
- The `quachem-engine` module has no OpenMM, ASE or spglib, so QM/MM jobs and crystals need the engine image or an environment of your own. Its GPU packages are untested.
- A conda environment needs the module that provides `conda` in the target's modules.
- The design is in `docs/superpowers/specs/2026-12-11-cluster-software-design.md`, and the decisions are in `docs/decisions.md`, "Cluster software on Slurm".
