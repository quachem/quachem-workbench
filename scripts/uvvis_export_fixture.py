"""Write tests/fixtures/uvvis-export.json: the UV-Vis files and phase sentences the service writes
(src/qchem_workbench/core/spectrum_files.py, methods_text.uv_vis_warnings) for literal inputs.
tests/unit/test_spectrum_files.py checks the service against the file and
web/app/src/chem/uvvisExport.test.ts checks the browser's files against it, so the two writers
stay byte for byte the same. Run from the repository root with the project's Python:
    .venv/Scripts/python.exe scripts/uvvis_export_fixture.py tests/fixtures/uvvis-export.json
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))

from conftest import build_uv_result  # noqa: E402
from helpers import excited_state  # noqa: E402

from qchem_workbench.core.methods_text import uv_vis_warnings  # noqa: E402
from qchem_workbench.core.molecule import Molecule  # noqa: E402
from qchem_workbench.core.result import OrbitalPair  # noqa: E402
from qchem_workbench.core.spectrum import UvVisDisplay  # noqa: E402
from qchem_workbench.core.spectrum_files import (  # noqa: E402
    uv_vis_csv,
    uv_vis_jcamp,
    uv_vis_level,
    uv_vis_states_csv,
)

WATER = "3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n"
STATES = [
    {"index": 1, "spin": "triplet", "energy_ev": 3.5, "oscillator_strength": 0.0,
     "overlap_lambda": None, "pairs": [["HOMO → LUMO", 0.95]]},
    {"index": 2, "spin": "singlet", "energy_ev": 4.0, "oscillator_strength": 0.1,
     "overlap_lambda": 0.6, "pairs": [["HOMO → LUMO", 0.82], ["HOMO-1 → LUMO", 0.13]]},
    {"index": 3, "spin": "singlet", "energy_ev": 4.9, "oscillator_strength": 0.302,
     "overlap_lambda": None, "pairs": [["HOMO-1 → LUMO+1", 0.71]]},
]
CASES = [
    {"name": "water", "method": "cam-b3lyp", "basis": "def2-tzvp", "solvent": None,
     "fwhm_ev": 0.3, "shift_ev": 0.0},
    {"name": "water", "method": "cam-b3lyp", "basis": "def2-tzvp", "solvent": "ethanol",
     "fwhm_ev": 0.4, "shift_ev": -0.15},
]


def build(case):
    water = Molecule.from_xyz(WATER, name="water")
    result = build_uv_result(water, method=case["method"], basis=case["basis"],
                             solvent=case["solvent"])
    states = []
    for s in STATES:
        st = excited_state(s["index"], s["energy_ev"], s["oscillator_strength"], s["spin"])
        pairs = tuple(OrbitalPair(occupied=7, virtual=8, label=lab, weight=w)
                      for lab, w in s["pairs"])
        states.append(st.model_copy(update={"pairs": pairs, "overlap_lambda": s["overlap_lambda"]}))
    block = result.excited_states.model_copy(update={"states": tuple(states)})
    return result.model_copy(update={"excited_states": block})


def main(path):
    out = {"source": "scripts/uvvis_export_fixture.py", "states": STATES, "cases": []}
    for case in CASES:
        result = build(case)
        display = UvVisDisplay(case["fwhm_ev"], case["shift_ev"])
        out["cases"].append({
            **case,
            "level": uv_vis_level(result.excited_states),
            "phase_sentence": uv_vis_warnings(result)[-1],
            "csv": uv_vis_csv(case["name"], result, display),
            "jcamp": uv_vis_jcamp(case["name"], result, display),
            "states_csv": uv_vis_states_csv(case["name"], result),
        })
    Path(path).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
