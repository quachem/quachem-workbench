"""A finished job saved as a plain PySCF script (saved_script/): literal scripts for small jobs,
the checks every script passes, and the jobs the workbench refuses to save. The engine tests in
tests/engine/test_engine_saved_script.py compare each script's numbers with its job's."""

import ast
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from conftest import make_provenance

from qchem_workbench.core.bundle import EngineImage
from qchem_workbench.core.calculation import Task
from qchem_workbench.core.methods import METHODS
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import (
    STUB_ENGINE_KEY,
    AtomShielding,
    EnginePatch,
    ExcitedState,
    ExcitedStates,
    ExcitedStatesRetry,
    Failure,
    Irc,
    IrcEnd,
    IrcPoint,
    NmrShieldings,
    ResidualGradient,
    Result,
    Scan,
    ScanCoordinate,
    ScanPoint,
    Solvation,
    Thermochemistry,
    TsSearch,
    Vibrations,
)
from qchem_workbench.core.script import ScriptRequest, resolve_script
from qchem_workbench.core.uvvis import davidson_space_inc
from qchem_workbench.saved_script import ScriptRefused, save_as_script
from qchem_workbench.saved_script.coverage import left_out
from qchem_workbench.saved_script.saddle import _orientation

FIXTURES = Path(__file__).parents[1] / "fixtures" / "saved-scripts"
HYDROGEN_IODIDE = Molecule.from_xyz("2\nHI\nH 0 0 0\nI 0 0 1.609\n")


STILL = [(0.0, 0.0, 1e-5)] * 3
SADDLE = Molecule.from_xyz("3\nHCN TS guess\nC 0 0 0\nN 1.18 0 0\nH 0.40 1.13 0\n")


def vibrations(first=1636.55, grid_level=5) -> Vibrations:
    return Vibrations(frequencies_cm1=[first, 3869.16, 3990.46],
                      ir_intensities_km_mol=[79.2, 4.8, 42.5],
                      residual_gradient=ResidualGradient(
                          gradient_hartree_per_bohr=STILL, rms_threshold_hartree_per_bohr=3e-4,
                          max_threshold_hartree_per_bohr=4.5e-4, grid_level=grid_level))


def thermochemistry(excluded=None) -> Thermochemistry:
    return Thermochemistry(temperature_k=298.15, pressure_pa=101325.0, zpe_hartree=0.02,
                           enthalpy_hartree=-75.9, gibbs_hartree=-76.0,
                           entropy_hartree_per_k=7e-5, point_group="C2v", symmetry_number=2,
                           excluded_imaginary_cm1=excluded)


def step_blocks(molecule, record, device) -> dict:
    """The blocks of the property steps that `record` has settings for."""
    common = dict(molecule_hash=molecule.content_hash, device=device, device_reason="test",
                  gpu=None, gpu_mode=None, ground_state_energy_hartree=-76.0)
    blocks = {}
    if (uv := record.settings_uv_vis) is not None:
        solvent = uv["solvent"].value
        spin = "singlet" if uv["spin"].value == "both" else uv["spin"].value
        blocks["excited_states"] = ExcitedStates(
            method=uv["method"].value, basis=uv["basis"].value,
            approximation=uv["approximation"].value, states_requested=1, states_computed=4,
            unconverged_extra_states=0, solvation=None if solvent is None else Solvation(
                model="IEF-PCM", solvent=solvent, epsilon=uv["epsilon"].value,
                epsilon_optical=uv["epsilon_optical"].value, equilibrium="non-equilibrium"),
            states=(ExcitedState(index=1, spin=spin, energy_ev=7.0, energy_hartree=0.257,
                                 wavelength_nm=177.1, oscillator_strength=0.0,
                                 transition_dipole_au=(0, 0, 0), pairs=(), converged=True),),
            **common)
    if (nmr := record.settings_nmr) is not None:
        row = (30.0, 0.0, 0.0), (0.0, 30.0, 0.0), (0.0, 0.0, 30.0)
        blocks["nmr"] = NmrShieldings(
            method=nmr["method"].value, basis=nmr["basis"].value, gauge="giao",
            cphf_converged=None,
            cphf_settings={"conv_tol": 1e-9, "max_cycle_cphf": 20, "cphf": True},
            atoms=tuple(AtomShielding(atom=i, element=e, isotropic_ppm=30.0, tensor_ppm=row,
                                      anisotropy_ppm=0.0, span_ppm=0.0)
                        for i, e in enumerate(molecule.elements)), **common)
    return blocks


