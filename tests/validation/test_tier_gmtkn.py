import io
import math
import tarfile

import pytest

from qchem_workbench.core.molecule import Molecule
from qchem_workbench.validation.gmtkn55 import PublishedResults, Reaction
from qchem_workbench.validation.profiles import PROFILES, GmtknPlan
from qchem_workbench.validation.sources import Source
from qchem_workbench.validation.tier_gmtkn import SubsetData, load_subset, load_subsets, run_plan

NEON = Molecule.from_xyz("1\n\nNe 0.0 0.0 0.0\n")
ENERGIES = {"A": -100.0, "B": -99.999, "C": -100.0005}
REACTIONS = [Reaction(1, ("A", "B"), (-1, 1), 0.60), Reaction(2, ("A", "C"), (-1, 1), -0.30)]
PUBLISHED = PublishedResults("r2SCAN-3c", {1: 0.60, 2: -0.30}, {1: 0.03, 2: -0.01},
                             md=0.01, mad=0.02, rmsd=0.0224)


def _subset():
    return {"SUB": SubsetData("SUB", REACTIONS, {s: NEON.model_copy(update={"name": s})
                                                 for s in "ABC"},
                              {("r2SCAN-3c", "r2SCAN-3c"): PUBLISHED})}


def _answer(make_result, fail=()):
    def answer(spec):
        system = spec.label.split()[0].split("/")[1]
        return None if system in fail else make_result(ENERGIES[system], method="r2scan-3c")
    return answer


PLAN = GmtknPlan("r2scan-3c", None, ("SUB",), published_page="r2SCAN-3c",
                 published_column="r2SCAN-3c")


def test_tier_b_reports_deviations_from_the_reference_values(make_result, fake_runner):
    section = run_plan(fake_runner(_answer(make_result)).run, PLAN, _subset())
    subset = section["subsets"][0]
    assert [r["computed"] for r in subset["reactions"]] == pytest.approx(
        [0.6275094740630558, -0.3137547370315279], abs=1e-9)
    assert subset["b_stats"]["md"] == pytest.approx(0.006877368515763954, abs=1e-9)
    assert subset["b_stats"]["mad"] == pytest.approx(0.020632105547291862, abs=1e-9)
    assert subset["b_stats"]["rmsd"] == pytest.approx(0.021748148818145716, abs=1e-9)
    assert section["pooled_b_stats"]["n"] == 2


def test_tier_a1_passes_reactions_within_0_10_and_a_mad_within_0_02(make_result, fake_runner):
    a1 = run_plan(fake_runner(_answer(make_result)).run, PLAN, _subset())["subsets"][0]["a1"]
    assert (a1["reactions_compared"], a1["reactions_within_tolerance"]) == (2, 2)
    assert a1["computed_mad"] == pytest.approx(0.020632105547291862, abs=1e-9)
    assert a1["mad_difference"] == pytest.approx(0.000632105547291862, abs=1e-9)
    assert a1["passed"] is True


def test_a_failed_system_leaves_its_reactions_uncomputed_and_the_mad_uncompared(
        make_result, fake_runner):
    subset = run_plan(fake_runner(_answer(make_result, fail=("C",))).run, PLAN,
                      _subset())["subsets"][0]
    assert "computed" not in subset["reactions"][1]
    assert subset["failed_systems"][0]["system"] == "C"
    assert subset["complete"] is False
    assert subset["a1"]["passed"] is False
    assert subset["a1"]["note"] == "The subset is incomplete, so its MAD is not compared."


def test_a_plan_with_a_basis_passes_it_to_every_job(make_result, fake_runner):
    runner = fake_runner(_answer(make_result))
    run_plan(runner.run, GmtknPlan("pbe0-d3bj", "def2-tzvp", ("SUB",)), _subset())
    assert [dict(s.calculation)["basis"] for s in runner.specs] == ["def2-tzvp"] * 3
    assert runner.specs[0].label == "SUB/A pbe0-d3bj def2-tzvp"


