"""Experimental gas-phase fundamentals from Shimanouchi's tables (NSRDS-NBS 39).

The selection and its transcription are in ``data/shimanouchi_fundamentals.toml``, and a second
selection, of molecules with heavier elements, in ``data/shimanouchi_heavier.toml``. Which
fundamentals the scale-factor fit uses is a workbench choice, provisional until the chemist
collaborator reviews it: grades A to C (an uncertainty of 6 cm-1 or less, Shimanouchi section
3.6), a gas-phase value, and no comment that marks the value as estimated or calculated (OC,
CF, SF).
"""

import re
import tomllib
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .sources import DATA_DIR

FUNDAMENTALS_FILE = DATA_DIR / "shimanouchi_fundamentals.toml"
HEAVIER_FILE = DATA_DIR / "shimanouchi_heavier.toml"
INCLUDED_GRADES = frozenset({"A", "B", "C"})
EXCLUDED_NOTES = frozenset({"OC", "CF", "SF"})
_GRADES = {"A", "B", "C", "D", "E", ""}
_NOTES = {"", "FR", "OV", "OC", "CF", "SF"}
_PHASES = {"gas", "condensed"}


@dataclass(frozen=True)
class Fundamental:
    n: int
    cm1: float
    grade: str
    deg: int = 1
    note: str = ""
    phase: str = "gas"

    @property
    def exclusion_reason(self) -> str | None:
        if self.grade not in INCLUDED_GRADES:
            return f"grade {self.grade}" if self.grade else "no grade"
        if self.phase != "gas":
            return "condensed-phase value"
        if self.note in EXCLUDED_NOTES:
            return f"comment {self.note}"
        return None

    @property
    def included(self) -> bool:
        return self.exclusion_reason is None


@dataclass(frozen=True)
class FrequencyMolecule:
    id: str
    name: str
    formula: str
    cccbdb_casno: str
    smiles: str | None
    shimanouchi_no: int
    pdf_page: int
    modes: tuple[Fundamental, ...]

    @property
    def mode_count(self) -> int:
        return sum(f.deg for f in self.modes)

    @property
    def element_counts(self) -> Counter[str]:
        """The atoms of the formula, such as CH3OH, by element."""
        counts: Counter[str] = Counter()
        for element, number in re.findall(r"([A-Z][a-z]?)(\d*)", self.formula):
            counts[element] += int(number or 1)
        return counts


_MODE_KEYS = frozenset({"n", "cm1", "grade", "deg", "note", "phase"})
_REQUIRED_MODE_KEYS = ("n", "cm1", "grade")
_REQUIRED_MOLECULE_KEYS = ("id", "name", "formula", "cccbdb_casno", "shimanouchi_no",
                           "pdf_page", "modes")


def _where(path: Path, lines: list[str], molecule_id: str | None, n: int | None = None) -> str:
    """Name the file and, where the text has it, the line of the molecule's id or of the mode."""
    line = None
    if molecule_id is not None:
        for i, text in enumerate(lines):
            if re.fullmatch(rf'\s*id\s*=\s*"{re.escape(molecule_id)}"\s*', text):
                line = i + 1
                if n is not None:
                    for j in range(i, len(lines)):
                        if j > i and lines[j].lstrip().startswith("[[molecule]]"):
                            break
                        if re.match(rf"\s*\{{\s*n\s*=\s*{n}\s*,", lines[j]):
                            line = j + 1
                            break
                break
    place = f"{path.name}, line {line}" if line else path.name
    if molecule_id is None:
        return place
    return f"{place}: {molecule_id}" + (f" mode {n}" if n is not None else "")


