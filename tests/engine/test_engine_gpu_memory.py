"""A GPU job stays inside its share of the GPU's memory and computes the same result
(runner/gpu_memory.py; docs/decisions.md, "GPU memory per job").

Each job runs in its own runner process, as the service runs it, while the test reads the GPU's
used memory from nvidia-smi every 0.1 s. Used memory includes what the desktop and other
programs held before the job started, so the job's peak is the largest reading less the first.
Evidence and timings: docs/evidence/2026-12-09-gpu-memory-cap/.
"""

import json
import os
import shutil
import subprocess
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.gpu_memory import GPU_MEMORY_VAR
from qchem_workbench.core.ids import new_id
from qchem_workbench.core.molecule import Molecule

from .test_engine_excited_gpu import PYRIDINE

pytestmark = pytest.mark.gpu
GIB = 2**30
MIB = 2**20

# Ethanol at a staggered geometry (B3LYP/6-31G* quality), close enough to a minimum for a
# frequency job. With the default share its CuPy pool reaches 287 MiB on an RTX 3070, so a 1 GB
# share, whose pool limit is 256 MiB, is smaller than what the job takes when it can.
ETHANOL = Molecule.from_xyz(
    "C -0.0007 -0.5530 0.0000\nC 1.2005 0.3816 0.0000\nO -1.1752 0.2475 0.0000\n"
    "H -0.0353 -1.1990 0.8828\nH -0.0353 -1.1990 -0.8828\nH 2.1288 -0.1918 0.0000\n"
    "H 1.1764 1.0250 0.8834\nH 1.1764 1.0250 -0.8834\nH -1.9461 -0.3247 0.0000",
    name="ethanol")


def _used_mib() -> int:
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used",
                          "--format=csv,noheader,nounits"], capture_output=True, text=True,
                         check=True).stdout
    return int(out.split()[0])


def _run(tmp_path: Path, molecule: Molecule, share: str | None, **request) -> tuple[dict, int]:
    """Run one job in a runner process with QCW_GPU_MEMORY set to `share` (None: unset), and
    return its result and the GPU memory it added at its peak, in MiB."""
    bundle = JobBundle(
        job_id=new_id(), created_at=datetime.now(UTC), molecule=molecule,
        calculation=resolve(CalculationRequest(device="gpu", **request)),
        image=EngineImage(reference=os.environ["QCW_IMAGE_REFERENCE"],
                          digest=os.environ["QCW_IMAGE_DIGEST"]))
    directory = tmp_path / bundle.job_id
    bundle.write(directory)
    env = {k: v for k, v in os.environ.items() if k != GPU_MEMORY_VAR}
    if share is not None:
        env[GPU_MEMORY_VAR] = share
    before = _used_mib()
    peak, done = [before], threading.Event()

    def sample():
        while not done.wait(0.1):
            peak[0] = max(peak[0], _used_mib())

    sampler = threading.Thread(target=sample)
    sampler.start()
    try:
        subprocess.run([sys.executable, "-m", "qchem_workbench.runner", str(directory)],
                       env=env, check=False, timeout=900)
    finally:
        done.set()
        sampler.join()
    result = json.loads((directory / OUTPUT_DIR / RESULT_FILE).read_text(encoding="utf-8"))
    return result, peak[0] - before


@pytest.fixture(scope="module")
def ethanol_frequencies(tmp_path_factory):
    if shutil.which("nvidia-smi") is None:
        pytest.skip("nvidia-smi is not in the container")
    tmp = tmp_path_factory.mktemp("gpu-memory")
    return {share: _run(tmp, ETHANOL, share, task=Task.FREQ)
            for share in (None, "3:1:none", "1:1:none")}


@pytest.mark.parametrize("share", ["3:1:none", "1:1:none"])
def test_a_gpu_job_given_a_share_stays_inside_it(ethanol_frequencies, share):
    result, peak_mib = ethanol_frequencies[share]
    use = result["provenance"]["gpu_memory"]
    assert result["status"] == "completed"
    assert use["source"] == "target"
    assert use["largest_pool_bytes"] <= use["pool_limit_bytes"]
    assert peak_mib * MIB <= use["budget_bytes"]


def test_a_gpu_job_given_3_gb_gives_the_same_energy_and_frequencies_as_the_default_share(
    ethanol_frequencies,
):
    default, _ = ethanol_frequencies[None]
    capped, _ = ethanol_frequencies["3:1:none"]
    assert default["provenance"]["gpu_memory"]["source"] == "automatic"
    assert abs(capped["energy_hartree"] - default["energy_hartree"]) < 1e-9
    for a, b in zip(capped["vibrations"]["frequencies_cm1"],
                    default["vibrations"]["frequencies_cm1"], strict=True):
        assert abs(a - b) < 1e-3


def test_a_gpu_job_whose_share_is_below_its_usual_use_plans_smaller_batches_and_agrees(
    ethanol_frequencies,
):
    default, _ = ethanol_frequencies[None]
    small, _ = ethanol_frequencies["1:1:none"]
    # The default run's pool grew past the small share's pool limit, so the small share bound.
    assert (default["provenance"]["gpu_memory"]["largest_pool_bytes"]
            > small["provenance"]["gpu_memory"]["pool_limit_bytes"])
    assert abs(small["energy_hartree"] - default["energy_hartree"]) < 1e-9
    for a, b in zip(small["vibrations"]["frequencies_cm1"],
                    default["vibrations"]["frequencies_cm1"], strict=True):
        assert abs(a - b) < 1e-3


def test_a_gpu_job_that_needs_more_than_its_share_fails_with_gpu_out_of_memory_inside_it(
    tmp_path,
):
    # The UV-Vis step's Davidson solver for pyridine (CAM-B3LYP/def2-TZVP, 10 states) holds
    # more than 1 GB at once; its subspace arrays are sized by the states, not by free memory.
    if shutil.which("nvidia-smi") is None:
        pytest.skip("nvidia-smi is not in the container")
    result, peak_mib = _run(tmp_path, PYRIDINE, "1.25:1:none", task=Task.SINGLE_POINT,
                            method="hf", basis="def2-svp", uv_vis={})
    use = result["provenance"]["gpu_memory"]
    assert result["failure"]["reason"] == "gpu_out_of_memory"
    assert peak_mib * MIB <= use["budget_bytes"] == int(1.25 * GIB)
