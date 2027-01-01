import math

import pytest

from qchem_workbench.core.molecule import Molecule
from qchem_workbench.validation.cccbdb import (
    ExperimentalGeometry,
    InternalCoordinate,
    parse_bands,
    parse_entropy,
    parse_geometry_page,
    parse_properties_page,
    record_checksum,
    structure_type,
)
from qchem_workbench.validation.geometry import (
    GeometryComparison,
    angle_degrees,
    compare_geometry,
    dihedral_degrees,
    distance,
    is_linear,
)

# Synthetic pages in CCCBDB's layout, including its unclosed <TD> cells; the values are made up.
GEOMETRY_HTML = """<html><body>
<p>Release 22 (May 2022) Standard Reference Database 101</p>
<table class="border">
<tr><th rowspan=2>Description</th><th rowspan=2>Value</th><th colspan=4>Connectivity</th>
<th rowspan=2>Reference</th><th rowspan=2>Comment</th></tr>
<tr><th>Atom 1</th><th>Atom 2</th><th>Atom 3</th><th>Atom 4</th></tr>
<tr><td>rOH</td><td>0.96</td><td>1</td><td>2</td><td></td><td></td><td>2000Abc</td><td>re</td></tr>
<tr><td>aHOH</td><td>103.4</td><td>2</td><td>1</td><td>3</td><td></td><td>2000Abc</td>
<td>r0</td></tr>
<tr><td>aXOH</td><td>128.3</td><td>255</td><td>1</td><td>2</td><td></td><td></td>
<td>from symmetry</td></tr>
</table>
<table class="border">
<TR><TH>Atom</TH><TH>x (&Aring;)</TH><TH>y (&Aring;)</TH><TH>z (&Aring;)</TH></TR>
  <TR><TD>O1
      <TD class="num">0.0000
      <TD class="num">0.0000
      <TD class="num">0.1200
  <TR><TD>H2
      <TD class="num">0.0000
      <TD class="num">0.7600
      <TD class="num">-0.4800
  <TR><TD>H3
      <TD class="num">0.0000
      <TD class="num">-0.7600
      <TD class="num">-0.4800
</TABLE>
</body></html>"""

PROPERTIES_HTML = """<html><body>Release 22 (May 2022)
<div class="box" title="Electric dipole moment"><table class="border">
<tr><th>State</th><th>Config</th><th>State description</th><th>Conf description</th>
<th>Exp. min.</th><th colspan=4>Dipole (Debye)</th><th>Reference</th><th>comment</th>
<th>Point Group</th><th colspan=2>Components</th></tr>
<tr><th>x</th><th>y</th><th>z</th><th>total</th><th>dipole</th><th>quadrupole</th></tr>
<tr><td>1</td><td>1</td><td>1A1</td><td>C2v</td><td>True</td><td></td><td></td><td></td>
<td>1.900</td><td>2000Abc/Def:1</td><td>MW &mu;0</td><td>C2v</td><td>1</td><td>2</td></tr>
<tr><td>1</td><td>2</td><td>1A'</td><td>Cs</td><td></td><td></td><td></td><td></td>
<td>2.500</td><td>2001Ghi</td><td>MW</td><td>Cs</td><td>2</td><td>3</td></tr>
</table></div></body></html>"""


def test_parse_geometry_page_reads_coordinates_and_internal_coordinates():
    geometry = parse_geometry_page(GEOMETRY_HTML)
    assert geometry.release == "Release 22 (May 2022)"
    assert geometry.elements == ("O", "H", "H")
    assert geometry.coordinates_angstrom == ((0.0, 0.0, 0.12), (0.0, 0.76, -0.48),
                                             (0.0, -0.76, -0.48))
    assert geometry.internal_coordinates[0] == InternalCoordinate(
        "rOH", "distance", 0.96, (1, 2), "2000Abc", "re")
    assert [c.atoms for c in geometry.internal_coordinates] == [(1, 2), (2, 1, 3), (255, 1, 2)]


