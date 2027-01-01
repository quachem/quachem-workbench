import hashlib
import io
import math
import tarfile
import tomllib
from dataclasses import replace

import pytest

from qchem_workbench.core.molecule import Molecule
from qchem_workbench.validation.gmtkn55 import (
    HARTREE_TO_KCAL_PER_MOL,
    PageErratum,
    PublishedResults,
    Reaction,
    load_page_errata,
)
from qchem_workbench.validation.profiles import PROFILES, GmtknPlan
from qchem_workbench.validation.report import SUBSET_REFERENCES_FILE, report_problems
from qchem_workbench.validation.sources import Source
from qchem_workbench.validation.tier_gmtkn import (
    SubsetData,
    closed_shell_reactions,
    load_subset,
    load_subsets,
    rescore_a1,
    run_plan,
)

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
    assert data.published[("r2SCAN-3c", "r2SCAN-3c")].reaction_energy_kcal_per_mol(
        data.reactions[0]) == pytest.approx(0.65)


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


# Rows copied from the GMTKN55 r2SCAN-3c results pages, with the reference values of the same
# reactions from the subsets' .res files. The maintainers corrected both pages on 2026-11-30
# after this project's report. ACONF_ROWS and AMINO_ROWS come from the corrected pages
# (ACONF SHA-256 c5442430...2b0e, Amino20x4 SHA-256 92bdc437...b0b1). The *_BEFORE_2026_11_30
# rows come from the pages downloaded on 2026-11-28 (ACONF SHA-256 329b6aa0...e3a5, Amino20x4
# SHA-256 88c98251...83bf2): the ACONF "Ref." column then held the r2SCAN-3c results, and the
# Amino20x4 page printed -0.92 for reaction 1, so those rows test the suite's handling of a
# "Ref." column with method results and of a recorded page erratum. Each extract prints the
# MD, MAD and RMSD of its own rows, rounded as the pages round them.
ACONF_RES = ("tmer2_GMTKN P_TT P_GG    x   -1 1   $w 0.961\n"
             "tmer2_GMTKN H_ttt H_x+g-x+ x -1 1   $w 4.925\n")
ACONF_ROWS = (("3", "P_TT", "P_GG", "0.961", "-0.13"),
              ("15", "H_ttt", "H_x+g-x+", "4.925", "0.21"))
ACONF_ROWS_BEFORE_2026_11_30 = (("3", "P_TT", "P_GG", "0.84", "-0.13"),
                                ("15", "H_ttt", "H_x+g-x+", "5.13", "0.21"))
AMINO_RES = ("tmer2_GMTKN ALA_xag ALA_xac x -1 1  $1  1.169\n"
             "tmer2_GMTKN ALA_xag ALA_xak x -1 1  $1  3.049\n")
AMINO_ROWS = (("1", "ALA_xag", "ALA_xac", "1.169", "-0.02"),
              ("2", "ALA_xag", "ALA_xak", "3.049", "-0.35"))
AMINO_ROWS_BEFORE_2026_11_30 = (("1", "ALA_xag", "ALA_xac", "1.169", "-0.92"),
                                ("2", "ALA_xag", "ALA_xak", "3.049", "-0.35"))


def _results_page(rows, md, mad, rmsd):
    cells = "".join(f"<tr align=right><td> {i} </td><td> {a} </td><td> {b} </td><td> -1 </td>"
                    f"<td>1 </td><td> {ref} </td><td> {dev} </td></tr>"
                    for i, a, b, ref, dev in rows)
    summary = "".join(f"<tr align=right><td> {label} </td><td></td><td></td><td></td><td></td>"
                      f"<td></td><td> {value} </td></tr>"
                      for label, value in (("MD", md), ("MAD", mad), ("RMSD", rmsd)))
    return ("<table><tr><th> # </th><th colspan=\"2\"> Systems </th><th colspan=\"2\"> "
            "Stoichiometry </th><th> Ref. </th><th> r2SCAN-3c</th></tr>"
            + cells + summary + "</table>")


