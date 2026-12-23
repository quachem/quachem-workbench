"""Write src/qchem_workbench/core/gth_coverage.json: the elements each GTH basis set of the
periodic calculations covers, and each element's valence charge in PySCF's gth-pbe
pseudopotential. It reads PySCF's data files as text, so it runs without an engine:

    python scripts/gth_coverage.py <folder of the pyscf package, version 2.15.1>

A basis set is made for one valence charge per element. The script keeps an element only when
that charge equals the one PySCF's gth-pbe uses by default, because a basis for another charge
would lack core or semicore functions. The MOLOPT files and GTH_BASIS_SETS name the charge
(q4); an element whose charge is named nowhere is left out. The GTH-cc files name none, and Ye
and Berkelbach (J. Chem. Theory Comput. 2022, 18, 1595) built them for the default GTH
potentials. tests/engine/test_engine_periodic_scf.py compares the file with the installed PySCF.
"""

import json
import re
import sys
from pathlib import Path

OUT = Path(__file__).parents[1] / "src" / "qchem_workbench" / "core" / "gth_coverage.json"
PYSCF = "2.15.1"
MOLOPT = ("gth-szv-molopt-sr", "gth-dzvp-molopt-sr", "gth-tzv2p-molopt")
CC = ("gth-cc-dzvp", "gth-cc-tzvp")
PLAIN = ("gth-szv", "gth-dzvp", "gth-tzvp", "gth-tzv2p")
HEADER = re.compile(r"^\s*([A-Z][a-z]?)\s+(\S*GTH\S*(?:\s+\S*GTH\S*)*)\s*$")


def headers(path: Path) -> list[tuple[str, list[str]]]:
    found = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if match := HEADER.match(line):
            found.append((match[1], match[2].split()))
    return found


def charge(names: list[str]) -> int | None:
    return next((int(m[1]) for n in names if (m := re.search(r"-q(\d+)$", n))), None)


def coverage(package: Path) -> dict:
    gto = package / "pbc" / "gto"
    valence = {symbol: charge(names) for symbol, names in headers(gto / "pseudo" / "gth-pbe.dat")
               if "GTH-PBE" in names}
    labelled = headers(gto / "basis" / "GTH_BASIS_SETS")
    basis: dict[str, list[str]] = {}
    for name in MOLOPT:
        basis[name] = [s for s, names in headers(gto / "basis" / f"{name}.dat")
                       if valence.get(s) is not None and charge(names) == valence[s]]
    for name in CC:
        basis[name] = [s for s, _ in headers(gto / "basis" / f"{name}.dat") if s in valence]
    for name in PLAIN:
        alias = f"{name.removeprefix('gth-').upper()}-GTH"
        charges = {s: charge(names) for s, names in labelled if alias in names}
        basis[name] = [s for s, _ in headers(gto / "basis" / f"{name}.dat")
                       if s in valence and charges.get(s) == valence[s]]
    return {"pyscf_version": PYSCF, "valence_charge": valence, "basis": basis}


if __name__ == "__main__":
    data = coverage(Path(sys.argv[1]))
    OUT.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(OUT, len(data["valence_charge"]), {k: len(v) for k, v in data["basis"].items()})