def search_block() -> TsSearch:
    return TsSearch(guess_molecule_hash="a" * 64, guess_imaginary_count=1,
                    guess_lowest_frequencies_cm1=(-1200.0,), converged=True, restarts=0,
                    trajectory=(), hessian_route="file")


def irc_block(molecule, problem=None, *, backward=None) -> Irc:
    """An IRC whose forward end is `molecule` and whose backward end has its last atom moved by
    1 angstrom along x, or is at `backward`."""
    *rest, (x, y, z) = molecule.coordinates_angstrom
    at = {"forward": molecule.coordinates_angstrom,
          "backward": backward or (*rest, (x + 1.0, y, z))}
    ends = tuple(IrcEnd(direction=d, last_energy_hartree=-76.0, optimised=molecule,
                        optimised_energy_hartree=-76.0, optimisation_converged=True,
                        fragments=("H2O",), bonds=()) for d in ("forward", "backward"))
    points = tuple(IrcPoint(direction=d, path_bohr_amu=1.0, energy_hartree=-76.0,
                            coordinates_angstrom=at[d]) for d in at)
    return Irc(points=points, ends=ends, evaluations=1, topology_step=True, problem=problem)


def scan_block(converged=(True, True, True)) -> Scan:
    points = tuple(ScanPoint(grid_index=(i,), targets=(t,), achieved=(t,), energy_hartree=-76.0,
                             converged=ok, steps=3, coordinates_angstrom=((0, 0, 0),) * 3)
                   for i, (t, ok) in enumerate(zip((1.0, 1.2, 1.4), converged, strict=True)))
    return Scan(coordinates=(ScanCoordinate(kind="distance", atoms=(1, 2),
                                            values=(1.0, 1.2, 1.4), unit="angstrom"),),
                points=points, guess_point=1, guess_warning=None)


SCAN = {"coordinates": [{"kind": "distance", "atoms": (1, 2), "start": 1.0, "stop": 1.4,
                         "points": 3}]}


def job(molecule, task=Task.SINGLE_POINT, *, provenance=None, blocks=None, **request) -> Result:
    """The completed result of a job on `molecule`. `request` holds the job's settings,
    `provenance` replaces fields of the result's provenance, and `blocks` replaces fields of the
    result."""
    device = "gpu" if request.get("device") == "gpu" else "cpu"
    if task is Task.SCAN:
        request["scan"] = SCAN
    record = make_provenance(molecule, task=task, **{**request, "device": device})
    record = record.model_copy(update={"device": device, "ecp": {}, **(provenance or {})})
    fields = step_blocks(molecule, record, device)
    grid = None if request.get("method") == "hf" else record.settings["grid_level"].value
    if task in (Task.FREQ, Task.OPT_FREQ):
        fields |= dict(vibrations=vibrations(grid_level=grid), thermochemistry=thermochemistry())
    if task is Task.TS:
        fields |= dict(vibrations=vibrations(-1200.0, grid),
                       thermochemistry=thermochemistry(-1200.0), ts_search=search_block(),
                       irc=irc_block(molecule))
    if task is Task.SCAN:
        fields["scan"] = scan_block()
    fields |= blocks or {}
    return Result(result_id="11111111-1111-4111-8111-111111111111",
                  job_id="22222222-2222-4222-8222-222222222222", status="completed",
                  energy_hartree=-76.0, final_molecule=molecule, scf_converged=True,
                  provenance=record, **fields)


def saved(molecule, *args, name="water", **kwargs) -> str:
    script = save_as_script(name, molecule, job(molecule, *args, **kwargs))
    ast.parse(script.text)
    request = ScriptRequest(file=script.file_name, device=script.device)
    assert resolve_script(request, script.text, {}).text == script.text
    return script.text


