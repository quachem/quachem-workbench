import copy
import io
import json
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest
from helpers import nmr_block, nmr_result_for

from qchem_workbench.chem.smiles import molecule_from_smiles
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.validation import __main__ as cli
from qchem_workbench.validation.delta50 import (
    DEFAULT_LEVEL,
    Delta50Compound,
    Delta50Shift,
    atom_groups,
    check_delta50,
    load_delta50,
    regression_blockers,
    regression_document,
    run_nmr_c,
    shift_shieldings,
)
from qchem_workbench.validation.jobs import JobOutcome, JobSpec


def _compound(cid, smiles, shifts, set_="benchmark", number=1, xlsx_name="x"):
    return Delta50Compound(cid, number, cid, xlsx_name, "", set_, smiles,
                           tuple(Delta50Shift(n, tuple(a), v) for n, a, v in shifts))


# Task 3's regression case: benchmark hydrogens measured at 1.0, 2.0 and 4.0 ppm with computed
# shieldings 30.0, 29.1 and 27.0 ppm; a probe hydrogen measured at 3.0 ppm computed at 28.0 ppm.
BENCH_PROBE = [_compound("b1", "[CH4:1]", [("H", ["1H"], 1.0)]),
               _compound("b2", "[CH4:1]", [("H", ["1H"], 2.0)]),
               _compound("b3", "[CH4:1]", [("H", ["1H"], 4.0)]),
               _compound("p1", "[CH4:1]", [("H", ["1H"], 3.0)], set_="probe")]
SIGMA_H = {"b1": 30.0, "b2": 29.1, "b3": 27.0, "p1": 28.0, "tms": 31.5}


def fake_run_nmr_c(spec: JobSpec) -> JobOutcome:
    """Every job completes; each hydrogen gets its compound's shielding and each carbon 180."""
    molecule = spec.molecule
    if isinstance(molecule, str):
        molecule = molecule_from_smiles(molecule, name=spec.label)
    sigma = SIGMA_H[spec.label.split()[0]]
    values = [sigma if e == "H" else 180.0 for e in molecule.elements]
    result = nmr_result_for(molecule, nmr_block(molecule, values))
    return JobOutcome(spec, "completed", Path("job"), result, None)


def test_tier_c_fits_slope_and_intercept_on_the_benchmark_set_and_reports_the_probe_rmsd():
    section = run_nmr_c(fake_run_nmr_c, BENCH_PROBE, (DEFAULT_LEVEL,))
    [row] = [r for r in section["rows"] if r["nucleus"] == "H"]
    assert (row["slope"], row["intercept"]) == (pytest.approx(-1.0071428571428571, rel=1e-12),
                                                pytest.approx(31.05, rel=1e-12))
    assert row["loo_rmsd_ppm"] == pytest.approx(0.21719367269514814, rel=1e-10)
    assert row["probe_rmsd_ppm"] == pytest.approx(0.028368794326242064, rel=1e-10)


def test_tier_c_compares_the_shifts_against_the_computed_tms_on_the_benchmark_set():
    section = run_nmr_c(fake_run_nmr_c, BENCH_PROBE, (DEFAULT_LEVEL,))
    [row] = [r for r in section["rows"] if r["nucleus"] == "H"]
    # TMS 31.5: shifts 1.5, 2.4 and 4.5 against 1.0, 2.0 and 4.0, errors 0.5, 0.4 and 0.5.
    assert row["tms_benchmark_mae_ppm"] == pytest.approx(1.4 / 3, rel=1e-12)


def test_tier_c_computes_the_other_levels_at_the_structure_of_the_first_levels_optimisation():
    specs = []

    def run(spec):
        specs.append(spec)
        return fake_run_nmr_c(spec)

    levels = (DEFAULT_LEVEL, type(DEFAULT_LEVEL)("pbe0", "pcsseg-2"))
    run_nmr_c(run, BENCH_PROBE[:1], levels)
    tasks = [(s.label, dict(s.calculation)["task"]) for s in specs]
    assert tasks == [("tms b3lyp/pcsseg-2 opt", "opt"),
                     ("tms pbe0/pcsseg-2 single-point", "single-point"),
                     ("b1 b3lyp/pcsseg-2 opt", "opt"),
                     ("b1 pbe0/pcsseg-2 single-point", "single-point")]
    assert isinstance(specs[1].molecule, Molecule)
    assert dict(specs[1].calculation)["method"] == "r2scan-3c"


