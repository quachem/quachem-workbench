"""A job saved as a plain PySCF script gives the job's numbers (saved_script/): each test runs a
job, saves it, runs the script as a script job and compares what the script prints with the
job's result.

The tolerances are the engine's own noise between two runs of one calculation: 1e-8 hartree for
an energy, and wider ones where a test says why."""

import re

import pytest

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, SCRIPT_LOG
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import read_result
from qchem_workbench.runner.run import run_bundle
from qchem_workbench.saved_script import save_as_script

from .conftest import write_bundle
from .test_engine_excited import FORMALDEHYDE as EXCITED_FORMALDEHYDE
from .test_engine_excited_gpu import BENZENE, BENZENE_B3LYP_EV
from .test_engine_script import run_script

HARTREE = 1e-8
_LINE = re.compile(r"^([^:=]+): (-?\d+(?:\.\d+)?)(?: |$)")


class Printed(dict):
    """The numbers a script printed, by label. A label it did not print fails the test with the
    script's own results."""

    def __init__(self, results: str):
        super().__init__()
        self.results = results
        for line in results.splitlines():
            if match := _LINE.match(line):
                self.setdefault(match[1], []).append(float(match[2]))

    def __missing__(self, label):
        pytest.fail(f"the script printed no {label!r}. Its results were:\n{self.results}")


def printed(directory) -> str:
    """What the script printed below its last "=== Results ===" line. PySCF can copy the script
    into the log, so the text can come earlier too."""
    log = (directory / OUTPUT_DIR / SCRIPT_LOG).read_text(encoding="utf-8")
    parts = re.split(r"^=== Results ===$", log, flags=re.M)
    if len(parts) == 1:
        pytest.fail("the script printed no results. The end of its log:\n" + log[-3000:])
    return parts[-1]


def run_and_save(parent, molecule, **request):
    """The job's result, the numbers its saved script printed and the script job's folder."""
    directory = write_bundle(parent, molecule, **request)
    assert run_bundle(directory) == 0
    job = read_result(directory / OUTPUT_DIR / RESULT_FILE)
    script = save_as_script("job", molecule, job)
    code, folder, result = run_script(parent, script.text, device=script.device)
    assert code == 0, result.failure
    values = Printed(printed(folder))
    # The script compares each value itself, within the limits of saved_script/agreement.py.
    agreed, compared = re.search(r"^(\d+) of (\d+) values agree", values.results, re.M).groups()
    assert int(compared) > 0 and agreed == compared, values.results
    return job, values, folder


def assert_same_ground_state(job, values, energy=HARTREE, property_=2e-5):
    """`property_` is the tolerance of the dipole (debye) and the orbitals (hartree)."""
    dipole = sum(c * c for c in job.dipole_debye) ** 0.5
    assert values["Total energy"] == [pytest.approx(job.energy_hartree, abs=energy)]
    assert values["Dipole moment"] == [pytest.approx(dipole, abs=property_)]
    assert values["HOMO"] == [pytest.approx(job.orbitals.homo_hartree, abs=property_)]
    assert values["LUMO"] == [pytest.approx(job.orbitals.lumo_hartree, abs=property_)]


def assert_same_structure(job, folder, tolerance=1e-5):
    """The script's final structure against the job's, coordinate by coordinate, in angstrom."""
    text = (folder / OUTPUT_DIR / "files" / "final-structure.xyz").read_text(encoding="utf-8")
    found = Molecule.from_xyz(text)
    assert found.elements == job.final_molecule.elements
    for ours, theirs in zip(found.coordinates_angstrom, job.final_molecule.coordinates_angstrom,
                            strict=True):
        assert ours == pytest.approx(theirs, abs=tolerance)


SINGLE_POINTS = {
    "hf": dict(method="hf", basis="def2-svp"),
    "b3lyp-d3bj": dict(method="b3lyp-d3bj", basis="def2-svp"),
    "r2scan-3c": dict(method="r2scan-3c"),
    "wb97x-3c": dict(method="wb97x-3c"),
}


