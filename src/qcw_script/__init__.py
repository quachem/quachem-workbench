"""qcw_script: a small helper for a PySCF script that runs as a Quachem Workbench job.

A script uses it to read the job's structure and input files and to report energies,
structures and named values, which the workbench shows with the job's result. The module uses
only the Python standard library, so a script that imports it also runs outside the workbench:
there, structure() reads structure.xyz from the working folder, input_path() returns the name
as a path in the working folder, and each report is printed as a line
"qcw_script: <kind> <label> = <value>".

Inside the workbench, the job runner sets four environment variables:

- QCW_SCRIPT_REPORT: the file the reports are appended to, one JSON object per line.
- QCW_SCRIPT_INPUTS: the folder that holds the job's input files.
- QCW_SCRIPT_STRUCTURE: the job's structure as an XYZ file, or empty for a job without one.
- QCW_SCRIPT_PROGRESS: the job's progress file.
"""

from __future__ import annotations

import json
import math
import numbers
import os
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

__all__ = ["Structure", "input_path", "progress", "report_energy", "report_structure",
           "report_value", "structure"]

REPORT_VAR = "QCW_SCRIPT_REPORT"
INPUTS_VAR = "QCW_SCRIPT_INPUTS"
STRUCTURE_VAR = "QCW_SCRIPT_STRUCTURE"
PROGRESS_VAR = "QCW_SCRIPT_PROGRESS"

LABEL_MAX_CHARS = 120  # the workbench's limit for a reported label (core/script_result.py)
STRUCTURE_FILE = "structure.xyz"
MESSAGE_MAX_CHARS = 200  # the workbench's limit for a progress message (core/progress.py)
PROGRESS_SECONDS = 5.0  # at most one progress line in this time; later calls are dropped

_monotonic = time.monotonic
_last_progress: float | None = None  # when the last progress line was written


@dataclass(frozen=True)
class Structure:
    """The job's structure: its name, elements, coordinates in ångström, charge and spin
    multiplicity."""

    name: str | None
    elements: tuple[str, ...]
    coordinates_angstrom: tuple[tuple[float, float, float], ...]
    charge: int
    multiplicity: int

    @property
    def atom(self) -> list[tuple[str, tuple[float, float, float]]]:
        """The atoms in the form PySCF's gto.M(atom=...) takes, in ångström."""
        return list(zip(self.elements, self.coordinates_angstrom, strict=True))

    @property
    def spin(self) -> int:
        """PySCF's spin: the number of unpaired electrons, multiplicity - 1."""
        return self.multiplicity - 1


def _parse_xyz(text: str, source: str) -> Structure:
    lines = text.splitlines()
    if len(lines) < 2 or not lines[0].strip().isdigit():
        raise ValueError(f"{source} is not an XYZ file: its first line must be the atom count")
    count = int(lines[0].strip())
    comment = lines[1].strip()
    name_words, charge, multiplicity = [], 0, 1
    for word in comment.split():
        key, _, value = word.partition("=")
        if key == "charge" and value:
            charge = int(value)
        elif key == "multiplicity" and value:
            multiplicity = int(value)
        else:
            name_words.append(word)
    elements, coordinates = [], []
    for line in lines[2:2 + count]:
        parts = line.split()
        if len(parts) < 4:
            raise ValueError(f"{source}: an atom line needs an element and three coordinates, "
                             f"got {line!r}")
        elements.append(parts[0])
        coordinates.append((float(parts[1]), float(parts[2]), float(parts[3])))
    if len(elements) != count:
        raise ValueError(f"{source} says {count} atoms but holds {len(elements)}")
    return Structure(name=" ".join(name_words) or None, elements=tuple(elements),
                     coordinates_angstrom=tuple(coordinates), charge=charge,
                     multiplicity=multiplicity)


def _job_structure(xyz: Path) -> Structure:
    """In a job, the structure from structure.json beside the job's XYZ file, which holds the
    charge and multiplicity whatever the molecule's name is; the XYZ file without it."""
    record = xyz.with_name("structure.json")
    if not record.is_file():
        return _parse_xyz(xyz.read_text(encoding="utf-8"), str(xyz))
    data = json.loads(record.read_text(encoding="utf-8"))
    return Structure(name=data.get("name"), elements=tuple(data["elements"]),
                     coordinates_angstrom=tuple(tuple(float(c) for c in row)
                                                for row in data["coordinates_angstrom"]),
                     charge=int(data["charge"]), multiplicity=int(data["multiplicity"]))


def structure() -> Structure:
    """The job's structure. Outside the workbench, the structure in structure.xyz in the
    working folder, with charge 0 and multiplicity 1 unless its comment line gives
    "charge=<n> multiplicity=<n>"."""
    if STRUCTURE_VAR in os.environ:
        path = os.environ[STRUCTURE_VAR]
        if not path:
            raise FileNotFoundError(
                "This job has no molecule. Add a molecule to the job in the New job form or "
                "the job file, or read your structure from an input file with input_path().")
        return _job_structure(Path(path))
    path = Path(STRUCTURE_FILE)
    if not path.is_file():
        raise FileNotFoundError(
            f"No {STRUCTURE_FILE} in the working folder ({Path.cwd()}). Outside the workbench, "
            f"qcw_script.structure() reads the structure from {STRUCTURE_FILE}; write one there, "
            "with 'charge=<n> multiplicity=<n>' on its comment line for an ion or an open "
            "shell.")
    return _parse_xyz(path.read_text(encoding="utf-8"), STRUCTURE_FILE)


