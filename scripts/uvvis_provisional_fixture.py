"""Write tests/fixtures/uvvis-provisional.json: the UV-Vis settings a job lists as provisional when
it leaves the step at its defaults, in the gas phase ("gas") and when it names a solvent
("solvent"), as the service resolves them.
tests/unit/test_defaults.py checks the service against the file and
web/app/src/api/mock/mockApi.test.ts checks the mock's list against it, so the two cannot drift.
Run from the repository root with the project's Python:
    .venv/Scripts/python.exe scripts/uvvis_provisional_fixture.py \
        tests/fixtures/uvvis-provisional.json
"""
import json
import sys
from pathlib import Path

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve


def main(path: Path) -> None:
    lists = {}
    for phase, step in (("gas", {}), ("solvent", {"solvent": "ethanol"})):
        resolved = resolve(CalculationRequest(task=Task.SINGLE_POINT, uv_vis=step))
        lists[phase] = sorted(k for k in resolved.provisional_defaults()
                              if k.startswith("uv_vis."))
    path.write_text(json.dumps(lists, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
