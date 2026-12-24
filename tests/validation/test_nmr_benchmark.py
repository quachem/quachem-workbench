import json

from helpers import nmr_block, nmr_result_for

from qchem_workbench.validation import batch, nmr_benchmark


def _save(folder, with_nmr):
    spec = batch.read_spec(folder)
    molecule = spec.molecule
    block = nmr_block(molecule, [30.0] * len(molecule.elements)) if with_nmr else None
    result = nmr_result_for(molecule, block)
    out = folder / "bundle" / "output"
    out.mkdir(parents=True)
    (out / "result.json").write_text(result.model_dump_json(), encoding="utf-8")
    (folder / batch.OUTCOME_FILE).write_text(json.dumps(
        {"status": "completed", "result": "bundle/output/result.json", "failure": None}),
        encoding="utf-8")


def test_the_benchmark_plans_three_optimisations_then_five_single_points_for_each(tmp_path):
    runs = tmp_path / "runs"
    first = nmr_benchmark.plan(runs)
    assert [j["label"] for j in first["to_do"]] == [
        "acetone r2scan-3c opt", "2-methylcyclohexanone r2scan-3c opt", "menthol r2scan-3c opt"]
    for job in first["to_do"]:
        _save(runs / "jobs" / job["key"], with_nmr=False)
    second = nmr_benchmark.plan(runs)
    devices = [j["device"] for j in second["to_do"]]
    assert (devices.count("cpu"), devices.count("gpu")) == (9, 6)


def test_the_summary_lists_every_job_and_marks_those_not_run(tmp_path):
    runs = tmp_path / "runs"
    for job in nmr_benchmark.plan(runs)["to_do"]:
        _save(runs / "jobs" / job["key"], with_nmr=False)
    nmr_benchmark.plan(runs)
    summary = nmr_benchmark.summarise(runs)
    statuses = [r["status"] for r in summary["rows"]]
    assert (len(statuses), statuses.count("completed")) == (18, 3)
    assert "| menthol b3lyp/pcsseg-2 gpu | | | failed | | |" in nmr_benchmark.table(summary)