def _add(tar, name, text):
    data = text.encode()
    info = tarfile.TarInfo(name)
    info.size = len(data)
    tar.addfile(info, io.BytesIO(data))


class FakeFetcher:
    def __init__(self, files):
        self.files = files

    def file(self, source):
        return self.files[source.key]


def test_load_subset_reads_reactions_charges_geometries_and_published_results(tmp_path):
    archive = tmp_path / "SUB.tar"
    with tarfile.open(archive, "w") as tar:
        _add(tar, "SUB/.res", "tmer2_GMTKN A B x -1 1 $w 0.60\n")
        for s in "AB":
            _add(tar, f"SUB/{s}/struc.xyz", "1\n\nNe 0.0 0.0 0.0\n")
    charges = tmp_path / "charges.txt"
    charges.write_text("A 0 1\nB 0 1\n", encoding="utf-8")
    page = tmp_path / "page.html"
    page.write_text("<table><tr><th>#</th><th>Systems</th><th>Stoichiometry</th><th>Ref.</th>"
                    "<th>r2SCAN-3c</th></tr><tr><td>1</td><td>A</td><td>B</td><td>-1</td>"
                    "<td>1</td><td>0.60</td><td>0.05</td></tr><tr><td>MD</td><td>0.05</td></tr>"
                    "<tr><td>MAD</td><td>0.05</td></tr><tr><td>RMSD</td><td>0.05</td></tr>"
                    "</table>", encoding="utf-8")
    keys = {"gmtkn55/SUB.tar": archive, "gmtkn55/CHARGE_MULTIPLICITY_SUB.txt": charges,
            "gmtkn55/results/SUB/r2SCAN-3c.html": page}
    sources = {k: Source(k, "https://example.org/" + k, "0" * 64, "gmtkn55") for k in keys}
    data = load_subset(FakeFetcher(keys), sources, "SUB", {("r2SCAN-3c", "r2SCAN-3c")})
    assert data.reactions == [Reaction(1, ("A", "B"), (-1, 1), 0.6)]
    assert sorted(data.molecules) == ["A", "B"]
    assert data.published[("r2SCAN-3c", "r2SCAN-3c")].reaction_energy_kcal_per_mol(1) == \
        pytest.approx(0.65)


# One reaction whose computed energy is near 0.15 kcal/mol against a reference of 0.0, so a
# published value exactly 0.10 away is representable as a float.
SMALL = [Reaction(1, ("A", "B"), (-1, 1), 0.0)]


def _tier_a1_run(fake_runner, reactions, published, answer):
    subsets = {"SUB": SubsetData("SUB", reactions, {s: NEON.model_copy(update={"name": s})
                                                    for s in "ABC"},
                                 {("r2SCAN-3c", "r2SCAN-3c"): published})}
    return run_plan(fake_runner(answer).run, PLAN, subsets)["subsets"][0]


def _exact_gap(value, gap):
    """A float whose distance from ``value`` is exactly ``gap``."""
    for direction in (math.inf, -math.inf):
        probe = value - gap
        for _ in range(200):
            if value - probe == gap:
                return probe
            probe = math.nextafter(probe, direction)
    raise AssertionError(f"no float lies exactly {gap} from {value}")


def _energy_answer(make_result, delta_kcal):
    energies = {"A": -100.0, "B": -100.0 + delta_kcal / 627.5094740630558, "C": -100.0}
    return lambda spec: make_result(energies[spec.label.split()[0].split("/")[1]],
                                    method="r2scan-3c")


def _page(value, mad):
    return PublishedResults("r2SCAN-3c", {1: 0.0}, {1: value}, 0.0, mad, 0.0)


def _reaction_run(make_result, fake_runner, published_value):
    answer = _energy_answer(make_result, 0.15)
    return _tier_a1_run(fake_runner, SMALL, _page(published_value, 0.0), answer)


