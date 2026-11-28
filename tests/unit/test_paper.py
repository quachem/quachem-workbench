"""The download for a paper of one job or a whole job set (storage/paper.py)."""

import csv
import zipfile

import pytest

from qchem_workbench.core.result import STUB_ENGINE_KEY
from qchem_workbench.storage.annotations import IrAnnotations, Peak
from qchem_workbench.storage.paper import PaperEntry, PaperTooLarge, paper_zip


def entry(result, name=None, annotations=None):
    name = name or (result.final_molecule.name if result.final_molecule else "job")
    return PaperEntry(job_id=f"job-{name.replace(' ', '-')}", name=name, task="opt-freq",
                      method="r2scan-3c", basis="def2-mtzvpp", result=result,
                      provisional_defaults=("method",), annotations=annotations)


@pytest.fixture
def finished_water(completed_result):
    return completed_result


@pytest.fixture
def three_isomers(completed_result):
    energies = {"acetaldehyde": -153.82, "vinyl alcohol": -153.80, "oxirane": -153.78}
    return [(name, completed_result.model_copy(update={"energy_hartree": e}))
            for name, e in energies.items()]


@pytest.fixture
def stub_result(completed_result):
    prov = completed_result.provenance
    return completed_result.model_copy(update={"provenance": prov.model_copy(update={
        "engine_versions": {**prov.engine_versions, STUB_ENGINE_KEY: "0.1.0"}})})


def _zip(archive) -> zipfile.ZipFile:
    return zipfile.ZipFile(archive.file)


def _spectra(z) -> list[str]:
    return z.read("spectra.csv").decode().splitlines()


def test_a_jobs_paper_bundle_holds_these_files(finished_water):
    names = sorted(_zip(paper_zip([entry(finished_water)], set_name=None)).namelist())
    assert names == ["METHODS.md", "README.txt", "water-frequencies.csv", "water-result.json",
                     "water-summary.txt", "water.xyz"]


def test_a_jobs_paper_bundle_adds_the_saved_peaks_and_scales_by_the_saved_factor(finished_water):
    saved = IrAnnotations(peaks=[Peak(wavenumber=1595, label="bend", intensity="m")],
                          scale_factor=0.96)
    z = _zip(paper_zip([entry(finished_water, annotations=saved)], set_name=None))
    assert "water-measured-peaks.json" in z.namelist()
    rows = z.read("water-frequencies.csv").decode().splitlines()
    assert rows[1] == "# Scale factor 0.96 (saved with the job by the researcher)"
    assert rows[3] == "1,1636.55,1571.088,79.2,false"


def test_a_sets_paper_bundle_has_one_methods_paragraph_naming_every_molecule(three_isomers):
    z = _zip(paper_zip([entry(r, n) for n, r in three_isomers], set_name="C2H4O isomers"))
    methods = z.read("METHODS.md").decode()
    assert methods.count("Calculations on") == 1
    assert "Calculations on the three molecules acetaldehyde, vinyl alcohol and oxirane used" \
        in methods


def test_a_set_at_two_levels_of_theory_has_one_paragraph_per_level(three_isomers, make_prov):
    name, other = three_isomers[2]
    hf = other.model_copy(update={"provenance": make_prov(other.final_molecule, method="hf",
                                                          basis="def2-svp")})
    z = _zip(paper_zip([entry(r, n) for n, r in three_isomers[:2]] + [entry(hf, name)],
                       set_name="C2H4O isomers"))
    methods = z.read("METHODS.md").decode()
    assert methods.count("Calculations on") == 2
    assert "Calculations on the two molecules acetaldehyde and vinyl alcohol used" in methods
    assert "Calculations on the molecule oxirane used" in methods


def test_a_sets_paper_bundle_holds_a_folder_per_molecule_and_the_set_files(three_isomers):
    names = set(_zip(paper_zip([entry(r, n) for n, r in three_isomers],
                               set_name="C2H4O isomers")).namelist())
    assert {"structures.xyz", "comparison.csv", "spectra.csv", "METHODS.md", "README.txt",
            "acetaldehyde/acetaldehyde.xyz", "vinyl alcohol/vinyl alcohol-summary.txt",
            "oxirane/oxirane-result.json"} <= names


def test_the_comparison_ranks_the_set_lowest_first(three_isomers):
    z = _zip(paper_zip([entry(r, n) for n, r in three_isomers], set_name="C2H4O isomers"))
    rows = list(csv.reader(line for line in z.read("comparison.csv").decode().splitlines()
                           if not line.startswith("#")))
    assert [(r[2], r[3]) for r in rows[1:]] == [("1", "acetaldehyde"), ("2", "vinyl alcohol"),
                                                ("3", "oxirane")]


def test_the_set_spectra_have_one_column_per_molecule_on_a_2_cm1_grid(three_isomers):
    z = _zip(paper_zip([entry(r, n) for n, r in three_isomers], set_name="C2H4O isomers"))
    rows = [line for line in z.read("spectra.csv").decode().splitlines()
            if not line.startswith("#")]
    assert rows[0] == 'wavenumber_cm1,"acetaldehyde","vinyl alcohol","oxirane"'
    assert [r.split(",")[0] for r in rows[1:3]] == ["400", "402"]
    assert len(rows) == 1 + 1801


def test_the_structures_file_holds_every_structure_one_after_another(three_isomers):
    z = _zip(paper_zip([entry(r, n) for n, r in three_isomers], set_name="C2H4O isomers"))
    lines = z.read("structures.xyz").decode().splitlines()
    assert [lines[0], lines[5], lines[10]] == ["3", "3", "3"]


def test_a_stand_in_result_is_labelled_in_the_readme(stub_result):
    z = _zip(paper_zip([entry(stub_result)], set_name=None))
    assert "stand-in values" in z.read("README.txt").decode()


