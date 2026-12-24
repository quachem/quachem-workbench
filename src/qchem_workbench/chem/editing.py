"""RDKit operations for the 3D editor: the force-field clean-up, adding hydrogens and the
chemistry checks the editor shows after each edit (spec section 4: "RDKit on the server checks
each edit's chemistry (for example valence)"; "a fast force-field clean-up of the geometry")."""

import re
from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock

from ..editor.errors import EditError
from ..editor.structure import Bond, Structure
from .rdmol import formal_charges, to_rdkit

# Force-field clean-up: MMFF94 when RDKit has parameters for every atom, otherwise UFF, with at
# most 2000 steps, as the SMILES import uses (chem/smiles.py). Workbench choice, provisional
# until the chemist collaborator's review.
CLEAN_MAX_STEPS = 2000
# The most atoms one clean-up accepts. RDKit's MMFF94 set-up and minimisation grow faster than
# the atom count on the development machine (498 atoms of water took 0.55 s, 999 atoms 2.2 s and
# 2,100 atoms 24 s), and RDKit has no time limit, so a larger structure is refused before RDKit
# sees it (docs/decisions.md,
# "Chemistry in the 3D editor: formal charges, clean-up, hydrogens and checks").
CLEAN_MAX_ATOMS = 500


@dataclass(frozen=True)
class CleanResult:
    structure: Structure
    force_field: str
    converged: bool


@dataclass(frozen=True)
class Problem:
    atoms: tuple[int, ...]  # 0-based
    message: str
    # The editor command that fixes the problem, when one does.
    fix: str | None = None


def _refuse_lattice(s: Structure, command: str) -> None:
    if s.lattice is not None:
        raise EditError(f"{command} works on molecules, and RDKit's force fields and valence "
                        "rules have no periodic images; this structure has a lattice")


def clean(s: Structure, fixed=()) -> CleanResult:
    """Optimises the geometry with a force field, keeping the fixed atoms in place."""
    from rdkit import Chem
    from rdkit.Chem import AllChem

    if not s.elements:
        raise EditError("there are no atoms to clean")
    _refuse_lattice(s, "clean")
    if len(s.elements) > CLEAN_MAX_ATOMS:
        raise EditError(f"clean works on at most {CLEAN_MAX_ATOMS} atoms, because the force "
                        "field's time grows faster than the atom count; this structure has "
                        f"{len(s.elements)}")
    mol = to_rdkit(s)
    try:
        Chem.SanitizeMol(mol)
    except Exception as exc:  # noqa: BLE001 - RDKit raises several exception types here
        raise EditError(f"RDKit cannot read the bonds and charges for a clean-up: {exc}; run "
                        "validate to see which atoms") from None
    if AllChem.MMFFHasAllMoleculeParams(mol):
        force_field = "MMFF94"
        field = AllChem.MMFFGetMoleculeForceField(mol, AllChem.MMFFGetMoleculeProperties(mol))
    elif AllChem.UFFHasAllMoleculeParams(mol):
        force_field, field = "UFF", AllChem.UFFGetMoleculeForceField(mol)
    else:
        raise EditError("neither MMFF94 nor UFF has parameters for every atom of this structure")
    for atom in fixed:
        field.AddFixedPoint(atom)
    field.Initialize()
    converged = field.Minimize(maxIts=CLEAN_MAX_STEPS) == 0
    positions = field.Positions()
    coordinates = tuple(tuple(positions[3 * i:3 * i + 3]) for i in range(len(s.elements)))
    return CleanResult(s.derive(coordinates=coordinates), force_field, converged)


def add_hydrogens(s: Structure) -> Structure:
    """Adds hydrogens so each atom has its usual valence, placed by RDKit from the geometry."""
    from rdkit import Chem

    _refuse_lattice(s, "addh")
    if len(s.elements) > CLEAN_MAX_ATOMS:
        raise EditError(f"addh works on at most {CLEAN_MAX_ATOMS} atoms; this structure has "
                        f"{len(s.elements)}")
    mol = to_rdkit(s, implicit_hydrogens=True)
    try:
        Chem.SanitizeMol(mol)
    except Exception as exc:  # noqa: BLE001
        raise EditError(f"RDKit cannot work out where hydrogens go: {exc}") from None
    full = Chem.AddHs(mol, addCoords=True)
    conformer = full.GetConformer()
    added = range(len(s.elements), full.GetNumAtoms())
    bonds = tuple(Bond(b.GetBeginAtomIdx(), b.GetEndAtomIdx(), 1.0) for b in full.GetBonds()
                  if b.GetBeginAtomIdx() in added or b.GetEndAtomIdx() in added)
    return s.derive(elements=s.elements + tuple("H" for _ in added),
                    coordinates=s.coordinates + tuple(tuple(conformer.GetAtomPosition(i))
                                                      for i in added),
                    bonds=s.bonds + bonds)


# Results are cached by what the check depends on (atoms, bonds, charge and multiplicity),
# because the service reports them for every structure after every command.
# Results are small, so the cache holds enough for many sessions at once; the key holds a hash of
# the bonds, not the bonds, so a cached entry does not keep a large structure alive.
_CACHE_SIZE = 8192
_cache: "OrderedDict[tuple, tuple[Problem, ...]]" = OrderedDict()
_cache_lock = Lock()


def _key(s: Structure) -> tuple:
    return (s.content_hash, len(s.bonds), hash(s.bonds))


def cached_problems(s: Structure) -> tuple[Problem, ...] | None:
    """The chemistry problems of a structure that has been checked, or None when it has not
    (or its result has been evicted)."""
    with _cache_lock:
        found = _cache.get(_key(s))
        if found is not None:
            _cache.move_to_end(_key(s))
        return found


