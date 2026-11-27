"""Turn a molecule as the researcher has it (a SMILES string, a 2D sketch, or a structure file)
into the 3D structure a job runs (spec section 4, "Molecule input and editing").

Everything here runs on the researcher's computer with RDKit; nothing is sent elsewhere. A file
with 3D coordinates keeps them. A SMILES string or a 2D structure (every z coordinate zero, as
from a sketch) is embedded in 3D with the same seeded method as `qcw run`'s SMILES input
(chem/smiles.py), so the same input always gives the same starting geometry.

Input is bounded so that one request cannot stall the service: a SMILES string has at most
MAX_SMILES_CHARS characters, a structure at most MAX_ATOMS atoms (hydrogens included), and
RDKit's embedding stops after EMBED_TIMEOUT_SECONDS. RDKit's embedding time grows faster than
the atom count (measured on the development machine, a failing embedding of a 532-atom peptide-like
structure took 2 s with a 2 s limit, and one of 792 atoms took 65 s without a limit).
"""

import time
from dataclasses import dataclass, field
from typing import Literal

from pydantic import ValidationError

from ..core.defaults import Default
from ..core.errors import InputError
from ..core.molecule import Molecule
from .fragments import split_fragments
from .smiles import EMBED_SEED

Format = Literal["smiles", "xyz", "mol", "sdf", "pdb"]
FORMATS: tuple[str, ...] = ("smiles", "xyz", "mol", "sdf", "pdb")
_monotonic = time.monotonic
MAX_SMILES_CHARS = 2000
MAX_ATOMS = 300
EMBED_TIMEOUT_SECONDS = 10
FORCE_FIELD_ITERATIONS = 2000

_WORKBENCH_CHOICE = "Workbench choice, provisional until the chemist collaborator's review. "
# The chemistry defaults of structure preparation. Each is provisional until a chemist reviews
# it; docs/decisions.md ("Structure preparation") records them with their sources.
PREPARATION_DEFAULTS: dict[str, Default] = {
    "embedding": Default(
        "ETKDGv3 with a fixed random seed", _WORKBENCH_CHOICE + "ETKDGv3: Wang, Witek, Landrum "
        "and Riniker, J. Chem. Inf. Model. 2020, 60, 2044-2058 (RDKit's default embedding); the "
        f"seed {EMBED_SEED} is shared with `qcw run`'s SMILES input (chem/smiles.py)."),
    "force_field_cleanup": Default(
        f"MMFF94 when RDKit has parameters for every atom, otherwise UFF; {FORCE_FIELD_ITERATIONS} "
        "iterations", _WORKBENCH_CHOICE + "MMFF94: Halgren, J. Comput. Chem. 1996, 17, 490-519; "
        "UFF: Rappe et al., J. Am. Chem. Soc. 1992, 114, 10024-10035. The same choice as "
        "chem/smiles.py; the quantum-chemistry optimisation refines the geometry afterwards."),
    "conformer": Default(
        "one conformer, the first that embeds, with no conformer search",
        _WORKBENCH_CHOICE + "A flexible molecule has many conformers, and this one is only a "
        "starting geometry; the energy ranking of conformers needs a conformer search."),
    "atom_limit": Default(
        MAX_ATOMS, _WORKBENCH_CHOICE + "A bound on the request's work, not a chemical limit: "
        "RDKit's embedding time grows faster than the atom count (see this module's header)."),
    "embedding_time_limit_seconds": Default(
        EMBED_TIMEOUT_SECONDS, _WORKBENCH_CHOICE + "RDKit's EmbedParameters.timeout, which "
        "bounds one request's embedding time."),
}


@dataclass(frozen=True)
class PreparedFragment:
    """One separate molecule of a structure, prepared on its own."""
    molecule: Molecule
    formula: str
    smiles: str


@dataclass(frozen=True)
class Prepared:
    """A prepared structure. `fragments` is empty for one molecule and holds every separate
    molecule, largest first, when the structure has two or more; `molecule` is always the whole
    structure, so a complex can still be kept together."""
    molecule: Molecule
    formula: str
    warnings: list[str] = field(default_factory=list)
    fragments: tuple[PreparedFragment, ...] = ()


def _too_many_atoms(count: int) -> InputError:
    return InputError(f"this structure has {count} atoms, which is more than {MAX_ATOMS} atoms "
                      "(hydrogens included), the most the service prepares in one request")


def _is_flat(mol) -> bool:
    """True for a structure without 3D coordinates, such as a 2D sketch or a SMILES string."""
    if mol.GetNumConformers() == 0:
        return True
    conf = mol.GetConformer()
    return all(abs(conf.GetAtomPosition(i).z) < 1e-4 for i in range(mol.GetNumAtoms()))


