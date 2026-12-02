"""The researcher's IR data saved with a job (storage/annotations.py)."""

from datetime import UTC, datetime, timedelta

import pytest

from qchem_workbench.storage import annotations
from qchem_workbench.storage.annotations import (
    IrAnnotations,
    IrAnnotationStore,
    Peak,
    StaleRecord,
    Trace,
    UvVisAnnotations,
    UvVisAnnotationStore,
)
from qchem_workbench.storage.base import CorruptRecord


def test_saved_peaks_read_back_as_they_were_written(tmp_path):
    store = IrAnnotationStore(tmp_path)
    store.save(IrAnnotations(peaks=[Peak(wavenumber=1715, label="C=O", intensity="s")], trace=None,
                             scale_factor=0.9688, fwhm=10.0))
    assert store.load().peaks[0].model_dump() == {"wavenumber": 1715.0, "label": "C=O",
                                                  "intensity": "s"}


def test_the_record_is_saved_in_the_researcher_folder_of_the_job(tmp_path):
    IrAnnotationStore(tmp_path).save(IrAnnotations(scale_factor=0.97))
    assert (tmp_path / "researcher" / "ir.json").is_file()


def test_a_job_without_saved_ir_data_reads_as_none(tmp_path):
    assert IrAnnotationStore(tmp_path).load() is None


def test_a_trace_over_twenty_thousand_points_is_refused_with_the_reason(tmp_path):
    with pytest.raises(ValueError, match="at most 20000 points"):
        IrAnnotations(peaks=[], trace=Trace(name="t", kind="absorbance", x=[0.0] * 20001,
                                            y=[0.0] * 20001))


def test_more_than_two_thousand_peaks_are_refused_with_the_reason():
    with pytest.raises(ValueError, match="at most 2000 peaks"):
        IrAnnotations(peaks=[Peak(wavenumber=1000)] * 2001)


def test_a_trace_with_more_wavenumbers_than_values_is_refused():
    with pytest.raises(ValueError, match="3 wavenumbers but 2 values"):
        Trace(name="t", kind="absorbance", x=[1.0, 2.0, 3.0], y=[1.0, 2.0])


def test_an_unreadable_record_is_reported_with_its_file(tmp_path):
    (tmp_path / "researcher").mkdir()
    (tmp_path / "researcher" / "ir.json").write_text("{", encoding="utf-8")
    with pytest.raises(CorruptRecord, match="ir.json is not a readable IR record"):
        IrAnnotationStore(tmp_path).load()


# The UV-Vis record ------------------------------------------------------------------------------

def test_saved_uv_vis_bands_read_back_as_they_were_written(tmp_path):
    from qchem_workbench.storage.annotations import Band, UvVisAnnotations, UvVisAnnotationStore

    store = UvVisAnnotationStore(tmp_path)
    store.save(UvVisAnnotations(bands=[Band(wavelength_nm=254.0, epsilon=12000.0,
                                            label="benzenoid")],
                                trace=None, fwhm_ev=0.25, shift_ev=-0.1, axis="nm"))
    loaded = store.load()
    assert (loaded.bands[0].wavelength_nm, loaded.fwhm_ev, loaded.shift_ev) == (254.0, 0.25, -0.1)
    assert (tmp_path / "researcher" / "uv-vis.json").is_file()


def test_a_broadening_width_of_zero_is_refused_with_the_reason():
    from qchem_workbench.storage.annotations import UvVisAnnotations

    with pytest.raises(ValueError, match="between 0.01 and 2 eV"):
        UvVisAnnotations(bands=[], trace=None, fwhm_ev=0.0, shift_ev=0.0, axis="nm")


def test_an_energy_shift_beyond_three_ev_is_refused_with_the_reason():
    from qchem_workbench.storage.annotations import UvVisAnnotations

    with pytest.raises(ValueError, match="between -3 and 3 eV"):
        UvVisAnnotations(shift_ev=3.5)


def test_a_uv_vis_trace_over_twenty_thousand_points_is_refused_with_the_reason():
    from qchem_workbench.storage.annotations import UvVisTrace

    with pytest.raises(ValueError, match="at most 20000 points, so thin it or cut it to 190-800"):
        UvVisTrace(name="t", kind="absorbance", x_nm=[300.0] * 20001, y=[0.1] * 20001)


def test_more_than_two_thousand_uv_vis_bands_are_refused_with_the_reason():
    from qchem_workbench.storage.annotations import Band, UvVisAnnotations

    with pytest.raises(ValueError, match="at most 2000 bands"):
        UvVisAnnotations(bands=[Band(wavelength_nm=254.0)] * 2001)


def test_an_unreadable_uv_vis_record_is_reported_with_its_file(tmp_path):
    from qchem_workbench.storage.annotations import UvVisAnnotationStore

    (tmp_path / "researcher").mkdir()
    (tmp_path / "researcher" / "uv-vis.json").write_text("{", encoding="utf-8")
    with pytest.raises(CorruptRecord, match="uv-vis.json is not a readable UV-Vis record"):
        UvVisAnnotationStore(tmp_path).load()


@pytest.mark.parametrize("wavelength", [0.0, -250.0])
def test_a_uv_vis_trace_point_at_or_below_zero_nm_is_refused(wavelength):
    from qchem_workbench.storage.annotations import UvVisTrace

    with pytest.raises(ValueError, match="greater than 0"):
        UvVisTrace(name="t", kind="absorbance", x_nm=[300.0, wavelength], y=[0.1, 0.2])


TICK = datetime(2026, 12, 2, 8, 0, tzinfo=UTC)


def test_two_saves_in_one_clock_tick_get_different_stamps(tmp_path, monkeypatch):
    monkeypatch.setattr(annotations, "_now", lambda: TICK)
    store = IrAnnotationStore(tmp_path)
    first = store.save(IrAnnotations(scale_factor=0.97), base=None)
    second = store.save(IrAnnotations(scale_factor=0.95), base=first.updated_at)
    assert (first.updated_at, second.updated_at) == (TICK, TICK + timedelta(microseconds=1))


def test_a_stale_save_in_the_same_clock_tick_as_a_newer_save_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(annotations, "_now", lambda: TICK)
    store = IrAnnotationStore(tmp_path)
    first = store.save(IrAnnotations(scale_factor=0.97), base=None)
    store.save(IrAnnotations(scale_factor=0.95), base=first.updated_at)
    with pytest.raises(StaleRecord):
        store.save(IrAnnotations(scale_factor=0.90), base=first.updated_at)
    assert store.load().scale_factor == 0.95


def test_the_saved_record_carries_the_stamp_the_store_gave_it(tmp_path, monkeypatch):
    monkeypatch.setattr(annotations, "_now", lambda: TICK)
    saved = UvVisAnnotationStore(tmp_path).save(UvVisAnnotations(fwhm_ev=0.4), base=None)
    assert (saved.updated_at, UvVisAnnotationStore(tmp_path).load().updated_at) == (TICK, TICK)