def expected(name: str) -> str:
    return (FIXTURES / f"{name}.txt").read_text(encoding="utf-8")


KRYLOV = EnginePatch(name="pyscf-krylov-per-rhs-lindep", sha256="b" * 64, source_commit="c",
                     libxc_commit=None)
GCP = EnginePatch(name="gpu4pyscf-3c-gcp", sha256="d" * 64, source_commit="e", libxc_commit=None)

# The literal scripts in tests/fixtures/saved-scripts, by file name.


def test_a_hartree_fock_single_point_gives_this_script(water):
    assert saved(water, method="hf", basis="def2-svp") == expected("hf-single-point")


def test_a_single_point_with_iodine_names_its_core_potential(water):
    assert saved(HYDROGEN_IODIDE, name="HI", provenance={"ecp": {"I": "def2-tzvp"}},
                 method="b3lyp-d3bj") == expected("b3lyp-iodine-single-point")


def test_a_gpu_optimisation_gives_this_script(water):
    assert saved(water, Task.OPT, method="r2scan-3c", device="gpu",
                 provenance={"gpu_mode": "synchronous", "engine_patches": (GCP, KRYLOV)}
                 ) == expected("r2scan-3c-gpu-optimisation")


def test_a_cpu_optimisation_with_frequencies_gives_this_script(water):
    assert saved(water, Task.OPT_FREQ, provenance={"engine_patches": (KRYLOV,)}
                 ) == expected("r2scan-3c-optimisation-frequencies")


def test_a_gpu_frequency_job_gives_this_script(water):
    assert saved(water, Task.FREQ, method="b3lyp-d3bj", device="gpu"
                 ) == expected("b3lyp-gpu-frequencies")


def test_a_uv_vis_step_in_a_solvent_gives_this_script(water):
    assert saved(water, method="hf", uv_vis={"solvent": "ethanol", "states": 5}
                 ) == expected("uv-vis-ethanol")


def test_a_uv_vis_step_down_to_a_wavelength_gives_this_script(water):
    assert saved(water, method="hf", uv_vis={"min_wavelength_nm": 200, "approximation": "tda",
                                             "spin": "both", "method": "hf"}
                 ) == expected("uv-vis-wavelength")


def test_an_nmr_step_gives_this_script(water):
    assert saved(water, method="hf", nmr={"basis": "pcsseg-1"}) == expected("nmr")


def test_a_transition_state_search_with_its_reaction_path_gives_this_script():
    assert saved(SADDLE, Task.TS, name="HCN", method="hf", ts={"hessian_restarts": 1}
                 ) == expected("transition-state")


def test_a_relaxed_scan_gives_this_script():
    assert saved(SADDLE, Task.SCAN, name="HCN", method="hf") == expected("scan")


# What every script holds ---------------------------------------------------------------------

@pytest.mark.parametrize("method", list(METHODS))
@pytest.mark.parametrize("task", list(Task))
@pytest.mark.parametrize("device", ["cpu", "gpu"])
def test_every_script_parses_passes_the_script_job_checks_and_imports_no_workbench(
        water, method, task, device):
    # A property step runs at a minimum, so a transition state and a scan have none.
    steps = {} if task in (Task.TS, Task.SCAN) else {"uv_vis": {"spin": "both"}, "nmr": {}}
    text = saved(water, task, method=method, device=device, **steps)
    modules = {n.module if isinstance(n, ast.ImportFrom) else n.names[0].name
               for n in ast.walk(ast.parse(text)) if isinstance(n, ast.Import | ast.ImportFrom)}
    allowed = {"numpy", "scipy", "cupy", "pyscf", "gpu4pyscf", "geometric", "os", "tempfile"}
    assert {m.split(".")[0] for m in modules} <= allowed


def test_a_setting_says_whether_the_researcher_chose_it(water):
    text = saved(water, method="pbe0-d3bj", grid_level=5)
    assert "mf.grids.level = 5  # DFT integration grid, 0 to 9; set in the job" in text
    assert "mf.max_cycle = 100  # most SCF cycles; the workbench's default" in text