def test_a_compound_whose_optimisation_failed_is_left_out_of_every_level_with_the_reason():
    def run(spec):
        if spec.label.startswith("b2"):
            return JobOutcome(spec, "failed", Path("job"), None,
                              {"reason": "scf_not_converged", "message": "no"})
        return fake_run_nmr_c(spec)

    section = run_nmr_c(run, BENCH_PROBE, (DEFAULT_LEVEL,))
    assert [x["compound"] for x in section["left_out"]] == ["b2"]
    assert "scf_not_converged" in section["left_out"][0]["reason"]


def test_without_a_probe_set_the_report_says_leave_one_out_is_not_an_independent_test():
    from qchem_workbench.validation.delta50 import render_nmr_c

    section = run_nmr_c(fake_run_nmr_c, BENCH_PROBE[:3], (DEFAULT_LEVEL,))
    assert "it is not an error on independent molecules" in "\n".join(render_nmr_c(section))


def test_a_compound_whose_optimisation_has_not_run_says_so_at_every_level():
    def run(spec):
        if spec.label.startswith("b2"):
            return JobOutcome(spec, "failed", Path("job"), None,
                              {"reason": "not_run", "message": "no outcome yet"})
        return fake_run_nmr_c(spec)

    levels = (DEFAULT_LEVEL, type(DEFAULT_LEVEL)("pbe0", "pcsseg-2"))
    section = run_nmr_c(run, BENCH_PROBE, levels)
    assert [(x["compound"], x["reason"]) for x in section["left_out"]] == [
        ("b2", "the job has not run yet"),
        ("b2", "the optimisation at the first level has not run yet")]


def test_two_hydrogens_reported_apart_take_the_smaller_shielding_for_the_larger_shift():
    compound = _compound("vinyl", "[CH2:1]=[CH2:2]",
                         [("H", ["1Ha"], 5.0), ("H", ["1Hb"], 4.0)])
    # Atoms: C1 C2 then H on C1 (indices 2, 3) and on C2 (4, 5).
    assert shift_shieldings(compound, [0, 0, 26.0, 25.0, 30.0, 30.0]) == [25.0, 26.0]


def test_a_shift_on_a_carbons_hydrogens_averages_their_shieldings():
    compound = _compound("ethane", "[CH3:1][CH3:2]", [("H", ["1H", "2H"], 0.86),
                                                       ("C", ["1", "2"], 7.0)])
    iso = [180.0, 182.0] + [31.0, 31.0, 31.0, 32.0, 32.0, 32.0]
    assert shift_shieldings(compound, iso) == [31.5, 181.0]


DATA = load_delta50()


def test_delta50_has_50_benchmark_compounds_with_143_carbon_and_114_proton_shifts():
    assert sum(c.set == "benchmark" for c in DATA) == 50
    shifts = [s for c in DATA for s in c.shifts]
    assert (sum(s.nucleus == "C" for s in shifts), sum(s.nucleus == "H" for s in shifts)) == (
        143, 114)


def test_every_delta50_shift_names_atoms_of_its_nucleus_that_exist_in_its_smiles():
    for c in DATA:
        assert len(atom_groups(c)) == len(c.shifts), c.id


def test_each_delta50_smiles_has_the_formula_of_its_supporting_information_coordinate_table():
    from rdkit import Chem
    from rdkit.Chem.rdMolDescriptors import CalcMolFormula

    for c in DATA:
        assert CalcMolFormula(Chem.MolFromSmiles(c.smiles)) == c.formula, c.id


def test_each_delta50_starting_structure_is_neutral_closed_shell_with_the_formula():
    from collections import Counter

    from qchem_workbench.validation.delta50 import starting_structure

    for c in DATA:
        m = starting_structure(c.smiles, c.id)
        counts = Counter(m.elements)
        hill = "".join(f"{e}{counts[e] if counts[e] > 1 else ''}"
                       for e in ["C", "H", *sorted(set(counts) - {"C", "H"})])
        assert (hill, m.charge, m.multiplicity) == (c.formula, 0, 1), c.id


