"""Large-molecule reference sets: defined and queued, not run by any profile yet.

So far, the published tiers cover molecules of up to 36 atoms (GMTKN55 Amino20x4). These sets
extend tier B to larger molecules and are suited to a data-centre GPU (docs/decisions.md,
"Large-molecule validation is queued"):

- GMTKN55 PCONF21 (peptide conformers, 37 to 43 atoms) and MCONF (melatonin conformers, 33
  atoms), read by the GMTKN55 loader (tier_gmtkn.load_subset).
- L7 (Sedlak et al., J. Chem. Theory Comput. 2013), seven dispersion-bound complexes of 48 to
  112 atoms, with QCISD(T)/CBS or CCSD(T)/CBS interaction energies (data/l7.toml).
- S30L (Sure and Grimme, J. Chem. Theory Comput. 2015), thirty host-guest complexes of 69 to 205
  atoms, with empirical gas-phase association energies back-corrected from experiment.

Each reference is a reaction in the GMTKN55 sense: an interaction or association energy is
E(complex) - E(A) - E(B), in kcal/mol, so gmtkn55.reaction_energy_kcal_per_mol scores it.
"""

import tarfile
import tomllib
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from ..core.molecule import Molecule, format_xyz, parse_xyz
from .fetch import ChecksumMismatch, Fetcher, sha256_of
from .gmtkn55 import Reaction
from .sources import Source

L7_FILE = Path(__file__).parent / "data" / "l7.toml"
L7_CACHE_KEY = "l7/begdb-dataset-40.zip"
S30L_SOURCE = "s30l/benchmark-S30L-71dadff9.tar.gz"
S30L_COMPLEXES = 30


@dataclass(frozen=True)
class QueuedSet:
    """A reference set the suite can fetch and read, waiting for its first run."""

    name: str
    description: str
    reference: str
    smallest_atoms: int
    largest_atoms: int
    reactions: int


QUEUED_SETS: tuple[QueuedSet, ...] = (
    QueuedSet("PCONF21", "GMTKN55 peptide conformers", "GMTKN55 reference energies", 37, 43, 18),
    QueuedSet("MCONF", "GMTKN55 melatonin conformers", "GMTKN55 reference energies", 33, 33, 51),
    QueuedSet("L7", "large dispersion-bound complexes",
              "QCISD(T)/CBS and CCSD(T)/CBS interaction energies (Sedlak et al. 2013)", 48, 112, 7),
    QueuedSet("S30L", "supramolecular host-guest complexes",
              "empirical gas-phase association energies (Sure and Grimme 2015)", 69, 205, 30),
)


@dataclass(frozen=True)
class ReferenceSet:
    name: str
    reactions: list[Reaction]
    molecules: dict[str, Molecule]


# L7 ------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class L7System:
    key: str
    name: str
    member: str
    sha256: str
    atoms: int
    fragment_a_atoms: int
    reference_kcal_per_mol: float
    reference_method: str


def load_l7_table(path: Path = L7_FILE) -> tuple[str, list[L7System]]:
    """The archive URL and the seven systems of data/l7.toml."""
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    systems = [L7System(**entry) for entry in data["system"]]
    for system in systems:
        if not 0 < system.fragment_a_atoms < system.atoms:
            raise ValueError(f"L7 {system.key}: fragment A must hold between 1 and "
                             f"{system.atoms - 1} atoms, not {system.fragment_a_atoms}")
    return data["archive_url"], systems


def read_l7(archive: Path, systems: list[L7System]) -> ReferenceSet:
    """Read the L7 complexes from BEGDB's structures archive, check each member's SHA-256 and
    split each complex into its two fragments."""
    reactions: list[Reaction] = []
    molecules: dict[str, Molecule] = {}
    with zipfile.ZipFile(archive) as zf:
        names = set(zf.namelist())
        for index, system in enumerate(systems, start=1):
            if system.member not in names:
                raise ValueError(f"{Path(archive).name} has no {system.member}")
            data = zf.read(system.member)
            actual = sha256_of(data)
            if actual != system.sha256:
                raise ChecksumMismatch(f"L7 {system.member}: SHA-256 {actual} does not match the "
                                       f"recorded {system.sha256}")
            elements, coordinates = parse_xyz(data.decode("utf-8"))
            if len(elements) != system.atoms:
                raise ValueError(f"L7 {system.key}: {len(elements)} atoms, expected "
                                 f"{system.atoms}")
            n = system.fragment_a_atoms
            parts = {"AB": (elements, coordinates), "A": (elements[:n], coordinates[:n]),
                     "B": (elements[n:], coordinates[n:])}
            for part, (els, xyz) in parts.items():
                name = f"{system.key}/{part}"
                molecules[name] = Molecule.from_xyz(format_xyz(name, els, xyz), name=f"L7/{name}")
            reactions.append(Reaction(index, (f"{system.key}/AB", f"{system.key}/A",
                                              f"{system.key}/B"), (1, -1, -1),
                                      system.reference_kcal_per_mol))
    return ReferenceSet("L7", reactions, molecules)


