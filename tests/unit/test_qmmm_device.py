"""The device and memory rules of QM/MM jobs: the preset rules apply to the quantum region's
calculation (runner/device.py). tests/engine/test_engine_qmmm_qm.py checks the memory rule."""

from qchem_workbench.core.qmmm import QmmmRequest, resolve_qmmm
from qchem_workbench.runner.device import choose_job_devices, cpu_fallback_warning


def test_qmmm_gpu_job_falls_back_to_cpu_with_reason_when_gpu_unusable():
    calc = resolve_qmmm(QmmmRequest()).calculation
    devices = choose_job_devices("auto", calc, None, probe_reason="no NVIDIA GPU was found",
                                 patches=())
    assert devices.ground.device == "cpu"
    assert "no NVIDIA GPU was found" in devices.ground.reason
    assert cpu_fallback_warning("auto", devices, gpu_assigned=True) is not None

