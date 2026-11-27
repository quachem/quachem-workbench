"""GMTKN55 subsets: reactions, charges, geometries and published per-reaction results.

Source: L. Goerigk, A. Hansen, C. Bauer, S. Ehrlich, A. Najibi and S. Grimme, Phys. Chem. Chem.
Phys. 2017, 19, 32184 (https://doi.org/10.1039/C7CP04913G), and the GMTKN55 web pages that
distribute its geometries, reference values and per-functional results
(https://www.chemie.uni-bonn.de/grimme/de/software/gmtkn/gmtkn55).

Every parser takes a ``source`` name, which its error messages put before the line number so that
a bad line can be found in the file it came from.
"""

import tarfile
from dataclasses import dataclass
from pathlib import Path

from ..core.molecule import Molecule
from ..core.units import HARTREE_TO_KCAL_PER_MOL, KCAL_TO_KJ  # CODATA 2022, see core/units.py
from .htmltables import read_tables

__all__ = ["HARTREE_TO_KCAL_PER_MOL", "KCAL_TO_KJ"]


@dataclass(frozen=True)
class Reaction:
    index: int  # 1-based, in the order of the subset's .res file
    systems: tuple[str, ...]
    stoichiometry: tuple[int, ...]
    reference_kcal_per_mol: float


@dataclass(frozen=True)
class PublishedResults:
    """One column of a GMTKN55 results page, in kcal/mol, keyed by reaction index.

    A page's deviations (result - reference) are taken from the reference values the page
    itself lists, which can differ from the subset's .res file (the r2SCAN-3c page for ACONF
    does), so the published reaction energy is the page's reference plus its deviation.
    """

    column: str
    references_kcal_per_mol: dict[int, float]
    deviations_kcal_per_mol: dict[int, float]
    md: float
    mad: float
    rmsd: float

    def reaction_energy_kcal_per_mol(self, index: int) -> float:
        return self.references_kcal_per_mol[index] + self.deviations_kcal_per_mol[index]


def _is_skipped(stripped: str) -> bool:
    """Blank lines and ``#`` comments carry nothing, so the parsers skip them."""
    return not stripped or stripped.startswith("#")


def parse_res(text: str, source: str = "the .res file") -> list[Reaction]:
    """Read the reaction lines of a subset's .res file.

    A reaction line starts with ``tmer2_GMTKN`` (``tmer2_GMTKN2`` in TAUT15), names the
    systems, then ``x``, then one stoichiometric count per system, a weight (``$w`` or ``$1``)
    and the reference value in kcal/mol. A ``w=`` line defines the weight variable that the
    reaction lines refer to; it holds no reaction, so it is recognised and not kept. Any other
    line raises a ValueError.
    """
    reactions: list[Reaction] = []
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if _is_skipped(stripped) or stripped.startswith("w="):
            continue
        where = f"{source}, line {number}"
        parts = stripped.split()
        if not parts[0].startswith("tmer2_GMTKN"):
            raise ValueError(f"{where}: unrecognised line {line!r}")
        if "x" not in parts:
            raise ValueError(f"{where}: reaction line without the 'x' separator: {line!r}")
        x = parts.index("x")
        systems = tuple(parts[1:x])
        counts = parts[x + 1:x + 1 + len(systems)]
        rest = parts[x + 1 + len(systems):]
        if not systems or len(counts) != len(systems) or len(rest) != 2:
            raise ValueError(f"{where}: cannot read the reaction line {line!r}")
        try:
            stoichiometry = tuple(int(c) for c in counts)
        except ValueError:
            raise ValueError(f"{where}: stoichiometric counts must be integers, "
                             f"got {counts!r}") from None
        try:
            reference = float(rest[1])
        except ValueError:
            raise ValueError(f"{where}: cannot read the reference value {rest[1]!r}") from None
        reactions.append(Reaction(len(reactions) + 1, systems, stoichiometry, reference))
    if not reactions:
        raise ValueError(f"{source} has no tmer2_GMTKN reaction lines")
    return reactions


def parse_charges(text: str, source: str = "the charge file") -> dict[str, tuple[int, int]]:
    """Read a CHARGE_MULTIPLICITY file: one ``system charge multiplicity`` line per system.

    The third column is the spin multiplicity. The W4-11 file has the line ``h 0 2``, which is
    a hydrogen atom with charge 0 and multiplicity 2 (a doublet), so the value is not the
    number of unpaired electrons.
    """
    charges: dict[str, tuple[int, int]] = {}
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if _is_skipped(stripped):
            continue
        where = f"{source}, line {number}"
        parts = stripped.split()
        if len(parts) != 3:
            raise ValueError(f"{where}: expected 'system charge multiplicity', got {line!r}")
        try:
            charge, multiplicity = int(parts[1]), int(parts[2])
        except ValueError:
            raise ValueError(f"{where}: charge and multiplicity must be integers, "
                             f"got {line!r}") from None
        if parts[0] in charges:
            raise ValueError(f"{where}: duplicate entry for {parts[0]}")
        charges[parts[0]] = (charge, multiplicity)
    return charges


