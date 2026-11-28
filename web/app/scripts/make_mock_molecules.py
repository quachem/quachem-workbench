"""Write the mock API's method list and prepared structures: web/app/src/api/mock/methods.json
prepared.json and basis.json.

Run from the repository root:
    python -m uv run --extra app python web/app/scripts/make_mock_molecules.py

The method list is the service's own (GET /api/v1/methods builds it from the same registry),
and each prepared structure is what POST /api/v1/molecules/prepare answers for its SMILES
string, so the mock shows what the service shows. The mock prepares only these SMILES strings,
because the browser has no RDKit.
"""

import json
from pathlib import Path

from qchem_workbench.api.molecules import methods_out, prepared_out
from qchem_workbench.chem.prepare import prepare_molecule
from qchem_workbench.core import basis

FOLDER = Path(__file__).resolve().parents[1] / "src" / "api" / "mock"
SMILES = {"O": "water", "CC=O": "acetaldehyde", "C=CO": "vinyl alcohol", "C1CO1": "oxirane",
          "C=C": "ethene", "CO": "methanol", "O.C": "water and methane"}


def main() -> None:
    methods = methods_out()
    prepared = {}
    for smiles, name in SMILES.items():
        p = prepare_molecule("smiles", smiles, name=name)
        prepared[smiles] = prepared_out(p)
    (FOLDER / "methods.json").write_text(
        json.dumps(methods.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8", newline="\n")
    # Every basis set name the service searches, with its display name and the elements it
    # covers, for the mock's basis set list and check.
    data = basis._shipped()
    names: dict[str, list[str]] = {}
    for entry in data["bse"].values():
        names[basis.pyscf_key(entry["display"])] = [
            entry["display"].lower(), entry["display"], entry["elements"]]
    for key, elements in data["pyscf"].items():
        names.setdefault(key, [key, key, elements])
    (FOLDER / "basis.json").write_text(
        json.dumps(sorted(names.values()), separators=(",", ":")) + "\n",
        encoding="utf-8", newline="\n")
    (FOLDER / "prepared.json").write_text(
        json.dumps({k: v.model_dump(mode="json") for k, v in prepared.items()}, indent=2) + "\n",
        encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