def test_a_reaction_exactly_0_10_from_the_published_value_passes(make_result, fake_runner):
    computed = _reaction_run(make_result, fake_runner, 0.0)["reactions"][0]["computed"]
    subset = _reaction_run(make_result, fake_runner, _exact_gap(computed, 0.10))
    assert subset["reactions"][0]["within_a1_tolerance"] is True
    assert subset["reactions"][0]["passed"] is True


def test_a_reaction_beyond_0_10_from_the_published_value_fails_the_subset(make_result,
                                                                          fake_runner):
    computed = _reaction_run(make_result, fake_runner, 0.0)["reactions"][0]["computed"]
    answer = _energy_answer(make_result, 0.15)
    published = _page(computed - 0.15, mad=computed)  # the MAD matches, only the reaction is off
    subset = _tier_a1_run(fake_runner, SMALL, published, answer)
    assert subset["reactions"][0]["within_a1_tolerance"] is False
    assert subset["reactions"][0]["passed"] is False
    assert subset["a1"]["mad_within_tolerance"] is True
    assert subset["a1"]["passed"] is False


def _mad_run(make_result, fake_runner, published_mad):
    # The reaction energy is near 0.03 kcal/mol against a reference of 0.0, and the page's own
    # value equals it, so only the published MAD decides the outcome.
    answer = _energy_answer(make_result, 0.03)
    probe = _tier_a1_run(fake_runner, SMALL, _page(0.0, 0.0), answer)
    computed = probe["reactions"][0]["computed"]
    return _tier_a1_run(fake_runner, SMALL, _page(computed, published_mad), answer)


def test_a_mad_exactly_0_02_from_the_published_mad_passes(make_result, fake_runner):
    computed = _mad_run(make_result, fake_runner, 0.0)["a1"]["computed_mad"]
    subset = _mad_run(make_result, fake_runner, _exact_gap(computed, 0.02))
    assert subset["a1"]["mad_within_tolerance"] is True
    assert subset["a1"]["passed"] is True


def test_a_mad_beyond_0_02_from_the_published_mad_fails_the_subset(make_result, fake_runner):
    subset = _mad_run(make_result, fake_runner, 0.0)
    assert subset["a1"]["mad_within_tolerance"] is False
    assert subset["a1"]["reactions_within_tolerance"] == 1
    assert subset["a1"]["passed"] is False


def test_a_published_page_reference_that_differs_from_the_res_value_sets_the_mad_baseline(
        make_result, fake_runner):
    # The page lists reference 0.70 where the .res file says 0.60. The published reaction energy
    # is 0.70 + (-0.08) = 0.62, and the published MAD is taken against the page's 0.70.
    published = PublishedResults("r2SCAN-3c", {1: 0.70, 2: -0.30}, {1: -0.08, 2: -0.01},
                                 md=0.0, mad=0.0, rmsd=0.0)
    subset = _tier_a1_run(fake_runner, REACTIONS, published, _answer(make_result))
    row = subset["reactions"][0]
    assert row["published_reference"] == 0.70
    assert row["published"] == pytest.approx(0.62)
    assert row["difference_from_published"] == pytest.approx(0.6275094740630558 - 0.62)
    assert subset["a1"]["largest_page_reference_difference"] == pytest.approx(0.10)
    assert subset["a1"]["computed_mad"] == pytest.approx(
        (abs(0.6275094740630558 - 0.70) + abs(-0.3137547370315279 + 0.30)) / 2)


def test_a_completed_result_with_an_unconverged_scf_is_a_failed_system(make_result,
                                                                       fake_runner):
    def answer(spec):
        result = _answer(make_result)(spec)
        if spec.label.startswith("SUB/C"):
            return result.model_copy(update={"scf_converged": False})
        return result
    subset = _tier_a1_run(fake_runner, REACTIONS, PUBLISHED, answer)
    assert subset["failed_systems"] == [
        {"system": "C", "failure": "the C result has scf_converged False"}]
    assert "computed" not in subset["reactions"][1]
    assert subset["a1"]["passed"] is False