def test_the_script_keeps_every_digit_of_the_coordinates():
    molecule = Molecule(elements=("H", "H"), coordinates_angstrom=(
        (0.1 + 0.2, 1e-17, 0.0), (0.0, 0.0, 0.7412345678901234)))
    text = saved(molecule, method="hf")
    assert '("H", (0.30000000000000004, 1e-17, 0.0)),' in text
    assert '("H", (0.0, 0.0, 0.7412345678901234)),' in text


@pytest.mark.parametrize("name", [
    "x\nimport os", "x\r\nimport os", "x\u2028import os", "x\x0cimport os", '"""\nimport os'])
def test_a_job_name_never_becomes_code(water, name):
    tree = ast.parse(saved(water, method="hf", name=name))
    plain = ast.parse(saved(water, method="hf"))
    assert ast.dump(tree) == ast.dump(plain)


class Watched(dict):
    """Resolved settings that note which of them the writer reads."""

    def __init__(self, settings, prefix, read):
        super().__init__(settings)
        self.prefix, self.read = prefix, read

    def __getitem__(self, key):
        self.read.add(self.prefix + key)
        return super().__getitem__(key)


UV_VIS_CASES = [None, {}, {"solvent": "ethanol"}, {"min_wavelength_nm": 200, "spin": "both"},
                {"approximation": "tda", "method": "b3lyp-d3bj"}, {"method": "hf"},
                {"validation_symmetry": True}]
NMR_CASES = [None, {}, {"method": "b3lyp-d3bj"}, {"method": "hf"}]


@pytest.mark.parametrize("method", ["r2scan-3c", "b3lyp-d3bj", "hf"])
@pytest.mark.parametrize("task", list(Task))
def test_every_resolved_setting_is_used_by_the_script_or_left_out_with_a_reason(water, task,
                                                                               method):
    minimum = task not in (Task.TS, Task.SCAN)  # only a job at a minimum takes a property step
    cases = [{"uv_vis": u} for u in UV_VIS_CASES] + [{"nmr": n} for n in NMR_CASES]
    if task is Task.TS:
        cases = [{"ts": {"irc": True}}, {"ts": {"irc": False}}]
    for case in cases if minimum or task is Task.TS else [{}]:
        result = job(water, task, method=method, **case)
        if case.get("ts") == {"irc": False}:
            result = result.model_copy(update={"irc": None})
        record, read = result.provenance, set()
        steps = {"settings": "", "settings_uv_vis": "uv_vis.", "settings_nmr": "nmr.",
                 "settings_ts": "ts.", "settings_scan": "scan."}
        resolved = {prefix + key for name, prefix in steps.items()
                    for key in getattr(record, name) or {}}
        watched = {name: Watched(getattr(record, name), prefix, read)
                   for name, prefix in steps.items() if getattr(record, name) is not None}
        save_as_script("water", water, result.model_copy(
            update={"provenance": record.model_copy(update=watched)}))
        reasons = left_out(record)
        assert resolved - read == set(reasons) & resolved == set(reasons), case
        assert all(reasons.values())


def test_the_script_leaves_out_the_target_the_actor_and_a_private_image(water):
    private = EngineImage(reference="/home/secret/engine.sif", digest="sha256:" + "a" * 64)
    text = saved(water, method="hf", provenance={"target": "secret-host", "actor": "secret-actor",
                                                 "image": private})
    assert "secret" not in text and "docker run" not in text


def test_the_script_says_how_to_install_and_run_what_the_job_used(water):
    versions = {"pyscf": "2.15.1+site", "numpy": "2.4.0", "openmm": "8.4",
                "pyscf-properties": "0.1"}
    image = EngineImage(reference="ghcr.io/quachem/engine:0.9.0-cpu", digest="sha256:" + "a" * 64)
    lines = saved(water, method="hf", nmr={"basis": "def2-svp"}, provenance={
        "engine_versions": versions, "image": image, "workbench_version": "0.9.0"}).splitlines()
    assert ("#   pip install pyscf==2.15.1 numpy==2.4.0 \"pyscf-properties @ https://github.com/"
            "pyscf/properties/archive/4eee5a430fb47eca5962f36fdcaf75c2b87e7ede.tar.gz\"") in lines
    assert ("#   docker run --rm --network none --user \"$(id -u):$(id -g)\" -e HOME=/tmp "
            "-v \"$PWD:/work\" -w /work --entrypoint python sha256:" + "a" * 64
            + " -m qchem_workbench.runner.scriptboot water-single-point.py") in lines


