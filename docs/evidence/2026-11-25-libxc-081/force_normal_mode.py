"""pytest plugin: run the engine tests in normal GPU launch mode on a GPU without concurrent
managed access, to test whether a Libxc build needs synchronous launches.

tests/engine/conftest.py sets CUDA_LAUNCH_BLOCKING=1 when the GPU reports
concurrentManagedAccess = 0, and the runner's launch_mode() chooses "synchronous" for such a
GPU. This plugin runs after the conftest has loaded and before any test module imports CuPy:
it removes CUDA_LAUNCH_BLOCKING and makes the runner choose "normal". Load it with
  -p force_normal_mode   (with this folder on PYTHONPATH)
It is evidence tooling for docs/evidence/2026-11-25-libxc-081 and is not part of the engine.
"""
import os
import sys


def pytest_sessionstart(session):
    assert "cupy" not in sys.modules, "CuPy was imported before the launch mode was forced"
    os.environ.pop("CUDA_LAUNCH_BLOCKING", None)
    import qchem_workbench.runner.device as device

    device.launch_mode = lambda gpu: "normal"


def pytest_runtest_setup(item):
    assert "CUDA_LAUNCH_BLOCKING" not in os.environ, "CUDA_LAUNCH_BLOCKING is set"


def pytest_report_header(config):
    return "force_normal_mode: CUDA_LAUNCH_BLOCKING unset, runner launch mode forced to normal"