def test_the_first_delta50_compound_is_nitromethane_with_its_carbon_at_62_49_ppm():
    first = DATA[0]
    assert (first.name, first.shifts[0].nucleus, first.shifts[0].value_ppm) == (
        "Nitromethane", "C", 62.49)


def _xlsx(rows_by_sheet: dict[str, list[list[str]]]) -> bytes:
    """A minimal spreadsheet with inline-number cells in columns A to C."""
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        strings: list[str] = []
        sheets = []
        for i, (name, rows) in enumerate(rows_by_sheet.items(), start=1):
            cells = []
            for r, row in enumerate(rows, start=1):
                xs = []
                for col, value in zip("ABC", row, strict=False):
                    if value is None:
                        continue
                    if isinstance(value, str):
                        strings.append(value)
                        xs.append(f'<c r="{col}{r}" t="s"><v>{len(strings) - 1}</v></c>')
                    else:
                        xs.append(f'<c r="{col}{r}"><v>{value}</v></c>')
                cells.append(f'<row r="{r}">{"".join(xs)}</row>')
            z.writestr(f"xl/worksheets/sheet{i}.xml",
                       f'<worksheet xmlns="{ns}"><sheetData>{"".join(cells)}</sheetData>'
                       "</worksheet>")
            sheets.append(f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>')
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{ns}" xmlns:r="{rel}"><sheets>'
                   f'{"".join(sheets)}</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                   'relationships">' + "".join(
                       f'<Relationship Id="rId{i}" Target="worksheets/sheet{i}.xml"/>'
                       for i in range(1, len(sheets) + 1)) + "</Relationships>")
        z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{ns}">' + "".join(
            f"<si><t>{s}</t></si>" for s in strings) + "</sst>")
    return out.getvalue()


ACETONE = _compound("acetone", "[CH3:1][C:2](=[O:3])[CH3:4]",
                    [("C", ["2"], 206.93), ("C", ["1", "4"], 30.94), ("H", ["1H", "4H"], 2.17)],
                    xlsx_name="Acetone")


def _si_zip(tmp_path, carbon_rows) -> Path:
    xlsx = _xlsx({"13C Functional": [["Compound", "C-#", "Expt"], ["Acetone"] + carbon_rows[0],
                                     [None] + carbon_rows[1]],
                  "1H Functional": [["Compound", "H-#", "Expt"], ["Acetone", "5-10", 2.17]]})
    path = tmp_path / "si.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("DELTA50_benchmark.xlsx", xlsx)
    return path


def test_check_delta50_passes_a_transcription_with_the_spreadsheets_values_and_group_sizes(
        tmp_path):
    si = _si_zip(tmp_path, [["2", 206.93], ["1,3", 30.94]])
    assert check_delta50([ACETONE], si) == []


def test_check_delta50_reports_a_value_that_differs_from_the_spreadsheet(tmp_path):
    si = _si_zip(tmp_path, [["2", 206.93], ["1,3", 30.95]])
    [problem] = check_delta50([ACETONE], si)
    assert problem.startswith("acetone C: transcribed (value, atoms)")


def test_check_delta50_reports_a_group_with_another_number_of_atoms(tmp_path):
    si = _si_zip(tmp_path, [["2", 206.93], ["1", 30.94]])
    assert len(check_delta50([ACETONE], si)) == 1


def _nmr_c_results(profile: str) -> dict:
    section = run_nmr_c(fake_run_nmr_c, BENCH_PROBE, (DEFAULT_LEVEL,))
    section["rows"] = [r for r in section["rows"] if r["nucleus"] == "H"]
    return {"schema": "qcw.validation.v1", "profile": profile, "image_digest": "sha256:" + "a" * 64,
            "started_at": "2026-12-23T01:00:00+00:00", "datasets": {},
            "environment": {"workbench_version": "0.9.0", "target": "local"},
            "tiers": {"nmr": {"a0": {"tolerance_ppm": 1e-3, "tolerance_source": "s", "rows": [],
                                     "skipped_methods": []}, "c": section}}}