def chemistry_problems(s: Structure) -> tuple[Problem, ...]:
    """What RDKit finds wrong with the structure's valences, rings and charges. An empty result
    means RDKit accepts it; it never stops an edit. The result is cached."""
    found = cached_problems(s)
    if found is None:
        found = _find_problems(s)
        with _cache_lock:
            _cache[_key(s)] = found
            while len(_cache) > _CACHE_SIZE:
                _cache.popitem(last=False)
    return found


def _find_problems(s: Structure) -> tuple[Problem, ...]:
    from rdkit import Chem, rdBase

    if not s.elements:
        return ()
    if s.lattice is not None:
        # RDKit's valence rules know no periodic images, so a crystal is checked only for atoms
        # that overlap, across cell faces too (chem/crystal.py, close_contacts).
        from .crystal import close_contacts

        return tuple(Problem((i, j), f"atoms {i + 1} ({s.elements[i]}) and {j + 1} "
                                     f"({s.elements[j]}) are {d:.2f} Å apart in the periodic "
                                     "structure, closer than any real contact")
                     for i, j, d in close_contacts(s))
    if s.annotations.has_residues:
        return _residue_problems(s)
    mol = to_rdkit(s)
    problems = []
    # BlockLogs silences RDKit's own log for this call and counts its users, so checks running
    # on several threads at once cannot switch the log back on under each other.
    with rdBase.BlockLogs():
        found_problems = Chem.DetectChemistryProblems(mol)
    for found in found_problems:
        if found.GetType() == "AtomValenceException":
            atoms = (found.GetAtomIdx(),)
        else:
            atoms = tuple(found.GetAtomIndices()) if hasattr(found, "GetAtomIndices") else ()
        problems.append(Problem(atoms, _plain(found.Message(), atoms, s)))
    if problems:
        return tuple(problems)
    with rdBase.BlockLogs():
        Chem.SanitizeMol(mol)
    unpaired = [(atom.GetIdx(), atom.GetNumRadicalElectrons()) for atom in mol.GetAtoms()
                if atom.GetNumRadicalElectrons()]
    expected = s.multiplicity - 1  # the unpaired electrons the structure says it has
    if sum(n for _, n in unpaired) != expected:
        for i, _ in unpaired:
            problems.append(Problem((i,), f"atom {i + 1} ({s.elements[i]}) has fewer bonds than "
                                          "its usual valence; add a bond or hydrogens", fix="addh"))
        if s.multiplicity > 1:
            problems.append(Problem((), f"the atoms have {sum(n for _, n in unpaired)} unpaired "
                                        f"electrons, but multiplicity {s.multiplicity} means "
                                        f"{expected}"))
    total = sum(formal_charges(s))
    if total != s.charge:
        problems.append(Problem((), f"the atoms' charges add up to {total}, but the "
                                    f"structure's charge is {s.charge}"))
    return tuple(problems)


_VALENCE = re.compile(r"Explicit valence for atom # \d+ \w+, (\d+), is greater than permitted")
_ATOM_NUMBER = re.compile(r"(atoms? #? ?)(\d+)")
_ATOM_LIST = re.compile(r"(Unkekulized atoms: )([\d ]+)")


def _plain(message: str, atoms, s: Structure) -> str:
    """RDKit's message in the editor's words, with atoms numbered from 1 as the editor does."""
    match = _VALENCE.search(message)
    if match and atoms:
        i = atoms[0]
        return (f"atom {i + 1} ({s.elements[i]}) has a valence of {match.group(1)}, more than "
                f"{s.elements[i]} allows")
    message = _ATOM_LIST.sub(lambda m: m.group(1) + " ".join(str(int(n) + 1)
                                                            for n in m.group(2).split()), message)
    return _ATOM_NUMBER.sub(lambda m: f"{m.group(1).replace('# ', '').replace('#', '')}"
                                      f"{int(m.group(2)) + 1}", message)


def _residue_problems(s: Structure) -> tuple[Problem, ...]:
    """The checks for a structure with residues, such as a protein: standard amino-acid residues
    and waters match their templates, so RDKit checks only the other residues (ligands,
    cofactors, residues the researcher built), each with the bonds among its atoms, for
    valences and missing bonds. Atom numbers stay those of the whole structure. The total charge
    of a protein follows from its residue states (chem/protonate.py), so it is not compared."""
    from ..structio.templates import AMINO_ACIDS, WATERS

    a = s.annotations
    keep = [i for i in range(len(s.elements))
            if a.residues[a.residue_index[i]].name.upper() not in AMINO_ACIDS | WATERS]
    if not keep:
        return ()
    position = {old: new for new, old in enumerate(keep)}
    sub = Structure(elements=tuple(s.elements[i] for i in keep),
                    coordinates=tuple(s.coordinates[i] for i in keep),
                    bonds=tuple(Bond(position[b.a], position[b.b], b.order) for b in s.bonds
                                if b.a in position and b.b in position and b.a != b.b),
                    # Residues that carry their own charge, such as a charged ligand, give it, so
                    # the charge rule places it (chem/rdmol.py) instead of reporting radicals.
                    charge=sum(a.residues[r].formal_charge or 0
                               for r in {a.residue_index[i] for i in keep}))
    found = _find_problems(sub)
    out = []
    for problem in found:
        if problem.message.startswith("the atoms' charges add up to"):
            continue
        atoms = tuple(keep[i] for i in problem.atoms)
        message = _ATOM_NUMBER.sub(lambda m: f"{m.group(1)}{keep[int(m.group(2)) - 1] + 1}",
                                   problem.message)
        out.append(Problem(atoms, message, problem.fix))
    return tuple(out)