def parse_results_page(html: str, column: str, reactions: list[Reaction],
                       source: str = "the results page") -> PublishedResults:
    """Read one functional's results page for a subset, matching its rows to the .res file.

    The k-th data row belongs to the k-th reaction of the .res file, and each system name on
    the page must equal or begin the reaction's system name, because the pages shorten some
    names (Amino20x4 lists "HIS_xa" for "HIS_xaq"). The row's first cell is not used: one page
    labels a row "i12" (TAUT15). Error messages give the table row, counting the header as
    row 1, and its first cell.
    """
    tables = [t for t in read_tables(html) if t.rows and "Ref." in t.rows[0]]
    if len(tables) != 1:
        raise ValueError(f"{source}: expected one results table, found {len(tables)}")
    rows = tables[0].rows
    labels = rows[0][rows[0].index("Ref.") + 1:]
    if column not in labels:
        raise ValueError(f"{source} has no column {column!r}; it has {labels}")
    from_end = len(labels) - labels.index(column)
    references: dict[int, float] = {}
    deviations: dict[int, float] = {}
    summary: dict[str, float] = {}
    data_rows = 0
    for table_row, row in enumerate(rows[1:], start=2):
        if not row:
            continue
        where = f"{source}, table row {table_row} ({row[0]})"
        if row[0] in ("MD", "MAD", "RMSD"):
            summary[row[0]] = _number(row, -from_end, where, f"the {column!r} value")
            continue
        data_rows += 1
        if data_rows > len(reactions):
            raise ValueError(f"{where}: the results page has more rows than the "
                             f"{len(reactions)} reactions of the .res file")
        reaction = reactions[data_rows - 1]
        n = len(reaction.systems)
        shown = row[1:1 + n]
        if len(shown) != n or not all(
                name and full.startswith(name)
                for name, full in zip(shown, reaction.systems, strict=True)):
            raise ValueError(f"{where}: lists {shown}, which does not match reaction "
                             f"{reaction.index} of the .res file ({list(reaction.systems)})")
        references[reaction.index] = _number(row, 1 + 2 * n, where, "the reference value")
        deviations[reaction.index] = _number(row, -from_end, where, f"the {column!r} value")
    if data_rows != len(reactions):
        raise ValueError(f"{source}: has {data_rows} reaction rows but the .res file has "
                         f"{len(reactions)} reactions")
    if set(summary) != {"MD", "MAD", "RMSD"}:
        raise ValueError(f"{source} lacks its MD, MAD or RMSD row")
    return PublishedResults(column, references, deviations, summary["MD"], summary["MAD"],
                            summary["RMSD"])


def _number(row: list[str], index: int, where: str, what: str) -> float:
    """Read one results-table cell as a float, naming the table row when the cell is missing
    or is not a number (such as "-" or an empty cell)."""
    try:
        cell = row[index]
    except IndexError:
        raise ValueError(f"{where}: has no cell {index} for {what}") from None
    try:
        return float(cell)
    except ValueError:
        raise ValueError(f"{where}: cannot read {what} {cell!r} as a number") from None


def read_systems(archive: Path, subset: str, charges: dict[str, tuple[int, int]],
                 names: list[str]) -> dict[str, Molecule]:
    """Read each named system's struc.xyz from the subset's tar archive without extracting it."""
    molecules: dict[str, Molecule] = {}
    archive_name = Path(archive).name
    with tarfile.open(archive) as tar:
        for name in names:
            member = f"{subset}/{name}/struc.xyz"
            try:
                handle = tar.extractfile(member)
            except KeyError:
                raise ValueError(f"{archive_name} has no {member}") from None
            if handle is None:
                raise ValueError(f"{archive_name}: {member} is not a regular file")
            if name not in charges:
                raise ValueError(f"{subset}: the charge file has no entry for {name}")
            try:
                text = handle.read().decode("utf-8")
            except UnicodeDecodeError as error:
                raise ValueError(f"{archive_name}: {member} is not valid UTF-8 "
                                 f"({error.reason})") from None
            charge, multiplicity = charges[name]
            try:
                molecules[name] = Molecule.from_xyz(text, charge=charge,
                                                    multiplicity=multiplicity,
                                                    name=f"{subset}/{name}")
            except ValueError as error:
                raise ValueError(f"{subset}/{name}: {error}") from error
    return molecules


def reaction_energy_kcal_per_mol(reaction: Reaction, energies_hartree: dict[str, float]) -> float:
    missing = [system for system in reaction.systems if system not in energies_hartree]
    if missing:
        raise ValueError(f"reaction {reaction.index}: no energy for {', '.join(missing)}")
    return HARTREE_TO_KCAL_PER_MOL * sum(
        count * energies_hartree[system]
        for system, count in zip(reaction.systems, reaction.stoichiometry, strict=True))