def test_a_failed_row_carries_its_reason_and_passed_false(make_result, fake_runner):
    subset = _tier_a1_run(fake_runner, REACTIONS, PUBLISHED, _answer(make_result, fail=("C",)))
    row = subset["reactions"][1]
    assert row["passed"] is False
    assert row["problem"] == ("C: the C job failed: scf_not_converged: "
                              "The SCF did not converge in 100 cycles.")
    assert subset["failed_systems"][0]["failure"] == (
        "the C job failed: scf_not_converged: The SCF did not converge in 100 cycles.")
    assert "problem" not in subset["reactions"][0]


def test_a_job_on_the_cpu_is_not_a_failure_and_the_devices_are_recorded(make_result,
                                                                        fake_runner):
    def answer(spec):
        system = spec.label.split()[0].split("/")[1]
        return make_result(ENERGIES[system], method="r2scan-3c",
                           device="gpu" if system == "A" else "cpu")
    subset = _tier_a1_run(fake_runner, REACTIONS, PUBLISHED, answer)
    assert subset["failed_systems"] == []
    assert subset["complete"] is True
    assert subset["devices"] == {"cpu": 2, "gpu": 1}
    assert subset["system_devices"] == {"A": "gpu", "B": "cpu", "C": "cpu"}


def _three_reaction_subsets():
    reactions = REACTIONS + [Reaction(3, ("A", "B"), (-1, 1), 0.60)]
    published = PublishedResults("r2SCAN-3c", {1: 0.60, 2: -0.30, 3: 0.60},
                                 {1: 0.03, 2: -0.01, 3: 0.03}, 0.0, 0.02, 0.0)
    return {"SUB": SubsetData("SUB", reactions, {s: NEON.model_copy(update={"name": s})
                                                 for s in "ABC"},
                              {("r2SCAN-3c", "r2SCAN-3c"): published})}


def test_a_sliced_subset_says_so_and_compares_against_the_full_reaction_count(
        make_result, fake_runner):
    plan = GmtknPlan("r2scan-3c", None, ("SUB",), published_page="r2SCAN-3c",
                     published_column="r2SCAN-3c", first_reactions=1)
    runner = fake_runner(_answer(make_result))
    subset = run_plan(runner.run, plan, _three_reaction_subsets())["subsets"][0]
    assert subset["sliced"] is True
    assert subset["incomplete_because"] == ["sliced"]
    assert (subset["reactions_total"], subset["reactions_computed"]) == (3, 1)
    assert subset["a1"]["reactions_compared"] == 1
    assert subset["a1"]["reactions_total"] == 3
    assert subset["a1"]["passed"] is False
    assert "only the 1 computed reactions of 3" in subset["note"]


def test_an_incomplete_subset_separates_slicing_from_failed_systems(make_result, fake_runner):
    plan = GmtknPlan("r2scan-3c", None, ("SUB",), published_page="r2SCAN-3c",
                     published_column="r2SCAN-3c", first_reactions=2)
    runner = fake_runner(_answer(make_result, fail=("C",)))
    subset = run_plan(runner.run, plan, _three_reaction_subsets())["subsets"][0]
    assert subset["incomplete_because"] == ["sliced", "failed systems"]


