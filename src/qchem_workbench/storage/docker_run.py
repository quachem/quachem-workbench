"""The `docker run` line that runs a script again in the engine image that ran its job. The header
of a saved script (saved_script/) and the README.txt of a script job's download for a paper
(storage/paper.py) both give it."""

import re
from collections.abc import Mapping


def applies_engine_fixes(workbench_version: str) -> bool:
    """Whether the job's image has runner/scriptboot.py, which gives a script the PySCF fix that
    the runner applies when a job starts: images from 0.8.0 on. Older images were built with it."""
    version = re.match(r"(\d+)\.(\d+)", workbench_version)
    return version is not None and (int(version[1]), int(version[2])) >= (0, 8)


def docker_run_line(digest: str, script: str, *, gpu: bool, workbench_version: str,
                    env: Mapping[str, str] | None = None) -> str:
    """The command, run from the folder that holds the files. `script` is the script's path in
    that folder, and `env` holds more environment variables.

    The image's own user (10001) cannot write into the researcher's folder on Linux, so the
    container runs as the researcher. That user has no home folder in the image, so HOME is /tmp,
    where CuPy keeps its kernel cache."""
    boot = "-m qchem_workbench.runner.scriptboot " if applies_engine_fixes(
        workbench_version) else ""
    variables = "".join(f" -e {k}={v}" for k, v in {"HOME": "/tmp", **(env or {})}.items())
    return (f"docker run --rm --network none{' --gpus all' if gpu else ''} "
            f'--user "$(id -u):$(id -g)"{variables} -v "$PWD:/work" -w /work '
            f"--entrypoint python {digest} {boot}{script}")
