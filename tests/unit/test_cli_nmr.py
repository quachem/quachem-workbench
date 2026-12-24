import json

import pytest
from helpers import nmr_block, nmr_result_for
from typer.testing import CliRunner

from qchem_workbench.chem.smiles import molecule_from_smiles
from qchem_workbench.cli import main as cli
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.jobs.manager import NewJob, SubmissionRequest
from qchem_workbench.jobs.references import reference_project_id

runner = CliRunner()
ACETONE = molecule_from_smiles("CC(C)=O", name="acetone")
TMS = molecule_from_smiles("C[Si](C)(C)C", name="TMS")
ACETONE_ISOS = [180.0, 0.0, 180.0, -400.0, 29.9, 29.9, 29.9, 29.9, 29.9, 30.2]
TMS_ISOS = [184.0, 400.0, 184.0, 184.0, 184.0] + [31.8] * 12


def _invoke(*args):
    result = runner.invoke(cli.app, [*args, "--json"])
    return result.exit_code, json.loads(result.stdout)


def _finish(env, job_id, molecule, isos):
    env.tick()
    env.executor.finish(job_id, nmr_result_for(molecule, nmr_block(molecule, isos)))
    env.tick()


@pytest.fixture
def nmr_cli(cli_client, tmp_path):
    """cli_client with a finished acetone NMR job and its finished TMS reference."""
    env = cli_client
    manager = env.ctx.manager
    manager.reference_folder = lambda: tmp_path / "references"
    [view] = manager.submit(SubmissionRequest(
        project_id=env.project_id, calculation=resolve(CalculationRequest(task=Task.OPT, nmr={})),
        molecules=(NewJob(name="acetone", molecule=ACETONE),), route="cli", priority=1))
    [(ref, _)] = env.ctx.storage.jobs(project_id=reference_project_id(env.ctx.storage))
    _finish(env, view.spec.job_id, ACETONE, ACETONE_ISOS)
    _finish(env, ref.job_id, TMS, TMS_ISOS)
    return env, view.spec.job_id


def test_nmr_shifts_prints_the_carbonyl_carbon_and_the_conversion(nmr_cli):
    env, job_id = nmr_cli
    out = runner.invoke(cli.app, ["jobs", "nmr-shifts", job_id, "--nucleus", "C"]).stdout
    assert "    C2      2                    1        0.00    184.00" in out.splitlines()
    assert "gas-phase" in out and "converted with tms" in out


def test_nmr_measured_writes_an_assigned_shift_that_the_api_reads_back(nmr_cli):
    env, job_id = nmr_cli
    code, body = _invoke("jobs", "nmr-measured", job_id, "--nucleus", "H", "--set",
                         "2.09 5,6,7 CH3")
    assert (code, body["schema"]) == (0, "qcw.nmr-annotations.v1")
    saved = env.client.get(f"/api/v1/jobs/{job_id}/nmr-annotations", headers=env.auth()).json()
    assert saved["measured"]["H"] == [{"value_ppm": 2.09, "atoms": [4, 5, 6], "label": "CH3"}]


def test_nmr_export_prints_a_jcamp_peak_table(nmr_cli):
    env, job_id = nmr_cli
    out = runner.invoke(cli.app, ["jobs", "nmr-export", job_id, "--nucleus", "C",
                                  "--format", "jcamp"]).stdout
    assert "##DATA TYPE=NMR PEAK TABLE" in out and "184.0000,1" in out


def test_nmr_submit_dry_run_lists_conformers_without_submitting(cli_client, tmp_path):
    path = tmp_path / "butane.toml"
    path.write_text('[calculation]\ntask = "opt"\nmethod = "hf"\nbasis = "def2-svp"\n'
                    '[calculation.nmr]\n[[molecule]]\nname = "butane"\nsmiles = "CCCC"\n',
                    encoding="utf-8")
    out = runner.invoke(cli.app, ["sets", "nmr-submit", str(path), "--project", "Test",
                                  "--dry-run"]).stdout
    assert "butane: " in out and "conformer 1: 0.0 kJ/mol above the lowest" in out
    assert cli_client.ctx.storage.jobs() == []


def test_nmr_submit_makes_a_set_with_one_job_per_conformer(cli_client, tmp_path):
    cli_client.ctx.manager.reference_folder = lambda: tmp_path / "references"
    path = tmp_path / "butane.toml"
    path.write_text('[calculation]\ntask = "opt"\nmethod = "hf"\nbasis = "def2-svp"\n'
                    '[calculation.nmr]\n[[molecule]]\nname = "butane"\nsmiles = "CCCC"\n',
                    encoding="utf-8")
    code, body = _invoke("sets", "nmr-submit", str(path), "--project", "Test")
    assert (code, body["schema"]) == (0, "qcw.nmr-set-submission.v1"), body
    assert body["submission"]["jobs"][0]["name"] == "butane, conformer 1"


def test_nmr_submit_refuses_a_job_file_without_an_nmr_section(cli_client, tmp_path):
    path = tmp_path / "plain.toml"
    path.write_text('[calculation]\ntask = "opt"\n[[molecule]]\nname = "x"\nsmiles = "C"\n',
                    encoding="utf-8")
    code, body = _invoke("sets", "nmr-submit", str(path), "--project", "Test")
    assert code != 0 and "[calculation.nmr]" in body["error"]


def test_set_nmr_measured_refuses_atom_numbers_before_reaching_the_service(cli_client):
    code, body = _invoke("sets", "nmr-measured", "set-1", "--set", "77.2 3")
    assert code == 2 and "cannot name atoms" in body["error"]
