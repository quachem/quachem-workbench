"""The engine image's PySCF patch (container/engine/patches/, file
pyscf-krylov-per-rhs-lindep-2.15.1.patch; docs/decisions.md, "The engine image patches PySCF's
per-root Krylov fallback").

Evidence: docs/evidence/2026-11-28-pyscf-cphf-patch/.
"""

import hashlib
import json
from importlib.metadata import distribution, version
from pathlib import Path

import numpy as np
import pytest

from qchem_workbench.core.bundle import LOG_FILE, OUTPUT_DIR, RESULT_FILE
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import read_result
from qchem_workbench.runner.run import run_bundle

from .conftest import write_bundle

ENGINE = Path(__file__).parents[2] / "container" / "engine"
PATCH = ENGINE / "patches" / "pyscf-krylov-per-rhs-lindep-2.15.1.patch"
RECORD = Path("/opt/qcw/engine-patches.json")
SITE = Path(distribution("pyscf").locate_file(""))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _pyscf_entry() -> dict:
    entry, = (e for e in json.loads(RECORD.read_text(encoding="utf-8"))["patches"]
              if e["name"] == "pyscf-krylov-per-rhs-lindep")
    return entry


# The record ------------------------------------------------------------------------------------

def test_the_image_records_the_pyscf_patch_with_the_sha256_of_the_repository_file():
    entry = _pyscf_entry()
    assert entry["sha256"] == _sha256(PATCH)
    assert entry["source_commit"] == "643c127ea6f86811de060a7845184bf51235e5be"


def test_the_pyscf_patch_record_names_the_installed_pyscf_wheel_it_patched():
    entry = _pyscf_entry()
    assert entry["replaces_wheel"] == f"pyscf=={version('pyscf')}" == "pyscf==2.15.1"
    assert entry["replaces_library_sha256"] == (
        "ea94c37c7e03b19d07cbfd05da56550f72befb9c11e88bed6773dff3d21adc69")


def test_the_installed_linalg_helper_is_the_patched_file_the_record_names():
    entry = _pyscf_entry()
    assert entry["library"] == "pyscf/lib/linalg_helper.py"
    assert _sha256(SITE / entry["library"]) == entry["library_sha256"] == (
        "04aa4de34688ea41beb5d849b1d0bf112b591d1ede695f2dde7b30186f764b1b")


def test_the_patched_linalg_helper_carries_a_notice_of_the_change():
    # Apache License 2.0, section 4(b): a modified file states that it was changed.
    text = (SITE / "pyscf" / "lib" / "linalg_helper.py").read_text(encoding="utf-8")
    assert "# Modified by the qchem-workbench engine image (2026-11-28): _per_rhs_refine" in text


def test_the_image_keeps_the_pyscf_patch_beside_the_libxc_sources():
    assert _sha256(Path("/opt/qcw/sources/pyscf-krylov-per-rhs-lindep-2.15.1.patch")) == (
        _sha256(PATCH))


# The fallback with a repeated trial vector -----------------------------------------------------
#
# The fixture holds exact small numbers, so every product and every elimination step is exact.
# The shared subspace holds e1 twice, as a stalled root holds a repeated direction, so two rows
# of the projected matrix are equal and LAPACK meets an exact zero pivot. (1 + A) keeps
# span(e1, e2, e3) invariant and b lies in it, so the patched fallback converges after one
# extension (e3) to the exact solution of (1 + A) x = b: x = (-0.2, 0.4, 0.5, 0).

A = np.array([[1.0, 1.0, 0.0, 0.0],
              [1.0, 2.0, 0.0, 0.0],
              [0.0, 0.0, 3.0, 0.0],
              [0.0, 0.0, 0.0, 1.0]])
B = np.array([[0.0, 1.0, 2.0, 0.0]])
E1, E2, E3 = np.eye(4)[:3]
SHARED = [E1, E1.copy(), E2]


def _aop(x):
    return np.atleast_2d(x) @ A.T


def _per_rhs_refine():
    from pyscf.lib.linalg_helper import _per_rhs_refine

    g = (np.array(SHARED) @ B[0])[:, None]
    return _per_rhs_refine(_aop, B, SHARED, [A @ v for v in SHARED], [1.0, 1.0, 1.0],
                           np.zeros((3, 1)), g, 1e-10, 1e-14, 30, np.dot, False, 4000, 0, 1)


def test_the_repeated_trial_vector_fixture_makes_the_unpatched_projected_solve_raise():
    # The matrix the unpatched fallback solves in its first cycle: the shared subspace and its
    # first extension, e3, which is the residual b orthogonalised against the shared vectors.
    xk = np.array(SHARED + [E3])
    h_k = xk @ (xk + xk @ A.T).T
    g_k = xk @ B[0]
    with pytest.raises(np.linalg.LinAlgError, match="Singular matrix"):
        np.linalg.solve(h_k, g_k)