def test_a_geometry_page_without_cartesian_rows_gives_no_atoms():
    html = GEOMETRY_HTML.split("<TR><TD>O1")[0] + "</TABLE>"
    assert parse_geometry_page(html).elements == ()


def test_parse_properties_page_takes_the_first_configuration_of_the_ground_state():
    dipole = parse_properties_page(PROPERTIES_HTML)
    assert (dipole.total_debye, dipole.reference, dipole.comment) == (1.9, "2000Abc/Def:1",
                                                                      "MW μ0")


def test_a_properties_page_without_a_dipole_table_gives_none():
    assert parse_properties_page("<html>Release 22 (May 2022)<table></table></html>") is None


def test_a_record_checksum_is_stable_and_changes_with_any_value():
    first = record_checksum(parse_properties_page(PROPERTIES_HTML))
    again = record_checksum(parse_properties_page(PROPERTIES_HTML))
    changed = record_checksum(parse_properties_page(PROPERTIES_HTML.replace("1.900", "1.901")))
    assert first == again and first != changed
    assert first.startswith("sha256:") and len(first) == 71


@pytest.mark.parametrize("comment, kind", [
    ("re", "equilibrium"), ("re values", "equilibrium"), ("equilibrium", "equilibrium"),
    ("r0", "vibrationally averaged"), ("rz", "vibrationally averaged"),
    ("rs, H in COC plane", "substitution"), ("rm structure", "mass-dependent"),
    ("from symmetry", "not stated"), ("", "not stated"),
])
def test_structure_type_classifies_cccbdb_comments(comment, kind):
    assert structure_type(comment) == kind


def test_distance_and_angle_of_the_synthetic_water_geometry():
    o, h1, h2 = (0.0, 0.0, 0.12), (0.0, 0.76, -0.48), (0.0, -0.76, -0.48)
    assert distance(o, h1) == pytest.approx(0.9682974749528164, abs=1e-12)
    assert angle_degrees(h1, o, h2) == pytest.approx(103.41967361551387, abs=1e-9)


def test_dihedral_of_a_quarter_turn_is_90_degrees_and_of_a_trans_chain_180():
    assert dihedral_degrees((1, 0, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1)) == pytest.approx(90.0)
    assert dihedral_degrees((1, 0, 0), (0, 0, 0), (0, 0, 1), (-1, 0, 1)) == pytest.approx(180.0)


def test_compare_geometry_measures_each_coordinate_and_skips_a_dummy_atom():
    geometry = parse_geometry_page(GEOMETRY_HTML)
    molecule = Molecule(elements=geometry.elements,
                        coordinates_angstrom=geometry.coordinates_angstrom)
    rows = compare_geometry(geometry, molecule)
    assert [r.label for r in rows] == ["rOH", "aHOH"]
    assert rows[0].deviation == pytest.approx(0.008297474952816408, abs=1e-12)
    assert rows[0].structure_type == "equilibrium"
    assert rows[1].structure_type == "vibrationally averaged"


def test_compare_geometry_refuses_a_structure_with_different_atoms():
    geometry = parse_geometry_page(GEOMETRY_HTML)
    molecule = Molecule(elements=("O", "H", "H", "H"), charge=1,
                        coordinates_angstrom=geometry.coordinates_angstrom + ((1.0, 1.0, 1.0),))
    with pytest.raises(ValueError, match="differ from the CCCBDB page's atoms"):
        compare_geometry(geometry, molecule)


def test_is_linear_accepts_carbon_dioxide_and_rejects_water():
    assert is_linear(((0.0, 0.0, 0.0), (0.0, 0.0, 1.162), (0.0, 0.0, -1.162)))
    assert not is_linear(((0.0, 0.0, 0.12), (0.0, 0.76, -0.48), (0.0, -0.76, -0.48)))