def test_the_smoke_profile_is_incomplete_by_design_and_cannot_pass_a1(make_result, fake_runner):
    plan = PROFILES["smoke"].gmtkn[0]
    assert (plan.subsets, plan.first_reactions) == (("ACONF",), 1)
    reactions = [Reaction(i, ("A", "B"), (-1, 1), 0.0) for i in (1, 2, 3)]
    zeros = {i: 0.0 for i in (1, 2, 3)}
    published = PublishedResults("r2SCAN-3c", zeros, dict(zeros), 0.0, 0.0, 0.0)
    subsets = {"ACONF": SubsetData("ACONF", reactions,
                                   {s: NEON.model_copy(update={"name": s}) for s in "AB"},
                                   {("r2SCAN-3c", "r2SCAN-3c"): published})}
    runner = fake_runner(lambda spec: make_result(-100.0, method="r2scan-3c"))
    subset = run_plan(runner.run, plan, subsets)["subsets"][0]
    assert subset["incomplete_because"] == ["sliced"]
    assert subset["a1"]["passed"] is False
    assert len(runner.specs) == 2


def test_each_profile_covers_the_documented_methods_and_subsets():
    smoke, workstation, full = (PROFILES[n] for n in ("smoke", "workstation", "full"))
    assert [(p.method, p.basis, p.subsets) for p in smoke.gmtkn] == [
        ("r2scan-3c", None, ("ACONF",))]
    expected = [("r2scan-3c", None, 6), ("wb97x-3c", None, 6), ("pbe0-d3bj", "def2-qzvp", 1),
                ("b3lyp-d3bj", "def2-tzvp", 5), ("pbe0-d3bj", "def2-tzvp", 5),
                ("wb97x-v", "def2-tzvp", 5), ("hf", "def2-tzvp", 5)]
    assert [(p.method, p.basis, len(p.subsets)) for p in workstation.gmtkn] == expected
    assert [(p.method, p.basis, len(p.subsets)) for p in full.gmtkn] == [
        (m, b, 6) for m, b, _ in expected]
    assert all("Amino20x4" not in p.subsets for p in workstation.gmtkn[3:])
    assert {(p.published_page, p.published_column) for p in full.gmtkn if p.published_page} == {
        ("r2SCAN-3c", "r2SCAN-3c"), ("PBE0", "D3(BJ)")}


def _bad_page_sources(tmp_path):
    archive = tmp_path / "SUB.tar"
    with tarfile.open(archive, "w") as tar:
        _add(tar, "SUB/.res", "tmer2_GMTKN A B x -1 1 $w 0.60\n")
        for s in "AB":
            _add(tar, f"SUB/{s}/struc.xyz", "1\n\nNe 0.0 0.0 0.0\n")
    charges = tmp_path / "charges.txt"
    charges.write_text("A 0 1\nB 0 1\n", encoding="utf-8")
    page = tmp_path / "page.html"
    page.write_text("<table><tr><th>#</th><th>Systems</th><th>Ref.</th><th>Other</th></tr>"
                    "</table>", encoding="utf-8")
    keys = {"gmtkn55/SUB.tar": archive, "gmtkn55/CHARGE_MULTIPLICITY_SUB.txt": charges,
            "gmtkn55/results/SUB/r2SCAN-3c.html": page}
    sources = {k: Source(k, "https://example.org/" + k, "0" * 64, "gmtkn55") for k in keys}
    return keys, sources


def test_a_parser_error_in_one_subset_fails_that_subset_and_not_the_run(tmp_path, make_result,
                                                                        fake_runner):
    keys, sources = _bad_page_sources(tmp_path)
    subsets = load_subsets(FakeFetcher(keys), sources, ("SUB",), {("r2SCAN-3c", "r2SCAN-3c")})
    runner = fake_runner(_answer(make_result))
    subset = run_plan(runner.run, PLAN, subsets)["subsets"][0]
    assert "has no column 'r2SCAN-3c'" in subset["load_error"]
    assert subset["complete"] is False
    assert subset["a1"]["passed"] is False
    assert subset["reactions"] == []
    assert runner.specs == []


def test_a_missing_source_fails_its_subset_with_the_missing_key(tmp_path):
    subsets = load_subsets(FakeFetcher({}), {}, ("SUB",), set())
    assert "gmtkn55/SUB.tar" in subsets["SUB"].error
