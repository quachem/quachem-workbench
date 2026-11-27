"""Write the mock API's method list and prepared structures: web/app/src/api/mock/methods.json
and prepared.json.

Run from the repository root:
    python -m uv run --extra app python web/app/scripts/make_mock_molecules.py

The method list is the service's own (GET /api/v1/methods builds it from the same registry),
and each prepared structure is what POST /api/v1/molecules/prepare answers for its SMILES
string, so the mock shows what the service shows. The mock prepares only these SMILES strings,
because the browser has no RDKit.
"""

import json
from pathlib import Path

from qchem_workbench.api.molecules import BasisOut, MethodOut, MethodsOut, PreparedOut
from qchem_workbench.chem.prepare import prepare_molecule
from qchem_workbench.core.defaults import DEFAULTS
from qchem_workbench.core.methods import BASIS_DISPLAY, METHODS

FOLDER = Path(__file__).resolve().parents[1] / "src" / "api" / "mock"
SMILES = {"O": "water", "CC=O": "acetaldehyde", "C=CO": "vinyl alcohol", "C1CO1": "oxirane",
          "C=C": "ethene", "CO": "methanol"}


def main() -> None:
    default = DEFAULTS["method"]
    methods = MethodsOut(
        methods=[MethodOut(name=m.name, display=m.display, default_basis=m.default_basis,
                           basis_fixed=m.basis_fixed, gpu_enabled=m.gpu_enabled,
                           cpu_gradients=m.cpu_gradients, notes=m.notes, source=m.source)
                 for m in METHODS.values()],
        bases=[BasisOut(name=k, display=v) for k, v in sorted(BASIS_DISPLAY.items())],
        default_method=default.value, default_method_source=default.source,
        default_method_provisional=default.provisional)
    prepared = {}
    for smiles, name in SMILES.items():
        p = prepare_molecule("smiles", smiles, name=name)
        prepared[smiles] = PreparedOut(molecule=p.molecule, formula=p.formula,
                                       xyz=p.molecule.to_xyz(), warnings=p.warnings)
    (FOLDER / "methods.json").write_text(
        json.dumps(methods.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8", newline="\n")
    (FOLDER / "prepared.json").write_text(
        json.dumps({k: v.model_dump(mode="json") for k, v in prepared.items()}, indent=2) + "\n",
        encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
