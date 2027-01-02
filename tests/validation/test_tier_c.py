import pytest

from qchem_workbench.core.calculation import Task
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import Thermochemistry
from qchem_workbench.validation.cccbdb import (
    ExperimentalBand,
    ExperimentalDipole,
    ExperimentalGeometry,
    InternalCoordinate,
)
from qchem_workbench.validation.fetch import ChecksumMismatch
from qchem_workbench.validation.shimanouchi import FrequencyMolecule, Fundamental
from qchem_workbench.validation.tier_c import (
    CccbdbData,
    compare_bands,
    entropy_at_1_bar,
    load_cccbdb,
    load_published_factors,
    run_method,
)

from .test_cccbdb_and_geometry import GEOMETRY_HTML, PROPERTIES_HTML

WATER_COORDS = ((0.0, 0.0, 0.12), (0.0, 0.76, -0.48), (0.0, -0.76, -0.48))
GEOMETRY = ExperimentalGeometry(
    "Release 22 (May 2022)", ("O", "H", "H"), WATER_COORDS,
    (InternalCoordinate("rOH", "distance", 0.96, (1, 2), "2000Abc", "re"),))
DIPOLE = ExperimentalDipole("Release 22 (May 2022)", 1.9, "2000Abc", "MW")
WATER = FrequencyMolecule("water", "Water", "H2O", "7732185", None, 4, 18, (
    Fundamental(1, 3657.0, "A"), Fundamental(2, 1595.0, "A"), Fundamental(3, 3756.0, "A")))


def _data(geometry=GEOMETRY):
    return CccbdbData({"water": geometry}, {"water": DIPOLE}, {})


def _answer(make_result, frequencies):
    def answer(spec):
        start = spec.molecule if isinstance(spec.molecule, Molecule) else None
        return make_result(-76.0, method=dict(spec.calculation)["method"], task=Task.OPT_FREQ,
                           molecule=start, frequencies=frequencies, dipole=(0.0, 0.0, 1.95))
    return answer


def test_tier_c_fits_a_scale_factor_and_compares_dipole_and_geometry(make_result, fake_runner):
    runner = fake_runner(_answer(make_result, [1650.0, 3830.0, 3940.0]))
    section = run_method(runner.run, "b3lyp-d3bj", [WATER], _data(), [])
    assert section["fit"]["factor"] == pytest.approx(0.955087346194744, abs=1e-12)
    assert section["fit"]["relative_factor"] == pytest.approx(0.9581914813377725, abs=1e-12)
    assert section["unscaled_stats_cm1"]["md"] == pytest.approx(137.33333333333334)
    assert section["scaled_stats_cm1"]["rmsd"] == pytest.approx(11.77035654642785, abs=1e-9)
    record = section["molecules"][0]
    assert [(m["n"], m["harmonic"]) for m in record["modes"]] == [
        (1, 3830.0), (2, 1650.0), (3, 3940.0)]
    assert record["dipole"]["deviation"] == pytest.approx(0.05, abs=1e-12)
    assert record["geometry"][0]["deviation"] == pytest.approx(0.008297474952816408, abs=1e-12)
    assert section["dipole_stats_debye"]["n"] == 1
    assert dict(runner.specs[0].calculation) == {"task": "opt-freq", "method": "b3lyp-d3bj",
                                                 "device": "auto"}


def test_a_result_that_is_not_a_minimum_is_listed_and_left_out_of_the_fit(make_result,
                                                                          fake_runner):
    runner = fake_runner(_answer(make_result, [-150.0, 3830.0, 3940.0]))
    section = run_method(runner.run, "b3lyp-d3bj", [WATER], _data(), [])
    assert section["not_minimum"] == ["water"]
    assert "fit" not in section


def test_a_molecule_without_cccbdb_coordinates_starts_from_its_smiles(make_result, fake_runner):
    methylamine = FrequencyMolecule("methylamine", "Methylamine", "CH3NH2", "74895", "CN", 114, 75,
                                    WATER.modes)
    data = CccbdbData({"methylamine": ExperimentalGeometry("Release 22 (May 2022)", (), (), ())},
                      {"methylamine": None}, {})
    runner = fake_runner(lambda spec: None)
    section = run_method(runner.run, "hf", [methylamine], data, [])
    assert runner.specs[0].molecule == "CN"
    assert section["molecules"][0]["started_from"] == "SMILES"


def test_published_factors_are_matched_by_method_and_basis(make_result, fake_runner):
    section = run_method(fake_runner(lambda spec: None).run, "b3lyp-d3bj", [WATER], _data(),
                         load_published_factors())
    assert [p["factor"] for p in section["published_factors"]] == [0.9671]


class FakePages:
    def __init__(self, tmp_path, geometry_html=GEOMETRY_HTML):
        self.tmp_path, self.geometry_html = tmp_path, geometry_html

    def page(self, url, key):
        path = self.tmp_path / key.replace("/", "_")
        path.write_text(self.geometry_html if "expgeom" in key else PROPERTIES_HTML,
                        encoding="utf-8")
        return path


