"""Write src/qchem_workbench/core/solvents.json from the solvent table PySCF 2.15.1 ships
(pyscf/solvent/_solvent_data.py: solvent_db rows are [n, n25, alpha, beta, gamma, epsilon, phi,
psi]; _alias maps abbreviations such as "dcm" to a solvent_db name; _solvent_keys maps every
spelling that resolve_solvent_name accepts, normalised by lower case and no spaces or hyphens, to
the solvent_db name). Run inside the engine image:
    MSYS_NO_PATHCONV=1 docker run --rm --network none -v "$(cygpath -w "$PWD")":/repo -w /repo \
        qcw-engine-test:dev python scripts/solvent_table.py src/qchem_workbench/core/solvents.json
tests/engine/test_engine_solvents.py checks the file against the engine.
"""
import json
import sys
from importlib.metadata import version

from pyscf.solvent import _solvent_data

rows = _solvent_data.solvent_db
solvents = {k: {"refractive_index": v[0], "epsilon": v[5]} for k, v in sorted(rows.items())}
data = {"pyscf": version("pyscf"),
        "solvents": solvents,
        "aliases": dict(sorted(_solvent_data._alias.items())),
        "keys": dict(sorted(_solvent_data._solvent_keys.items()))}
with open(sys.argv[1], "w", encoding="utf-8") as fh:
    json.dump(data, fh, indent=1, sort_keys=True)
    fh.write("\n")
