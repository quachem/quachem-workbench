"""GMTKN55 subsets: reactions, charges, geometries and published per-reaction results.

Source: L. Goerigk, A. Hansen, C. Bauer, S. Ehrlich, A. Najibi and S. Grimme, Phys. Chem. Chem.
Phys. 2017, 19, 32184 (https://doi.org/10.1039/C7CP04913G), and the GMTKN55 web pages that
distribute its geometries, reference values and per-functional results
(https://www.chemie.uni-bonn.de/grimme/de/software/gmtkn/gmtkn55).

Every parser takes a ``source`` name, which its error messages put before the line number so that
a bad line can be found in the file it came from.
"""

import re
import tarfile
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path

from ..core.molecule import Molecule
from ..core.units import HARTREE_TO_KCAL_PER_MOL, KCAL_TO_KJ  # CODATA 2022, see core/units.py
from .htmltables import read_tables

__all__ = ["HARTREE_TO_KCAL_PER_MOL", "KCAL_TO_KJ"]

ERRATA_FILE = Path(__file__).parent / "data" / "gmtkn55_page_errata.toml"

# What a results page's "Ref." column holds, as check_reference_column finds it.
REFERENCE_COLUMN_MATCHES_RES = "matches-res"
REFERENCE_COLUMN_METHOD_RESULTS = "method-results"
# The pages print "Ref." with two or three decimals and the .res files have three, so a "Ref."
# cell that copies the .res value is within 0.005 kcal/mol of it. When the column holds the
# method's own results, the cell and the deviation are each rounded to 0.01 kcal/mol, so
# "Ref." - .res equals the deviation to within 0.01 kcal/mol.
REFERENCE_ROUNDING_KCAL = 0.005
DEVIATION_ROUNDING_KCAL = 0.01
_FLOAT_SLACK = 1e-9
UNFILLED_CELL = "X.XX"
_COMMENT = re.compile(r"\s#.*$")
_INTEGER = re.compile(r"[+-]?\d+")


@dataclass(frozen=True)
class Reaction:
    index: int  # 1-based, in the order of the subset's .res file
    systems: tuple[str, ...]
    stoichiometry: tuple[int, ...]
    reference_kcal_per_mol: float


@dataclass(frozen=True)
class PublishedResults:
    """One column of a GMTKN55 results page, in kcal/mol, keyed by reaction index.

    A page's deviations (result - reference) are measured from the subset's .res reference
    values, so the published reaction energy is the .res reference plus the page's deviation.
    ``page_references_kcal_per_mol`` holds the page's "Ref." cells, and ``reference_column``
    says what check_reference_column found them to be: the .res values, or the method's own
    results (as on the ACONF r2SCAN-3c page until 2026-11-30). ``excluded`` maps a reaction
    to the reason a recorded page erratum (data/gmtkn55_page_errata.toml) leaves it out of the
    per-reaction tier A1 comparison.
    """

    column: str
    page_references_kcal_per_mol: dict[int, float]
    deviations_kcal_per_mol: dict[int, float]
    md: float
    mad: float
    rmsd: float
    reference_column: str = REFERENCE_COLUMN_MATCHES_RES
    excluded: dict[int, str] = field(default_factory=dict)

    def reaction_energy_kcal_per_mol(self, reaction: Reaction) -> float:
        return reaction.reference_kcal_per_mol + self.deviations_kcal_per_mol[reaction.index]


@dataclass(frozen=True)
class PageErratum:
    """A results-page cell the suite does not use, recorded in data/gmtkn55_page_errata.toml.

    The erratum applies only to the page whose SHA-256 it names, so a changed page needs the
    entry reviewed again.
    """

    subset: str
    page: str
    column: str
    reaction: int
    page_value: float
    page_url: str
    page_sha256: str
    reason: str
    evidence: str


def _is_skipped(stripped: str) -> bool:
    """Blank lines and ``#`` comments carry nothing, so the parsers skip them."""
    return not stripped or stripped.startswith("#")