def load_l7(fetcher: Fetcher, path: Path = L7_FILE) -> ReferenceSet:
    """Download (or reuse) BEGDB's L7 archive and read it."""
    url, systems = load_l7_table(path)
    return read_l7(fetcher.page(url, L7_CACHE_KEY), systems)


# S30L ----------------------------------------------------------------------------------------

def parse_s30l_res(text: str, source: str = "the S30L .res file") -> list[Reaction]:
    """Read the reaction lines of the S30L .res file.

    A reaction line reads ``$tmer S30L/<n>_{AB,A,B}/$f x 1 -1 -1 $w <reference>``: complex n's
    association energy E(AB) - E(A) - E(B) in kcal/mol. Shell lines (comments, variable
    assignments) are skipped; a ``$tmer`` line in any other form raises a ValueError.
    """
    reactions: list[Reaction] = []
    for number, line in enumerate(text.splitlines(), start=1):
        parts = line.split()
        if not parts or parts[0] != "$tmer":
            continue
        where = f"{source}, line {number}"
        prefix, suffix = "S30L/", "_{AB,A,B}/$f"
        if (len(parts) != 8 or parts[2:6] != ["x", "1", "-1", "-1"]
                or not parts[1].startswith(prefix) or not parts[1].endswith(suffix)):
            raise ValueError(f"{where}: cannot read the reaction line {line!r}")
        complex_id = parts[1][len(prefix):-len(suffix)]
        if not complex_id.isdigit():
            raise ValueError(f"{where}: {complex_id!r} is not a complex number")
        try:
            reference = float(parts[7])
        except ValueError:
            raise ValueError(f"{where}: cannot read the reference value {parts[7]!r}") from None
        reactions.append(Reaction(int(complex_id),
                                  (f"{complex_id}/AB", f"{complex_id}/A", f"{complex_id}/B"),
                                  (1, -1, -1), reference))
    return reactions


def read_s30l(archive: Path) -> ReferenceSet:
    """Read the S30L reactions, geometries and charges from the repository's tar archive.

    Every member sits under one top folder (``benchmark-S30L-<commit>/``). Each system folder
    ``S30L/<n>/{A,B,AB}`` holds ``mol.xyz`` and, for a charged system, ``.CHRG``. All systems
    are closed-shell singlets.
    """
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
    reactions = parse_s30l_res(files[".res"].decode("utf-8"))
    if len(reactions) != S30L_COMPLEXES:
        raise ValueError(f"the S30L .res file lists {len(reactions)} reactions, expected "
                         f"{S30L_COMPLEXES}")
    molecules: dict[str, Molecule] = {}
    for reaction in reactions:
        for system in reaction.systems:
            xyz = files.get(f"S30L/{system}/mol.xyz")
            if xyz is None:
                raise ValueError(f"{Path(archive).name} has no S30L/{system}/mol.xyz")
            charge_text = files.get(f"S30L/{system}/.CHRG", b"0").decode("utf-8").strip()
            try:
                charge = int(charge_text)
            except ValueError:
                raise ValueError(f"S30L/{system}/.CHRG: cannot read the charge "
                                 f"{charge_text!r}") from None
            try:
                molecules[system] = Molecule.from_xyz(xyz.decode("utf-8"), charge=charge,
                                                      name=f"S30L/{system}")
            except ValueError as error:
                raise ValueError(f"S30L/{system}: {error}") from error
    return ReferenceSet("S30L", reactions, molecules)


def load_s30l(fetcher: Fetcher, sources: dict[str, Source]) -> ReferenceSet:
    """Download (or reuse) the pinned S30L archive and read it."""
    return read_s30l(fetcher.file(sources[S30L_SOURCE]))