def _page_sources(tmp_path, res, rows, summary):
    systems = sorted({name for row in rows for name in row[1:3]})
    archive = tmp_path / "SUB.tar"
    with tarfile.open(archive, "w") as tar:
        _add(tar, "SUB/.res", "w=$1\n" + res)
        for s in systems:
            _add(tar, f"SUB/{s}/struc.xyz", "1\n\nNe 0.0 0.0 0.0\n")
    charges = tmp_path / "charges.txt"
    charges.write_text("".join(f"{s} 0 1\n" for s in systems), encoding="utf-8")
    page = tmp_path / "page.html"
    page.write_text(_results_page(rows, *summary), encoding="utf-8")
    keys = {"gmtkn55/SUB.tar": archive, "gmtkn55/CHARGE_MULTIPLICITY_SUB.txt": charges,
            "gmtkn55/results/SUB/r2SCAN-3c.html": page}
    sources = {k: Source(k, "https://example.org/" + k, "0" * 64, "gmtkn55") for k in keys}
    return FakeFetcher(keys), sources


def _kcal_answer(make_result, kcal_by_system):
    """Energies that put each system kcal_by_system[s] kcal/mol above -100 hartree."""
    return lambda spec: make_result(
        -100.0 + kcal_by_system[spec.label.split()[0].split("/")[1]] / HARTREE_TO_KCAL_PER_MOL,
        method="r2scan-3c")


def test_a_ref_column_that_holds_the_method_results_is_recognised_and_the_res_values_are_used(
        tmp_path, make_result, fake_runner):
    fetcher, sources = _page_sources(tmp_path, ACONF_RES, ACONF_ROWS_BEFORE_2026_11_30,
                                     ("0.04", "0.17", "0.17"))
    data = load_subset(fetcher, sources, "SUB", {("r2SCAN-3c", "r2SCAN-3c")}, errata=[])
    published = data.published[("r2SCAN-3c", "r2SCAN-3c")]
    assert published.reference_column == "method-results"
    # The workbench gives the r2SCAN-3c values the page's "Ref." column shows.
    answer = _kcal_answer(make_result, {"P_TT": 0.0, "P_GG": 0.84, "H_ttt": 0.0,
                                        "H_x+g-x+": 5.13})
    subset = run_plan(fake_runner(answer).run, PLAN, {"SUB": data})["subsets"][0]
    first, last = subset["reactions"]
    assert first["published"] == pytest.approx(0.961 - 0.13, abs=1e-12)  # .res + deviation
    assert last["published"] == pytest.approx(4.925 + 0.21, abs=1e-12)
    assert (first["page_reference"], last["page_reference"]) == (0.84, 5.13)
    assert first["difference_from_published"] == pytest.approx(0.84 - 0.831, abs=1e-9)
    assert last["difference_from_published"] == pytest.approx(5.13 - 5.135, abs=1e-9)
    a1 = subset["a1"]
    assert a1["page_reference_column"] == "method-results"
    assert a1["largest_page_reference_difference"] == pytest.approx(0.205, abs=1e-12)
    assert a1["computed_mad"] == pytest.approx((0.121 + 0.205) / 2, abs=1e-9)
    assert (a1["reactions_within_tolerance"], a1["passed"]) == (2, True)


def test_a_ref_column_that_fits_no_known_pattern_fails_its_subset_and_names_the_rows(tmp_path):
    # ACONF reaction 3 differs from .res by its deviation, and Amino20x4 reaction 2 matches .res
    # with a deviation of -0.35, so neither pattern holds for the whole page.
    rows = (ACONF_ROWS_BEFORE_2026_11_30[0], AMINO_ROWS[1])
    res = ("tmer2_GMTKN P_TT P_GG    x   -1 1   $w 0.961\n"
           "tmer2_GMTKN ALA_xag ALA_xak x -1 1  $1  3.049\n")
    fetcher, sources = _page_sources(tmp_path, res, rows, ("-0.24", "0.24", "0.26"))
    failure = load_subsets(fetcher, sources, ("SUB",), {("r2SCAN-3c", "r2SCAN-3c")},
                           errata=[])["SUB"]
    assert failure.error == (
        "ValueError: gmtkn55/results/SUB/r2SCAN-3c.html: the \"Ref.\" column differs from the "
        ".res reference values in a pattern the suite does not know. The column does not match "
        ".res to within 0.005 kcal/mol, and on 1 of 2 rows the difference is not the page's "
        "deviation to within 0.01 kcal/mol (reaction 2: Ref. 3.049, .res 3.049, deviation "
        "-0.35), so the suite cannot tell what the page's deviations are measured from")


