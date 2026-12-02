"""Solvent names the engines accept, with their dielectric constants and refractive indices.

The host has no PySCF, so scripts/solvent_table.py records PySCF's own solvent table inside the
engine image in solvents.json, and tests/engine/test_engine_solvents.py checks that the file
agrees with the pinned PySCF.
"""

import difflib
import json
from dataclasses import dataclass
from functools import cache
from importlib import resources

from .errors import SettingError

SOLVENT_SOURCE = (
    "PySCF 2.15.1 and GPU4PySCF 1.9.2 solvent table (solvent/_solvent_data.py), adapted from the "
    "Minnesota Solvent Descriptor Database (https://comp.chem.umn.edu/solvation/mnsddb.pdf), "
    "with water's dielectric constant 78.3553; ε is the static dielectric constant and n² the "
    "optical one"
)


@dataclass(frozen=True)
class Solvent:
    name: str
    epsilon: float
    refractive_index: float


@cache
def _table() -> dict:
    text = resources.files(__package__).joinpath("solvents.json").read_text("utf-8")
    return json.loads(text)


def _normalize(name: str) -> str:
    # PySCF 2.15.1, solvent/_solvent_data.py, _normalize.
    return name.strip().lower().replace(" ", "").replace("-", "")


def find_solvent(text: str) -> Solvent:
    """The solvent a name refers to. Matching follows PySCF: case, spaces and hyphens are
    ignored, and abbreviations such as "dcm" and "thf" name their solvent."""
    if not _normalize(text):
        raise SettingError("the solvent name is empty")
    table = _table()
    name = table["keys"].get(_normalize(text))
    if name is None:
        close = {table["keys"][k] for k in difflib.get_close_matches(
            _normalize(text), table["keys"], n=5, cutoff=0.75)}
        hint = f"; close matches: {', '.join(sorted(close))}" if close else ""
        raise SettingError(f"unknown solvent {text!r}{hint}")
    row = table["solvents"][name]
    return Solvent(name, row["epsilon"], row["refractive_index"])


def all_solvents() -> list[Solvent]:
    """Every named solvent of the table, in alphabetical order."""
    table = _table()
    return [Solvent(name, row["epsilon"], row["refractive_index"])
            for name, row in sorted(table["solvents"].items())
            if name and row["epsilon"] > 0]