def test_the_per_root_fallback_solves_a_subspace_with_a_repeated_trial_vector():
    x = _per_rhs_refine()
    assert x.shape == (1, 4)
    assert x[0].tolist() == pytest.approx([-0.2, 0.4, 0.5, 0.0], abs=1e-12)


# End to end: ethylene ωB97X-3c on the CPU ------------------------------------------------------
#
# The geometry is the ethylene of the 2026-11-27 workstation validation run (tier A0, SMILES
# C=C), which is not a stationary point for ωB97X-3c. Before the patch, this CPU job failed with
# "LinAlgError: Singular matrix" in 6 of 8 attempts; with the fix it completed in 4 of 4.

ETHYLENE = Molecule.from_xyz(
    "C -0.5895534262421045 -0.16919548087731898 0.2643512490133906\n"
    "C 0.589553537814782 0.1691953297543375 -0.2643510750574999\n"
    "H -1.032960453690888 0.4154736289533957 1.0642543512244398\n"
    "H -1.1345752017909532 -1.0375325542241003 -0.09234847465805111\n"
    "H 1.1345752371594802 1.0375325162421756 0.09234850585560488\n"
    "H 1.0329603067497009 -0.4154734398484793 -1.0642545563778787",
    name="ethylene wb97x-3c cpu",
)
# The CPU frequencies of the four runs of the diagnosis with the fix applied, which agreed with
# each other to 3.6e-6 cm-1 (diag/runs/eth-fixed-1 to -4).
CPU_FREQUENCIES_CM1 = [857.4050, 990.8422, 1000.8160, 1075.5479, 1267.6682, 1384.4074,
                       1487.5347, 1699.8266, 3176.8482, 3194.1599, 3275.6053, 3297.5476]
# The GPU frequencies of the run's GPU job (job 3a786d35, GPU4PySCF on the RTX 3070).
GPU_FREQUENCIES_CM1 = [857.3758, 990.8396, 1000.8103, 1075.5198, 1267.6649, 1384.4128,
                       1487.4676, 1699.8273, 3175.7744, 3194.1518, 3275.5898, 3297.3988]
A0_FREQUENCY_TOLERANCE_CM1 = 0.5  # validation/tier_a0.py, TOLERANCES["frequency_cm1"]


@pytest.fixture(scope="module")
def ethylene_cpu_job(tmp_path_factory):
    directory = write_bundle(tmp_path_factory.mktemp("ethylene"), ETHYLENE, task="freq",
                             method="wb97x-3c", device="cpu")
    code = run_bundle(directory)
    return code, directory


def test_ethylene_wb97x3c_cpu_frequency_job_completes_through_the_per_root_fallback(
    ethylene_cpu_job,
):
    code, directory = ethylene_cpu_job
    result = read_result(directory / OUTPUT_DIR / RESULT_FILE)
    assert (code, result.status, result.failure) == (0, "completed", None)
    log = (directory / OUTPUT_DIR / LOG_FILE).read_text(encoding="utf-8")
    assert "Falling back to per-root solve" in log


def test_ethylene_wb97x3c_cpu_frequencies_match_the_patched_diagnostic_runs(ethylene_cpu_job):
    _, directory = ethylene_cpu_job
    vib = read_result(directory / OUTPUT_DIR / RESULT_FILE).vibrations
    assert list(vib.frequencies_cm1) == pytest.approx(CPU_FREQUENCIES_CM1, abs=0.01)


def test_ethylene_wb97x3c_cpu_frequencies_other_than_the_3176_cm1_mode_match_the_gpu_within_a0(
    ethylene_cpu_job,
):
    _, directory = ethylene_cpu_job
    cpu = read_result(directory / OUTPUT_DIR / RESULT_FILE).vibrations.frequencies_cm1
    others = [i for i in range(12) if i != 8]
    assert [cpu[i] for i in others] == pytest.approx(
        [GPU_FREQUENCIES_CM1[i] for i in others], abs=A0_FREQUENCY_TOLERANCE_CM1)


@pytest.mark.xfail(strict=True, reason=(
    "Validation finding for review: the C-H stretch near 3176 cm-1 differs between the CPU "
    "(3176.85) and the GPU (3175.77) by 1.07 cm-1, with and without the PySCF patch "
    "(docs/evidence/2026-11-28-pyscf-cphf-patch/README.md). Remove this mark when the "
    "difference is resolved."))
def test_ethylene_wb97x3c_cpu_frequencies_match_the_gpu_within_the_a0_tolerance(
    ethylene_cpu_job,
):
    _, directory = ethylene_cpu_job
    cpu = read_result(directory / OUTPUT_DIR / RESULT_FILE).vibrations.frequencies_cm1
    assert list(cpu) == pytest.approx(GPU_FREQUENCIES_CM1, abs=A0_FREQUENCY_TOLERANCE_CM1)