@pytest.mark.parametrize("method", SINGLE_POINTS)
def test_a_saved_single_point_gives_the_jobs_energy(tmp_path, water, method):
    job, values, _ = run_and_save(tmp_path, water, task="single-point", device="cpu",
                                  **SINGLE_POINTS[method])
    assert_same_ground_state(job, values)


@pytest.mark.parametrize("request_", [dict(method="b3lyp-d3bj", basis="def2-svp"),
                                      dict(method="r2scan-3c")],
                         ids=["b3lyp-d3bj", "r2scan-3c"])
def test_a_saved_single_point_uses_the_jobs_core_potential_for_iodine(tmp_path, request_):
    molecule = Molecule.from_xyz("2\nHI\nH 0 0 0\nI 0 0 1.609\n")
    job, values, _ = run_and_save(tmp_path, molecule, task="single-point", device="cpu",
                                  **request_)
    assert set(job.provenance.ecp) == {"I"}
    assert_same_ground_state(job, values)


def test_a_saved_single_point_of_an_ion_keeps_its_charge(tmp_path):
    hydroxide = Molecule.from_xyz("2\nOH-\nO 0 0 0\nH 0 0 0.97\n", charge=-1)
    job, values, _ = run_and_save(tmp_path, hydroxide, task="single-point", device="cpu",
                                  method="hf", basis="def2-svp")
    assert_same_ground_state(job, values)


@pytest.mark.parametrize("request_", [dict(method="b3lyp-d3bj", basis="def2-svp"),
                                      dict(method="r2scan-3c")],
                         ids=["b3lyp-d3bj", "r2scan-3c"])
def test_a_saved_optimisation_ends_at_the_jobs_structure_and_energy(tmp_path, water, request_):
    job, values, folder = run_and_save(tmp_path, water, task="opt", device="cpu", **request_)
    assert_same_ground_state(job, values, energy=1e-7, property_=1e-4)
    assert_same_structure(job, folder)


@pytest.mark.gpu
@pytest.mark.parametrize("method", ["b3lyp-d3bj", "r2scan-3c"])
def test_a_saved_gpu_optimisation_ends_at_the_jobs_structure_and_energy(tmp_path, water, method):
    # Two GPU runs of one optimisation differ by more than two CPU runs, so the structure is
    # compared to 1e-4 angstrom and the energy to 1e-6 hartree.
    job, values, folder = run_and_save(tmp_path, water, task="opt", device="gpu",
                                       **SINGLE_POINTS[method])
    assert job.provenance.device == "gpu"
    assert_same_ground_state(job, values, energy=1e-6, property_=1e-3)
    assert_same_structure(job, folder, tolerance=1e-4)


# Frequencies ---------------------------------------------------------------------------------

def assert_same_vibrations(job, values, *, frequency=0.05, intensity=0.02,
                           energy=1e-7):
    vibrations = job.vibrations
    modes = range(1, len(vibrations.frequencies_cm1) + 1)
    assert [values[f"Frequency {i}"][0] for i in modes] == pytest.approx(
        vibrations.frequencies_cm1, abs=frequency)
    assert [values[f"IR intensity {i}"][0] for i in modes] == pytest.approx(
        vibrations.ir_intensities_km_mol, abs=intensity)
    thermo = job.thermochemistry
    assert values["Zero-point energy"] == [pytest.approx(thermo.zpe_hartree, abs=energy)]
    assert values["Enthalpy"] == [pytest.approx(thermo.enthalpy_hartree, abs=energy)]
    assert values["Gibbs energy"] == [pytest.approx(thermo.gibbs_hartree, abs=2 * energy)]
    assert values["Entropy"] == [pytest.approx(thermo.entropy_hartree_per_k, abs=1e-9)]


@pytest.mark.parametrize("method", SINGLE_POINTS)
def test_a_saved_optimisation_with_frequencies_gives_the_jobs_frequencies(tmp_path, water,
                                                                          method):
    # wb97x-3c has effective core potentials, which the dipole derivatives must allow for.
    job, values, _ = run_and_save(tmp_path, water, task="opt-freq", device="cpu",
                                       **SINGLE_POINTS[method])
    assert job.thermochemistry.symmetry_number == 2
    assert_same_ground_state(job, values, energy=1e-7, property_=1e-4)
    assert_same_vibrations(job, values)


