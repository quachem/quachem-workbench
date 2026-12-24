import math
from dataclasses import replace

import pytest

from qchem_workbench.core.calculation import Task
from qchem_workbench.core.methods import METHODS
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.validation.tier_a0 import (
    A0Molecule,
    compare_devices,
    load_a0,
    psi4_molecule,
    psi4_reference_value,
    run_device_comparison,
    run_psi4_comparison,
)

ROWS_CPU = ((0.0, 0.0, 1.0e-6), (0.0, 1.0e-6, -0.5e-6), (0.0, -1.0e-6, -0.5e-6))
ROWS_GPU = ((0.0, 0.0, 1.2e-6), (0.0, 1.0e-6, -0.5e-6), (0.0, -1.0e-6, -0.5e-6))


def test_the_a0_data_lists_ten_molecules_and_eleven_psi4_cases():
    molecules, cases = load_a0()
    assert len(molecules) == 10 and len(cases) == 11
    scf1 = next(c for c in cases if c.id == "scf1")
    assert (scf1.method, scf1.basis, scf1.molecule.elements) == ("hf", "cc-pvqz", ("B", "H"))


def test_psi4_reference_values_come_from_a_variable_a_list_entry_or_an_output_line():
    text = "nucenergy = 2.5 #TEST\nrefSCF = [ -1.0, -2.0 ]\n    Total Energy =   -3.5\n"
    assert psi4_reference_value({"variable": "nucenergy"}, text) == 2.5
    assert psi4_reference_value({"variable": "refSCF", "index": 1}, text) == -2.0
    assert psi4_reference_value({"total_energy_occurrence": 1}, text) == -3.5


def test_devices_that_agree_within_the_spec_tolerances_pass(make_result):
    cpu = make_result(-76.0, task=Task.FREQ, frequencies=[1600.0, 3800.0, 3900.0],
                      gradient=ROWS_CPU)
    gpu = make_result(-76.0 + 3e-12, task=Task.FREQ, device="gpu",
                      frequencies=[1600.004, 3800.0, 3900.0], gradient=ROWS_GPU)
    record = compare_devices(cpu, gpu)
    assert record["energy_difference_hartree"] == pytest.approx(3e-12, rel=1e-3)
    assert record["gradient_difference_hartree_per_bohr"] == pytest.approx(2e-7, rel=1e-6)
    assert record["frequency_difference_cm1"] == pytest.approx(0.004, rel=1e-6)
    assert record["passed"] is True


def test_a_frequency_difference_above_half_a_wavenumber_fails(make_result):
    cpu = make_result(-76.0, task=Task.FREQ, frequencies=[1600.0, 3800.0, 3900.0])
    gpu = make_result(-76.0, task=Task.FREQ, device="gpu", frequencies=[1600.6, 3800.0, 3900.0])
    assert compare_devices(cpu, gpu)["passed"] is False


def test_methods_are_compared_with_the_task_their_cpu_engine_supports(make_result,
                                                                      fake_runner):
    def answer(spec):
        calc = dict(spec.calculation)
        if calc["task"] == "freq":
            return make_result(-1.0, method=calc["method"], task=Task.FREQ,
                               device=calc["device"], frequencies=[1600.0, 3800.0, 3900.0])
        return make_result(-1.0, method=calc["method"], device=calc["device"])

    runner = fake_runner(answer)
    rows, skipped = run_device_comparison(runner.run, [A0Molecule("water", "O")],
                                          ("r2scan-3c", "wb97x-v", "hf"))
    assert [(r["method"], r["task"], r["passed"]) for r in rows] == [
        ("r2scan-3c", "freq", True), ("wb97x-v", "single-point", True), ("hf", "freq", True)]
    assert skipped == []
    assert [dict(s.calculation)["device"] for s in runner.specs] == ["cpu", "gpu"] * 3


def test_a_method_without_a_gpu_path_is_skipped_with_its_reason(make_result, fake_runner,
                                                                 monkeypatch):
    monkeypatch.setitem(METHODS, "wb97x-v", replace(METHODS["wb97x-v"], gpu_enabled=False,
                                                    gpu_source="no GPU path in this test"))
    runner = fake_runner(lambda spec: make_result(-1.0, method="hf",
                                                  device=dict(spec.calculation)["device"]))
    rows, skipped = run_device_comparison(runner.run, [A0Molecule("water", "O")],
                                          ("wb97x-v", "hf"))
    assert [r["method"] for r in rows] == ["hf"]
    assert skipped == [{"method": "wb97x-v", "reason": "no GPU path in this test"}]