def test_the_regression_document_holds_the_fitted_line_with_the_level_of_the_tms_job():
    document = regression_document(_nmr_c_results("workstation"), "report.md")
    [reg] = document["regressions"]
    assert (reg["nucleus"], reg["n"]) == ("H", 3)
    assert reg["level"]["nmr_method"] == "b3lyp"
    assert document["schema"] == "qcw.nmr-regressions.v1" and document["provisional"] is True


def test_nmr_regressions_are_written_only_from_a_workstation_or_full_run(tmp_path, monkeypatch):
    path = tmp_path / "results.json"
    path.write_text(json.dumps(_nmr_c_results("smoke")), encoding="utf-8")
    target = tmp_path / "nmr_regressions.json"
    monkeypatch.setattr(cli, "REGRESSIONS_FILE", target)
    assert cli.main(["report", "--results", str(path), "--evidence", str(tmp_path / "ev"),
                     "--nmr-regressions"]) == 2
    assert not target.exists()


def test_nmr_regressions_from_a_workstation_run_are_written_for_the_app(tmp_path, monkeypatch):
    path = tmp_path / "results.json"
    path.write_text(json.dumps(_nmr_c_results("workstation")), encoding="utf-8")
    target = tmp_path / "nmr_regressions.json"
    monkeypatch.setattr(cli, "REGRESSIONS_FILE", target)
    assert cli.main(["report", "--results", str(path), "--evidence", str(tmp_path / "ev"),
                     "--nmr-regressions"]) == 0
    from qchem_workbench.core.nmr_regressions import load_regressions

    [reg] = load_regressions(target)
    assert reg.slope == pytest.approx(-1.0071428571428571, rel=1e-12)


def test_a_tier_c_row_with_a_problem_blocks_the_regressions():
    results = _nmr_c_results("workstation")
    broken = copy.deepcopy(results)
    broken["tiers"]["nmr"]["c"]["left_out"].append(
        {"compound": "b1", "level": "b3lyp/pcsseg-2", "reason": "the job failed"})
    assert regression_blockers(results) == []
    assert regression_blockers(broken) == ["1 section(s) failed with an error"]


def test_tier_c_reports_the_mean_and_largest_leave_one_out_error_with_the_worst_shift():
    section = run_nmr_c(fake_run_nmr_c, BENCH_PROBE, (DEFAULT_LEVEL,))
    [row] = [r for r in section["rows"] if r["nucleus"] == "H"]
    # Task 3's case without each point: b1 +1/7, b2 -0.1, b3 +1/3 ppm (computed 2026-12-24;
    # their RMSD is the plan's 0.21719367269514814).
    assert row["loo_max_abs_ppm"] == pytest.approx(1 / 3, rel=1e-9)
    assert row["loo_mae_ppm"] == pytest.approx((1 / 7 + 0.1 + 1 / 3) / 3, rel=1e-9)
    assert [e["compound"] for e in row["largest_loo_errors"]] == ["b3", "b1", "b2"]


def _butene(c1_up: bool):
    from qchem_workbench.validation.delta50 import CisRule

    compound = replace(_compound("mb", "[CH3:1][C:2](=[CH:3][CH3:4])[CH3:5]",
                                 [("C", ["1"], 17.32), ("C", ["5"], 25.63)]),
                       cis=(CisRule(1, 5, 4, (3, 2)),))
    up, down = (-0.7, 1.2, 0.0), (-0.7, -1.2, 0.0)
    heavy = [up if c1_up else down, (0.0, 0.0, 0.0), (1.34, 0.0, 0.0), (2.0, 1.2, 0.0),
             down if c1_up else up]
    hydrogens = [(9.0 + i, 0.5 * i, 1.0) for i in range(10)]
    return compound, heavy + hydrogens


def test_a_cis_rule_keeps_the_labels_when_the_computed_structure_has_them_as_the_paper_does():
    compound, coords = _butene(c1_up=True)
    iso = [170.0, 0.0, 0.0, 0.0, 160.0] + [31.0] * 10
    assert shift_shieldings(compound, iso, coords) == [170.0, 160.0]