def test_a_geometry_page_with_an_unreadable_coordinate_names_the_source_and_table_row():
    html = GEOMETRY_HTML.replace("0.7600", "0.76a", 1)
    with pytest.raises(ValueError, match=r"cccbdb-test, table row 3: coordinate '0.76a' is not"):
        parse_geometry_page(html, source="cccbdb-test")


def test_a_properties_page_with_an_unreadable_dipole_names_the_source_and_table_row():
    html = PROPERTIES_HTML.replace("1.900", "n/a")
    with pytest.raises(ValueError, match=r"cccbdb-test, table row 3: total dipole 'n/a'"):
        parse_properties_page(html, source="cccbdb-test")


def test_a_geometry_row_with_an_unknown_label_prefix_names_the_source_and_row():
    html = GEOMETRY_HTML.replace("<tr><td>aHOH</td>", "<tr><td>xHOH</td>")
    with pytest.raises(ValueError, match=r"cccbdb-test, table row 4: label 'xHOH'"):
        parse_geometry_page(html, source="cccbdb-test")


def test_internal_coordinate_labels_match_their_prefix_case_insensitively():
    geometry = parse_geometry_page(GEOMETRY_HTML.replace("rOH", "ROH"))
    assert (geometry.internal_coordinates[0].label, geometry.internal_coordinates[0].kind) == (
        "ROH", "distance")


def test_an_unknown_element_symbol_names_the_source_and_table_row():
    html = GEOMETRY_HTML.replace("<TD>H2", "<TD>Xq2")
    with pytest.raises(ValueError, match=r"cccbdb-test, table row 3: element 'Xq' is not known"):
        parse_geometry_page(html, source="cccbdb-test")


def test_a_geometry_page_without_a_release_names_the_source():
    with pytest.raises(ValueError, match=r"cccbdb-test: the page names no CCCBDB release"):
        parse_geometry_page("<html><table></table></html>", source="cccbdb-test")


def test_a_cartesian_row_with_fewer_than_four_cells_names_the_source_and_row():
    html = GEOMETRY_HTML.replace('      <TD class="num">0.1200\n', "")
    with pytest.raises(ValueError, match=r"cccbdb-test, table row 2: expected an atom and three"):
        parse_geometry_page(html, source="cccbdb-test")


def test_an_internal_coordinate_row_with_fewer_than_eight_cells_names_the_source_and_row():
    html = GEOMETRY_HTML.replace(
        "<tr><td>rOH</td><td>0.96</td><td>1</td><td>2</td><td></td><td></td><td>2000Abc</td>"
        "<td>re</td></tr>",
        "<tr><td>rOH</td><td>0.96</td><td>1</td><td>2</td></tr>")
    with pytest.raises(ValueError, match=r"cccbdb-test, table row 3: expected 8 cells for 'rOH'"):
        parse_geometry_page(html, source="cccbdb-test")


@pytest.mark.parametrize("comment, kind", [
    ("r(e)", "equilibrium"), ("r_e", "equilibrium"), ("R_E", "equilibrium"),
    ("r_0", "vibrationally averaged"), ("r(0)", "vibrationally averaged"),
    ("R0", "vibrationally averaged"), ("r(z)", "vibrationally averaged"),
    ("r_z", "vibrationally averaged"), ("RZ", "vibrationally averaged"),
    ("r(s)", "substitution"), ("r_s", "substitution"), ("RS", "substitution"),
])
def test_structure_type_accepts_the_bracketed_and_underscored_spellings(comment, kind):
    assert structure_type(comment) == kind


def test_a_reference_20_degrees_above_its_mirror_image_deviates_by_20_degrees():
    # Reference +170 and a computed -170 are 20 degrees apart across the 180-degree seam.
    row = GeometryComparison("dCCCC", "dihedral", (1, 2, 3, 4), 170.0, -170.0, "not stated",
                             "2000Abc")
    assert row.deviation == pytest.approx(20.0, abs=1e-9)