def _from_rdkit(mol, name: str | None, charge: int | None, warnings: list[str], *,
                what: str) -> Molecule:
    from rdkit import Chem
    from rdkit.Chem import AllChem

    if mol.GetNumAtoms() == 0:
        raise InputError("the structure has no atoms; draw or load a molecule first")
    if mol.GetNumAtoms() > MAX_ATOMS:
        raise _too_many_atoms(mol.GetNumAtoms())
    if _is_flat(mol):
        mol = Chem.AddHs(mol)
        if mol.GetNumAtoms() > MAX_ATOMS:
            raise _too_many_atoms(mol.GetNumAtoms())
        mol.RemoveAllConformers()
        params = AllChem.ETKDGv3()
        params.randomSeed = EMBED_SEED
        params.timeout = EMBED_TIMEOUT_SECONDS
        started = _monotonic()
        if AllChem.EmbedMolecule(mol, params) != 0:
            if _monotonic() - started >= EMBED_TIMEOUT_SECONDS:
                raise InputError(f"RDKit could not generate 3D coordinates for this {what} "
                                 f"within {EMBED_TIMEOUT_SECONDS} seconds")
            raise InputError(f"RDKit could not generate 3D coordinates for this {what}; its "
                             "bonds or atoms may not fit together in space (check valences, "
                             "rings and charges)")
        # The result status is not checked: the quantum-chemistry optimisation refines the
        # geometry afterwards (chem/smiles.py does the same).
        if AllChem.MMFFHasAllMoleculeParams(mol):
            AllChem.MMFFOptimizeMolecule(mol, maxIters=FORCE_FIELD_ITERATIONS)
        else:
            AllChem.UFFOptimizeMolecule(mol, maxIters=FORCE_FIELD_ITERATIONS)
        warnings.append(
            "RDKit generated the 3D structure from the SMILES string; the calculation refines "
            "the geometry." if what == "SMILES string" else
            "The structure had no 3D coordinates, so RDKit generated them and cleaned them up "
            "with a force field; the calculation refines the geometry.")
    elif any(a.GetNumImplicitHs() > 0 for a in mol.GetAtoms()):
        mol = Chem.AddHs(mol, addCoords=True)
        if mol.GetNumAtoms() > MAX_ATOMS:
            raise _too_many_atoms(mol.GetNumAtoms())
        warnings.append("The file has no hydrogen atoms on some heavy atoms, so RDKit added them "
                        "at standard positions; check the structure before you run it.")
    conf = mol.GetConformer()
    formal = Chem.GetFormalCharge(mol)
    if charge is not None and charge != formal:
        raise InputError(f"charge {charge} contradicts the {what}'s formal charge {formal}"
                         if what != "SMILES string" else
                         f"charge {charge} contradicts the SMILES formal charge {formal}")
    radicals = sum(a.GetNumRadicalElectrons() for a in mol.GetAtoms())
    try:
        return Molecule(
            name=name, elements=tuple(a.GetSymbol() for a in mol.GetAtoms()),
            coordinates_angstrom=tuple(
                (float(p.x), float(p.y), float(p.z))
                for p in (conf.GetAtomPosition(i) for i in range(mol.GetNumAtoms()))),
            charge=formal, multiplicity=radicals + 1,
            bonds=tuple((b.GetBeginAtomIdx(), b.GetEndAtomIdx(), float(b.GetBondTypeAsDouble()))
                        for b in mol.GetBonds()))
    except ValidationError as exc:
        raise InputError(exc.errors()[0]["msg"]) from exc


def _fragments_of(mol, what: str) -> tuple[PreparedFragment, ...]:
    """Each separate molecule of `mol`, prepared on its own; empty when there is only one."""
    from rdkit import Chem

    pieces = split_fragments(mol)
    if len(pieces) < 2:
        return ()
    out = []
    for piece in pieces:
        molecule = _from_rdkit(piece, None, None, [], what=what)
        out.append(PreparedFragment(molecule=molecule, formula=molecule.formula,
                                    smiles=Chem.MolToSmiles(Chem.RemoveHs(piece))))
    return tuple(out)