def test_a_gpu_scripts_docker_line_gives_the_container_the_gpu(water):
    lines = saved(water, method="hf", device="gpu", provenance={
        "workbench_version": "0.9.0"}).splitlines()
    assert ("#   docker run --rm --network none --gpus all --user \"$(id -u):$(id -g)\" "
            "-e HOME=/tmp -v \"$PWD:/work\" -w /work --entrypoint python sha256:" + "a" * 64
            + " -m qchem_workbench.runner.scriptboot water-single-point.py") in lines


def test_every_script_carries_the_licence_and_names_what_it_adapts(water):
    plain, ported = saved(water, method="hf"), saved(water, Task.TS, method="hf")
    assert "under the Apache License, Version 2.0" in words(plain)
    assert "adapted from" not in words(plain)
    assert "run_geometric is adapted from kernel in PySCF 2.15.1" in words(ported)
    assert ("dipole_derivatives and ir_intensities are adapted from pyscf-properties"
            in words(ported))


def printed_report(text: str, calls: str, capsys) -> list[str]:
    """What the script's own report function prints for `calls`."""
    start = text.index("# --- The job's own numbers ---")
    code = text[start:text.index("# --- Results ---")]
    exec(code + calls + text[text.rindex("print(f\"{sum(agreed)}"):], {})
    return capsys.readouterr().out.splitlines()


def test_a_value_is_printed_beside_the_jobs_with_the_difference_and_the_limit(water, capsys):
    text = saved(water, method="hf")
    assert printed_report(text, 'report("Total energy", -76.000000001, 10, "hartree")\n'
                          'report("Total energy", -75.5, 10, "hartree")\n', capsys) == [
        "Total energy: -76.0000000010 hartree (job: -76.0000000000, difference -1.0e-09)",
        "Total energy: -75.5000000000 hartree (job: -76.0000000000, difference +5.0e-01, more "
        "than 1e-08)", "1 of 2 values agree with the job's."]


def test_a_value_the_job_does_not_have_is_printed_alone(water, capsys):
    text = saved(water, Task.FREQ)  # three modes
    assert printed_report(text, 'report("Frequency", 1636.59, 3, "cm-1", 0)\n'
                          'report("Frequency", 9.0, 3, "cm-1", 3)\n', capsys) == [
        "Frequency 1: 1636.590 cm-1 (job: 1636.550, difference +4.0e-02)",
        "Frequency 4: 9.000 cm-1",
        "1 of 1 values agree with the job's."]


def test_the_file_name_comes_from_the_jobs_name(water):
    names = [save_as_script(n, water, job(water, method="hf")).file_name
             for n in ("water", "../a b/ü", "", "CON")]
    assert names == ["water-single-point.py", "a-b-single-point.py", "job-single-point.py",
                     "CON-single-point.py"]


# Jobs the workbench does not save ------------------------------------------------------------

def refusal(molecule, result) -> str:
    with pytest.raises(ScriptRefused) as caught:
        save_as_script("water", molecule, result)
    return str(caught.value)


def test_a_failed_job_is_refused(water):
    failed = job(water).model_copy(update={
        "status": "failed", "failure": Failure(reason="scf_not_converged", message="No.")})
    assert "did not complete" in refusal(water, failed)


def test_a_stand_in_result_is_refused(water):
    stub = job(water, provenance={"engine_versions": {STUB_ENGINE_KEY: "1"}})
    assert "no calculation ran" in refusal(water, stub)


def test_a_result_of_another_structure_is_refused(water):
    assert "is not the one its result names" in refusal(HYDROGEN_IODIDE, job(water))


