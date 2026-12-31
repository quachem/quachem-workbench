# One PySCF for every Quachem user on a cluster

This folder is for the people who run a cluster. It describes a module, `quachem-engine`, that holds Python, PySCF 2.15 and the packages Quachem Workbench runs its jobs with. When the module is installed, Quachem finds it and proposes it to each researcher. They then share one copy, and everyone has the same versions.

Installing it is optional. Without it, Quachem uses the cluster's own Python and PySCF.

## What is here

- [packages.md](packages.md) lists every package with its version.
- `requirements.lock`, `build.lock` and `gpu.lock` pin those packages with the SHA-256 of every file. They are in the release archive, and in `container/engine` in the repository.
- [quachem-engine.tcl](quachem-engine.tcl) is a module file for Lmod and Environment Modules.
- [install.sh](install.sh) installs the packages and the module file.

There are no compiled files from the Quachem project here. Everything is downloaded from pypi.org, except the source of pyscf-properties, which comes from GitHub.

## Install it with your own tools

1. Install the packages in `packages.md` for Python 3.12 or later, in the way your centre installs Python software. Quachem needs PySCF 2.14 or later, and some of its calculations need 2.15.
2. Copy `quachem-engine.tcl` to `quachem-engine/<version>` in a folder of your module path, and set `root` to the folder whose `bin` holds that Python.

Quachem looks for a module named `quachem-engine`, loads it, and runs `python`. Nothing else about the installation matters to it.

## Install it with the script

You need Python 3.12 or 3.13 and a machine that reaches pypi.org and github.com. The script needs no root if you can write to the folder. It takes about 400 MB.

Download `quachem-engine-module-<version>.tar.gz` from the [latest release](https://github.com/quachem/quachem-workbench/releases/latest), unpack it, and look at what the script would do:

    ./install.sh --prefix /apps/quachem --dry-run

Then install:

    ./install.sh --prefix /apps/quachem

- `--python PATH` names the Python to use. If it runs only while another module is loaded, load that module in the module file too, at the line marked for it.
- `--index-url URL` downloads from a mirror of pypi.org.
- `--gpu` adds the GPU packages for x86-64 and CUDA 12. Nobody has tested this on a cluster yet.

pip checks the SHA-256 of every file and installs no package that is not in the lock files. It takes ready-made wheels, except for geometric and pyscf-properties, which are published only as source, so pip runs their build scripts. The last step calculates the energy of a hydrogen molecule.

Add `/apps/quachem/modulefiles` to the module path. Check it as a user:

    module load quachem-engine
    python -c "import pyscf; print(pyscf.__version__)"

## Update or remove it

Each version is installed in its own folder, so running jobs keep theirs. Quachem proposes the newest version it finds. It also works with an older one, and shows what that version cannot run. To remove a version, delete its module file and its folder.