def test_load_cccbdb_records_checksums_and_then_holds_the_pages_to_them(tmp_path):
    data = load_cccbdb(FakePages(tmp_path), [WATER], {}, update_lock=True)
    assert sorted(data.checksums) == [
        "bands-7732185", "dipole-7732185", "entropy-7732185", "geometry-7732185"]
    again = load_cccbdb(FakePages(tmp_path), [WATER], data.checksums, update_lock=False)
    assert again.dipoles["water"].total_debye == 1.9
    changed = FakePages(tmp_path, GEOMETRY_HTML.replace("0.96", "0.97"))
    with pytest.raises(ChecksumMismatch, match="geometry-7732185"):
        load_cccbdb(changed, [WATER], data.checksums, update_lock=False)


def test_load_cccbdb_rejects_a_transcription_whose_mode_count_does_not_fit_the_atoms(tmp_path):
    four = FrequencyMolecule("water", "Water", "H2O", "7732185", None, 4, 18,
                             WATER.modes + (Fundamental(4, 100.0, "A"),))
    with pytest.raises(ValueError, match="give 3 modes, but the Shimanouchi transcription has 4"):
        load_cccbdb(FakePages(tmp_path), [four], {}, update_lock=True)


def test_load_cccbdb_refuses_a_page_of_another_molecule_with_as_many_atoms(tmp_path):
    sulfide = FrequencyMolecule("hydrogen-sulfide", "Hydrogen sulfide", "H2S", "7783064", None,
                                6, 19, WATER.modes)
    with pytest.raises(ValueError, match="CAS 7783064 gives the atoms .*O.*, not H2S"):
        load_cccbdb(FakePages(tmp_path), [sulfide], {}, update_lock=True)


def test_a_failed_job_is_a_failed_system_with_its_reason(fake_runner):
    section = run_method(fake_runner(lambda spec: None).run, "hf", [WATER], _data(), [])
    record = section["molecules"][0]
    assert record["status"] == "failed"
    assert record["problems"] == [
        "the water hf job failed: scf_not_converged: The SCF did not converge in 100 cycles."]
    assert section["failed"] == ["water"]
    assert "fit" not in section


def test_an_unconverged_optimisation_is_a_failed_system_and_stays_out_of_the_fit(
        make_result, fake_runner):
    def answer(spec):
        result = _answer(make_result, [1650.0, 3830.0, 3940.0])(spec)
        return result.model_copy(update={"optimisation_converged": False})
    section = run_method(fake_runner(answer).run, "hf", [WATER], _data(), [])
    assert section["molecules"][0]["problems"] == [
        "the water hf result has optimisation_converged False"]
    assert section["failed"] == ["water"]
    assert "fit" not in section


def test_a_mode_count_mismatch_fails_its_row_and_not_the_run(make_result, fake_runner):
    runner = fake_runner(_answer(make_result, [1650.0, 3830.0]))
    section = run_method(runner.run, "hf", [WATER, WATER], _data(), [])
    assert len(section["molecules"]) == 2
    assert "2 computed frequencies but 3 fundamentals" in (
        section["molecules"][0]["frequency_problem"])
    assert "modes" not in section["molecules"][0]
    assert "fit" not in section


def test_the_device_each_system_ran_on_is_recorded(make_result, fake_runner):
    runner = fake_runner(_answer(make_result, [1650.0, 3830.0, 3940.0]))
    section = run_method(runner.run, "hf", [WATER], _data(), [])
    assert section["molecules"][0]["device"] == "cpu"


def test_a_non_minimum_leaves_its_dipole_and_geometry_out_of_the_statistics(make_result,
                                                                           fake_runner):
    runner = fake_runner(_answer(make_result, [-150.0, 3830.0, 3940.0]))
    section = run_method(runner.run, "hf", [WATER], _data(), [])
    record = section["molecules"][0]
    assert record["is_minimum"] is False
    assert "has an imaginary frequency" in record["not_minimum_reason"]
    assert "modes" not in record and "dipole" not in record and "geometry" not in record
    assert section["dipole_stats_debye"] is None


def test_the_chemist_flags_on_allene_and_carbon_dioxide_reach_the_mode_records(
        make_result, fake_runner):
    allene = FrequencyMolecule("allene", "Allene", "C3H4", "463490", "C=C=C", 178, 123, (
        Fundamental(1, 3015.0, "A"), Fundamental(2, 1443.0, "A"), Fundamental(3, 1073.0, "A"),
        Fundamental(4, 865.0, "C")))
    data = CccbdbData({"allene": ExperimentalGeometry("r", (), (), ())}, {"allene": None}, {})
    runner = fake_runner(_answer(make_result, [900.0, 1100.0, 1500.0, 3100.0]))
    section = run_method(runner.run, "hf", [allene], data, [])
    flagged = {m["n"]: m["flag"] for m in section["molecules"][0]["modes"] if m["flag"]}
    assert list(flagged) == [4]
    assert "IR-inactive" in flagged[4]


