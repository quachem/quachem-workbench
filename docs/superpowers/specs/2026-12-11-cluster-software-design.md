# Running on a cluster's own software

Status: draft for the developer's review, 2026-12-11.

## Goal

A researcher can run workbench jobs on a university cluster in the same way they run their own PySCF scripts. Jobs use the Python and PySCF that the cluster provides, as ordinary Slurm jobs, and nobody has to install a container image. This becomes the default for cluster targets. The engine image stays available on workstations and on clusters that allow containers, and it becomes optional.

The reason for the change: cluster administrators do not accept a multi-gigabyte image of software they did not install, and at least one university's IT department refused to let anyone try the workbench for that reason.

## How it works, in the words the app uses

Both the target page and the docs page "How Quachem runs on your cluster" show these steps:

1. Quachem connects to the cluster over SSH as you, with your normal login.
2. It uses the cluster's own Python and PySCF modules. Everything it adds goes into one folder in your home directory, `~/quachem`, and nothing is installed for other users.
3. For each job it writes an ordinary Slurm script, submits it with `sbatch`, and reads the results back when the job ends. You can open the script from the job page.
4. Every result records the cluster's modules and package versions.

The docs page also has a section for cluster administrators. It shows a sample job script, lists what goes in `~/quachem`, and explains how the service polls the queue.

## Setting up a target

### The prompt

When a Slurm target is added, the workbench connects and checks the cluster: whether `module` (Lmod or Environment Modules) is present, which `python` modules there are, whether a site wheel collection is configured (`avail_wheels`, `pip config`), and whether the target already has an environment. From that check it proposes the setup commands and shows the developer's wording:

> **Quachem would like to launch these modules in your home folder on the cluster. Do you want that? You can also run them manually.**

- **Yes:** the workbench runs the commands over the SSH connection and shows their output as they run.
- **Show the commands (a dropdown):** shows the exact commands, with instructions for opening a terminal on the cluster (`ssh you@cluster`), pasting the commands and then clicking **Check again**.
- **Use an existing environment:** the researcher can instead enter the modules to load and the path of a venv or conda environment they already have.

### Commands proposed on a cluster with a site wheel collection

These commands are as checked on a university cluster on 2026-12-11:

```sh
module load python/3.12 scipy-stack
python -m venv ~/quachem/env
source ~/quachem/env/bin/activate
pip install --no-index pyscf geometric pyscf-dispersion dftd4 pydantic basis-set-exchange
pip install --no-index gpu4pyscf cupy      # only when the cluster has GPUs GPU4PySCF supports
```

On a cluster with no wheel collection, the proposed commands use `pip install` from PyPI and say so. When a package would have to build from source, the check reports it before anything runs.

### Checking the environment

`Check again`, and every target check after it, loads the modules, activates the environment and runs a short Python probe. The probe reports the Python version and the versions of pyscf, gpu4pyscf, cupy, geometric, pyscf-dispersion, pydantic and basis-set-exchange. The target status then reads, for example, "Ready: cluster software, PySCF 2.14.0, GPU4PySCF 1.8.0".

## Running a job

- **The runner:** the workbench copies its job runner to `~/quachem/runner/<workbench version>/` once per version, then reuses it. The runner is the `runner` and `core` Python files and their two data files, with no compiled code.
- **The job script:** an ordinary sbatch script with these steps:

  ```sh
  module load python/3.12 scipy-stack
  source ~/quachem/env/bin/activate
  export PYTHONPATH=~/quachem/runner/<version> OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK
  python -m qchem_workbench.runner "$JOB"
  ```

  The script keeps the exit-code and state lines it has today. It has no container line.
- **Viewing the script:** the job page has "View job script".
- **Errors:** missing modules or packages get their own error codes and plain messages, for example "The cluster's PySCF could not be loaded: module python/3.12 not found".

## What runs where

Each method is checked against the versions the probe reports.

- **Patches that run in Python** apply on the cluster's PySCF, so they carry over: the GPU memory cap, the UV-Vis subspace fix (`MAX_SPACE_INC`, which comes with the UV-Vis branch) and the CPU frequency fix (the Krylov linear-dependence patch). Today the Krylov patch is applied to the image at build time, and it changes into a runtime patch that both modes use.
- **r²SCAN-3c on the GPU** needs the patched GPU4PySCF (the gcp patch), so on cluster software it runs on the CPU. The New job form gives the reason. This also fixes `core/methods.py`, which marks r²SCAN-3c GPU-ready whether or not the patch is there.
- **The Libxc host-memory patch** matters only on Windows/WSL2, so it has no effect here.
- **Version floors:** the runner supports the oldest versions the probe finds on real clusters, starting with PySCF 2.14.0 and GPU4PySCF 1.8.0. Any method that needs something newer is marked unavailable on that target, with the reason.

## Results and provenance

- **The environment record:** a result records where it ran. That is either the image, as today, or a new environment record holding the module list, the interpreter path, the Python version and the versions of all installed packages. The spec invariant "every result records the container image digest" becomes "every result records the image digest or the environment record".
- **The unvalidated note:** results carry the note "Results from the cluster's PySCF 2.14.0 are unvalidated. Please check your work." It stays until the validation suite has run on that combination of versions.
- **Places that read the image digest:** the methods paragraph, scale factors, the paper download's rerun line and validation all accept either the image or the environment record. Scale factors are fitted per environment, keyed by the package versions.

## Script jobs

A researcher's own script runs like any cluster job, under their account. The network and read-only limits that the image applies cannot be enforced here, and the docs say so. Approval still applies to agents' scripts, and `qcw_script` ships with the runner.

## Python version

The runner needs Python 3.12 or later, as it does today. The setup picks the newest `python` module from 3.12 up. On the cluster checked on 2026-12-11 the modules range from 3.10 to 3.15, and the default is 3.11. A cluster that offers only 3.11 or older is a documented limit until real users need it.

## Engine image mode

The image mode stays as it is for workstations and for clusters that allow containers. On a Slurm target it becomes an opt-in, labelled "Use the Quachem engine image (needs Apptainer or enroot)".

## Testing

- **Unit:**
  - the cluster-software job script (no container line, modules, venv, `PYTHONPATH`);
  - parsing the probe output;
  - building the setup commands for clusters with and without a wheel collection;
  - the environment record in provenance;
  - the method check against reported versions;
  - the new error codes.
- **Engine:** the runner's test suite also runs in a plain Python environment with PySCF 2.14.0, outside the image, in CI. This shows that the runner works without the image and at the version floor.
- **Slurm cluster CI:** the test cluster gets a venv with PySCF from PyPI, and a water single point runs end to end in cluster-software mode.
- **Manual check:** on the university cluster, set up a target through the prompt, run a water optimisation and frequencies on the CPU, and compare the result with the image result to 1e-6 Eh.

## Out of scope

- Installing anything system-wide.
- Spack or EasyBuild recipes for the cluster's own stack.
- Clusters whose newest Python is 3.11 or older.
