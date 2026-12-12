"""Check the host's own Python environment before a job runs in it (runtime "cluster").

The job script runs `python -m qchem_workbench.runner.envcheck <message file>` after it loads
the modules and activates the environment. It exits 0 when Python and every package the runner
needs are present at or above the version floor, MISSING_EXIT when a package is not installed
and TOO_OLD_EXIT when Python or a package is older than its floor, and writes one plain
sentence that names each problem to the message file and to standard error. The executors map
the exit codes to their own failure reasons (executors/slurm.py).

The module uses only the standard library and the syntax of Python 3.6, so it reports an old
Python or a missing pydantic instead of failing on import. The floors are the oldest versions
found on real clusters (docs/decisions.md, "Cluster software on Slurm").
"""

import sys

MISSING_EXIT = 94
TOO_OLD_EXIT = 95
PYTHON_FLOOR = (3, 12)
# Distribution name -> the oldest version the runner supports.
FLOORS = {
    "pyscf": "2.14.0",
    "numpy": "1.24",
    "scipy": "1.10",
    "pydantic": "2.14",
    "geometric": "1.1",
    "basis-set-exchange": "0.8.13",
    "pyscf-dispersion": "1.3.0",
}
# Needed only by a job that the cluster gives a GPU (QCW_GPU_ASSIGNED=1). GPU4PySCF is
# installed as gpu4pyscf from a cluster's wheel collection and as gpu4pyscf-cuda12x from PyPI,
# and CuPy as cupy or cupy-cuda12x.
GPU_FLOORS = {
    ("gpu4pyscf", "gpu4pyscf-cuda12x"): "1.8.0",
    ("cupy", "cupy-cuda12x"): "13.0",
}


def version_tuple(text):
    """The leading numeric parts of a version, for example "2.14.0.post1" -> (2, 14, 0)."""
    parts = []
    for piece in str(text).split("."):
        digits = ""
        for char in piece:
            if not char.isdigit():
                break
            digits += char
        if not digits:
            break
        parts.append(int(digits))
        if len(digits) != len(piece):
            break
    return tuple(parts)


def installed_version(name):
    try:
        from importlib.metadata import PackageNotFoundError, version
    except ImportError:  # Python before 3.8
        return None
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def problems(python=None, lookup=installed_version, gpu=False):
    """(exit code, message) for the environment, or (0, "") when it can run the runner."""
    python = tuple(python if python is not None else sys.version_info[:3])
    if python[:2] < PYTHON_FLOOR:
        return TOO_OLD_EXIT, ("The cluster's Python {} is older than {}, which the runner "
                              "needs. Load a newer python module.".format(
                                  ".".join(str(p) for p in python),
                                  ".".join(str(p) for p in PYTHON_FLOOR)))
    floors = [((name,), floor) for name, floor in FLOORS.items()]
    if gpu:
        floors += list(GPU_FLOORS.items())
    missing, old = [], []
    for names, floor in floors:
        found = next(((n, v) for n, v in ((n, lookup(n)) for n in names) if v), None)
        if found is None:
            missing.append(names[0])
        elif version_tuple(found[1]) < version_tuple(floor):
            old.append(f"{found[0]} {found[1]} (needs {floor} or later)")
    if missing:
        return MISSING_EXIT, ("The cluster's environment lacks {}, which the runner needs. "
                              "Install {} into the environment, or run the target's setup "
                              "again.".format(", ".join(missing),
                                              "it" if len(missing) == 1 else "them"))
    if old:
        return TOO_OLD_EXIT, ("The cluster's environment has {}. Update {} in the "
                              "environment.".format(", ".join(old),
                                                    "it" if len(old) == 1 else "them"))
    return 0, ""


def main(argv):
    import os

    code, message = problems(gpu=os.environ.get("QCW_GPU_ASSIGNED") == "1")
    if code:
        sys.stderr.write(message + "\n")
        if len(argv) > 1:
            with open(argv[1], "w") as fh:
                fh.write(message + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