def _amino_erratum(page_sha256):
    return PageErratum("SUB", "r2SCAN-3c", "r2SCAN-3c", 1, -0.92, "https://example.org/page",
                       page_sha256, "The summary rows contradict the cell.", "MAD 0.20")


def test_a_reaction_named_by_a_page_erratum_is_left_out_of_a1_and_kept_in_tier_b_and_the_mad(
        tmp_path, make_result, fake_runner):
    fetcher, sources = _page_sources(tmp_path, AMINO_RES, AMINO_ROWS_BEFORE_2026_11_30,
                                     ("-0.18", "0.18", "0.25"))
    page_sha256 = hashlib.sha256((tmp_path / "page.html").read_bytes()).hexdigest()
    data = load_subset(fetcher, sources, "SUB", {("r2SCAN-3c", "r2SCAN-3c")},
                       errata=[_amino_erratum(page_sha256)])
    # Reaction 1 is the workbench's 1.156 kcal/mol; reaction 2 is 0.02 above the page's value.
    answer = _kcal_answer(make_result, {"ALA_xag": 0.0, "ALA_xac": 1.156, "ALA_xak": 2.719})
    plan = run_plan(fake_runner(answer).run, PLAN, {"SUB": data})
    subset = plan["subsets"][0]
    first = subset["reactions"][0]
    assert first["a1_excluded"] == "The summary rows contradict the cell."
    assert "within_a1_tolerance" not in first and "passed" not in first
    assert first["deviation"] == pytest.approx(1.156 - 1.169, abs=1e-9)
    assert subset["b_stats"]["n"] == 2
    a1 = subset["a1"]
    assert a1["reactions_excluded"] == [{"index": 1, "page_deviation": -0.92,
                                         "reason": "The summary rows contradict the cell."}]
    assert (a1["reactions_compared"], a1["reactions_within_tolerance"]) == (1, 1)
    assert a1["computed_mad"] == pytest.approx((0.013 + 0.33) / 2, abs=1e-9)
    assert a1["passed"] is True
    results = {"tiers": {"gmtkn": {"a1_scoring": 2, "plans": [plan]}}}
    assert report_problems(results) == ([], [
        "Tier A1/B r2scan-3c/own basis, SUB: reaction 1 is left out of the A1 comparison. "
        "The summary rows contradict the cell."])


def test_a_page_erratum_for_a_page_with_another_checksum_fails_its_subset(tmp_path):
    fetcher, sources = _page_sources(tmp_path, AMINO_RES, AMINO_ROWS_BEFORE_2026_11_30,
                                     ("-0.18", "0.18", "0.25"))
    page_sha256 = hashlib.sha256((tmp_path / "page.html").read_bytes()).hexdigest()
    failure = load_subsets(fetcher, sources, ("SUB",), {("r2SCAN-3c", "r2SCAN-3c")},
                           errata=[_amino_erratum("f" * 64)])["SUB"]
    assert failure.error == (
        "ValueError: gmtkn55/results/SUB/r2SCAN-3c.html: the erratum for reaction 1 in "
        f"gmtkn55_page_errata.toml names page SHA-256 {'f' * 64}, but the page has "
        f"{page_sha256}; review the erratum against the page")


def test_the_committed_errata_file_has_no_entries_after_the_pages_were_corrected():
    assert load_page_errata() == []


def test_a_ref_column_that_matches_the_res_values_is_recognised_and_scored_from_them(
        tmp_path, make_result, fake_runner):
    fetcher, sources = _page_sources(tmp_path, ACONF_RES, ACONF_ROWS, ("0.04", "0.17", "0.17"))
    data = load_subset(fetcher, sources, "SUB", {("r2SCAN-3c", "r2SCAN-3c")}, errata=[])
    assert data.published[("r2SCAN-3c", "r2SCAN-3c")].reference_column == "matches-res"
    answer = _kcal_answer(make_result, {"P_TT": 0.0, "P_GG": 0.84, "H_ttt": 0.0,
                                        "H_x+g-x+": 5.13})
    subset = run_plan(fake_runner(answer).run, PLAN, {"SUB": data})["subsets"][0]
    first, last = subset["reactions"]
    assert first["published"] == pytest.approx(0.831, abs=1e-12)
    assert last["published"] == pytest.approx(5.135, abs=1e-12)
    a1 = subset["a1"]
    assert a1["page_reference_column"] == "matches-res"
    assert (a1["reactions_within_tolerance"], a1["passed"]) == (2, True)