def test_a_gpu_job_that_ran_on_the_cpu_is_reported_as_a_failure(make_result, fake_runner):
    runner = fake_runner(lambda spec: make_result(-1.0, method="hf"))
    rows, _ = run_device_comparison(runner.run, [A0Molecule("water", "O")], ("wb97x-v",))
    assert rows[0]["passed"] is False
    assert rows[0]["problem"] == "the gpu job ran on cpu"


@pytest.fixture
def psi4_cases():
    _, cases = load_a0()
    return {c.id: c for c in cases}


SCF1_TEXT = "nucenergy =    2.6458860533     #TEST\nrefenergy =  -25.10354689562797 #TEST\n"
URLS = {"psi4/scf1/input.dat": "https://example.org/scf1",
        "psi4/dft-b3lyp/output.ref": "https://example.org/dft-b3lyp"}


def test_a_hartree_fock_case_passes_when_nuclear_repulsion_and_energy_match(
        psi4_cases, make_result, fake_runner):
    runner = fake_runner(lambda spec: make_result(-25.1035468960, method="hf",
                                                  nuclear=2.6458860546))
    row = run_psi4_comparison(runner.run, [psi4_cases["scf1"]],
                              {"psi4/scf1/input.dat": SCF1_TEXT}, URLS)[0]
    assert row["nuclear_repulsion_difference"] == pytest.approx(1.3e-9, abs=1e-12)
    assert row["energy_difference"] == pytest.approx(3.72e-10, abs=1e-12)
    assert row["passed"] is True
    assert dict(runner.specs[0].calculation) == {"task": "single-point", "method": "hf",
                                                 "basis": "cc-pvqz", "device": "cpu"}


def test_a_hartree_fock_case_fails_when_nuclear_repulsion_is_off_by_2e_8(
        psi4_cases, make_result, fake_runner):
    runner = fake_runner(lambda spec: make_result(-25.10354689562797, method="hf",
                                                  nuclear=2.6458860733))
    row = run_psi4_comparison(runner.run, [psi4_cases["scf1"]],
                              {"psi4/scf1/input.dat": SCF1_TEXT}, URLS)[0]
    assert row["passed"] is False


def test_a_dft_case_compares_the_energy_without_its_dispersion_term(
        psi4_cases, make_result, fake_runner):
    text = ("  Nuclear repulsion =    9.163830145965930\n"
            "    Total Energy =                        -76.4445770970312708\n")
    runner = fake_runner(lambda spec: make_result(-76.4645770970, dispersion=-0.02,
                                                  nuclear=9.1638301460))
    row = run_psi4_comparison(runner.run, [psi4_cases["dft-b3lyp"]],
                              {"psi4/dft-b3lyp/output.ref": text}, URLS)[0]
    assert row["energy_computed"] == pytest.approx(-76.444577097, abs=1e-10)
    assert row["dispersion_removed_hartree"] == -0.02
    assert row["passed"] is True


@pytest.mark.parametrize("method", [m for m, spec in METHODS.items() if spec.has_dispersion])
def test_a_dispersion_corrected_method_without_a_dispersion_term_raises_an_error(
        method, make_result, fake_runner):
    _, cases = load_a0()
    case = replace(next(c for c in cases if c.id == "dft-b3lyp"), method=method)
    runner = fake_runner(lambda spec: make_result(-76.4, method=method, dispersion=None,
                                                  nuclear=9.16))
    with pytest.raises(ValueError, match="dispersion_hartree"):
        run_psi4_comparison(runner.run, [case],
                            {"psi4/dft-b3lyp/output.ref": DFT_TEXT_SHORT}, URLS)


def test_a_method_without_dispersion_may_record_no_dispersion_term(
        psi4_cases, make_result, fake_runner):
    runner = fake_runner(lambda spec: make_result(-25.10354689562797, method="hf",
                                                  nuclear=2.6458860546))
    row = run_psi4_comparison(runner.run, [psi4_cases["scf1"]],
                              {"psi4/scf1/input.dat": SCF1_TEXT}, URLS)[0]
    assert row["dispersion_removed_hartree"] == 0.0


DFT_TEXT_SHORT = "  Nuclear repulsion = 9.16\n    Total Energy = -76.4\n"


