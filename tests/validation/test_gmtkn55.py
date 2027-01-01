import io
import tarfile

import pytest

from qchem_workbench.validation.gmtkn55 import (
    HARTREE_TO_KCAL_PER_MOL,
    Reaction,
    parse_charges,
    parse_res,
    parse_results_page,
    reaction_energy_kcal_per_mol,
    read_systems,
)

# Synthetic files in the GMTKN55 formats; the names and values are made up.
RES = """w=$1
#comment line
tmer2_GMTKN HIS_xaq HIS_xam x -1 1  $1  0.598
tmer2_GMTKN2 HIS_xaq HIS_xab x  -1 1   $w -0.50
"""

RESULTS_HTML = """<table>
<tr><th> # </th><th colspan="2"> Systems </th><th colspan="2"> Stoichiometry </th>
<th> Ref. </th><th> without </th><th> D3(0) </th><th> D3(BJ) </th></tr>
<tr align=right><td> 1 </td><td> HIS_xa </td><td> HIS_xam </td><td> -1 </td><td>1 </td>
<td> 0.598 </td><td> 0.10 </td><td> 0.05 </td><td> -0.02 </td></tr>
<tr align=right><td> i2 </td><td> HIS_xa </td><td> HIS_xab </td><td> -1 </td><td>1 </td>
<td> -0.50 </td><td> 0.20 </td><td> 0.15 </td><td> 0.12 </td></tr>
<tr align=right><td> MD </td><td></td><td></td><td></td><td></td><td></td>
<td> 0.15 </td><td> 0.10 </td><td> 0.05 </td></tr>
<tr align=right><td> MAD </td><td></td><td></td><td></td><td></td><td></td>
<td> 0.15 </td><td> 0.10 </td><td> 0.07 </td></tr>
<tr align=right><td> RMSD </td><td></td><td></td><td></td><td></td><td></td>
<td> 0.16 </td><td> 0.11 </td><td> 0.09 </td></tr>
</table>"""


def test_parse_res_reads_systems_counts_and_reference_including_the_taut15_prefix():
    assert parse_res(RES) == [
        Reaction(1, ("HIS_xaq", "HIS_xam"), (-1, 1), 0.598),
        Reaction(2, ("HIS_xaq", "HIS_xab"), (-1, 1), -0.5),
    ]


def test_parse_res_rejects_a_reaction_line_without_the_x_separator():
    with pytest.raises(ValueError, match="without the 'x' separator"):
        parse_res("tmer2_GMTKN A B -1 1 $w 1.0\n")


def test_parse_res_names_the_source_and_line_number_of_an_unrecognised_line():
    text = "w=$1\n#comment\n\nmystery line\ntmer2_GMTKN A B x -1 1 $1 1.0\n"
    with pytest.raises(ValueError, match=r"ACONF\.res, line 4: .*mystery line"):
        parse_res(text, source="ACONF.res")


def test_parse_res_reads_a_reaction_with_three_systems_and_counts_other_than_one():
    assert parse_res("tmer2_GMTKN A B C x -2 1 1 $1 3.5\n") == [
        Reaction(1, ("A", "B", "C"), (-2, 1, 1), 3.5),
    ]


def test_parse_res_names_the_source_and_line_of_a_count_that_is_not_an_integer():
    with pytest.raises(ValueError, match=r"ACONF\.res, line 2: .*'one'"):
        parse_res("w=$1\ntmer2_GMTKN A B x -1 one $1 1.0\n", source="ACONF.res")


def test_parse_charges_reads_charge_and_multiplicity():
    assert parse_charges("E1 0 1\nE2 -1 1\n\n") == {"E1": (0, 1), "E2": (-1, 1)}


def test_parse_charges_reads_an_open_shell_multiplicity_as_the_spin_multiplicity():
    # The W4-11 CHARGE_MULTIPLICITY file has the line "h 0 2": charge 0, doublet.
    assert parse_charges("h 0 2\n") == {"h": (0, 2)}


def test_parse_charges_skips_blank_lines_and_comment_lines():
    assert parse_charges("# charges\n\nE1 0 1\n") == {"E1": (0, 1)}


def test_parse_charges_rejects_a_system_listed_twice_and_names_the_line():
    with pytest.raises(ValueError, match=r"W4-11\.txt, line 2: .*duplicate.*E1"):
        parse_charges("E1 0 1\nE1 1 2\n", source="W4-11.txt")


def test_parse_charges_names_the_source_and_line_of_a_value_that_is_not_an_integer():
    with pytest.raises(ValueError, match=r"W4-11\.txt, line 1"):
        parse_charges("E1 0 x\n", source="W4-11.txt")


def test_parse_results_page_takes_the_named_column_and_matches_rows_by_position():
    published = parse_results_page(RESULTS_HTML, "D3(BJ)", parse_res(RES))
    assert published.deviations_kcal_per_mol == {1: -0.02, 2: 0.12}
    assert published.page_references_kcal_per_mol == {1: 0.598, 2: -0.5}
    assert (published.md, published.mad, published.rmsd) == (0.05, 0.07, 0.09)


