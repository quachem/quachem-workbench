"""Write src/qchem_workbench/core/gth_shells.json: for each GTH basis set and element of
core/gth_coverage.json, the number of basis functions and the tightest primitive of each shell. The
workbench needs them to know a periodic job's plane-wave mesh before the job runs
(core/periodic_cost.py). It reads PySCF's data files as text, so it needs NumPy and no engine:

    python scripts/gth_shells.py <folder of the pyscf package, version 2.15.1>

A shell is [l, exponent, coefficient]: the largest exponent, and the largest coefficient that
primitive has in a normalised contraction of the shell, as PySCF's estimate_ke_cutoff takes them.
tests/engine/test_engine_periodic_scf.py compares the cutoffs with PySCF's.
"""

import json
import math
import sys
from pathlib import Path

import numpy as np

CORE = Path(__file__).parents[1] / "src" / "qchem_workbench" / "core"
OUT = CORE / "gth_shells.json"


def _integral(n: int, alpha):
    """The integral of r^n exp(-alpha r²) from 0 to infinity."""
    return math.gamma((n + 1) / 2) / (2 * alpha ** ((n + 1) / 2))


def tightest(angular: int, exponents: np.ndarray, contractions: np.ndarray) -> list:
    c = contractions / np.sqrt(_integral(2 * angular + 2, 2 * exponents))[:, None]
    overlap = _integral(2 * angular + 2, exponents[:, None] + exponents[None])
    c = c / np.sqrt(np.einsum("pi,pq,qi->i", c, overlap, c))
    k = int(exponents.argmax())
    return [angular, float(f"{exponents[k]:.8g}"), float(f"{abs(c[k]).max():.8g}")]


def read(path: Path) -> dict[str, dict]:
    """The first entry of each element of a basis file in CP2K's format."""
    lines = [x.split() for x in path.read_text(encoding="utf-8").splitlines()
             if x.strip() and not x.lstrip().startswith("#")]
    found: dict[str, dict] = {}
    i = 0
    while i < len(lines):
        if not lines[i][0].isalpha() or len(lines[i][0]) > 2:
            i += 1
            continue
        symbol, sets = lines[i][0], int(lines[i + 1][0])
        i += 2
        functions, shells = 0, []
        for _ in range(sets):
            _, lowest, highest, primitives, *counts = map(int, lines[i])
            table = np.array([[float(x) for x in row] for row in lines[i + 1:i + 1 + primitives]])
            i += 1 + primitives
            column = 1
            for angular, count in zip(range(lowest, highest + 1), counts, strict=True):
                shells.append(tightest(angular, table[:, 0], table[:, column:column + count]))
                functions += (2 * angular + 1) * count
                column += count
        found.setdefault(symbol, {"functions": functions, "shells": shells})
    return found


def shells(package: Path) -> dict:
    coverage = json.loads((CORE / "gth_coverage.json").read_text(encoding="utf-8"))
    basis = {}
    for name, elements in coverage["basis"].items():
        entries = read(package / "pbc" / "gto" / "basis" / f"{name}.dat")
        basis[name] = {symbol: entries[symbol] for symbol in elements}
    return {"pyscf_version": coverage["pyscf_version"], "basis": basis}


if __name__ == "__main__":
    data = shells(Path(sys.argv[1]))
    rows = [f'  "{name}": {{\n' + ",\n".join(
        f'   "{s}": {json.dumps(e)}' for s, e in elements.items()) + "\n  }"
        for name, elements in data["basis"].items()]
    OUT.write_text(f'{{\n "pyscf_version": "{data["pyscf_version"]}",\n "basis": {{\n'
                   + ",\n".join(rows) + "\n }\n}\n", encoding="utf-8", newline="\n")
    print(OUT, {k: len(v) for k, v in data["basis"].items()})