def test_the_a0_data_lists_the_gradient_check_for_both_dft_cases(psi4_cases):
    for case_id in ("dft-b3lyp", "dft-custom-hybrid-pbe0"):
        assert psi4_cases[case_id].nuclear_repulsion == {"output_nuclear_repulsion_occurrence": 1}


def test_a_nuclear_repulsion_reference_can_come_from_an_output_line():
    text = "  Nuclear repulsion =    9.163830145965930\n  Nuclear repulsion =    1.0\n"
    spec = {"output_nuclear_repulsion_occurrence": 2}
    assert psi4_reference_value(spec, text) == 1.0


def test_a_dft_case_fails_when_its_nuclear_repulsion_is_off_by_2e_8(
        psi4_cases, make_result, fake_runner):
    text = ("  Nuclear repulsion =    9.163830145965930\n"
            "    Total Energy =                        -76.4445770970312708\n")
    runner = fake_runner(lambda spec: make_result(-76.4645770970, dispersion=-0.02,
                                                  nuclear=9.1638301660))
    row = run_psi4_comparison(runner.run, [psi4_cases["dft-b3lyp"]],
                              {"psi4/dft-b3lyp/output.ref": text}, URLS)[0]
    assert row["passed"] is False


def test_a_psi4_job_that_ran_on_the_gpu_is_reported_as_a_failure(
        psi4_cases, make_result, fake_runner):
    runner = fake_runner(lambda spec: make_result(-25.1035468960, method="hf", device="gpu",
                                                  nuclear=2.6458860546))
    row = run_psi4_comparison(runner.run, [psi4_cases["scf1"]],
                              {"psi4/scf1/input.dat": SCF1_TEXT}, URLS)[0]
    assert row["passed"] is False
    assert row["problem"] == "the cpu job ran on gpu"


def test_a_failed_job_reports_its_failure_reason_and_message(
        psi4_cases, fake_runner):
    runner = fake_runner(lambda spec: None)
    row = run_psi4_comparison(runner.run, [psi4_cases["scf1"]],
                              {"psi4/scf1/input.dat": SCF1_TEXT}, URLS)[0]
    assert row["passed"] is False
    assert row["problem"] == ("the cpu job failed: scf_not_converged: "
                              "The SCF did not converge in 100 cycles.")


def test_a_failed_device_job_reports_its_failure_reason_and_message(fake_runner):
    runner = fake_runner(lambda spec: None)
    rows, _ = run_device_comparison(runner.run, [A0Molecule("water", "O")], ("wb97x-v",))
    assert rows[0]["passed"] is False
    assert rows[0]["problem"].startswith("the cpu job failed: scf_not_converged: The SCF did")


@pytest.mark.parametrize("field", ["scf_converged", "optimisation_converged"])
def test_a_completed_result_that_did_not_converge_fails_with_that_reason(
        field, psi4_cases, make_result, fake_runner):
    runner = fake_runner(lambda spec: make_result(-25.1035468960, method="hf", nuclear=2.6458860546)
                         .model_copy(update={field: False}))
    row = run_psi4_comparison(runner.run, [psi4_cases["scf1"]],
                              {"psi4/scf1/input.dat": SCF1_TEXT}, URLS)[0]
    assert row["passed"] is False
    assert field in row["problem"]


def test_a_device_comparison_fails_when_a_result_did_not_converge(make_result, fake_runner):
    runner = fake_runner(lambda spec: make_result(-1.0, method="hf", device=dict(
        spec.calculation)["device"]).model_copy(update={"scf_converged": False}))
    rows, _ = run_device_comparison(runner.run, [A0Molecule("water", "O")], ("wb97x-v",))
    assert rows[0]["passed"] is False and "scf_converged" in rows[0]["problem"]


def test_a_frequency_comparison_fails_when_a_device_returned_no_vibrations(
        make_result, fake_runner):
    def answer(spec):
        device = dict(spec.calculation)["device"]
        if device == "cpu":
            return make_result(-1.0, method="hf", task=Task.FREQ, frequencies=[1600.0])
        return make_result(-1.0, method="hf", task=Task.FREQ, device="gpu")

    rows, _ = run_device_comparison(fake_runner(answer).run, [A0Molecule("water", "O")], ("hf",))
    assert rows[0]["passed"] is False
    assert rows[0]["problem"] == "the gpu result has no vibrations"