def test_results_scored_by_the_page_reference_rule_are_an_error_until_rescored(
        tmp_path, make_result, fake_runner):
    fetcher, sources = _page_sources(tmp_path, ACONF_RES, ACONF_ROWS_BEFORE_2026_11_30,
                                     ("0.04", "0.17", "0.17"))
    data = load_subset(fetcher, sources, "SUB", {("r2SCAN-3c", "r2SCAN-3c")}, errata=[])
    answer = _kcal_answer(make_result, {"P_TT": 0.0, "P_GG": 0.84, "H_ttt": 0.0,
                                        "H_x+g-x+": 5.13})
    plan = run_plan(fake_runner(answer).run, PLAN, {"SUB": data})
    # The rows as rule 1 wrote them: the published value was the page's "Ref." plus deviation.
    old = {"plans": [plan]}
    for row, value in zip(plan["subsets"][0]["reactions"], (0.71, 5.34), strict=True):
        row.update(published=value, published_reference=row.pop("page_reference"),
                   difference_from_published=row["computed"] - value)
    errors, _ = report_problems({"tiers": {"gmtkn": old}})
    assert errors == ["Tier A1/B: tier A1 was scored by rule 1, and the current rule is 2; "
                      "write the report with --rescore-a1 to score it again from the results' "
                      "reaction energies"]
    rescored = rescore_a1(old, {"SUB": data})
    assert report_problems({"tiers": {"gmtkn": rescored}}) == ([], [])
    assert (rescored["a1_scoring"], rescored["a1_rescored"]) == (2, True)
    row = rescored["plans"][0]["subsets"][0]["reactions"][0]
    assert "published_reference" not in row
    assert row["published"] == pytest.approx(0.831, abs=1e-12)
    assert rescored["plans"][0]["subsets"][0]["a1"]["passed"] is True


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


def test_reactions_with_an_open_shell_system_are_left_out_and_the_others_keep_their_indices():
    charges = {"hcn": (0, 1), "hcnts": (0, 1), "h": (0, 2), "h2": (0, 1), "h3ts": (0, 2),
               "f-": (-1, 1), "ch3f": (0, 1), "fch3fts": (-1, 1)}
    reactions = [Reaction(1, ("hcn", "hcnts"), (-1, 1), 48.1),
                 Reaction(2, ("h", "h2", "h3ts"), (-1, -1, 1), 9.7),
                 Reaction(3, ("f-", "ch3f", "fch3fts"), (-1, -1, 1), -0.6)]
    assert [r.index for r in closed_shell_reactions(reactions, charges)] == [1, 3]


def test_the_published_mad_is_not_compared_for_a_subset_with_open_shell_reactions(
        make_result, fake_runner):
    subsets = {"SUB": replace(_subset()["SUB"], open_shell_reactions=3)}
    subset = run_plan(fake_runner(_answer(make_result)).run, PLAN, subsets)["subsets"][0]
    assert subset["reactions_open_shell"] == 3
    assert "mad_difference" not in subset["a1"]
    assert "covers open-shell reactions" in subset["a1"]["mad_note"]
    assert subset["a1"]["passed"] is True  # both reactions are within 0.10 kcal/mol


def test_a_reaction_without_a_published_value_stays_in_tier_b_and_out_of_tier_a1(
        make_result, fake_runner):
    published = PublishedResults("r2SCAN-3c", {1: 0.60, 2: -0.30}, {1: 0.03}, md=0.03, mad=0.03,
                                 rmsd=0.03, excluded={2: "No value."})
    subset = _tier_a1_run(fake_runner, REACTIONS, published, _answer(make_result))
    assert subset["b_stats"]["n"] == 2
    assert subset["a1"]["reactions_compared"] == 1
    assert subset["a1"]["reactions_excluded"] == [
        {"index": 2, "page_deviation": None, "reason": "No value."}]
    assert subset["a1"]["computed_mad"] == pytest.approx(0.0275094740630558, abs=1e-9)


def test_every_barrier_and_coverage_subset_names_the_source_of_its_reference_values():
    cited = tomllib.loads(SUBSET_REFERENCES_FILE.read_text(encoding="utf-8"))
    used = {s for name in ("barriers", "coverage") for p in PROFILES[name].gmtkn
            for s in p.subsets}
    assert set(cited) == used
    assert all("https://doi.org/" in c["reference"] for c in cited.values())
