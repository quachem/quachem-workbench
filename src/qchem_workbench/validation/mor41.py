"""MOR41: 41 closed-shell metal-organic reactions, their structures and published results.

Source: S. Dohm, A. Hansen, M. Steinmetz, S. Grimme and M. P. Checinski, J. Chem. Theory Comput.
2018, 14, 2596 (https://doi.org/10.1021/acs.jctc.7b01183). The suite downloads the authors'
repository (github.com/grimme-lab/benchmark-MOR41) at a pinned commit, which holds TPSS-D3(BJ)/
def2-TZVP structures and a ``.res`` file with the reactions and their DLPNO-CCSD(T)/CBS reference
energies. data/mor41.toml holds the published DFT reaction energies, transcribed from the
supporting information.
"""

import re
import tarfile
import tomllib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from ..core.molecule import Molecule
from .fetch import Fetcher
from .gmtkn55 import Reaction
from .large import ReferenceSet
from .sources import Source

MOR41_SOURCE = "mor41/benchmark-MOR41-089ca8ea.tar.gz"
MOR41_FILE = Path(__file__).parent / "data" / "mor41.toml"
MOR41_REACTIONS = 41
# The tables of the supporting information print one decimal.
PUBLISHED_ROUNDING_KCAL = 0.05
_FLOAT_SLACK = 1e-9
_REACTION = re.compile(r"\$tmer\s+MOR41/\{([^}]*)\}\s+x\s+(.+?)\s+\$w\s+(\S+)\s*(?:#.*)?")


@dataclass(frozen=True)
class PublishedColumn:
    """One method's published reaction energies, in kcal/mol, keyed by reaction index. A column
    that is not ``scored`` is shown beside the workbench's values without a pass or fail."""

    method: str
    basis: str
    table: str
    energies_kcal_per_mol: dict[int, float]
    scored: bool
    why_not_scored: str | None = None


@dataclass(frozen=True)
class Mor41Table:
    references_kcal_per_mol: dict[int, float]  # Table S1, one decimal
    reference_differs: dict[int, str]  # reactions whose .res value differs, and why it is used
    published: dict[str, PublishedColumn]  # by workbench method


def load_mor41_table(path: Path = MOR41_FILE) -> Mor41Table:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    columns = data["columns"]
    if any(len(row) != len(columns) for row in data["rows"]):
        raise ValueError(f"{Path(path).name}: every row needs {len(columns)} values")
    by_column = {name: {int(row[0]): float(row[k]) for row in data["rows"]}
                 for k, name in enumerate(columns)}
    published = {method: PublishedColumn(method, entry["basis"], entry["table"],
                                         by_column[method], entry["scored"],
                                         entry.get("why_not_scored"))
                 for method, entry in data["published"].items()}
    return Mor41Table(by_column["reference"],
                      {int(k): v for k, v in data["reference_differs"].items()}, published)


def parse_mor41_res(text: str, source: str = "the MOR41 .res file") -> list[Reaction]:
    """Read the reaction lines of the MOR41 .res file.

    A reaction line reads ``$tmer MOR41/{ED01/$f,CO/$f,PR01/$f} x -1 -1 1 $w -43.07 # level``:
    the systems, one stoichiometric count each, and the reference energy in kcal/mol. Shell lines
    are skipped; a ``$tmer`` line in any other form raises a ValueError.
    """
    reactions: list[Reaction] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.startswith("$tmer"):
            continue
        where = f"{source}, line {number}"
        match = _REACTION.fullmatch(line.strip())
        members = match[1].split(",") if match else []
        if not members or not all(m.endswith("/$f") for m in members):
            raise ValueError(f"{where}: cannot read the reaction line {line!r}")
        systems = tuple(m.removesuffix("/$f") for m in members)
        try:
            counts, reference = tuple(int(c) for c in match[2].split()), float(match[3])
        except ValueError:
            raise ValueError(f"{where}: cannot read the numbers of {line!r}") from None
        if len(counts) != len(systems):
            raise ValueError(f"{where}: {len(systems)} systems but {len(counts)} counts")
        reactions.append(Reaction(len(reactions) + 1, systems, counts, reference))
    return reactions


def check_references(reactions: list[Reaction], table: Mor41Table) -> None:
    """Compare the .res references with Table S1, which rounds them to one decimal. A reaction
    that differs by more and is not recorded in the table file raises a ValueError."""
    for reaction in reactions:
        printed = table.references_kcal_per_mol[reaction.index]
        gap = abs(reaction.reference_kcal_per_mol - printed)
        if (gap > PUBLISHED_ROUNDING_KCAL + _FLOAT_SLACK
                and reaction.index not in table.reference_differs):
            raise ValueError(f"MOR41 reaction {reaction.index}: the .res file has "
                             f"{reaction.reference_kcal_per_mol:g} kcal/mol and Table S1 "
                             f"{printed:g}")


def read_mor41(archive: Path) -> ReferenceSet:
    """Read the reactions and structures from the repository's tar archive. Every member is under
    one top folder, and ``MOR41/<system>/mol.xyz`` holds each structure. Every system is a
    neutral closed-shell singlet (the repository has no charge files, and the paper's Table S14
    gives singlet ground states)."""
    with tarfile.open(archive, "r:gz") as tar:
        files: dict[str, bytes] = {}
        for member in tar.getmembers():
            path = PurePosixPath(member.name)
            if member.isfile() and len(path.parts) > 1:
                handle = tar.extractfile(member)
                if handle is not None:
                    files["/".join(path.parts[1:])] = handle.read()
    if ".res" not in files:
        raise ValueError(f"{Path(archive).name} has no .res file")
    reactions = parse_mor41_res(files[".res"].decode("utf-8"))
    if len(reactions) != MOR41_REACTIONS:
        raise ValueError(f"the MOR41 .res file lists {len(reactions)} reactions, expected "
                         f"{MOR41_REACTIONS}")
    molecules: dict[str, Molecule] = {}
    for name in sorted({s for r in reactions for s in r.systems}):
        xyz = files.get(f"MOR41/{name}/mol.xyz")
        if xyz is None:
            raise ValueError(f"{Path(archive).name} has no MOR41/{name}/mol.xyz")
        try:
            molecules[name] = Molecule.from_xyz(xyz.decode("utf-8"), name=f"MOR41/{name}")
        except ValueError as error:
            raise ValueError(f"MOR41/{name}: {error}") from error
    return ReferenceSet("MOR41", reactions, molecules)


def load_mor41(fetcher: Fetcher, sources: dict[str, Source]) -> tuple[ReferenceSet, Mor41Table]:
    """Download (or reuse) the pinned MOR41 archive, read it and check its references."""
    data, table = read_mor41(fetcher.file(sources[MOR41_SOURCE])), load_mor41_table()
    check_references(data.reactions, table)
    return data, table
