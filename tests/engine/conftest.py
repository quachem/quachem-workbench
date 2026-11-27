import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

pytest.importorskip("pyscf")

from qchem_workbench.core.bundle import EngineImage, JobBundle  # noqa: E402
from qchem_workbench.core.calculation import CalculationRequest, resolve  # noqa: E402
from qchem_workbench.core.ids import new_id  # noqa: E402
from qchem_workbench.runner.device import gpu_is_usable, launch_mode, probe_gpu  # noqa: E402
from qchem_workbench.runner.patches import installed_patches  # noqa: E402

# Select the GPU launch mode once, before any test imports CuPy (spec section 9), by the same
# rule as the runner: the image's patch record decides it on a GPU without concurrent managed
# access.
GPU = probe_gpu()
if GPU is not None and launch_mode(GPU, installed_patches()) == "synchronous":
    os.environ["CUDA_LAUNCH_BLOCKING"] = "1"


def pytest_collection_modifyitems(config, items):
    usable = gpu_is_usable(GPU)
    skip = pytest.mark.skip(reason="no usable NVIDIA GPU in the container")
    for item in items:
        item.add_marker(pytest.mark.engine)
        if "gpu" in item.keywords and not usable:
            item.add_marker(skip)


def write_bundle(parent: Path, molecule, **request) -> Path:
    """Write a job bundle for ``molecule`` in a new folder under ``parent``."""
    bundle = JobBundle(
        job_id=new_id(), created_at=datetime.now(UTC), molecule=molecule,
        calculation=resolve(CalculationRequest(**request)),
        image=EngineImage(reference=os.environ["QCW_IMAGE_REFERENCE"],
                          digest=os.environ["QCW_IMAGE_DIGEST"]),
    )
    directory = parent / bundle.job_id
    bundle.write(directory)
    return directory


@pytest.fixture
def make_bundle(tmp_path):
    def _make(molecule, **request) -> Path:
        return write_bundle(tmp_path, molecule, **request)

    return _make
