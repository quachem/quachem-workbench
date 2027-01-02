"""Which periodic jobs may use the GPU, and what the app says about their size."""

import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from periodic_cases import ALUMINIUM, HYBRID_CASES, LIF, MGO, SEMILOCAL_CASES, SILICON, UREA, ZNS

from qchem_workbench.api.models import periodic_summary
from qchem_workbench.core.crystal import PeriodicStructure
from qchem_workbench.core.gpu import job_wants_gpu
from qchem_workbench.core.gth import BASIS_DISPLAY
from qchem_workbench.core.magnetism import StartingMoments
from qchem_workbench.core.periodic import (
    PERIODIC_METHODS,
    PeriodicRequest,
    prepare_periodic_job,
)
from qchem_workbench.core.periodic_cost import SHELLS_FILE, element_cutoff
from qchem_workbench.core.periodic_gpu import (
    CASE_BASES,
    CASE_ELEMENTS,
    UNTESTED_BASES,
    UNTESTED_ELEMENTS,
)
from qchem_workbench.core.result import GpuInfo
from qchem_workbench.jobs.targets import RemoteConfig, SlurmConfig, TargetConfig
from qchem_workbench.runner.errors import DeviceUnavailable
from qchem_workbench.runner.periodic.run import choose_periodic_devices

FIXTURES = Path(__file__).parents[1] / "fixtures" / "periodic"
GPU = SimpleNamespace(reason=None, gpu=GpuInfo(
    name="Test GPU", compute_capability="8.6", total_memory_bytes=8 * 1024**3,
    concurrent_managed_access=False, driver_version=13000, runtime_version=12000))
TESTED = {"gpu4pyscf": "1.9.2"}


def rock_salt(first: str, second: str, a: float) -> PeriodicStructure:
    h = a / 2
    return PeriodicStructure(name=first + second, elements=(first, second),
                             lattice_vectors_angstrom=((0, h, h), (h, 0, h), (h, h, 0)),
                             coordinates_angstrom=((0, 0, 0), (h, h, h)))


def devices(structure, versions=TESTED, probe=GPU, **request):
    job = prepare_periodic_job(structure, PeriodicRequest(**request))
    found = choose_periodic_devices(job, probe, (), versions)
    return found.main, found.step


def slurm(gpus: int, memory: str = "64G") -> TargetConfig:
    return TargetConfig(name="hpc", kind="slurm", cpus_per_job=8, remote=RemoteConfig(
        host="login.example.org", username="alex", remote_root="/scratch/alex/qcw",
        runtime="cluster", slurm=SlurmConfig(gpus_per_job=gpus, mem_per_job=memory)))


@pytest.mark.parametrize("name", PERIODIC_METHODS)
def test_a_method_on_the_gpu_names_cases_whose_reference_is_committed(name):
    method = PERIODIC_METHODS[name]
    cases = {**SEMILOCAL_CASES, **HYBRID_CASES}
    named = [c for c in re.findall(r"[a-z][a-z0-9-]+", method.gpu_evidence.split("): ")[1])
             if c in cases]
    assert method.gpu_enabled and named
    assert all((FIXTURES / f"{c}.json").is_file() for c in named)


@pytest.mark.parametrize("structure", [SILICON, UREA, ALUMINIUM, MGO, LIF, ZNS])
def test_an_auto_job_of_tested_elements_uses_a_usable_gpu(structure):
    main, _ = devices(structure)
    assert main.device == "gpu"
    assert job_wants_gpu(None, None, periodic=prepare_periodic_job(structure, PeriodicRequest()))


@pytest.mark.parametrize(("structure", "element"), [
    (rock_salt("Ca", "O", 4.81), "Ca"), (rock_salt("Na", "Cl", 5.64), "Na"),
    (rock_salt("Ni", "O", 4.17), "Ni")])
def test_an_auto_job_with_an_element_no_gpu_case_covers_runs_on_the_cpu_and_says_why(
        structure, element):
    main, _ = devices(structure)
    assert main.device == "cpu" and element in main.reason and "no GPU-against-CPU" in main.reason
    assert not job_wants_gpu(None, None,
                             periodic=prepare_periodic_job(structure, PeriodicRequest()))
    with pytest.raises(DeviceUnavailable, match=element):
        devices(structure, device="gpu")


