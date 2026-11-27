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
from ..core.molecule import Molecule, hill_formula
from ..core.spacing import MIN_ATOM_DISTANCE_ANGSTROM, check_atom_spacing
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
    "minimum_atom_distance_angstrom": Default(
        MIN_ATOM_DISTANCE_ANGSTROM, _WORKBENCH_CHOICE + "Any two atoms "
        "closer "
        "than this are overlapping, and the structure is refused (core/spacing.py). No literature "
        "source: H-H in H2 is 0.74 angstrom, so 0.5 angstrom leaves a wide margin."),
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
    structure, so a complex can still be kept together, but only when `together_geometry` is true:
    the molecules then share a real 3D frame (a MOL or SDF record with 3D coordinates, a PDB
    file). A SMILES string, a flat sketch and an SDF file of several records have no such frame,
    so `molecule` is then the first fragment alone and the molecules can only be run apart."""
    molecule: Molecule
    formula: str
    warnings: list[str] = field(default_factory=list)
    fragments: tuple[PreparedFragment, ...] = ()
    together_geometry: bool = False
    # When the fragments share no 3D frame, `molecule` is the first fragment alone and `formula`
    # is the whole structure's; the API and the CLI document then leave molecule and xyz empty.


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


def _pieces(mol, name: str | None, charge: int | None, warnings: list[str], *,
            what: str) -> tuple[Molecule, tuple[PreparedFragment, ...], bool]:
    """Prepare an RDKit structure that may hold several separate molecules. Returns the whole
    molecule, the fragments (empty for one molecule) and whether the fragments share a real 3D
    frame. RDKit embeds the separate molecules of a flat structure without keeping them apart,
    so for those the returned molecule is the first fragment alone and the molecules cannot be
    kept together as a complex."""
    from rdkit import Chem

    pieces = split_fragments(mol)
    if len(pieces) < 2:
        return _from_rdkit(mol, name, charge, warnings, what=what), (), False
    flat = _is_flat(mol)
    own: list[str] = []
    fragments = tuple(
        PreparedFragment(molecule=m, formula=m.formula, smiles=Chem.MolToSmiles(Chem.RemoveHs(p)))
        for p, m in ((p, _from_rdkit(p, None, None, own, what=what)) for p in pieces))
    if not flat:
        return _from_rdkit(mol, name, charge, warnings, what=what), fragments, True
    warnings.extend(dict.fromkeys(own))
    total = sum(f.molecule.charge for f in fragments)
    if charge is not None and charge != total:
        raise InputError(f"charge {charge} contradicts the {what}'s formal charge {total}")
    return fragments[0].molecule.model_copy(update={"name": name}), fragments, False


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
    together = False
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
        molecule, fragments, together = _pieces(mol, name, charge, warnings, what="SMILES string")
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
        if not records:
            raise InputError("RDKit could not read the structure in this MOL or SDF file")
        for number, record in enumerate(records, start=1):
            if record is None:
                raise InputError(f"RDKit could not read record {number} of this SDF file")
        if len(records) == 1:
            molecule, fragments, together = _pieces(records[0], name, charge, warnings,
                                                    what="structure")
        else:
            if sum(r.GetNumAtoms() for r in records) > MAX_ATOMS:
                raise _too_many_atoms(sum(r.GetNumAtoms() for r in records))
            # The records are separate structures with no shared frame, so there is no whole
            # structure to build: `molecule` is the first fragment alone.
            if charge is not None:
                raise InputError("a charge belongs to one molecule, so it cannot be given for "
                                 "an SDF file of several records; each record keeps its own "
                                 "formal charge")
            parts = [_from_rdkit(r, None, None, warnings, what="structure") for r in records]
            fragments = tuple(
                PreparedFragment(molecule=part, formula=part.formula,
                                 smiles=Chem.MolToSmiles(Chem.RemoveHs(record)))
                for part, record in sorted(
                    zip(parts, records, strict=True),
                    key=lambda pr: -sum(e != "H" for e in pr[0].elements)))
            molecule = fragments[0].molecule.model_copy(update={"name": name})
    elif fmt == "mol":
        mol = Chem.MolFromMolBlock(text.split("$$$$")[0], removeHs=False)
        if mol is None:
            raise InputError("RDKit could not read the structure in this MOL or SDF file")
        molecule, fragments, together = _pieces(mol, name, charge, warnings, what="structure")
    elif fmt == "pdb":
        mol = Chem.MolFromPDBBlock(text, removeHs=False)
        if mol is None:
            raise InputError("RDKit could not read the structure in this PDB file")
        molecule, fragments, together = _pieces(mol, name, charge, warnings, what="structure")
    else:
        raise InputError(f"unknown structure format {fmt!r}; expected one of {', '.join(FORMATS)}")
    for checked in (molecule, *(f.molecule for f in fragments)):
        check_atom_spacing(checked)
    # Without a shared 3D frame `molecule` is the first fragment only, but the formula is the
    # whole structure's.
    formula = (hill_formula(e for f in fragments for e in f.molecule.elements)
               if fragments and not together else molecule.formula)
    return Prepared(molecule=molecule, formula=formula, warnings=warnings,
                    fragments=fragments, together_geometry=together)