def load_fundamentals(path: Path = FUNDAMENTALS_FILE) -> list[FrequencyMolecule]:
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    data = tomllib.loads(text)
    molecules = []
    for index, entry in enumerate(data["molecule"], start=1):
        mid = entry.get("id")
        for key in _REQUIRED_MOLECULE_KEYS:
            if key not in entry:
                raise ValueError(f"{_where(path, lines, mid)}: molecule {index} is missing key "
                                 f"{key!r}")
        modes = []
        for position, m in enumerate(entry["modes"], start=1):
            n = m.get("n", position)
            where = _where(path, lines, mid, n)
            unknown = sorted(set(m) - _MODE_KEYS)
            if unknown:
                raise ValueError(f"{where}: unknown key {unknown[0]!r}")
            for key in _REQUIRED_MODE_KEYS:
                if key not in m:
                    raise ValueError(f"{where}: missing key {key!r}")
            f = Fundamental(n=m["n"], cm1=float(m["cm1"]), grade=m["grade"],
                            deg=m.get("deg", 1), note=m.get("note", ""),
                            phase=m.get("phase", "gas"))
            if f.grade not in _GRADES or f.note not in _NOTES or f.phase not in _PHASES:
                raise ValueError(f"{where}: unknown grade, note or phase")
            if f.deg not in (1, 2, 3) or f.cm1 <= 0:
                raise ValueError(f"{where}: bad degeneracy or frequency")
            modes.append(f)
        modes = tuple(modes)
        if [f.n for f in modes] != list(range(1, len(modes) + 1)):
            raise ValueError(f"{_where(path, lines, mid)}: modes must be numbered 1 to "
                             f"{len(modes)} in order")
        molecules.append(FrequencyMolecule(
            id=entry["id"], name=entry["name"], formula=entry["formula"],
            cccbdb_casno=entry["cccbdb_casno"],
            smiles=entry.get("smiles"), shimanouchi_no=entry["shimanouchi_no"],
            pdf_page=entry["pdf_page"], modes=modes))
    ids = [m.id for m in molecules]
    for mid in ids:
        if ids.count(mid) > 1:
            raise ValueError(f"{path.name}: molecule id {mid!r} appears twice")
    return molecules


def pdf_page_text(pdf_path: Path) -> Callable[[int], str]:
    """Return a function that gives the text layer of a 1-based page of ``pdf_path``."""
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))

    def text(page: int) -> str:
        if page < 1:
            raise ValueError(f"{Path(pdf_path).name}: PDF pages count from 1, got page {page}")
        return reader.pages[page - 1].extract_text() or ""

    return text


def check_transcription(molecules: list[FrequencyMolecule],
                        page_text: Callable[[int], str]) -> list[str]:
    """Return a problem for each transcribed value that does not appear in the text layer of its
    page. The text layer is an OCR of the 1972 print, so a match shows the digits are on the
    page, and the transcription still needs a check by eye against the page image."""
    problems = []
    for molecule in molecules:
        text = re.sub(r"\s+", "", page_text(molecule.pdf_page))
        for f in molecule.modes:
            if f"{f.cm1:g}" not in text:
                problems.append(f"{molecule.id} mode {f.n}: {f.cm1:g} cm-1 does not appear "
                                f"on PDF page {molecule.pdf_page}")
    return problems


def match_by_order(modes: tuple[Fundamental, ...],
                   harmonic_cm1: list[float]) -> list[tuple[Fundamental, float]]:
    """Pair each fundamental with the mean of the computed harmonic frequencies it takes.

    Both lists are sorted by frequency, with each fundamental repeated by its degeneracy, and
    paired in order. This assumes no mode changes place between experiment and calculation, a
    documented limit that the report makes visible by listing every pair.
    """
    expanded = sorted((f.cm1, f.n) for f in modes for _ in range(f.deg))
    computed = sorted(harmonic_cm1)
    if len(expanded) != len(computed):
        raise ValueError(f"{len(computed)} computed frequencies but {len(expanded)} "
                         "fundamentals, counting degeneracy")
    taken: dict[int, list[float]] = {}
    for (_, n), w in zip(expanded, computed, strict=True):
        taken.setdefault(n, []).append(w)
    return [(f, sum(taken[f.n]) / len(taken[f.n])) for f in modes]
