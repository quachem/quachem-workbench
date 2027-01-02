"""The metals tier: the MOR41 loader, the published values, scoring and the report."""

import io
import tarfile

import pytest

from qchem_workbench.core.molecule import Molecule
from qchem_workbench.validation.gmtkn55 import Reaction
from qchem_workbench.validation.large import ReferenceSet
from qchem_workbench.validation.mor41 import (
    MOR41_SOURCE,
    Mor41Table,
    PublishedColumn,
    check_references,
    load_mor41_table,
    parse_mor41_res,
    read_mor41,
)
from qchem_workbench.validation.profiles import PROFILES, MetalsPlan
from qchem_workbench.validation.report import render_report, report_problems
from qchem_workbench.validation.sources import load_sources
from qchem_workbench.validation.suite import RESULTS_SCHEMA, fetch_profile, run_profile
from qchem_workbench.validation.tier_metals import run_metals

# The layout of the repository's .res file, with made-up values.
RES = """#!/bin/bash
# reaction 5 and 37: CCSD(T)/aug-cc-pwCVTZ
tmer=${TMER:-tmer2++}

$tmer  MOR41/{ED01/$f,CO/$f,PR01/$f}             x  -1 -1 1    $w  -43.07  # DLPNO-CCSD(T)
$tmer  MOR41/{ED26/$f,PMe3/$f,PR26/$f,COD/$f}    x  -1 -2 1 1  $w  -36.39  # DLPNO-CCSD(T)
$tmer  MOR41/{ED05/$f,CO/$f,PR05/$f}             x  -1 -1 1    $w    3.70
"""


def _atom(symbol: str, name: str, more: int = 0) -> Molecule:
    """A single atom, with ``more`` helium atoms to reach a size."""
    lines = [f"{symbol} 0 0 0"] + [f"He 0 0 {3 * k}" for k in range(1, more + 1)]
    return Molecule.from_xyz(f"{len(lines)}\n\n" + "\n".join(lines) + "\n", name=name)


# Two reactions of made-up atoms: one of nickel (3d), one of palladium (4d) with a 5-atom product.
DATA = ReferenceSet("MOR41", [Reaction(1, ("A", "L", "B"), (-1, -1, 1), -10.0),
                              Reaction(2, ("C", "L", "D"), (-1, -1, 1), -20.0)],
                    {"A": _atom("Ni", "A"), "B": _atom("Ni", "B", 1), "C": _atom("Pd", "C"),
                     "D": _atom("Pd", "D", 4), "L": _atom("He", "L")})
# Reaction energies of -0.016 and -0.032 hartree: -10.0402 and -20.0803 kcal/mol.
ENERGIES = {"A": -10.0, "L": -1.0, "B": -11.016, "C": -20.0, "D": -21.032}


def _table(scored=True, values=None) -> Mor41Table:
    return Mor41Table({1: -10.0, 2: -20.0}, {2: "Made up."}, {"pbe0-d3bj": PublishedColumn(
        "pbe0-d3bj", "def2-qzvpp", "Table S4, page 9", values or {1: -10.1, 2: -20.3}, scored,
        None if scored else "Its definition is not stated.")})


def _run(fake_runner, make_result, plan, table=None, fail=()):
    def answer(spec):
        system = spec.label.split()[0].split("/")[1]
        return None if system in fail else make_result(ENERGIES[system], method=plan.method)
    return run_metals(fake_runner(answer).run, (plan,), DATA, table or _table())


TIER_B = MetalsPlan("pbe0-d3bj", "def2-tzvp")
TIER_A1 = MetalsPlan("pbe0-d3bj", "def2-qzvpp", compare_published=True)


def test_the_res_file_gives_each_reaction_its_systems_counts_and_reference():
    assert [(r.index, r.systems, r.stoichiometry, r.reference_kcal_per_mol)
            for r in parse_mor41_res(RES)] == [
        (1, ("ED01", "CO", "PR01"), (-1, -1, 1), -43.07),
        (2, ("ED26", "PMe3", "PR26", "COD"), (-1, -2, 1, 1), -36.39),
        (3, ("ED05", "CO", "PR05"), (-1, -1, 1), 3.70)]


@pytest.mark.parametrize("line", [
    "$tmer MOR41/{ED01/$f,CO/$f} x -1 -1 1 $w -43.07",
    "$tmer MOR41/{ED01,CO/$f} x -1 1 $w -43.07",
    "$tmer MOR41/{ED01/$f,CO/$f} x -1 1 $w high",
    "$tmer S30L/1_{AB,A,B}/$f x 1 -1 -1 $w -29.04"])