def test_the_readme_names_a_set_job_without_a_completed_result(three_isomers):
    entries = [entry(r, n) for n, r in three_isomers] + [
        PaperEntry(job_id="job-x", name="ketene", task="opt-freq", method="r2scan-3c",
                   basis="def2-mtzvpp", result=None)]
    readme = _zip(paper_zip(entries, set_name="C2H4O isomers")).read("README.txt").decode()
    assert "the archive holds no files for them: ketene." in readme


def test_a_bundle_above_the_limit_is_refused(finished_water, monkeypatch):
    from qchem_workbench.storage import paper
    monkeypatch.setattr(paper, "MAX_PAPER_BYTES", 100)
    with pytest.raises(PaperTooLarge):
        paper_zip([entry(finished_water)], set_name=None)


def test_writing_stops_at_the_first_file_that_passes_the_limit(finished_water, monkeypatch):
    from qchem_workbench.storage import paper
    made = []
    real = paper.summary_text
    monkeypatch.setattr(paper, "summary_text", lambda e: made.append("summary") or real(e))
    monkeypatch.setattr(paper, "MAX_PAPER_BYTES", 100)
    with pytest.raises(PaperTooLarge):
        paper_zip([entry(finished_water)], set_name=None)
    # METHODS.md is written first and passes 100 bytes, so the summary is never made.
    assert made == []


def test_a_bundle_larger_than_the_spool_is_written_to_a_temporary_file(three_isomers,
                                                                      monkeypatch):
    from qchem_workbench.storage import paper
    monkeypatch.setattr(paper, "SPOOL_BYTES", 1000)
    archive = paper_zip([entry(r, n) for n, r in three_isomers], set_name="C2H4O isomers")
    assert archive.file._rolled is True and archive.size > 1000
    assert len(_zip(archive).namelist()) == archive.files == 17
    archive.close()


def test_two_molecules_whose_names_differ_only_in_case_get_two_folders(completed_result):
    entries = [entry(completed_result, "Water"), entry(completed_result, "water")]
    names = _zip(paper_zip(entries, set_name="pair")).namelist()
    assert "Water/Water.xyz" in names and "water-job-water/water.xyz" in names


def test_a_molecule_named_like_a_set_file_gets_a_folder_with_its_job_id(completed_result):
    names = _zip(paper_zip([entry(completed_result, "readme.txt")], set_name="one")).namelist()
    assert "readme.txt-job-readme.txt/readme.txt.xyz" in names


def test_a_molecule_named_with_a_reserved_windows_name_gets_an_underscore(completed_result):
    names = _zip(paper_zip([entry(completed_result, "CON")], set_name="one")).namelist()
    assert "_CON/_CON.xyz" in names


def test_the_set_spectra_use_the_factor_every_job_at_a_level_saved(three_isomers):
    saved = IrAnnotations(scale_factor=0.96, fwhm=20)
    z = _zip(paper_zip([entry(r, n, saved) for n, r in three_isomers], set_name="C2H4O isomers"))
    assert _spectra(z)[1] == ("# r2SCAN-3c: scale factor 0.96 (saved with every job at this "
                              "level by the researcher); line width 20 cm-1 (saved with every "
                              "job at this level)")


def test_the_set_spectra_are_unscaled_when_one_job_at_the_level_has_no_saved_factor(
        three_isomers):
    saved = IrAnnotations(scale_factor=0.96)
    entries = [entry(r, n, saved if n != "oxirane" else None) for n, r in three_isomers]
    z = _zip(paper_zip(entries, set_name="C2H4O isomers"))
    assert _spectra(z)[1] == ("# r2SCAN-3c: scale factor 1 (unscaled, because the jobs at this "
                              "level have different saved factors or some have none); line "
                              "width 10 cm-1 (the workbench's display default)")


def test_the_set_spectra_give_each_level_of_theory_its_own_factor(three_isomers):
    import dataclasses
    saved = IrAnnotations(scale_factor=0.96)
    entries = [entry(r, n, saved) for n, r in three_isomers[:2]]
    hf = dataclasses.replace(entry(three_isomers[2][1], "oxirane"), method="hf",
                             basis="def2-svp")
    lines = _spectra(_zip(paper_zip([*entries, hf], set_name="C2H4O isomers")))
    assert lines[1:4] == [
        "# r2SCAN-3c: scale factor 0.96 (saved with every job at this level by the researcher); "
        "line width 10 cm-1 (the workbench's display default)",
        "# HF/def2-SVP: scale factor 1 (unscaled; no job at this level has a saved factor); "
        "line width 10 cm-1 (the workbench's display default)",
        'wavenumber_cm1,"acetaldehyde (r2SCAN-3c)","vinyl alcohol (r2SCAN-3c)",'
        '"oxirane (HF/def2-SVP)"']


def test_the_comparison_csv_names_each_level_as_researchers_write_it(three_isomers):
    z = _zip(paper_zip([entry(r, n) for n, r in three_isomers], set_name="C2H4O isomers"))
    rows = [line for line in z.read("comparison.csv").decode().splitlines()
            if not line.startswith("#")]
    first = next(csv.DictReader(rows))
    assert (first["level"], first["level_display"]) == ("r2scan-3c/def2-mtzvpp", "r2SCAN-3c")


def test_a_paper_without_a_completed_job_raises_nothing_to_download():
    from qchem_workbench.storage.paper import NothingToDownload
    with pytest.raises(NothingToDownload):
        paper_zip([PaperEntry(job_id="job-x", name="ketene", task="opt-freq",
                              method="r2scan-3c", basis="def2-mtzvpp", result=None)],
                  set_name=None)