def test_a_cis_rule_swaps_the_labels_when_the_computed_structure_has_them_the_other_way():
    compound, coords = _butene(c1_up=False)
    iso = [170.0, 0.0, 0.0, 0.0, 160.0] + [31.0] * 10
    assert shift_shieldings(compound, iso, coords) == [160.0, 170.0]


def test_n_methylpiperidine_starts_from_its_equatorial_conformer_as_the_paper_has_it():
    from qchem_workbench.validation.delta50 import (
        _map_indices,
        dihedral_degrees,
        starting_structure,
    )

    [c] = [c for c in DATA if c.id == "n-methylpiperidine"]
    m = starting_structure(c.smiles, c.id, c.conformer)
    idx = _map_indices(c.smiles)
    angle = dihedral_degrees(*(m.coordinates_angstrom[idx[k]] for k in (2, 3, 4, 6)))
    assert abs(angle) > 150.0


def test_only_the_amides_and_2_methyl_2_butene_carry_cis_rules():
    assert sorted(c.id for c in DATA if c.cis) == [
        "2-methyl-2-butene", "n-n-dimethylacetamide", "n-n-dimethylformamide"]


def test_every_pair_of_shifts_the_smiles_cannot_tell_apart_is_assigned_by_a_geometry_rule():
    from rdkit import Chem

    for c in DATA:
        mol = Chem.AddHs(Chem.MolFromSmiles(c.smiles))
        plain = Chem.Mol(mol)
        for a in plain.GetAtoms():
            a.SetAtomMapNum(0)
        ranks = list(Chem.CanonicalRankAtoms(plain, breakTies=False, includeChirality=False))
        ruled = ({r.atom for r in c.cis} | {r.partner for r in c.cis}
                 | {r.carbon for r in c.cis_h})
        classes = {}
        for shift, group in zip(c.shifts, atom_groups(c), strict=True):
            idx = [group[1]] if isinstance(group[0], str) else list(group)
            classes.setdefault((shift.nucleus, ranks[idx[0]]), []).append(shift)
        for (nucleus, _), shifts in classes.items():
            if len({s.value_ppm for s in shifts}) > 1:
                maps = {int(a.rstrip("Hab")) for s in shifts for a in s.atoms}
                assert maps & ruled, (c.id, nucleus, [s.atoms for s in shifts])


def test_a_hydrogen_rule_gives_the_a_shift_to_the_hydrogen_on_the_references_side():
    from qchem_workbench.validation.delta50 import HydrogenCisRule

    compound = replace(_compound("vinyl", "[CH2:1]=[CH:2][CH3:3]",
                                 [("H", ["1Ha"], 4.91), ("H", ["1Hb"], 4.83)]),
                       cis_h=(HydrogenCisRule(1, "a", 3, (2, 1)),))
    # C1 C2 C3, then H on C1 (3, 4), on C2 (5), on C3 (6, 7, 8). H3 is on C3's side.
    coords = [(0.0, 0.0, 0.0), (1.34, 0.0, 0.0), (2.0, 1.3, 0.0), (-0.6, 0.9, 0.0),
              (-0.6, -0.9, 0.0), (1.9, -0.9, 0.0), (3.0, 1.3, 0.1), (1.6, 2.2, 0.1),
              (2.0, 1.3, 1.0)]
    iso = [0.0, 0.0, 0.0, 27.0, 26.0, 25.0, 31.0, 31.0, 31.0]
    assert shift_shieldings(compound, iso, coords) == [27.0, 26.0]


def test_nitroethane_starts_with_the_eclipsed_nitro_group_of_the_paper():
    from qchem_workbench.validation.delta50 import (
        _map_indices,
        dihedral_degrees,
        starting_structure,
    )

    [c] = [c for c in DATA if c.id == "nitroethane"]
    m = starting_structure(c.smiles, c.id, c.conformer)
    idx = _map_indices(c.smiles)
    assert abs(dihedral_degrees(*(m.coordinates_angstrom[idx[k]] for k in (1, 2, 3, 5)))) < 1.0