def test_a_reaction_line_in_another_form_is_refused_with_its_line_number(line):
    with pytest.raises(ValueError, match="line 2"):
        parse_mor41_res("# MOR41\n" + line + "\n")


def _archive(tmp_path, reactions: int, leave_out: str = ""):
    """An archive in the repository's layout: each reaction is He + He -> He2."""
    members = {".res": "".join(f"$tmer MOR41/{{ED{n}/$f,L/$f,PR{n}/$f}} x -1 -1 1 $w -{n}.25\n"
                               for n in range(1, reactions + 1)),
               "MOR41/L/mol.xyz": "1\nEnergy =\nHe 0 0 0\n"}
    for n in range(1, reactions + 1):
        members[f"MOR41/ED{n}/mol.xyz"] = "1\nEnergy =\nHe 0 0 0\n"
        members[f"MOR41/PR{n}/mol.xyz"] = "2\nEnergy =\nHe 0 0 0\nHe 0 0 3\n"
    path = tmp_path / "benchmark-MOR41.tar.gz"
    with tarfile.open(path, "w:gz") as tar:
        for name, text in members.items():
            if name == leave_out:
                continue
            info = tarfile.TarInfo(f"benchmark-MOR41-089ca8ea/{name}")
            info.size = len(text.encode())
            tar.addfile(info, io.BytesIO(text.encode()))
    return path


def test_the_archive_gives_41_reactions_of_neutral_singlets(tmp_path):
    data = read_mor41(_archive(tmp_path, 41))
    assert len(data.reactions) == 41
    assert data.reactions[2].reference_kcal_per_mol == -3.25
    assert len(data.molecules) == 83
    assert data.molecules["PR3"].elements == ("He", "He")
    assert {(m.charge, m.multiplicity) for m in data.molecules.values()} == {(0, 1)}


def test_an_archive_with_a_missing_reaction_or_structure_is_refused(tmp_path):
    with pytest.raises(ValueError, match="lists 40 reactions, expected 41"):
        read_mor41(_archive(tmp_path, 40))
    with pytest.raises(ValueError, match="no MOR41/PR7/mol.xyz"):
        read_mor41(_archive(tmp_path, 41, leave_out="MOR41/PR7/mol.xyz"))


def test_the_published_wb97xv_values_give_the_mads_of_table_s13():
    # Table S13 (page 19) prints 2.6 kcal/mol for the 3d metals and 2.1 for the 4d and 5d ones.
    table = load_mor41_table()
    values = table.published["wb97x-v"].energies_kcal_per_mol
    deviations = {i: abs(values[i] - ref) for i, ref in table.references_kcal_per_mol.items()}
    row_3d = {1, 2, 3, 4, 5, 6, 12, 14, 15, 40}
    assert sorted(deviations) == list(range(1, 42))
    assert sum(deviations[i] for i in row_3d) / 10 == pytest.approx(2.6, abs=0.05)
    assert sum(d for i, d in deviations.items() if i not in row_3d) / 31 == pytest.approx(
        2.1, abs=0.05)


def test_a_reference_that_differs_from_table_s1_is_refused_unless_it_is_recorded():
    check_references([Reaction(1, ("A",), (1,), -10.05), Reaction(2, ("A",), (1,), -20.9)],
                     _table())
    with pytest.raises(ValueError, match="reaction 1: the .res file has -10.06"):
        check_references([Reaction(1, ("A",), (1,), -10.06)], _table())


def test_tier_b_gives_the_deviations_of_all_3d_and_4d_5d_reactions(fake_runner, make_result):
    plan = _run(fake_runner, make_result, TIER_B)["plans"][0]
    assert [r["deviation"] for r in plan["reactions"]] == pytest.approx(
        [-0.040152, -0.080304], abs=1e-5)
    assert [r["metal_row"] for r in plan["reactions"]] == ["3d", "4d and 5d"]
    assert {g: s["n"] for g, s in plan["b_stats"].items()} == {"all": 2, "3d": 1, "4d and 5d": 1}
    assert plan["b_stats"]["all"]["mad"] == pytest.approx(0.060228, abs=1e-5)
    assert "a1" not in plan


def test_tier_a1_accepts_015_kcal_per_mol_for_values_printed_with_one_decimal(
        fake_runner, make_result):
    section = _run(fake_runner, make_result, TIER_A1)
    plan = section["plans"][0]
    # -10.04 against -10.1 is inside the tolerance, and -20.08 against -20.3 is outside it.
    assert section["a1_tolerance_kcal"] == pytest.approx(0.15)
    assert [r["within_a1_tolerance"] for r in plan["reactions"]] == [True, False]
    assert plan["a1"]["passed"] is False
    assert plan["a1"]["published_mad"] == pytest.approx(0.2)
    assert plan["a1"]["computed_mad"] == pytest.approx(0.060228, abs=1e-5)


