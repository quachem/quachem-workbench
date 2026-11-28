"""The download for a paper of one job or a whole job set (storage/paper.py)."""

import csv
import io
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


def _zip(data: bytes) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(data))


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
    assert [(r[1], r[2]) for r in rows[1:]] == [("1", "acetaldehyde"), ("2", "vinyl alcohol"),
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