def test_a_mode_count_mismatch_is_listed_in_the_section(make_result, fake_runner):
    runner = fake_runner(_answer(make_result, [1650.0, 3830.0]))
    section = run_method(runner.run, "hf", [WATER], _data(), [])
    assert section["count_mismatch"] == ["water"]
    assert section["failed"] == [] and section["not_minimum"] == []


def test_the_flagged_carbon_dioxide_mode_carries_its_flag_and_stays_in_the_fit(
        make_result, fake_runner):
    co2 = FrequencyMolecule("carbon-dioxide", "Carbon dioxide", "CO2", "124389", "O=C=O", 58, 47, (
        Fundamental(1, 1333.0, "C", note="FR"), Fundamental(2, 667.0, "A", deg=2),
        Fundamental(3, 2349.0, "A")))
    data = CccbdbData({"carbon-dioxide": ExperimentalGeometry("r", (), (), ())},
                      {"carbon-dioxide": None}, {})
    runner = fake_runner(_answer(make_result, [650.0, 650.0, 1370.0, 2400.0]))
    section = run_method(runner.run, "hf", [co2], data, [])
    modes = {m["n"]: m for m in section["molecules"][0]["modes"]}
    assert "Fermi-resonance" in modes[1]["flag"]
    assert modes[1]["included"] is True
    assert modes[2]["flag"] is None
    assert "fit" in section


def test_the_flagged_allene_mode_stays_in_the_fit(make_result, fake_runner):
    allene = FrequencyMolecule("allene", "Allene", "C3H4", "463490", "C=C=C", 178, 123, (
        Fundamental(1, 3015.0, "A"), Fundamental(2, 1443.0, "A"), Fundamental(3, 1073.0, "A"),
        Fundamental(4, 865.0, "C")))
    data = CccbdbData({"allene": ExperimentalGeometry("r", (), (), ())}, {"allene": None}, {})
    runner = fake_runner(_answer(make_result, [900.0, 1100.0, 1500.0, 3100.0]))
    section = run_method(runner.run, "hf", [allene], data, [])
    mode4 = next(m for m in section["molecules"][0]["modes"] if m["n"] == 4)
    assert mode4["included"] is True and mode4["flag"]
    assert section["fit"]["n"] == 4


def test_an_entropy_at_1_atm_is_converted_to_1_bar():
    # 7.19e-5 hartree/K is 188.7734 J/(mol K); moving from 101325 Pa to 1 bar adds
    # 8.314462618 ln(1.01325) = 0.1094 J/(mol K).
    thermo = Thermochemistry(temperature_k=298.15, pressure_pa=101325.0, zpe_hartree=0.02,
                             enthalpy_hartree=-76.0, gibbs_hartree=-76.02,
                             entropy_hartree_per_k=7.19e-5, point_group="C2v", symmetry_number=2)
    assert entropy_at_1_bar(thermo) == pytest.approx(188.8829, abs=1e-4)


def _band(symmetry, cm1, intensity):
    return ExperimentalBand(symmetry, cm1, intensity, "1982vibint")


def test_a_degenerate_bands_intensity_is_the_sum_over_its_computed_modes():
    # Methane: the T2 modes are three computed modes each, and A1 and E have no intensity.
    bands = (_band("A1", 2917.0, None), _band("E", 1534.0, None), _band("T2", 3019.0, 69.7),
             _band("T2", 1306.0, 33.4))
    rows = compare_bands(bands, [1350.0] * 3 + [1580.0] * 2 + [3040.0] + [3160.0] * 3,
                         [10.0] * 3 + [0.0] * 3 + [20.0] * 3)
    assert [(r["bands"], r["reference"], r["computed"]) for r in rows] == [
        (["T2 1306"], 33.4, 30.0), (["T2 3019"], 69.7, 60.0)]


def test_close_bands_are_compared_as_one_sum_so_their_order_does_not_matter():
    bands = (_band("A1", 1464.0, 3.4), _band("E", 1467.0, 6.0))
    [row] = compare_bands(bands, [1500.0, 1500.0, 1510.0], [3.0, 3.0, 4.0])
    assert (row["reference"], row["computed"]) == (pytest.approx(9.4), pytest.approx(10.0))


def test_a_group_with_an_allowed_band_that_was_not_measured_is_not_compared():
    assert compare_bands((_band("A1", 1464.0, 3.4), _band("B1", 1467.0, None)),
                         [1500.0, 1510.0], [3.0, 4.0]) == []
    # A g species is forbidden, so its missing intensity does not matter.
    assert len(compare_bands((_band("B2u", 3105.0, 24.9), _band("B1g", 3103.0, None)),
                             [3200.0, 3210.0], [0.0, 22.0])) == 1


def test_a_page_whose_bands_do_not_add_up_to_the_computed_modes_gives_no_comparison():
    assert compare_bands((_band("A1", 1464.0, 3.4),), [1500.0, 1510.0], [3.0, 4.0]) == []