def test_a_published_column_without_a_full_definition_is_shown_and_not_scored(
        fake_runner, make_result):
    section = _run(fake_runner, make_result, TIER_A1, _table(scored=False))
    a1 = section["plans"][0]["a1"]
    assert "passed" not in a1 and a1["largest_difference"] == pytest.approx(0.219696, abs=1e-5)
    results = _results(section)
    assert report_problems(results) == ([], [])
    assert "pbe0-d3bj/def2-qzvpp: Its definition is not stated." in render_report(results)


def test_a_failed_system_blocks_its_reaction_and_is_an_error(fake_runner, make_result):
    section = _run(fake_runner, make_result, TIER_A1, _table(values={1: -10.0, 2: -20.0}),
                   fail=("D",))
    plan = section["plans"][0]
    assert "D: the D job failed" in plan["reactions"][1]["problem"]
    assert plan["b_stats"]["4d and 5d"] is None
    assert plan["a1"]["reactions_within_tolerance"] == 1 and plan["a1"]["passed"] is False
    errors, _ = report_problems(_results(section))
    assert len(errors) == 1 and "MOR41/D: the D job failed" in errors[0]


def test_an_atom_limit_runs_only_the_reactions_of_smaller_systems(fake_runner, make_result):
    plan = MetalsPlan("pbe0-d3bj", "def2-tzvp", max_atoms=2)
    section = _run(fake_runner, make_result, plan)
    assert [r["index"] for r in section["plans"][0]["reactions"]] == [1]
    assert sorted(section["plans"][0]["system_devices"]) == ["A", "B", "L"]
    text = render_report(_results(section))
    assert "covers the 1 reactions whose systems have at most 2 atoms, and leaves out 1." in text


def _results(section: dict) -> dict:
    return {"schema": RESULTS_SCHEMA, "profile": "metals", "image_digest": "sha256:" + "a" * 64,
            "started_at": "2027-01-02T00:00:00+00:00", "datasets": {},
            "tiers": {"metals": section}}


def test_the_report_gives_both_tiers_the_recorded_difference_and_every_reaction(
        fake_runner, make_result):
    text = render_report(_results(_run(fake_runner, make_result, TIER_A1)))
    assert "## Metals: the MOR41 reactions" in text
    assert "- Reaction 2: Made up." in text
    assert "| pbe0-d3bj/def2-qzvpp | 1 of 2 | 0.20 | 0.06 | 0.22 | FAIL |" in text
    assert "| pbe0-d3bj/def2-qzvpp | 3d | 1 | -0.04 | 0.04 | 0.04 | 0.04 |" in text
    assert "| 2 | C L D | 4d and 5d | -20.00 | -20.08 | -0.08 | -20.3 |" in text


def test_every_published_comparison_of_the_profiles_has_a_column_in_the_same_basis():
    published = load_mor41_table().published
    compared = [p for profile in PROFILES.values() for p in profile.metals
                if p.compare_published]
    assert {p.method for p in compared} == {"pbe0-d3bj", "b3lyp-d3bj", "wb97x-v"}
    assert all(published[p.method].basis == p.basis for p in compared)


class _ArchiveFetcher:
    def __init__(self, path):
        self.path, self.keys = path, []

    def file(self, source):
        self.keys.append(source.key)
        return self.path


def test_the_metals_profile_fetches_the_archive_and_runs_each_system_once_per_method(
        tmp_path, fake_runner, make_result, monkeypatch):
    from qchem_workbench.validation import mor41

    monkeypatch.setattr(mor41, "check_references", lambda reactions, table: None)
    fetcher = _ArchiveFetcher(_archive(tmp_path, 41))
    fetch_profile(PROFILES["metals"], fetcher, ("metals",), False)
    assert fetcher.keys == [MOR41_SOURCE] and MOR41_SOURCE in load_sources()
    runner = fake_runner(lambda spec: make_result(-1.0, method=dict(spec.calculation)["method"]))
    runner.image_digest, runner.environment = "sha256:" + "a" * 64, {}
    results = run_profile(PROFILES["metals"], fetcher, runner, ("metals",))
    assert set(results["tiers"]) == {"metals"}
    assert [len(p["reactions"]) for p in results["tiers"]["metals"]["plans"]] == [41] * 5
    assert len(runner.specs) == 5 * 83
    assert {s.tier for s in runner.specs} == {"metals"}
