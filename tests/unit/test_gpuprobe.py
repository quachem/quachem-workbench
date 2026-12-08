import json
import sys

from qchem_workbench.core.gpu import no_gpu_reason

NO_GPU4PYSCF = "this engine image has no GPU support for aarch64; the GH200 image has"


def test_the_probe_reports_no_gpu_with_the_reason_when_gpu4pyscf_is_missing(monkeypatch, capsys):
    from qchem_workbench.runner import gpuprobe

    monkeypatch.setitem(sys.modules, "gpu4pyscf", None)
    monkeypatch.setattr(gpuprobe.platform, "machine", lambda: "aarch64")
    gpuprobe.main()
    assert json.loads(capsys.readouterr().out) == {"available": False, "reason": NO_GPU4PYSCF}


def test_the_reason_for_an_image_without_gpu4pyscf_is_passed_through_unchanged():
    assert no_gpu_reason(None, NO_GPU4PYSCF) == NO_GPU4PYSCF


def test_a_probe_failure_is_reported_as_no_nvidia_gpu_with_the_probe_reason():
    assert no_gpu_reason(None, "no CUDA devices") == (
        "no NVIDIA GPU was found (probe: no CUDA devices)")
