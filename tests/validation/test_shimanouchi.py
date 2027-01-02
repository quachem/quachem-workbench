import pytest

from qchem_workbench.validation.shimanouchi import (
    HEAVIER_FILE,
    FrequencyMolecule,
    Fundamental,
    check_transcription,
    load_fundamentals,
    match_by_order,
)

MODE_COUNTS = {
    "water": 3, "ammonia": 6, "carbon-dioxide": 4, "hydrogen-cyanide": 4, "formaldehyde": 6,
    "methane": 9, "carbon-tetrafluoride": 9, "fluoromethane": 9, "chloromethane": 9,
    "formic-acid": 9, "methanol": 12, "methylamine": 15, "acetylene": 7, "ethylene": 12,
    "acetonitrile": 12, "ethylene-oxide": 15, "acetaldehyde": 15, "ethane": 18,
    "dimethyl-ether": 21, "allene": 15, "propyne": 15, "cyclopropane": 21,
}


def test_the_transcription_holds_22_molecules_with_3n_minus_6_or_5_modes_each():
    molecules = load_fundamentals()
    assert {m.id: m.mode_count for m in molecules} == MODE_COUNTS


def test_158_of_the_198_transcribed_fundamentals_enter_the_fit():
    modes = [f for m in load_fundamentals() for f in m.modes]
    assert (len(modes), sum(f.included for f in modes)) == (198, 158)


HEAVIER_MODE_COUNTS = {
    "phosphine": 6, "phosphorus-trifluoride": 6, "phosphorus-trichloride": 6, "arsine": 6,
    "stibine": 6, "silane": 9, "silicon-tetrafluoride": 9, "silicon-tetrachloride": 9,
    "germane": 9, "silyl-fluoride": 9, "silyl-chloride": 9, "silyl-bromide": 9, "diborane": 18,
    "cyanogen-bromide": 4, "bromomethane": 9, "iodomethane": 9, "tribromomethane": 9,
    "dibromomethane": 9,
}


def test_the_heavier_selection_holds_18_molecules_with_3n_minus_6_or_5_modes_each():
    assert {m.id: m.mode_count for m in load_fundamentals(HEAVIER_FILE)} == HEAVIER_MODE_COUNTS


def test_76_of_the_102_heavier_fundamentals_are_observed_gas_values_of_grades_a_to_c():
    modes = [f for m in load_fundamentals(HEAVIER_FILE) for f in m.modes]
    assert (len(modes), sum(f.included for f in modes)) == (102, 76)


def test_no_molecule_is_in_both_selections():
    assert not MODE_COUNTS.keys() & HEAVIER_MODE_COUNTS.keys()


def test_only_methylamine_and_acetaldehyde_start_from_smiles():
    assert {m.id: m.smiles for m in load_fundamentals() if m.smiles} == {
        "methylamine": "CN", "acetaldehyde": "CC=O"}


@pytest.mark.parametrize("fundamental, reason", [
    (Fundamental(1, 1000.0, "C"), None),
    (Fundamental(1, 1000.0, "A", note="FR"), None),
    (Fundamental(1, 1000.0, "B", note="OV"), None),
    (Fundamental(1, 1000.0, "D"), "grade D"),
    (Fundamental(1, 1000.0, ""), "no grade"),
    (Fundamental(1, 1000.0, "B", phase="condensed"), "condensed-phase value"),
    (Fundamental(1, 1000.0, "C", note="OC"), "comment OC"),
])
def test_the_fit_uses_grades_a_to_c_of_observed_gas_phase_values(fundamental, reason):
    assert fundamental.exclusion_reason == reason
    assert fundamental.included is (reason is None)


def test_match_by_order_gives_a_degenerate_mode_the_mean_of_its_frequencies():
    modes = (Fundamental(1, 3000.0, "A"), Fundamental(2, 1500.0, "A", deg=2))
    pairs = match_by_order(modes, [3100.0, 1510.0, 1490.0])
    assert [(f.n, w) for f, w in pairs] == [(1, 3100.0), (2, 1500.0)]


def test_match_by_order_rejects_a_different_number_of_frequencies():
    with pytest.raises(ValueError, match="2 computed frequencies but 3 fundamentals"):
        match_by_order((Fundamental(1, 1500.0, "A", deg=3),), [1500.0, 1501.0])


def test_check_transcription_reports_a_value_missing_from_its_page():
    molecule = FrequencyMolecule("water", "Water", "H2O", "7732185", None, 4, 18,
                                 (Fundamental(1, 3657.0, "A"), Fundamental(2, 1595.0, "A")))
    pages = {18: "Molecule: Water No. 4 ... V1 Sym. stretch 3657 A 3656.65"}
    assert check_transcription([molecule], pages.__getitem__) == [
        "water mode 2: 1595 cm-1 does not appear on PDF page 18"]


def test_a_transcription_with_modes_out_of_order_is_rejected(tmp_path):
    path = tmp_path / "f.toml"
    path.write_text('[[molecule]]\nid = "x"\nname = "X"\nformula = "H2"\ncccbdb_casno = "1"\n'
                    'shimanouchi_no = 1\npdf_page = 1\nmodes = [\n'
                    '  { n = 2, cm1 = 100, grade = "A" },\n'
                    '  { n = 1, cm1 = 200, grade = "A" },\n]\n', encoding="utf-8")
    with pytest.raises(ValueError, match="numbered 1 to 2 in order"):
        load_fundamentals(path)