def _joined(parts: list[Molecule], name: str | None) -> Molecule:
    """The molecules side by side in one structure: each later one is shifted along x so that
    its atoms start 4 angstrom beyond the atoms before it."""
    elements: list[str] = []
    coordinates: list[tuple[float, float, float]] = []
    bonds: list[tuple[int, int, float]] = []
    right = None
    for part in parts:
        xs = [c[0] for c in part.coordinates_angstrom]
        shift = 0.0 if right is None else right + 4.0 - min(xs)
        bonds += [(a + len(elements), b + len(elements), order) for a, b, order in part.bonds]
        elements += part.elements
        coordinates += [(x + shift, y, z) for x, y, z in part.coordinates_angstrom]
        right = max(x + shift for x in xs)
    return Molecule(name=name, elements=tuple(elements), coordinates_angstrom=tuple(coordinates),
                    charge=sum(p.charge for p in parts),
                    multiplicity=sum(p.multiplicity - 1 for p in parts) + 1, bonds=tuple(bonds))


def prepare_molecule(fmt: str, text: str, *, name: str | None = None,
                     charge: int | None = None) -> Prepared:
    """Prepare a structure. Every refusal is an InputError with a plain reason: RDKit or the
    molecule model failing in any other way is reported as one, never as a failure of the
    service."""
    try:
        return _prepare(fmt, text, name=name, charge=charge)
    except InputError:
        raise
    except Exception as exc:
        reason = str(exc).strip().splitlines()[0][:200] if str(exc).strip() else ""
        raise InputError("RDKit could not prepare this structure "
                         f"({type(exc).__name__}{': ' + reason if reason else ''})") from exc


def _prepare(fmt: str, text: str, *, name: str | None, charge: int | None) -> Prepared:
    from rdkit import Chem

    warnings: list[str] = []
    fragments: tuple[PreparedFragment, ...] = ()
    if fmt == "smiles":
        smiles = text.strip()
        if len(smiles) > MAX_SMILES_CHARS:
            raise InputError(f"this SMILES string is longer than {MAX_SMILES_CHARS} characters, "
                             "the most the service prepares in one request")
        if not smiles or any(c.isspace() for c in smiles):
            raise InputError("a SMILES string is one line without spaces")
        mol = Chem.MolFromSmiles(smiles)
        if mol is None:
            raise InputError(f"RDKit could not parse the SMILES string {smiles!r}")
        molecule = _from_rdkit(mol, name, charge, warnings, what="SMILES string")
        fragments = _fragments_of(mol, "SMILES string")
    elif fmt == "xyz":
        lines = [line for line in text.splitlines() if line.strip()]
        listed = len(lines) - (2 if lines and lines[0].strip().isdigit() else 0)
        if listed > MAX_ATOMS:
            raise _too_many_atoms(listed)
        try:
            molecule = Molecule.from_xyz(text, charge=charge or 0, name=name)
        except ValueError as exc:
            raise InputError(str(exc)) from exc
        if len(molecule.elements) > MAX_ATOMS:
            raise _too_many_atoms(len(molecule.elements))
    elif fmt == "sdf":
        supplier = Chem.SDMolSupplier()
        supplier.SetData(text, removeHs=False)
        records = list(supplier)
        if not records or any(r is None for r in records):
            raise InputError("RDKit could not read the structure in this MOL or SDF file")
        if len(records) == 1:
            molecule = _from_rdkit(records[0], name, charge, warnings, what="structure")
            fragments = _fragments_of(records[0], "structure")
        else:
            if sum(r.GetNumAtoms() for r in records) > MAX_ATOMS:
                raise _too_many_atoms(sum(r.GetNumAtoms() for r in records))
            parts = [_from_rdkit(r, None, None, warnings, what="structure") for r in records]
            molecule = _joined(parts, name)
            if charge is not None and charge != molecule.charge:
                raise InputError(f"charge {charge} contradicts the structure's formal charge "
                                 f"{molecule.charge}")
            fragments = tuple(
                PreparedFragment(molecule=part, formula=part.formula,
                                 smiles=Chem.MolToSmiles(Chem.RemoveHs(record)))
                for part, record in sorted(
                    zip(parts, records, strict=True),
                    key=lambda pr: -sum(e != "H" for e in pr[0].elements)))
    elif fmt == "mol":
        mol = Chem.MolFromMolBlock(text.split("$$$$")[0], removeHs=False)
        if mol is None:
            raise InputError("RDKit could not read the structure in this MOL or SDF file")
        molecule = _from_rdkit(mol, name, charge, warnings, what="structure")
        fragments = _fragments_of(mol, "structure")
    elif fmt == "pdb":
        mol = Chem.MolFromPDBBlock(text, removeHs=False)
        if mol is None:
            raise InputError("RDKit could not read the structure in this PDB file")
        molecule = _from_rdkit(mol, name, charge, warnings, what="structure")
        fragments = _fragments_of(mol, "structure")
    else:
        raise InputError(f"unknown structure format {fmt!r}; expected one of {', '.join(FORMATS)}")
    return Prepared(molecule=molecule, formula=molecule.formula, warnings=warnings,
                    fragments=fragments)
