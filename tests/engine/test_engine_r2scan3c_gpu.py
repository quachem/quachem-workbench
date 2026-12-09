"""r2SCAN-3c on the GPU, with the engine image's GPU4PySCF patch (container/engine/patches/,
file gpu4pyscf-3c-gcp-1.9.2.patch; docs/decisions.md, "The engine image backports GPU4PySCF's
r2SCAN-3c support").

Evidence: docs/evidence/2026-12-08-r2scan3c-gpu/. The project's CPU against GPU tolerances are
1e-6 hartree, 1e-5 hartree/bohr and 0.5 cm-1 (docs/decisions.md, validation tolerances).
"""

import hashlib
import json
from importlib.metadata import PackageNotFoundError, distribution, version
from pathlib import Path

import numpy as np
import pytest

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.runner.engine import build_scf, run_scf, to_numpy
from qchem_workbench.runner.frequencies import harmonic_analysis_with_ir

ENGINE = Path(__file__).parents[2] / "container" / "engine"
PATCH = ENGINE / "patches" / "gpu4pyscf-3c-gcp-1.9.2.patch"
HASHES = ENGINE / "patches" / "gpu4pyscf-3c-gcp-1.9.2.sha256"
RECORD = Path("/opt/qcw/engine-patches.json")
try:
    SITE = Path(distribution("gpu4pyscf-cuda12x").locate_file(""))
except PackageNotFoundError:
    # The patch is applied in the GPU layer, which the cpu and cpu-full images do not hold.
    pytest.skip("GPU4PySCF is in the GPU layer only", allow_module_level=True)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _entry() -> dict:
    entry, = (e for e in json.loads(RECORD.read_text(encoding="utf-8"))["patches"]
              if e["name"] == "gpu4pyscf-3c-gcp")
    return entry


# The record ------------------------------------------------------------------------------------

def test_the_image_records_the_gpu4pyscf_patch_with_the_sha256_of_the_repository_file():
    entry = _entry()
    assert entry["sha256"] == _sha256(PATCH)
    assert entry["source_commit"] == "8536a80c1e03260aab030e108ef1d181a3709057"
    assert entry["replaces_wheel"] == f"gpu4pyscf-cuda12x=={version('gpu4pyscf-cuda12x')}" == (
        "gpu4pyscf-cuda12x==1.9.2")


def test_every_file_the_gpu4pyscf_patch_changed_is_installed_as_the_record_names_it():
    entry = _entry()
    after = {line.split()[2]: line.split()[1] for line in HASHES.read_text().splitlines()
             if line.startswith("after ")}
    assert {f["library"]: f["library_sha256"] for f in entry["libraries"]} == after
    for library, digest in after.items():
        assert _sha256(SITE / library) == digest, library


def test_each_file_the_gpu4pyscf_patch_changed_carries_a_notice_of_the_change():
    # Apache License 2.0, section 4(b): a modified file states that it was changed.
    for f in _entry()["libraries"]:
        text = (SITE / f["library"]).read_text(encoding="utf-8")
        assert text.startswith("# Modified by the qchem-workbench engine image (2026-12-08)")


# Agreement with the CPU on the water fixture ---------------------------------------------------

def _scf(molecule, device, task=Task.SINGLE_POINT):
    calc = resolve(CalculationRequest(task=task, scf_conv_tol=1e-10))
    mf = build_scf(molecule, calc, device)
    run_scf(mf)
    return mf, calc


@pytest.fixture(scope="module")
def water_scf_on_cpu_and_gpu(water):
    return _scf(water, "cpu")[0], _scf(water, "gpu")[0]


@pytest.mark.gpu
def test_gpu_r2scan3c_fits_the_coulomb_term_with_def2_mtzvpp_rij(water_scf_on_cpu_and_gpu):
    cpu, gpu = water_scf_on_cpu_and_gpu
    assert cpu.with_df.auxbasis == gpu.with_df.auxbasis == "def2-mTZVPP-RIJ"


@pytest.mark.gpu
def test_gpu_and_cpu_r2scan3c_energies_agree_within_1e_6_hartree(water_scf_on_cpu_and_gpu):
    cpu, gpu = water_scf_on_cpu_and_gpu
    assert abs(float(gpu.e_tot) - float(cpu.e_tot)) < 1e-6


@pytest.mark.gpu
def test_gpu_r2scan3c_energy_includes_the_same_d4_and_gcp_terms_as_the_cpu(
    water_scf_on_cpu_and_gpu,
):
    cpu, gpu = water_scf_on_cpu_and_gpu
    # Literal values for the water fixture from PySCF 2.15.1 on the CPU (2026-12-08).
    assert gpu.scf_summary["dispersion"] == pytest.approx(cpu.scf_summary["dispersion"],
                                                          abs=1e-12)
    assert gpu.scf_summary["gcp"] == pytest.approx(cpu.scf_summary["gcp"], abs=1e-12)
    assert gpu.scf_summary["gcp"] == pytest.approx(1.8015e-3, abs=1e-6)


@pytest.mark.gpu
def test_gpu_and_cpu_r2scan3c_gradients_agree_within_1e_5_hartree_per_bohr(
    water_scf_on_cpu_and_gpu,
):
    cpu, gpu = water_scf_on_cpu_and_gpu
    g_cpu = cpu.Gradients().kernel()
    g_gpu = to_numpy(gpu.Gradients().kernel())
    assert np.abs(g_gpu - g_cpu).max() < 1e-5


@pytest.mark.gpu
def test_gpu_and_cpu_r2scan3c_frequencies_and_intensities_agree_at_grid_level_5(water):
    out = {}
    for device in ("cpu", "gpu"):
        mf, calc = _scf(water, device, Task.FREQ)
        assert calc.value("grid_level") == 5
        out[device] = harmonic_analysis_with_ir(mf, calc, device)[0]
    assert np.allclose(out["gpu"].frequencies_cm1, out["cpu"].frequencies_cm1, atol=0.5)
    assert np.allclose(out["gpu"].ir_intensities_km_mol, out["cpu"].ir_intensities_km_mol,
                       atol=0.5)


@pytest.mark.gpu
def test_gpu_and_cpu_r2scan3c_energies_agree_for_hydrogen_iodide_with_its_ecp():
    # Iodine is beyond Kr, so it gets the def2 ECP (runner/ecp.py) and, outside
    # def2-mTZVPP-RIJ, the def2-universal-jfit fitting basis.
    from qchem_workbench.core.molecule import Molecule

    hi = Molecule.from_xyz("H 0 0 0\nI 0 0 1.609", name="hydrogen iodide")
    cpu, _ = _scf(hi, "cpu")
    gpu, _ = _scf(hi, "gpu")
    assert gpu.with_df.auxbasis == {"H": "def2-mTZVPP-RIJ", "I": "def2-universal-jfit"}
    assert "I" in gpu.mol.ecp
    assert abs(float(gpu.e_tot) - float(cpu.e_tot)) < 1e-6