@pytest.mark.gpu
@pytest.mark.parametrize("method", SINGLE_POINTS)
def test_a_saved_gpu_optimisation_with_frequencies_gives_the_jobs_frequencies(tmp_path, water,
                                                                              method):
    job, values, _ = run_and_save(tmp_path, water, task="opt-freq", device="gpu",
                                       **SINGLE_POINTS[method])
    assert job.provenance.device == "gpu"
    assert_same_ground_state(job, values, energy=1e-6, property_=1e-3)
    assert_same_vibrations(job, values, frequency=0.5, intensity=0.1, energy=2e-6)


# UV-Vis and NMR ------------------------------------------------------------------------------

FORMALDEHYDE = Molecule.from_xyz(
    "4\nformaldehyde\nC 0 0 -0.529\nO 0 0 0.676\nH 0 0.935 -1.109\nH 0 -0.935 -1.109\n")
UV_VIS = {
    "tddft": dict(states=4),
    "tda-both-spins": dict(states=4, approximation="tda", spin="both"),
    "ethanol": dict(states=4, solvent="ethanol"),
    "down-to-150-nm": dict(states=1, min_wavelength_nm=150),
    "tdhf": dict(states=4, method="hf"),
    "wb97x-3c": dict(states=4, method="wb97x-3c"),
}


def check_uv_vis(parent, device, case, tolerance):
    step = dict(UV_VIS[case])
    if step.get("method") != "wb97x-3c":
        step["basis"] = "def2-svp"
    job, values, _ = run_and_save(parent, FORMALDEHYDE, task="single-point", method="hf",
                                       basis="def2-svp", device=device, uv_vis=step)
    block = job.excited_states
    assert block.device == device
    assert values["UV-Vis ground-state energy"] == [
        pytest.approx(block.ground_state_energy_hartree, abs=HARTREE)]
    for spin in ("singlet", "triplet"):
        states = [s for s in block.states if s.spin == spin]
        for i, state in enumerate(states, 1):
            assert values[f"{spin.capitalize()} {i}"] == [
                pytest.approx(state.energy_ev, abs=tolerance)]
            if spin == "singlet":
                assert values[f"Oscillator strength {i}"] == [
                    pytest.approx(state.oscillator_strength, abs=tolerance)]
        assert f"{spin.capitalize()} {len(states) + 1}" not in values


@pytest.mark.parametrize("case", UV_VIS)
def test_a_saved_uv_vis_step_gives_the_jobs_states(tmp_path, case):
    check_uv_vis(tmp_path, "cpu", case, 1e-4)


@pytest.mark.gpu
@pytest.mark.parametrize("case", ["tddft", "ethanol"])
def test_a_saved_gpu_uv_vis_step_gives_the_jobs_states(tmp_path, case):
    check_uv_vis(tmp_path, "gpu", case, 2e-4)


def test_a_script_of_a_job_that_retried_its_states_gives_the_jobs_states(tmp_path):
    # tests/engine/test_engine_excited.py: this step converges on the first retry, with 18 cycles.
    job, values, _ = run_and_save(
        tmp_path, EXCITED_FORMALDEHYDE, task="single-point", method="hf", basis="def2-svp",
        device="cpu", uv_vis={"basis": "def2-svp", "states": 5, "max_cycle": 6})
    assert [r.max_cycle for r in job.excited_states.retries] == [18]
    assert [values[f"Singlet {i}"][0] for i in range(1, 6)] == pytest.approx(
        [s.energy_ev for s in job.excited_states.states], abs=1e-4)


@pytest.mark.gpu
def test_a_saved_gpu_script_of_benzene_finds_the_bright_degenerate_pair(tmp_path):
    _, values, _ = run_and_save(
        tmp_path, BENZENE, task="single-point", method="hf", basis="def2-svp", device="gpu",
        uv_vis={"method": "b3lyp", "basis": "def2-svp", "states": 5})
    assert [values[f"Singlet {i}"][0] for i in range(1, 6)] == pytest.approx(
        BENZENE_B3LYP_EV, abs=2e-4)
    assert [values[f"Oscillator strength {i}"][0] for i in (3, 4)] == pytest.approx(
        [0.5926, 0.5926], abs=1e-3)