def test_no_function_allowed_on_the_gpu_is_tighter_than_the_tested_ones_or_above_d():
    # Oxygen's, in urea. The elements with cases of their own are tighter or have f functions.
    tested = element_cutoff("gth-dzvp-molopt-sr", "O")
    for basis in set(BASIS_DISPLAY) - UNTESTED_BASES:
        shells = json.loads(SHELLS_FILE.read_text(encoding="utf-8"))["basis"][basis]
        for element in set(shells) - UNTESTED_ELEMENTS - CASE_ELEMENTS:
            assert max(s[0] for s in shells[element]["shells"]) <= 2, (basis, element)
            assert element_cutoff(basis, element) <= tested, (basis, element)


def test_magnesium_lithium_fluorine_and_zinc_use_the_gpu_only_with_the_functions_of_their_cases():
    whole = json.loads(SHELLS_FILE.read_text(encoding="utf-8"))["basis"]
    for basis in CASE_BASES:
        for element in CASE_ELEMENTS:
            used, tested = ({s[1] for s in whole[b][element]["shells"]}
                            for b in (basis, "gth-dzvp-molopt-sr"))
            assert used <= tested, (basis, element)
    assert devices(MGO, basis="gth-szv-molopt-sr")[0].device == "gpu"
    main, _ = devices(MGO, basis="gth-dzvp")
    assert main.device == "cpu" and "covers Mg in the basis set DZVP-GTH" in main.reason


def test_a_job_shows_the_gpus_mesh_only_when_it_may_run_there_and_the_mesh_is_another():
    def size(structure, **request):
        return periodic_summary(prepare_periodic_job(structure, PeriodicRequest(**request))).size

    assert (size(MGO).pw_mesh, size(MGO).gpu_pw_mesh) == ((99, 99, 99), (169, 169, 169))
    assert size(MGO, device="cpu").gpu_pw_mesh is None
    assert size(SILICON).gpu_pw_mesh is None
    assert size(MGO, basis="gth-dzvp").gpu_pw_mesh is None


def test_a_magnetic_crystal_runs_on_the_cpu_until_its_gpu_cases_pass():
    job = prepare_periodic_job(SILICON, PeriodicRequest(),
                               StartingMoments(atom_moments=(1.0, 1.0)))
    found = choose_periodic_devices(job, GPU, (), TESTED).main
    assert found.device == "cpu" and "covers magnetic crystals yet" in found.reason
    assert not job_wants_gpu(None, None, periodic=job)


def test_a_basis_set_no_gpu_case_covers_runs_on_the_cpu():
    main, _ = devices(UREA, basis="gth-cc-tzvp")
    assert main.device == "cpu" and "GTH-cc-pVTZ" in main.reason
    assert devices(UREA, basis="gth-tzv2p-molopt")[0].device == "cpu"
    assert devices(UREA, basis="gth-szv-molopt-sr")[0].device == "gpu"


def test_a_hybrid_step_runs_on_the_gpu_unless_the_job_has_smearing():
    assert devices(SILICON, band_gap={"method": "hse06"})[1].device == "gpu"
    main, step = devices(SILICON, band_gap={"method": "hse06"}, smearing=True)
    assert (main.device, step.device) == ("gpu", "cpu") and "smearing" in step.reason


def test_an_older_gpu4pyscf_than_the_tests_used_runs_the_job_on_the_cpu():
    main, _ = devices(SILICON, versions={"gpu4pyscf": "1.8.0"})
    assert main.device == "cpu" and "1.9.2" in main.reason


def test_a_large_job_warns_about_the_cpu_only_when_it_can_run_there():
    auto, gpu, cpu = (prepare_periodic_job(UREA, PeriodicRequest(device=d))
                      for d in ("auto", "gpu", "cpu"))

    def warning(job, target=None):
        return periodic_summary(job, target).size.warning

    assert warning(auto, slurm(gpus=1)) is None and warning(gpu) is None
    assert warning(auto, slurm(gpus=0)).startswith("O needs a dense plane-wave mesh")
    assert warning(cpu, slurm(gpus=1)).startswith("O needs a dense plane-wave mesh")
    assert warning(auto).startswith("If the target has no usable GPU, this job runs on the CPU. O")
