import os
import subprocess
from datetime import UTC, datetime

import pytest

from qchem_workbench import __version__
from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.ids import new_id
from qchem_workbench.core.result import read_result
from qchem_workbench.executors.base import ExecutionState
from qchem_workbench.executors.local import LocalDockerExecutor

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(os.environ.get("QCW_DOCKER_TESTS") != "1",
                       reason="set QCW_DOCKER_TESTS=1 to run Docker tests"),
]


def test_engine_container_completes_a_job_with_no_network(tmp_path, water):
    ex = LocalDockerExecutor(f"qcw-engine:{__version__}")
    image = ex.image_reference()
    bundle = JobBundle(job_id=new_id(), created_at=datetime.now(UTC), molecule=water,
                       calculation=resolve(CalculationRequest(task=Task.SINGLE_POINT)),
                       image=image)
    bundle.write(tmp_path / "job")
    assert ex.run_to_completion(tmp_path / "job") == ExecutionState.COMPLETED
    result = read_result(tmp_path / "job" / OUTPUT_DIR / RESULT_FILE)
    assert result.status == "completed"
    image_id = subprocess.run(
        ["docker", "image", "inspect", "--format", "{{.Id}}", image.reference],
        capture_output=True, text=True, check=True).stdout.strip()
    assert result.provenance.image.digest == image_id