def test_a_core_potential_plain_pyscf_cannot_load_by_name_is_refused():
    result = job(HYDROGEN_IODIDE, method="hf", basis="cc-pwcvtz-pp")
    assert "from basis-set-exchange itself" in refusal(HYDROGEN_IODIDE, result)


def test_a_result_that_does_not_record_its_core_potentials_is_refused():
    result = job(HYDROGEN_IODIDE, method="hf", provenance={"ecp": None})
    assert "does not say which effective core potentials" in refusal(HYDROGEN_IODIDE, result)


def test_a_setting_that_is_not_a_finite_number_is_refused(water):
    assert "inf" in refusal(water, job(water, method="hf", scf_conv_tol=float("inf")))


def test_a_scan_with_a_point_that_did_not_converge_is_refused(water):
    result = job(water, Task.SCAN, blocks={"scan": scan_block((True, True, False))})
    assert "some points of this scan did not converge" in refusal(water, result)


def test_a_reaction_path_that_did_not_finish_is_refused(water):
    result = job(water, Task.TS, blocks={"irc": irc_block(water, problem="It stopped.")})
    assert "(IRC) of this job did not finish" in refusal(water, result)


# What the script leaves out, it says ---------------------------------------------------------

def words(text: str) -> str:
    return " ".join(line.lstrip("# ") for line in text.splitlines())


def test_a_job_that_is_not_at_a_minimum_gives_a_script_without_thermochemistry(water):
    text = saved(water, Task.FREQ, blocks={"vibrations": vibrations(-500.0),
                                           "thermochemistry": None})
    assert "the structure is not a minimum of this method" in words(text)
    assert "thermo.thermo(" not in text


def test_a_job_without_a_symmetry_number_says_so(water):
    text = saved(water, Task.FREQ, blocks={"thermochemistry": None,
                                           "thermochemistry_warning": "Not found."})
    assert "could not determine the molecule's rotational symmetry number" in words(text)


def test_a_search_without_a_reaction_path_says_so(water):
    text = saved(water, Task.TS, blocks={"irc": None}, ts={"irc": False})
    assert "did not follow the reaction path (IRC)" in words(text) and "irc=True" not in text


def test_a_result_without_a_setting_the_script_needs_is_refused(water):
    result = job(water, method="hf")
    settings = {k: v for k, v in result.provenance.settings.items() if k != "scf_max_cycle"}
    old = result.model_copy(update={"provenance": result.provenance.model_copy(
        update={"settings": settings})})
    assert "no scf_max_cycle" in refusal(water, old)


# The UV-Vis solver ---------------------------------------------------------------------------

class FakeTd:
    """Stands in for a TD object: records what the script sets and finds `count` states."""

    def __init__(self, module, seen):
        self.module, self.seen = module, seen

    def kernel(self):
        self.seen.append((self.singlet, self.nstates, self.max_cycle, self.module.MAX_SPACE_INC))
        self.e = np.arange(1, self.nstates + 1) / 10
        self.converged = np.ones(self.nstates, dtype=bool)

    def oscillator_strength(self, gauge):
        return np.zeros(self.nstates)


def solves(text: str) -> list[tuple]:
    """(singlet, states computed, max_cycle, MAX_SPACE_INC) of each solve a script makes, from
    running its solver functions and its calls to them on a fake TD object."""
    seen, module = [], SimpleNamespace(MAX_SPACE_INC=None)
    tree = ast.parse(text)
    wanted = {"to_numpy", "solve_states", "excited_states"}
    constants = {"HARTREE_EV", "EV_NM", "STATES", "EXTRA_STATES", "MAX_CYCLE", "SHORTEST_NM",
                 "MOST_STATES", "singlets", "triplets"}
    kept = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in wanted)
            or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in constants)]
    td = lambda: FakeTd(module, seen)  # noqa: E731
    mf = SimpleNamespace(TDDFT=td, TDHF=td, TDA=td)
    exec(compile(ast.Module(kept, []), "script", "exec"),
         {"np": np, "_lr_eig": module, "uv_vis_mf": mf})
    return seen