def test_a_reference_of_240_degrees_matches_a_computed_minus_120_degrees():
    row = GeometryComparison("dCCCC", "dihedral", (1, 2, 3, 4), 240.0, -120.0, "not stated",
                             "2000Abc")
    assert row.deviation == pytest.approx(0.0, abs=1e-9)


def test_a_dihedral_deviation_keeps_its_sign_within_the_principal_range():
    row = GeometryComparison("dCCCC", "dihedral", (1, 2, 3, 4), -90.0, -60.0, "not stated",
                             "2000Abc")
    assert row.deviation == pytest.approx(30.0, abs=1e-9)


def test_compare_geometry_takes_a_signed_dihedral_and_wraps_its_deviation():
    # Dihedral of -170 degrees for the four atoms below; the page gives +170.
    phi = math.radians(-170.0)
    geometry = ExperimentalGeometry(
        release="Release 22 (May 2022)", elements=("C", "C", "C", "C"),
        coordinates_angstrom=(), internal_coordinates=(
            InternalCoordinate("dCCCC", "dihedral", 170.0, (1, 2, 3, 4), "2000Abc", "re"),))
    molecule = Molecule(elements=("C", "C", "C", "C"), coordinates_angstrom=(
        (1.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 1.0),
        (math.cos(phi), math.sin(phi), 1.0)))
    (row,) = compare_geometry(geometry, molecule)
    assert row.computed == pytest.approx(-170.0, abs=1e-9)
    assert row.deviation == pytest.approx(20.0, abs=1e-9)


def test_compare_geometry_refuses_an_atom_index_beyond_the_structure():
    geometry = ExperimentalGeometry(
        release="Release 22 (May 2022)", elements=("O", "H", "H"), coordinates_angstrom=(),
        internal_coordinates=(InternalCoordinate("rOX", "distance", 1.0, (1, 9), "2000Abc",
                                                 "re"),))
    molecule = Molecule(elements=("O", "H", "H"), coordinates_angstrom=GEOMETRY_COORDINATES)
    with pytest.raises(ValueError, match="rOX.*atom 9"):
        compare_geometry(geometry, molecule)


GEOMETRY_COORDINATES = ((0.0, 0.0, 0.12), (0.0, 0.76, -0.48), (0.0, -0.76, -0.48))


THERMO_HTML = """<html>Release 22 (May 2022)
<div title="Enthalpy and Entropy and more"></div><table>
<tr><th>Property</th><th>Value</th><th>Uncertainty</th><th>units</th><th>Reference</th>
<th>Comment</th></tr>
<tr><td>Entropy (298.15K)</td><td>188.84</td><td>0.01</td><td>J K-1 mol-1</td><td>CODATA</td>
<td></td></tr></table>
<div title="Vibrational symmetries, frequencies, and intensities"></div><table>
<tr><th>Mode Number</th></tr><tr><th>Fundamental(cm-1)</th></tr>
<tr><td>1</td><td>A1</td><td>3657</td><td></td><td>Shim</td><td>2.9</td><td></td><td>1992Cul</td>
<td></td><td></td></tr>
<tr><td>4</td><td>E</td><td>1627</td><td></td><td>Shim</td><td></td><td></td><td></td><td></td>
<td></td></tr></table></html>"""


def test_the_entropy_and_the_measured_band_intensities_are_read_from_the_properties_page():
    entropy = parse_entropy(THERMO_HTML)
    assert (entropy.joule_per_mol_kelvin, entropy.reference) == (188.84, "CODATA")
    bands = parse_bands(THERMO_HTML)
    assert [(b.symmetry, b.cm1, b.intensity_km_per_mol, b.degeneracy) for b in bands] == [
        ("A1", 3657.0, 2.9, 1), ("E", 1627.0, None, 2)]


def test_an_entropy_in_another_unit_is_rejected():
    with pytest.raises(ValueError, match="unit is 'cal"):
        parse_entropy(THERMO_HTML.replace("J K-1 mol-1", "cal K-1 mol-1"))