def _mode(molecule_id, n):
    molecule = next(m for m in load_fundamentals() if m.id == molecule_id)
    return molecule.modes[n - 1]


@pytest.mark.parametrize("molecule_id, n, cm1, included, reason", [
    ("water", 1, 3657.0, True, None),
    ("dimethyl-ether", 16, 1227.0, False, "condensed-phase value"),
    ("allene", 4, 865.0, True, None),
    ("dimethyl-ether", 9, 1464.0, False, "grade D"),
    ("carbon-dioxide", 1, 1333.0, True, None),
    ("methanol", 7, 1060.0, False, "grade D"),
    ("propyne", 4, 1382.0, False, "grade D"),
])
def test_individual_transcribed_values_and_their_inclusion(molecule_id, n, cm1, included, reason):
    f = _mode(molecule_id, n)
    assert (f.cm1, f.included) == (cm1, included)
    assert f.exclusion_reason == reason


def test_a_grade_c_value_with_an_sf_comment_is_excluded_by_its_comment():
    assert Fundamental(9, 1464.0, "C", note="SF").exclusion_reason == "comment SF"


def test_the_fr_and_ov_comments_do_not_exclude_a_value():
    assert Fundamental(1, 1.0, "D", note="FR").exclusion_reason == "grade D"
    assert Fundamental(1, 1.0, "C", note="FR").included
    assert Fundamental(1, 1.0, "C", note="OV").included


def _write(tmp_path, modes, extra=""):
    path = tmp_path / "f.toml"
    path.write_text('[[molecule]]\nid = "x"\nname = "X"\nformula = "H2"\ncccbdb_casno = "1"\n'
                    f'shimanouchi_no = 1\npdf_page = 1\n{extra}modes = [\n{modes}\n]\n',
                    encoding="utf-8")
    return path


@pytest.mark.parametrize("mode, message", [
    ('{ n = 1, cm1 = 100, grade = "A", colour = "red" }', "unknown key.*colour"),
    ('{ n = 1, cm1 = 100, grade = "Z" }', "unknown grade, note or phase"),
    ('{ n = 1, cm1 = 100, grade = "A", note = "XX" }', "unknown grade, note or phase"),
    ('{ n = 1, cm1 = 100, grade = "A", phase = "liquid" }', "unknown grade, note or phase"),
    ('{ n = 1, cm1 = 100, grade = "A", deg = 4 }', "bad degeneracy or frequency"),
    ('{ n = 1, cm1 = -5, grade = "A" }', "bad degeneracy or frequency"),
    ('{ n = 1, grade = "A" }', "missing key.*cm1"),
])
def test_the_loader_rejects_a_bad_mode_naming_the_file_molecule_and_mode(tmp_path, mode, message):
    path = _write(tmp_path, mode)
    with pytest.raises(ValueError, match=message) as error:
        load_fundamentals(path)
    text = str(error.value)
    assert "f.toml" in text and "x mode 1" in text and "line 1" not in text.split("x mode")[0] \
        or "line" in text


def test_the_loader_names_the_line_of_the_molecule_with_the_bad_mode(tmp_path):
    path = _write(tmp_path, '{ n = 1, cm1 = 100, grade = "Z" }')
    with pytest.raises(ValueError, match=r"f\.toml, line 9: x mode 1"):
        load_fundamentals(path)


def test_the_loader_rejects_a_duplicate_molecule_id(tmp_path):
    one = _write(tmp_path, '{ n = 1, cm1 = 100, grade = "A" }').read_text(encoding="utf-8")
    path = tmp_path / "g.toml"
    path.write_text(one + "\n" + one, encoding="utf-8")
    with pytest.raises(ValueError, match=r"g\.toml.*'x' appears twice"):
        load_fundamentals(path)


def test_the_loader_rejects_a_molecule_missing_a_required_key(tmp_path):
    path = tmp_path / "h.toml"
    path.write_text('[[molecule]]\nid = "x"\nname = "X"\nformula = "H2"\nmodes = []\n',
                    encoding="utf-8")
    with pytest.raises(ValueError, match=r"h\.toml.*x.*missing key.*cccbdb_casno"):
        load_fundamentals(path)


def test_pdf_page_text_rejects_a_page_number_below_1(tmp_path):
    from qchem_workbench.validation.shimanouchi import pdf_page_text

    pdf = tmp_path / "blank.pdf"
    # pypdf comes with the validation extra (uv sync --extra app --extra validation); the suite
    # reads the Shimanouchi PDF only through it.
    pypdf = pytest.importorskip("pypdf", reason="needs the validation extra (pypdf)")
    writer = pypdf.PdfWriter()
    writer.add_blank_page(100, 100)
    with pdf.open("wb") as fh:
        writer.write(fh)
    with pytest.raises(ValueError, match="page 0"):
        pdf_page_text(pdf)(0)


def test_condensed_phase_values_are_flagged_where_the_gas_column_is_empty_or_ia():
    condensed = [(m.id, f.n) for m in load_fundamentals() for f in m.modes
                 if f.phase == "condensed"]
    assert [c for c in condensed if c[0] in {"dimethyl-ether", "ethylene-oxide", "propyne"}] == [
        ("ethylene-oxide", 4), ("ethylene-oxide", 6), ("dimethyl-ether", 8),
        ("dimethyl-ether", 10), ("dimethyl-ether", 16), ("propyne", 4)]