def test_a_published_reaction_energy_is_the_res_reference_plus_the_page_deviation():
    reactions = parse_res(RES)
    published = parse_results_page(RESULTS_HTML, "without", reactions)
    assert published.reaction_energy_kcal_per_mol(reactions[0]) == pytest.approx(0.698,
                                                                                  abs=1e-12)


def test_a_results_row_whose_systems_differ_from_the_res_file_is_rejected():
    html = RESULTS_HTML.replace("HIS_xab", "HIS_xzz")
    with pytest.raises(ValueError, match="does not match reaction 2"):
        parse_results_page(html, "D3(BJ)", parse_res(RES))


def test_a_results_page_without_the_requested_column_is_rejected():
    with pytest.raises(ValueError, match="no column 'r2SCAN-3c'"):
        parse_results_page(RESULTS_HTML, "r2SCAN-3c", parse_res(RES))


def test_a_dash_in_a_results_cell_is_rejected_and_the_error_names_the_table_row():
    html = RESULTS_HTML.replace("<td> -0.02 </td>", "<td> - </td>")
    with pytest.raises(ValueError,
                       match=r"table row 2 \(1\): cannot read the 'D3\(BJ\)' value '-'"):
        parse_results_page(html, "D3(BJ)", parse_res(RES), source="ACONF page")


def test_an_empty_results_cell_is_rejected_and_the_error_names_the_table_row():
    html = RESULTS_HTML.replace("<td> 0.598 </td>", "<td></td>")
    with pytest.raises(ValueError, match=r"ACONF page, table row 2 \(1\)"):
        parse_results_page(html, "D3(BJ)", parse_res(RES), source="ACONF page")


def test_a_stray_line_of_empty_cells_after_the_last_reaction_is_ignored():
    # The MCONF PBE0 page has "~ </td><td> </td><td> </td><td> </td></tr>" after its last row.
    html = RESULTS_HTML.replace(
        "<td> 0.12 </td></tr>",
        "<td> 0.12 </td></tr>\n~ </td><td> \t </td><td> \t </td><td> \t </td></tr>")
    published = parse_results_page(html, "D3(BJ)", parse_res(RES))
    assert published.deviations_kcal_per_mol == {1: -0.02, 2: 0.12}


def _archive(tmp_path, members: dict[str, str]):
    path = tmp_path / "SUB.tar"
    with tarfile.open(path, "w") as tar:
        for name, text in members.items():
            data = text.encode()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path


def test_read_systems_reads_struc_xyz_from_the_archive_with_its_charge(tmp_path):
    archive = _archive(tmp_path, {"SUB/A1/struc.xyz": "1\ncomment line\nNe 0.0 0.0 0.0\n"})
    molecules = read_systems(archive, "SUB", {"A1": (0, 1)}, ["A1"])
    assert molecules["A1"].elements == ("Ne",)
    assert molecules["A1"].name == "SUB/A1"
    assert molecules["A1"].charge == 0


def test_read_systems_names_an_open_shell_system_that_version_one_cannot_build(tmp_path):
    # W4-11 lists "h 0 2" (a doublet), and Molecule accepts only multiplicity 1 in version 1.
    archive = _archive(tmp_path, {"W4-11/h/struc.xyz": "1\ncomment line\nH 0.0 0.0 0.0\n"})
    with pytest.raises(ValueError, match=r"W4-11/h: [\s\S]*outside version 1"):
        read_systems(archive, "W4-11", parse_charges("h 0 2\n"), ["h"])


def test_read_systems_names_a_system_missing_from_the_archive(tmp_path):
    archive = _archive(tmp_path, {"SUB/A1/struc.xyz": "1\n\nNe 0.0 0.0 0.0\n"})
    with pytest.raises(ValueError, match="has no SUB/B2/struc.xyz"):
        read_systems(archive, "SUB", {"B2": (0, 1)}, ["B2"])


def test_read_systems_names_a_system_with_no_entry_in_the_charge_file(tmp_path):
    archive = _archive(tmp_path, {"SUB/A1/struc.xyz": "1\n\nNe 0.0 0.0 0.0\n"})
    with pytest.raises(ValueError, match="no entry for A1"):
        read_systems(archive, "SUB", {}, ["A1"])


def test_read_systems_rejects_a_directory_where_struc_xyz_should_be_a_file(tmp_path):
    path = tmp_path / "SUB.tar"
    with tarfile.open(path, "w") as tar:
        info = tarfile.TarInfo("SUB/A1/struc.xyz")
        info.type = tarfile.DIRTYPE
        tar.addfile(info)
    with pytest.raises(ValueError, match="SUB/A1/struc.xyz is not a regular file"):
        read_systems(path, "SUB", {"A1": (0, 1)}, ["A1"])


