from pathlib import Path

import pytest
from helpers import nmr_block, nmr_result_for

from qchem_workbench.chem.smiles import molecule_from_smiles
from qchem_workbench.core import methods
from qchem_workbench.validation.jobs import JobOutcome, JobSpec
from qchem_workbench.validation.nmr import NmrA0Molecule, load_nmr_a0, render_nmr, run_nmr_a0

METHANE = NmrA0Molecule("methane", "C")
METHANE_MOLECULE = molecule_from_smiles("C", name="methane")


def fake_run(cpu, gpu):
    """A runner that answers each NMR job with methane shieldings: the carbon's and the same
    value for every hydrogen, per device."""

    def run(spec: JobSpec) -> JobOutcome:
        device = dict(spec.calculation)["device"]
        c, h = cpu if device == "cpu" else gpu
        block = nmr_block(METHANE_MOLECULE, [c, h, h, h, h])
        block = block.model_copy(update={"device": device})
        result = nmr_result_for(METHANE_MOLECULE, block)
        result = result.model_copy(update={"provenance": result.provenance.model_copy(
            update={"device": device})})
        return JobOutcome(spec, "completed", Path("job"), result, None)
    return run


@pytest.fixture
def b3lyp_on_the_gpu(monkeypatch):
    from dataclasses import replace

    monkeypatch.setitem(methods.NMR_METHODS, "b3lyp",
                        replace(methods.NMR_METHODS["b3lyp"], gpu_enabled=True))


def test_nmr_a0_passes_when_gpu_and_cpu_shieldings_agree_within_1e_3_ppm(b3lyp_on_the_gpu):
    section = run_nmr_a0(fake_run((195.5610, 31.4320), (195.5612, 31.4318)), [METHANE],
                         ("b3lyp",))
    [row] = section["rows"]
    assert row["passed"] is True
    assert row["max_difference_ppm"] == pytest.approx(2e-4, abs=1e-12)


def test_nmr_a0_fails_when_one_shielding_differs_by_more_than_1e_3_ppm(b3lyp_on_the_gpu):
    section = run_nmr_a0(fake_run((195.561, 31.432), (195.563, 31.432)), [METHANE], ("b3lyp",))
    assert section["rows"][0]["passed"] is False


def test_nmr_a0_skips_a_method_that_runs_on_the_cpu_only_with_the_reason():
    section = run_nmr_a0(fake_run((1.0, 1.0), (1.0, 1.0)), [METHANE], ("cam-b3lyp",))
    assert section["rows"] == []
    assert "range-separated" in section["skipped_methods"][0]["reason"]


def test_the_job_file_of_an_nmr_validation_job_has_the_nmr_sub_table_after_the_calculation():
    spec = JobSpec.make("nmr", "methane", "C", nmr={"basis": "pcsseg-1"},
                        task="single-point", method="hf", basis="pcsseg-1")
    assert ('[calculation]\nbasis = "pcsseg-1"\nmethod = "hf"\ntask = "single-point"\n\n'
            '[calculation.nmr]\nbasis = "pcsseg-1"\n') in spec.input_toml()


def test_the_nmr_a0_selection_lists_six_molecules():
    assert [m.id for m in load_nmr_a0()] == ["methane", "ethylene", "benzene", "acetone",
                                             "acetonitrile", "methanol"]


def test_the_nmr_report_section_names_each_row_and_the_skipped_methods(b3lyp_on_the_gpu):
    section = run_nmr_a0(fake_run((195.5610, 31.4320), (195.5612, 31.4318)), [METHANE],
                         ("b3lyp", "hf"))
    text = "\n".join(render_nmr({"a0": section}))
    assert "| methane | b3lyp/pcsseg-1 | 2.0e-04 | PASS |" in text
    assert "hf is not compared, because it runs on the CPU only" in text