def check_nmr(parent, molecule, device, method):
    job, values, _ = run_and_save(parent, molecule, task="single-point", method="hf",
                                  basis="def2-svp", device=device,
                                  nmr={"method": method, "basis": "def2-svp"})
    assert job.nmr.device == device
    assert values["NMR ground-state energy"] == [
        pytest.approx(job.nmr.ground_state_energy_hartree, abs=HARTREE)]
    for atom in job.nmr.atoms:
        assert values[f"Shielding {atom.element}{atom.atom + 1}"] == [
            pytest.approx(atom.isotropic_ppm, abs=1e-3)]


@pytest.mark.parametrize("method", ["b3lyp", "hf"])
def test_a_saved_nmr_step_gives_the_jobs_shieldings(tmp_path, water, method):
    check_nmr(tmp_path, water, "cpu", method)


@pytest.mark.gpu
def test_a_saved_gpu_nmr_step_gives_the_jobs_shieldings(tmp_path, water):
    check_nmr(tmp_path, water, "gpu", "b3lyp")


# Transition states and scans -----------------------------------------------------------------

# The guess of tests/engine/test_engine_ts.py.
HCN_GUESS = Molecule.from_xyz("3\nHCN TS guess\nC 0 0 0\nN 1.18 0 0\nH 0.40 1.13 0\n")


def check_transition_state(parent, device, *, irc, tolerance):
    job, values, _ = run_and_save(parent, HCN_GUESS, task="ts", method="hf",
                                       basis="def2-svp", device=device, ts={"irc": irc})
    assert values["Imaginary frequencies"] == [1]
    assert_same_ground_state(job, values, energy=tolerance, property_=1e-3)
    assert_same_vibrations(job, values, frequency=0.5, intensity=0.1, energy=2e-6)
    if irc:
        for end in job.irc.ends:
            assert values[f"IRC {end.direction} end energy"] == [
                pytest.approx(end.optimised_energy_hartree, abs=2e-6)]


@pytest.mark.parametrize("irc", [False, True], ids=["search", "with-irc"])
def test_a_saved_transition_state_search_gives_the_jobs_saddle_point_and_ends(tmp_path, irc):
    check_transition_state(tmp_path, "cpu", irc=irc, tolerance=1e-7)


@pytest.mark.gpu
def test_a_saved_gpu_transition_state_search_gives_the_jobs_saddle_point(tmp_path):
    check_transition_state(tmp_path, "gpu", irc=False, tolerance=1e-6)


def test_a_saved_relaxed_scan_gives_the_energy_of_each_point(tmp_path, water):
    scan = {"coordinates": [{"kind": "distance", "atoms": (1, 2), "start": 0.9, "stop": 1.1,
                             "points": 3}]}
    job, values, _ = run_and_save(tmp_path, water, task="scan", method="hf", basis="def2-svp",
                                  device="cpu", scan=scan)
    assert values["Total energy"] == [pytest.approx(job.energy_hartree, abs=1e-7)]
    assert [values[f"Point {i}"][0] for i in (1, 2, 3)] == pytest.approx(
        [p.energy_hartree for p in job.scan.points], abs=1e-7)


def test_a_saved_optimisation_with_uv_vis_and_nmr_steps_gives_the_jobs_numbers(tmp_path, water):
    job, values, _ = run_and_save(
        tmp_path, water, task="opt", method="hf", basis="def2-svp", device="cpu",
        uv_vis={"method": "cam-b3lyp", "basis": "def2-svp", "states": 3},
        nmr={"method": "b3lyp", "basis": "def2-svp"})
    assert_same_ground_state(job, values, energy=1e-7, property_=1e-4)
    assert values["Singlet 3"] == [pytest.approx(job.excited_states.states[2].energy_ev, abs=1e-4)]
    assert values["Shielding O1"] == [pytest.approx(job.nmr.atoms[0].isotropic_ppm, abs=1e-2)]