def test_a_gradient_with_a_different_atom_count_fails_the_row_and_the_run_goes_on(
        make_result, fake_runner):
    two_atoms = ((0.0, 0.0, 1.0e-6), (0.0, 1.0e-6, -0.5e-6))
    bh = Molecule.from_xyz("2\nBH\nB 0.0 0.0 0.0\nH 0.0 0.0 1.0\n", name="BH")

    def answer(spec):
        device = dict(spec.calculation)["device"]
        if device == "gpu" and spec.label.startswith("water"):
            return make_result(-1.0, method="hf", task=Task.FREQ, device=device, molecule=bh,
                               frequencies=[1600.0, 3800.0, 3900.0], gradient=two_atoms)
        return make_result(-1.0, method="hf", task=Task.FREQ, device=device,
                           frequencies=[1600.0, 3800.0, 3900.0], gradient=ROWS_CPU)

    rows, _ = run_device_comparison(
        fake_runner(answer).run, [A0Molecule("water", "O"), A0Molecule("ammonia", "N")],
        ("hf",))
    assert [r["passed"] for r in rows] == [False, True]
    assert "3 atoms" in rows[0]["problem"] and "2 atoms" in rows[0]["problem"]


def test_a_different_number_of_frequencies_fails_the_row_and_states_both_counts(
        make_result, fake_runner):
    def answer(spec):
        device = dict(spec.calculation)["device"]
        freqs = [1600.0, 3800.0] if device == "gpu" else [1600.0, 3800.0, 3900.0]
        return make_result(-1.0, method="hf", task=Task.FREQ, device=device, frequencies=freqs)

    rows, _ = run_device_comparison(fake_runner(answer).run, [A0Molecule("water", "O")], ("hf",))
    assert rows[0]["passed"] is False
    assert "3 frequencies" in rows[0]["problem"] and "2 frequencies" in rows[0]["problem"]


def test_frequencies_are_compared_in_ascending_order_with_imaginary_modes_first(make_result):
    cpu = make_result(-76.0, task=Task.FREQ, frequencies=[-120.0, 1600.0, 3800.0])
    gpu = make_result(-76.0, task=Task.FREQ, device="gpu", frequencies=[3800.0, -120.1, 1600.0])
    record = compare_devices(cpu, gpu)
    assert record["frequency_difference_cm1"] == pytest.approx(0.1)
    assert record["passed"] is True


PYSCF_BOHR = 0.52917721092  # PySCF 2.15.1's constant, which the engine uses
ATOMIC_NUMBER = {"H": 1, "B": 5, "O": 8, "Ne": 10}


def _nuclear_repulsion_with_pyscf_bohr(molecule) -> float:
    atoms = list(zip(molecule.elements, molecule.coordinates_angstrom, strict=True))
    return sum(ATOMIC_NUMBER[a[0]] * ATOMIC_NUMBER[b[0]] * PYSCF_BOHR / math.dist(a[1], b[1])
               for i, a in enumerate(atoms) for b in atoms[:i])


def test_the_dft_b3lyp_water_geometry_reproduces_psi4s_nuclear_repulsion_to_1e_9(psi4_cases):
    # 9.163830145965930 is the "Nuclear repulsion =" value of Psi4's dft-b3lyp output.ref.
    case = psi4_cases["dft-b3lyp"]
    assert case.bohr_angstrom == 0.52917720859
    assert _nuclear_repulsion_with_pyscf_bohr(case.molecule) == pytest.approx(
        9.163830145965930, abs=1e-9)


def test_the_scf1_geometry_reproduces_the_test_inputs_nuclear_repulsion_to_1e_9(psi4_cases):
    case = psi4_cases["scf1"]
    assert case.bohr_angstrom == 0.52917721067
    assert _nuclear_repulsion_with_pyscf_bohr(case.molecule) == pytest.approx(
        2.6458860533, abs=1e-9)


def test_every_psi4_case_records_the_bohr_constant_its_reference_used(psi4_cases):
    constants = {c.id: c.bohr_angstrom for c in psi4_cases.values()}
    assert set(constants.values()) == {0.52917721067, 0.52917720859}
    assert [i for i, v in constants.items() if v == 0.52917720859] == ["dft-b3lyp"]


def test_a_psi4_geometry_in_bohr_is_converted_with_the_engines_constant():
    molecule = psi4_molecule("2\nH2\nH 0.0 0.0 0.0\nH 0.0 0.0 1.4\n", "bohr", 0.52917721067,
                             "h2")
    assert molecule.coordinates_angstrom[1][2] == pytest.approx(1.4 * PYSCF_BOHR, rel=1e-15)