def parse_res(text: str, source: str = "the .res file") -> list[Reaction]:
    """Read the reaction lines of a subset's .res file.

    A reaction line starts with ``tmer2_GMTKN`` (``tmer2_GMTKN2`` in TAUT15), names the
    systems, then ``x``, then one stoichiometric count per system, a weight (``$w`` or ``$1``)
    and the reference value in kcal/mol. A ``w=`` line defines the weight variable that the
    reaction lines refer to; it holds no reaction, so it is recognised and not kept. A reaction
    line may end in a ``#`` comment (BHDIV10), or in a charge, a multiplicity and a description
    (BHPERI, "0  1 furan + ethylene"); both are skipped. Any other line raises a ValueError.
    """
    reactions: list[Reaction] = []
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if _is_skipped(stripped) or stripped.startswith("w="):
            continue
        where = f"{source}, line {number}"
        parts = _COMMENT.sub("", stripped).split()
        if not parts[0].startswith("tmer2_GMTKN"):
            raise ValueError(f"{where}: unrecognised line {line!r}")
        if "x" not in parts:
            raise ValueError(f"{where}: reaction line without the 'x' separator: {line!r}")
        x = parts.index("x")
        systems = tuple(parts[1:x])
        counts = parts[x + 1:x + 1 + len(systems)]
        rest = parts[x + 1 + len(systems):]
        if len(rest) > 4 and all(_INTEGER.fullmatch(p) for p in rest[2:4]):
            rest = rest[:2]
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
                       source: str = "the results page",
                       only: set[int] | None = None) -> PublishedResults:
    """Read one functional's results page for a subset, matching its rows to the .res file.

    The k-th data row belongs to the k-th reaction of the .res file, and each system name on
    the page must equal or begin the reaction's system name, because the pages shorten some
    names (Amino20x4 lists "HIS_xa" for "HIS_xaq"). The row's first cell is not used: one page
    labels a row "i12" (TAUT15). Error messages give the table row, counting the header as
    row 1, and its first cell. The page's "Ref." column is checked against the .res values by
    check_reference_column, which raises a ValueError for a pattern the suite does not know.

    ``only`` names the reactions to read; the other rows are counted and not read. A value the
    page prints as "X.XX" (HEAVY28 r2SCAN-3c, reaction 19) was never filled in, so its reaction
    has no deviation and is listed in ``excluded``.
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
    unfilled: dict[int, str] = {}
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
        if only is not None and reaction.index not in only:
            continue
        references[reaction.index], values = _read_row(row, reaction, len(labels), where)
        if values[-from_end] == UNFILLED_CELL:
            unfilled[reaction.index] = (f"The results page prints {UNFILLED_CELL} in place of "
                                        "a value.")
            continue
        deviations[reaction.index] = _number(values, -from_end, where, f"the {column!r} value")
    if data_rows != len(reactions):
        raise ValueError(f"{source}: has {data_rows} reaction rows but the .res file has "
                         f"{len(reactions)} reactions")
    if set(summary) != {"MD", "MAD", "RMSD"}:
        raise ValueError(f"{source} lacks its MD, MAD or RMSD row")
    pattern = check_reference_column(
        references, deviations, [r for r in reactions if r.index in deviations], source)
    return PublishedResults(column, references, deviations, summary["MD"], summary["MAD"],
                            summary["RMSD"], reference_column=pattern, excluded=unfilled)


def _read_row(row: list[str], reaction: Reaction, n_labels: int, where: str
              ) -> tuple[float, list[str]]:
    """The "Ref." value and the method cells of one results-page row.

    A row holds its number, the systems, their counts, "Ref." and one cell per method column.
    The pages lay the systems out in several ways: a subset that mixes two-system and
    three-system reactions pads the shorter rows with blank cells (WCPT18), some rows hold two
    names in one cell (BHPERI), one has a stray letter after a name (HEAVY28, "bih3_2 i"), and
    the MCONF PBE0 page has a stray line of blank cells after its last reaction. So the row is
    read as its words from the right: the method values, "Ref.", one count per system, and the
    names. Extra words among the names are accepted only when every system's full name is
    there, in order. A missing value leaves too few words, which raises.
    """
    n = len(reaction.systems)
    words = " ".join(row[1:]).split()
    tail = n + 1 + n_labels
    names, values = words[:-tail], words[-tail:]
    matches = (all(full.startswith(shown) for shown, full in zip(names, reaction.systems,
                                                                strict=True))
               if len(names) == n else
               len(names) > n and [w for w in names if w in reaction.systems]
               == list(reaction.systems))
    if not matches:
        raise ValueError(f"{where}: lists {names}, which does not match reaction "
                         f"{reaction.index} of the .res file ({list(reaction.systems)})")
    return _number(values, n, where, "the reference value"), values


def check_reference_column(page_references: dict[int, float], deviations: dict[int, float],
                           reactions: list[Reaction], source: str = "the results page") -> str:
    """Say what a results page's "Ref." column holds, from its difference to the .res values.

    The column matches the .res file when every cell is within 0.005 kcal/mol of the .res
    value. The column holds the method's own results, rounded to 0.01 kcal/mol, when every
    cell differs and on every row the difference (page "Ref." - .res) equals the page's
    deviation to within 0.01 kcal/mol. The ACONF r2SCAN-3c page showed that pattern until the
    GMTKN55 maintainers corrected it on 2026-11-30 (docs/decisions.md, "Validation reference
    data"). Any other pattern raises a ValueError that lists the rows neither
    pattern explains, because the suite could not tell what the page's deviations are measured
    from.
    """
    gaps = {r.index: page_references[r.index] - r.reference_kcal_per_mol for r in reactions}
    if all(abs(gap) <= REFERENCE_ROUNDING_KCAL + _FLOAT_SLACK for gap in gaps.values()):
        return REFERENCE_COLUMN_MATCHES_RES
    unexplained = [r for r in reactions
                   if abs(gaps[r.index] - deviations[r.index])
                   > DEVIATION_ROUNDING_KCAL + _FLOAT_SLACK]
    if not unexplained:
        return REFERENCE_COLUMN_METHOD_RESULTS
    shown = "; ".join(f"reaction {r.index}: Ref. {page_references[r.index]:g}, .res "
                      f"{r.reference_kcal_per_mol:g}, deviation {deviations[r.index]:g}"
                      for r in unexplained[:5])
    more = f" and {len(unexplained) - 5} more" if len(unexplained) > 5 else ""
    raise ValueError(
        f"{source}: the \"Ref.\" column differs from the .res reference values in a pattern the "
        "suite does not know. The column does not match .res to within "
        f"{REFERENCE_ROUNDING_KCAL} kcal/mol, and on {len(unexplained)} of {len(reactions)} "
        f"rows the difference is not the page's deviation to within {DEVIATION_ROUNDING_KCAL} "
        f"kcal/mol ({shown}{more}), so the suite cannot tell what the page's deviations are "
        "measured from")


def load_page_errata(path: Path = ERRATA_FILE) -> list[PageErratum]:
    """Read the recorded results-page errata. A missing file means there are none."""
    if not Path(path).is_file():
        return []
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    errata = []
    for number, entry in enumerate(data.get("erratum", []), start=1):
        try:
            errata.append(PageErratum(
                str(entry["subset"]), str(entry["page"]), str(entry["column"]),
                int(entry["reaction"]), float(entry["page_value"]), str(entry["page_url"]),
                str(entry["page_sha256"]), str(entry["reason"]), str(entry["evidence"])))
        except KeyError as error:
            name = Path(path).name
            raise ValueError(f"{name}: erratum {number} lacks {error.args[0]!r}") from None
    return errata


def apply_errata(published: PublishedResults, errata: list[PageErratum], subset: str,
                 page: str, page_sha256: str, source: str = "the results page"
                 ) -> PublishedResults:
    """Mark the reactions that recorded errata leave out of the per-reaction A1 comparison.

    An erratum for this subset, page and column must name the page's SHA-256 and the value the
    page prints; otherwise the page has changed since the erratum was recorded, and a
    ValueError asks for the entry to be reviewed.
    """
    excluded = dict(published.excluded)
    for erratum in errata:
        if (erratum.subset, erratum.page, erratum.column) != (subset, page, published.column):
            continue
        where = f"{source}: the erratum for reaction {erratum.reaction} in {ERRATA_FILE.name}"
        if erratum.page_sha256 != page_sha256:
            raise ValueError(f"{where} names page SHA-256 {erratum.page_sha256}, but the page "
                             f"has {page_sha256}; review the erratum against the page")
        if erratum.reaction not in published.deviations_kcal_per_mol:
            raise ValueError(f"{where} names a reaction the page does not have")
        shown = published.deviations_kcal_per_mol[erratum.reaction]
        if abs(shown - erratum.page_value) > _FLOAT_SLACK:
            raise ValueError(f"{where} records the value {erratum.page_value:g}, but the page "
                             f"shows {shown:g}; review the erratum against the page")
        excluded[erratum.reaction] = erratum.reason
    return replace(published, excluded=excluded) if excluded else published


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