def input_path(name: str) -> Path:
    """The path of the job's input file `name`. Outside the workbench, `name` in the working
    folder."""
    folder = os.environ.get(INPUTS_VAR)
    return Path(folder) / name if folder else Path(name)


def _label(label: str) -> str:
    if not isinstance(label, str) or not label.strip():
        raise ValueError("a report needs a label of at least one character")
    if len(label) > LABEL_MAX_CHARS:
        raise ValueError(f"a report's label holds at most {LABEL_MAX_CHARS} characters; this "
                         f"one has {len(label)}")
    return label


def _write(line: dict[str, Any], printed: str) -> None:
    path = os.environ.get(REPORT_VAR)
    if not path:
        print(f"qcw_script: {printed}", flush=True)
        return
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(line, allow_nan=False) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def _finite(value: float, what: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{what} must be a finite number, got {value!r}")
    return number


def report_energy(energy_hartree: float, *, label: str, method: str | None = None) -> None:
    """Report an energy in hartree under `label`, with the method that gave it when you name
    one."""
    label = _label(label)
    energy = _finite(energy_hartree, "an energy")
    if method is not None:
        method = _label(str(method))
    suffix = f" Eh ({method})" if method else " Eh"
    _write({"type": "energy", "label": label, "energy_hartree": energy, "method": method},
           f"energy {label} = {energy!r}{suffix}")


def _atoms_of(mol_or_atoms: Any) -> tuple[list[str], list[tuple[float, float, float]],
                                           int | None, int | None]:
    """Elements, coordinates in ångström, and the charge and multiplicity when the object
    carries them, from a PySCF Mole or a list of (symbol, (x, y, z)) in ångström."""
    if hasattr(mol_or_atoms, "atom_coords") and hasattr(mol_or_atoms, "elements"):
        elements = [str(e) for e in mol_or_atoms.elements]
        rows = mol_or_atoms.atom_coords(unit="Angstrom")
        coordinates = [tuple(_finite(c, "a coordinate") for c in row) for row in rows]
        charge = int(getattr(mol_or_atoms, "charge", 0))
        multiplicity = int(getattr(mol_or_atoms, "spin", 0)) + 1
        return elements, coordinates, charge, multiplicity
    elements, coordinates = [], []
    for item in mol_or_atoms:
        symbol, xyz = item
        if len(xyz) != 3:
            raise ValueError(f"an atom needs three coordinates, got {xyz!r}")
        elements.append(str(symbol))
        coordinates.append(tuple(_finite(c, "a coordinate") for c in xyz))
    return elements, coordinates, None, None


def report_structure(mol_or_atoms: Any, *, label: str, charge: int | None = None,
                     multiplicity: int | None = None) -> None:
    """Report a structure under `label`: a PySCF Mole, or a list of (symbol, (x, y, z)) with
    coordinates in ångström. `charge` and `multiplicity` replace the Mole's own; for a list of
    atoms they default to 0 and 1."""
    label = _label(label)
    elements, coordinates, own_charge, own_multiplicity = _atoms_of(mol_or_atoms)
    if not elements:
        raise ValueError("a structure needs at least one atom")
    charge = charge if charge is not None else (own_charge if own_charge is not None else 0)
    multiplicity = (multiplicity if multiplicity is not None
                    else own_multiplicity if own_multiplicity is not None else 1)
    _write({"type": "structure", "label": label, "elements": elements,
            "coordinates_angstrom": [list(row) for row in coordinates], "charge": int(charge),
            "multiplicity": int(multiplicity)},
           f"structure {label} = {len(elements)} atoms, charge {charge}, "
           f"multiplicity {multiplicity}")


def report_value(label: str, value: bool | int | float | str, *, unit: str | None = None
                 ) -> None:
    """Report a named value: a number, a truth value or a short text, with its unit when it
    has one."""
    label = _label(label)
    if isinstance(value, bool | str):
        pass
    elif isinstance(value, numbers.Integral):  # including NumPy's integers
        value = int(value)
    else:
        value = _finite(value, "a reported value")
    if unit is not None:
        unit = _label(str(unit))
    _write({"type": "value", "label": label, "value": value, "unit": unit},
           f"value {label} = {value}" + (f" {unit}" if unit else ""))


def progress(message: str) -> None:
    """Tell the workbench how far the script has got, for example "conformer 3 of 10". The
    job page and the job lists show the latest message. At most one message is recorded every
    five seconds, so a call within five seconds of the last recorded one is dropped, and a
    message is cut to 200 characters. A failure to record progress never stops the script."""
    global _last_progress
    text = " ".join(str(message).split())[:MESSAGE_MAX_CHARS]
    path = os.environ.get(PROGRESS_VAR)
    if not path:
        print(f"qcw_script: progress {text}", flush=True)
        return
    now = _monotonic()
    if _last_progress is not None and now - _last_progress < PROGRESS_SECONDS:
        return
    _last_progress = now
    line = {"schema_version": 1, "at": datetime.now(UTC).isoformat(), "stage": "script",
            "message": text or None}
    try:
        # One write call in append mode, so the workbench reads whole lines.
        with open(path, "ab") as fh:
            fh.write((json.dumps(line) + "\n").encode("utf-8"))
    except OSError as exc:
        print(f"qcw_script: progress could not be recorded ({exc})", file=sys.stderr)
