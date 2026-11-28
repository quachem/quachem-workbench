"""Measured spectra and peak lists as `qcw sets match` reads them, with the interface's rules
(web/app/src/chem/jcamp.test.ts and spectrum.test.ts hold the same cases)."""

import pytest

from qchem_workbench.chem.measured import (
    MeasuredSpectrum,
    parse_jcamp,
    read_peaks,
    read_spectrum,
    tokenize,
)


def test_the_compressed_characters_of_jcamp_dx_4_24_are_read():
    assert [f"{k}:{v:g}" for k, v in tokenize("100@A1%J2T")] == [
        "abs:100", "abs:0", "abs:11", "dif:0", "dif:12", "dup:2"]


def test_an_affn_table_is_read_with_its_factors_and_transmittance_units():
    text = "\n".join(["##TITLE=test", "##JCAMP-DX=4.24", "##XUNITS=1/CM",
                      "##YUNITS=TRANSMITTANCE", "##XFACTOR=1", "##YFACTOR=0.5", "##FIRSTX=4000",
                      "##LASTX=3997", "##NPOINTS=4", "##XYDATA=(X++(Y..Y))", "4000 190 188",
                      "3998 186 184", "##END="])
    assert parse_jcamp(text) == MeasuredSpectrum(
        title="test", x=[4000, 3999, 3998, 3997], y=[95, 94, 93, 92], kind="transmittance")


def test_a_dif_dup_table_drops_each_lines_repeated_check_value():
    text = "\n".join(["##TITLE=difdup", "##XUNITS=1/CM", "##YUNITS=ABSORBANCE", "##FIRSTX=1000",
                      "##LASTX=1005", "##NPOINTS=6", "##XYDATA=(X++(Y..Y))", "1000A0JJ",
                      "1002A2%T", "1004A2J", "##END="])
    assert parse_jcamp(text).y == [10, 11, 12, 12, 12, 13]


def test_a_spectrum_whose_x_axis_is_not_in_wavenumbers_is_refused():
    with pytest.raises(ValueError, match="the x axis is in MICROMETERS"):
        parse_jcamp("##XUNITS=MICROMETERS\n##PEAK TABLE=(XY..XY)\n5.8,1\n##END=")


def test_a_two_column_file_is_read_sorted_with_its_header_skipped():
    spectrum = read_spectrum("film.csv", "wavenumber,T\n1800,0.9\n1700,0.2\n", "transmittance")
    assert (spectrum.x, spectrum.y, spectrum.kind) == ([1700, 1800], [0.2, 0.9], "transmittance")


def test_a_peak_list_with_labels_and_commas_gives_the_wavenumbers():
    assert read_peaks("1715 s C=O\n# comment\n2970, 1748") == [1715.0, 2970.0, 1748.0]


def test_a_peak_list_item_without_a_wavenumber_is_refused():
    with pytest.raises(ValueError, match='"strong" does not start with a wavenumber'):
        read_peaks("1715\nstrong")
