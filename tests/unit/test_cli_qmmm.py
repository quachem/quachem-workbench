"""QM/MM results on the command line (cli/job_cmds.py, qmmm_result_lines) and their --json
document."""

import json

from test_qmmm_result import result

from qchem_workbench.cli.documents import document
from qchem_workbench.cli.job_cmds import qmmm_result_lines


def body():
    return {"kind": "qmmm", "job_id": "j1",
            "unvalidated_notes": ["QM/MM is unvalidated. Please check your work."],
            "result": json.loads(result().model_dump_json())}


def test_qcw_jobs_result_prints_each_energy_part_in_hartree_and_kj_per_mol():
    lines = qmmm_result_lines(body(), "methods")
    assert lines[0] == "QM/MM is unvalidated. Please check your work."
    assert "total energy: -40.2500000000 hartree (-105676.360 kJ/mol)" in lines
    assert "  bonded terms across the boundary: 0.0060000000 hartree (15.753 kJ/mol)" in lines
    assert ("quantum atoms: 4, link atoms: 1, movable atoms: 10, boundary charges: RCD"
            in lines)


def test_the_qmmm_result_document_validates_against_its_schema():
    doc = document("qcw.qmmm-result.v1", **body(), methods_paragraph="methods")
    assert doc["schema"] == "qcw.qmmm-result.v1"
    assert doc["result"]["kind"] == "qmmm"