def test_read_systems_names_the_member_when_struc_xyz_is_not_utf8(tmp_path):
    path = tmp_path / "SUB.tar"
    data = b"1\n\nNe \xff 0.0 0.0\n"
    with tarfile.open(path, "w") as tar:
        info = tarfile.TarInfo("SUB/A1/struc.xyz")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    with pytest.raises(ValueError, match="SUB/A1/struc.xyz is not valid UTF-8"):
        read_systems(path, "SUB", {"A1": (0, 1)}, ["A1"])


def test_a_reaction_energy_of_one_millihartree_is_0_6275_kcal_per_mol():
    reaction = Reaction(1, ("A", "B"), (-1, 1), 0.0)
    energy = reaction_energy_kcal_per_mol(reaction, {"A": -100.0, "B": -99.999})
    assert HARTREE_TO_KCAL_PER_MOL == pytest.approx(627.50947406, abs=1e-8)
    assert energy == pytest.approx(0.6275094740630558, abs=1e-9)


def test_a_reaction_energy_names_a_system_missing_from_the_energies():
    reaction = Reaction(1, ("A", "B"), (-1, 1), 0.0)
    with pytest.raises(ValueError, match="no energy for B"):
        reaction_energy_kcal_per_mol(reaction, {"A": -100.0})


def test_a_reaction_energy_with_three_systems_and_counts_other_than_one_weights_each_count():
    reaction = Reaction(1, ("A", "B", "C"), (-2, 1, 1), 0.0)
    energy = reaction_energy_kcal_per_mol(reaction, {"A": -1.0, "B": -0.5, "C": -0.25})
    assert energy == pytest.approx(HARTREE_TO_KCAL_PER_MOL * (2.0 - 0.5 - 0.25), abs=1e-9)


def test_parse_res_skips_a_trailing_comment_and_a_charge_multiplicity_and_description():
    # BHDIV10 and BHPERI write their reaction lines this way.
    text = ("tmer2_GMTKN ed1 ts1 x -1 1 $1 25.65      # org. h2o split from Marek\n"
            "tmer2_GMTKN 04r 00r 04ts x -1 -1 1  $w 22.9  0  1 furan + ethylene\n")
    assert parse_res(text) == [Reaction(1, ("ed1", "ts1"), (-1, 1), 25.65),
                               Reaction(2, ("04r", "00r", "04ts"), (-1, -1, 1), 22.9)]


def _page(*rows):
    def cells(row):
        return "".join(f"<td>{c}</td>" for c in row)
    return ("<table><tr><th>#</th><th>Systems</th><th>Stoichiometry</th><th>Ref.</th>"
            "<th>r2SCAN-3c</th></tr>" + "".join(f"<tr>{cells(r)}</tr>" for r in rows)
            + "<tr><td>MD</td><td>0.1</td></tr><tr><td>MAD</td><td>0.1</td></tr>"
            "<tr><td>RMSD</td><td>0.1</td></tr></table>")


TWO_SYSTEMS = [Reaction(1, ("bih3_2", "bih3"), (-1, 2), 1.16)]


@pytest.mark.parametrize("row", [
    ("1", "bih3_2", "bih3", "", "-1", "2", "", "1.16", "-0.43"),    # blank cells (WCPT18)
    ("1", "bih3_2 bih3", "", "-1", "2", "1.16", "-0.43"),           # one cell (BHPERI)
    ("1", "bih3_2 i", "bih3", "", "-1", "2", "", "1.16", "-0.43"),  # a stray letter (HEAVY28)
])
def test_a_results_row_is_read_however_the_page_spreads_its_cells(row):
    published = parse_results_page(_page(row), "r2SCAN-3c", TWO_SYSTEMS)
    assert published.page_references_kcal_per_mol == {1: 1.16}
    assert published.deviations_kcal_per_mol == {1: -0.43}


def test_a_page_value_that_was_never_filled_in_leaves_its_reaction_without_a_published_value():
    reactions = [*TWO_SYSTEMS, Reaction(2, ("a", "b"), (-1, 1), 1.89)]
    published = parse_results_page(
        _page(("1", "bih3_2", "bih3", "-1", "2", "1.16", "-0.43"),
              ("2", "a", "b", "-1", "1", "1.89", "X.XX")), "r2SCAN-3c", reactions)
    assert published.deviations_kcal_per_mol == {1: -0.43}
    assert published.excluded == {2: "The results page prints X.XX in place of a value."}


def test_rows_of_reactions_that_are_not_asked_for_are_counted_and_not_read():
    # BH76 prints "h", "h cl" for the systems h and hcl of an open-shell reaction.
    reactions = [Reaction(1, ("h", "hcl", "ts"), (-1, -1, 1), 6.1), Reaction(2, *(
        ("hcn", "hcnts"), (-1, 1), 48.1))]
    published = parse_results_page(
        _page(("1", "h", "h cl", "ts", "-1", "-1", "1", "6.1", "-6.34"),
              ("2", "hcn", "hcnts", "-1", "1", "48.1", "-0.99")), "r2SCAN-3c", reactions,
        only={2})
    assert published.deviations_kcal_per_mol == {2: -0.99}