@pytest.mark.parametrize("states", [5, 10, 30])
def test_the_script_gives_the_solver_the_same_space_as_the_workbench(water, states):
    text = saved(water, method="hf", uv_vis={"states": states})
    assert solves(text) == [(True, states + 3, 100, davidson_space_inc(states + 3))]


@pytest.mark.parametrize(("device", "module"), [("cpu", "pyscf"), ("gpu", "gpu4pyscf")])
def test_the_script_sets_the_solver_space_of_the_package_that_solves(water, device, module):
    text = saved(water, method="hf", device=device, uv_vis={})
    assert f"from {module}.tdscf import _lr_eig" in text.splitlines()


def test_a_script_of_an_old_gpu_job_says_its_states_can_differ(water):
    text = words(saved(water, method="hf", device="gpu", uv_vis={}))
    assert "workbench version before 0.9.0, whose solver could leave out states" in text
    assert "before 0.9.0" not in words(saved(water, method="hf", uv_vis={}))


def retry(max_cycle, computed, unconverged, spin="singlet") -> ExcitedStatesRetry:
    return ExcitedStatesRetry(spin=spin, max_cycle=max_cycle, states_computed=computed,
                              unconverged_states=unconverged, converged=unconverged == 0)


def retried(water, *runs, **uv_vis) -> str:
    result = job(water, method="hf", uv_vis=uv_vis)
    block = result.excited_states.model_copy(update={"retries": runs})
    return save_as_script("water", water, result.model_copy(
        update={"excited_states": block})).text


def test_a_job_retried_once_gives_a_script_with_the_retrys_iterations_and_says_so(water):
    text = retried(water, retry(300, 13, 0))
    assert solves(text) == [(True, 13, 300, 26)]
    assert ("In the job, the singlet states did not all converge within 100 solver cycles, so "
            "the workbench computed them again until they did. The script uses the settings of "
            "the last run from the start: at most 300 cycles and 3 extra states."
            ) in words(text)


def test_a_job_retried_twice_gives_a_script_with_five_more_states(water):
    text = retried(water, retry(300, 13, 1), retry(300, 18, 0))
    assert solves(text) == [(True, 18, 300, 36)]


def test_only_the_spin_that_was_retried_takes_the_retrys_settings(water):
    text = retried(water, retry(300, 13, 0, "triplet"), spin="both")
    assert solves(text) == [(True, 13, 100, 26), (False, 13, 300, 26)]


def test_a_script_of_a_job_without_a_retry_mentions_none(water):
    assert "computed them again" not in words(saved(water, method="hf", uv_vis={}))


def test_a_full_response_script_says_it_does_not_recover_lost_states_and_a_tda_one_need_not(water):
    warning = "The solver's trial vectors can become linearly dependent"
    assert warning in words(saved(water, method="hf", uv_vis={}))
    assert warning not in words(saved(water, method="hf", uv_vis={"approximation": "tda"}))


# The direction of the reaction path -----------------------------------------------------------

def turned(irc, first, last) -> list[str]:
    """The names of the script's path, first to last, after its orientation lines ran on a path
    from `first` to `last`."""
    path = SimpleNamespace(qm_energies=["first", "last"], xyzs=[np.array(first), np.array(last)])
    scope = {"np": np, "path": path}
    exec(_orientation(irc), scope)
    return [energy for energy, _ in scope["points"]]


def test_the_script_turns_a_path_that_runs_the_other_way_round_from_the_jobs():
    irc = irc_block(SADDLE)
    forward, backward = (p.coordinates_angstrom for p in irc.points)
    assert turned(irc, forward, backward) == ["first", "last"]
    assert turned(irc, backward, forward) == ["last", "first"]


def test_a_path_whose_ends_no_distance_tells_apart_says_the_ends_can_swap(water):
    mirror = tuple((-x, y, z) for x, y, z in water.coordinates_angstrom)
    text = saved(water, Task.TS, method="hf",
                 blocks={"irc": irc_block(water, backward=mirror)})
    assert "the forward and backward ends can swap between two runs" in words(text)
    assert "points.reverse()" not in text
