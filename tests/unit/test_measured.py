"""Measured spectra and peak lists as `qcw sets match` reads them, with the interface's rules.
The JCAMP-DX cases are files in tests/fixtures/jcamp/, which web/app/src/chem/jcamp.test.ts
reads too."""

import json
from pathlib import Path

import pytest

from qchem_workbench.chem.measured import parse_jcamp, read_peaks, read_spectrum, tokenize

JCAMP = Path(__file__).parents[1] / "fixtures" / "jcamp"
EXPECTED = json.loads((JCAMP / "expected.json").read_text("utf-8"))["files"]
SPECTRA = {k: v for k, v in EXPECTED.items() if "error" not in v}
REFUSED = {k: v for k, v in EXPECTED.items() if "error" in v}


def test_the_compressed_characters_of_jcamp_dx_4_24_are_read():
    assert [f"{k}:{v:g}" for k, v in tokenize("100@A1%J2T")] == [
        "abs:100", "abs:0", "abs:11", "dif:0", "dif:12", "dup:2"]


@pytest.mark.parametrize("name", sorted(SPECTRA))
def test_a_shared_jcamp_file_gives_its_expected_spectrum(name):
    spectrum = parse_jcamp((JCAMP / name).read_text("utf-8"))
    want = SPECTRA[name]
    assert (spectrum.title, spectrum.kind) == (want["title"], want["kind"])
    assert spectrum.x == pytest.approx(want["x"]) and spectrum.y == pytest.approx(want["y"])


@pytest.mark.parametrize("name", sorted(REFUSED))
def test_a_malformed_shared_jcamp_file_is_refused_with_a_plain_message(name):
    with pytest.raises(ValueError) as refused:
        parse_jcamp((JCAMP / name).read_text("utf-8"))
    assert str(refused.value).startswith(REFUSED[name]["error"])


def test_a_two_column_file_is_read_sorted_with_its_header_skipped():
    spectrum = read_spectrum("film.csv", "wavenumber,T\n1800,0.9\n1700,0.2\n", "transmittance")
    assert (spectrum.x, spectrum.y, spectrum.kind) == ([1700, 1800], [0.2, 0.9], "transmittance")


def test_a_peak_list_with_labels_and_commas_gives_the_wavenumbers():
    assert read_peaks("1715 s C=O\n# comment\n2970, 1748") == [1715.0, 2970.0, 1748.0]


def test_a_peak_list_item_without_a_wavenumber_is_refused():
    with pytest.raises(ValueError, match='"strong" does not start with a wavenumber'):
        read_peaks("1715\nstrong")


PEAK_CASES = json.loads((Path(__file__).parents[1] / "fixtures" / "measured-peaks.json")
                        .read_text("utf-8"))["parse"]


@pytest.mark.parametrize("case", PEAK_CASES, ids=[c["name"] for c in PEAK_CASES])
def test_a_peak_list_reads_as_the_shared_fixture_says(case):
    from dataclasses import asdict

    from qchem_workbench.chem.measured import read_peak_entries

    assert [asdict(p) for p in read_peak_entries(case["text"])] == case["peaks"]


@pytest.mark.parametrize("line", ["254 log e 400", "254 1e400"])
def test_a_band_with_a_non_finite_epsilon_is_refused_with_its_line_number(line):
    from qchem_workbench.chem.measured import read_band_entries

    with pytest.raises(ValueError, match=f'line 2: "{line}" has a molar absorption coefficient'):
        read_band_entries(f"205\n{line}")
