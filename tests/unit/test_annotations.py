"""The researcher's IR data saved with a job (storage/annotations.py)."""

import pytest

from qchem_workbench.storage.annotations import IrAnnotations, IrAnnotationStore, Peak, Trace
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
