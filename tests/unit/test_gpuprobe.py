import json
import sys

import pytest

from qchem_workbench.core.gpu import no_gpu_reason

NO_GPU4PYSCF = "this engine image has no GPU support; GPU jobs need the gpu image"


@pytest.mark.parametrize(("machine", "reason"), [
    ("x86_64", NO_GPU4PYSCF),
    ("aarch64", NO_GPU4PYSCF + ", which is not published for arm64 yet"),
])
def test_the_probe_reports_no_gpu_and_names_the_gpu_image_when_gpu4pyscf_is_missing(
        monkeypatch, capsys, machine, reason):
    from qchem_workbench.runner import gpuprobe

    monkeypatch.setitem(sys.modules, "gpu4pyscf", None)
    monkeypatch.setattr(gpuprobe.platform, "machine", lambda: machine)
    gpuprobe.main()
    assert json.loads(capsys.readouterr().out) == {"available": False, "reason": reason}


def test_the_reason_for_an_image_without_gpu4pyscf_is_passed_through_unchanged():
    assert no_gpu_reason(None, NO_GPU4PYSCF) == NO_GPU4PYSCF


def test_a_probe_failure_is_reported_as_no_nvidia_gpu_with_the_probe_reason():
    assert no_gpu_reason(None, "no CUDA devices") == (
        "no NVIDIA GPU was found (probe: no CUDA devices)")
