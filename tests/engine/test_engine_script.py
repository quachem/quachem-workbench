"""Script jobs in the engine image: the runner runs the researcher's script through run_bundle,
each starter template gives the preset job's energy for water, and a GPU script gets the
launch mode of the GPU probe and the patch record.

The engine-test container itself runs with no network (scripts/engine-tests.sh), so the
network test here shows how a script sees a refused connection; tests/docker shows the
isolation of the container a script job runs in."""

import os
from datetime import UTC, datetime

import pytest

from qchem_workbench.core.bundle import (
    OUTPUT_DIR,
    RESULT_FILE,
    EngineImage,
    JobBundle,
    write_bundle_files,
)
from qchem_workbench.core.ids import new_id
from qchem_workbench.core.result import read_result
from qchem_workbench.core.script import ScriptRequest, resolve_script
from qchem_workbench.core.script_result import read_job_result
from qchem_workbench.runner.device import launch_mode
from qchem_workbench.runner.patches import installed_patches
from qchem_workbench.runner.run import run_bundle
from qchem_workbench.script_templates import find_template

from .conftest import GPU, write_bundle

HARTREE_TO_EV = 27.211386245988  # CODATA 2018, as the engine and the UV-Vis template use

# The preset job each template is made from, on the CPU in def2-SVP (the templates' basis).
PRESET_OF = {
    "single-point": dict(task="single-point", method="b3lyp-d3bj", basis="def2-svp"),
    "optimisation": dict(task="opt", method="b3lyp-d3bj", basis="def2-svp"),
    "opt-freq": dict(task="opt-freq", method="b3lyp-d3bj", basis="def2-svp"),
    "uv-vis": dict(task="single-point", method="b3lyp-d3bj", basis="def2-svp",
                   uv_vis={"method": "cam-b3lyp", "basis": "def2-svp"}),
}
# The label of the energy each template reports for the structure the preset computes last.
ENERGY_LABEL = {"single-point": "SCF energy", "optimisation": "Optimised energy",
                "opt-freq": "Optimised energy", "uv-vis": "Ground-state energy"}


def run_script(parent, text, *, molecule=None, device="cpu"):
    """Write a script job's bundle for `text` (as run.py) under `parent`, run it with
    run_bundle as the engine container does, and return the exit code and the result."""
    script = resolve_script(ScriptRequest(file="run.py", device=device), text, {})
    bundle = JobBundle(
        job_id=new_id(), created_at=datetime.now(UTC), molecule=molecule, calculation=None,
        script=script,
        image=EngineImage(reference=os.environ["QCW_IMAGE_REFERENCE"],
                          digest=os.environ["QCW_IMAGE_DIGEST"]),
    )
    directory = parent / bundle.job_id
    bundle.write(directory)
    write_bundle_files(directory, bundle.files({}))
    code = run_bundle(directory)
    return code, directory, read_job_result(directory / OUTPUT_DIR / RESULT_FILE)


def run_preset(parent, molecule, **request):
    directory = write_bundle(parent, molecule, device="cpu", **request)
    assert run_bundle(directory) == 0
    return read_result(directory / OUTPUT_DIR / RESULT_FILE)


def test_a_script_job_cannot_open_a_network_connection(tmp_path):
    code, _, result = run_script(
        tmp_path, "import socket\nsocket.create_connection(('1.1.1.1', 53), 3)\n")
    assert (code, result.status) == (2, "failed")
    assert result.failure.reason == "script_exited_with_error"
    assert "OSError" in "\n".join(result.failure.log_tail)


def test_a_script_job_reads_the_structure_and_reports_through_qcw_script(tmp_path, water):
    text = ("import qcw_script as qcw\n"
            "s = qcw.structure()\n"
            "qcw.report_value('atoms', len(s.atom))\n"
            "qcw.report_energy(-1.5, label='made up')\n"
            "open('out.txt', 'w').write('abc')\n")
    code, _, result = run_script(tmp_path, text, molecule=water)
    assert (code, result.status, result.exit_code) == (0, "completed", 0)
    assert [(v.label, v.value) for v in result.reported.values] == [("atoms", 3)]
    assert [(e.label, e.energy_hartree) for e in result.reported.energies] == [("made up", -1.5)]
    assert [(f.path, f.bytes) for f in result.files] == [("out.txt", 3)]
    assert result.provenance.engine_versions["pyscf"] == "2.15.1"
    assert result.provenance.molecule_hash == water.content_hash


@pytest.mark.parametrize("template", ["single-point", "optimisation", "opt-freq", "uv-vis"])
def test_each_template_gives_the_preset_jobs_energy_for_water(tmp_path, water, template):
    code, _, script = run_script(tmp_path, find_template(template).text, molecule=water)
    assert (code, script.status) == (0, "completed"), script.failure
    preset = run_preset(tmp_path, water, **PRESET_OF[template])
    [energy] = [e.energy_hartree for e in script.reported.energies
                if e.label == ENERGY_LABEL[template]]
    if template == "uv-vis":
        block = preset.excited_states
        assert abs(energy - block.ground_state_energy_hartree) < 1e-8
        first = {v.label: v.value for v in script.reported.values}["State 1 energy"]
        assert abs(first - block.states[0].energy_ev) < 1e-6
    else:
        assert abs(energy - preset.energy_hartree) < 1e-8


@pytest.mark.gpu
def test_a_gpu_script_runs_with_the_launch_mode_of_the_gpu_probe_and_patch_record(
        tmp_path, monkeypatch):
    # conftest.py sets CUDA_LAUNCH_BLOCKING in this process on a GPU that needs it, so it is
    # removed here: the value the script prints must come from the runner.
    monkeypatch.delenv("CUDA_LAUNCH_BLOCKING", raising=False)
    expected = launch_mode(GPU, installed_patches())
    code, directory, result = run_script(
        tmp_path, "import os\nprint('blocking:', os.environ.get('CUDA_LAUNCH_BLOCKING'))\n",
        device="gpu")
    assert (code, result.provenance.device) == (0, "gpu")
    assert result.provenance.gpu_mode == expected
    log = (directory / OUTPUT_DIR / "script.log").read_text(encoding="utf-8")
    assert ("blocking: 1" if expected == "synchronous" else "blocking: None") in log
