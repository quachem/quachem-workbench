"""The protein system a QM/MM job computes (docs/superpowers/specs/2026-12-08-qmmm-design.md).

A ProteinSystem is written by the preparation job or by the import of a researcher's Amber
topology, shown and edited in the 3D editor, and carried in a QM/MM job's bundle. It holds every
atom with its residue and chain, the bonds with their orders, the ligands with what the force
field cannot supply for them, the force field, the protonation state of each titratable residue
and where the system came from.
"""

import hashlib
import json
import math
from collections.abc import Iterator
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .elements import ATOMIC_NUMBER
from .molecule import BOND_ORDERS, HASH_DECIMALS, MAX_RECORD_ATOMS

Coordinate = tuple[float, float, float]
ForceFieldName = Literal["amber-ff14sb-tip3p", "amber-ff19sb-tip3p", "amber-prmtop"]
FORCE_FIELDS: tuple[str, ...] = ("amber-ff14sb-tip3p", "amber-ff19sb-tip3p", "amber-prmtop")
SHA256_PATTERN = r"^[0-9a-f]{64}$"

# Formal charges of the atoms of the Amber residue templates that carry one. Each charged group
# takes its charge on one atom, so a quantum region holds the group's charge only when it holds
# that atom; the charge check (core/qmmm.py) also refuses a region that splits a charged group
# between the regions, through the cut-bond rules. Termini are recognised by their atoms: an
# N-terminal amine has H2 and H3 on N (OpenMM names its
# hydrogens H, H2 and H3; PDB files use H1, H2 and H3), and a C-terminal carboxylate has OXT.
_RESIDUE_CHARGES: dict[str, dict[str, int]] = {
    "ASP": {"OD2": -1}, "GLU": {"OE2": -1}, "LYS": {"NZ": 1}, "ARG": {"NH2": 1},
    "HIP": {"NE2": 1}, "CYM": {"SG": -1},
}
# Ions of OpenMM's Amber water files (amber14/tip3p.xml), with their charges.
ION_CHARGES: dict[str, int] = {
    "LI": 1, "NA": 1, "K": 1, "RB": 1, "CS": 1, "MG": 2, "CA": 2, "ZN": 2, "CL": -1,
    "BR": -1, "F": -1, "IOD": -1, "CU": 2, "FE2": 2, "MN": 2, "CO": 2, "NI": 2, "CD": 2,
    "SR": 2, "BA": 2, "HG": 2, "PB": 2, "SN": 2, "FE": 3, "AL": 3, "CR": 3,
}
WATER_RESIDUES = frozenset({"HOH", "WAT", "TIP3"})


def template_formal_charge(residue: str, atom: str, residue_atoms: frozenset[str]) -> int:
    """The formal charge of `atom` in a residue of the standard templates, or 0."""
    if residue in ION_CHARGES and len(residue_atoms) == 1:
        return ION_CHARGES[residue]
    charge = _RESIDUE_CHARGES.get(residue, {}).get(atom, 0)
    if atom == "N" and {"H2", "H3"} <= residue_atoms and residue not in ("ACE", "NME"):
        charge += 1
    if atom == "OXT":
        charge -= 1
    return charge


class ProteinAtom(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    element: str
    name: str = Field(min_length=1, max_length=8)  # PDB atom name
    residue: str = Field(min_length=1, max_length=8)  # the force field's template name
    residue_number: int
    insertion_code: str = Field(default="", max_length=1)
    chain: str = Field(default="A", max_length=4)
    xyz: Coordinate  # ångström


class LigandVdw(BaseModel):
    """The Sage 2.3.0 van der Waals parameters of one ligand atom (core/sage_vdw.py)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    parameter_id: str
    epsilon_kj_per_mol: float = Field(ge=0)
    rmin_half_angstrom: float = Field(gt=0)

    @property
    def sigma_nm(self) -> float:
        """σ in nm, as OpenMM's NonbondedForce takes it: σ = 2 rmin_half / 2^(1/6)."""
        return 2 * self.rmin_half_angstrom / 2 ** (1 / 6) / 10


class Ligand(BaseModel):
    """A ligand or cofactor that the protein force field has no template for. Its atoms lie
    wholly in the quantum region unless the system comes from a researcher's topology. The
    bond orders and formal charges are what the editor resolves for it, and `vdw` holds its
    atoms' van der Waals parameters, one entry per atom in system order, assigned when the job
    is submitted."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    residue_number: int
    chain: str = "A"
    name: str = Field(min_length=1, max_length=8)
    formal_charges: tuple[int, ...]  # one per atom of the ligand, in system order
    bond_orders: tuple[tuple[int, int, float], ...]  # system atom indices
    vdw: tuple[LigandVdw, ...] = ()


class Protonation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    chain: str
    residue_number: int
    state: str  # the template name chosen, for example "HIE" or "ASH"
    pka: float | None = None
    source: Literal["propka", "researcher", "topology"]


class ForceFieldChoice(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: ForceFieldName
    prmtop_sha256: str | None = Field(default=None, pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def _prmtop_has_hash(self) -> "ForceFieldChoice":
        if (self.name == "amber-prmtop") != (self.prmtop_sha256 is not None):
            raise ValueError("an amber-prmtop force field needs the topology file's SHA-256, "
                             "and the other force fields take none")
        return self


class ImportedFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    sha256: str = Field(pattern=SHA256_PATTERN)


class SystemOrigin(BaseModel):
    """Where the system came from: the preparation job that wrote it, or the imported files."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    preparation_job: str | None = None
    imported: tuple[ImportedFile, ...] = ()

    @model_validator(mode="after")
    def _one_origin(self) -> "SystemOrigin":
        if (self.preparation_job is None) == (not self.imported):
            raise ValueError("a system comes either from a preparation job or from imported "
                             "files")
        return self


class ProteinSystem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    atoms: tuple[ProteinAtom, ...] = Field(min_length=1, max_length=MAX_RECORD_ATOMS)
    bonds: tuple[tuple[int, int, float], ...] = Field(max_length=4 * MAX_RECORD_ATOMS)
    ligands: tuple[Ligand, ...] = ()
    force_field: ForceFieldChoice
    protonation: tuple[Protonation, ...] = ()
    ph: float | None = Field(default=None, ge=0, le=14)
    origin: SystemOrigin
    warnings: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _consistent(self) -> "ProteinSystem":
        n = len(self.atoms)
        for i, atom in enumerate(self.atoms):
            if atom.element not in ATOMIC_NUMBER:
                raise ValueError(f"atoms[{i}] has the element {atom.element!r}, which is not an "
                                 "element symbol")
            if not all(math.isfinite(c) for c in atom.xyz):
                raise ValueError(f"atoms[{i}] has a coordinate that is not a finite number")
        seen: set[tuple[int, int]] = set()
        for k, (a, b, order) in enumerate(self.bonds):
            for atom in (a, b):
                if not 0 <= atom < n:
                    raise ValueError(f"bonds[{k}] joins atom {atom}, which is not in the system "
                                     f"of {n} atoms")
            if a == b:
                raise ValueError(f"bonds[{k}] joins atom {a} to itself")
            if order not in BOND_ORDERS:
                raise ValueError(f"bonds[{k}] has the order {order:g}, which is not 1, 1.5, 2 "
                                 "or 3")
            pair = (min(a, b), max(a, b))
            if pair in seen:
                raise ValueError(f"bonds[{k}] joins atoms {a} and {b} a second time")
            seen.add(pair)
        for ligand in self.ligands:
            members = self.ligand_atoms(ligand)
            label = f"the ligand {ligand.name} {ligand.chain}{ligand.residue_number}"
            if not members:
                raise ValueError(f"{label} has no atoms in the system")
            if len(ligand.formal_charges) != len(members):
                raise ValueError(f"{label} has {len(members)} atoms but "
                                 f"{len(ligand.formal_charges)} formal charges")
            if len(members) > 1 and not ligand.bond_orders:
                raise ValueError(f"{label} has no bond orders; the editor resolves them from "
                                 "the chemical component dictionary or a confirmed SMILES")
            inside = set(members)
            for a, b, order in ligand.bond_orders:
                if a not in inside or b not in inside or order not in BOND_ORDERS:
                    raise ValueError(f"{label} has the bond order entry ({a}, {b}, {order:g}), "
                                     "which does not join two of its atoms with a valid order")
            if ligand.vdw and len(ligand.vdw) != len(members):
                raise ValueError(f"{label} has {len(members)} atoms but van der Waals "
                                 f"parameters for {len(ligand.vdw)}")
        return self

    def ligand_atoms(self, ligand: Ligand) -> list[int]:
        return [i for i, a in enumerate(self.atoms)
                if a.residue_number == ligand.residue_number and a.chain == ligand.chain
                and a.residue == ligand.name]

    def residues(self) -> Iterator[list[int]]:
        """The atom indices of each residue, in system order."""
        current: list[int] = []
        key = None
        for i, atom in enumerate(self.atoms):
            k = (atom.chain, atom.residue_number, atom.insertion_code, atom.residue)
            if k != key and current:
                yield current
                current = []
            key = k
            current.append(i)
        if current:
            yield current

    def formal_charges(self) -> list[int]:
        """Each atom's formal charge: a ligand's own, or the template's (template_formal_charge)."""
        charges = [0] * len(self.atoms)
        ligand_atoms: set[int] = set()
        for ligand in self.ligands:
            for index, charge in zip(self.ligand_atoms(ligand), ligand.formal_charges,
                                     strict=True):
                charges[index] = charge
                ligand_atoms.add(index)
        for residue in self.residues():
            names = frozenset(self.atoms[i].name for i in residue)
            for i in residue:
                if i not in ligand_atoms:
                    atom = self.atoms[i]
                    charges[i] = template_formal_charge(atom.residue, atom.name, names)
        return charges

    def neighbours(self) -> list[list[tuple[int, float]]]:
        """For each atom, its bonded atoms with the bond orders."""
        table: list[list[tuple[int, float]]] = [[] for _ in self.atoms]
        for a, b, order in self.bonds:
            table[a].append((b, order))
            table[b].append((a, order))
        return table

    def content_hash(self) -> str:
        """SHA-256 of the key-sorted compact JSON of the record, with every coordinate rounded to
        9 decimals (as core/molecule.py, content_hash_of), so the order of keys in a file never
        changes it and any change of an atom, bond or coordinate does. The ligands' van der
        Waals parameters are left out: the service derives them from the ligand's own bonds and
        charges when the job is submitted (core/qmmm_job.py), after the setup named the hash."""
        data = self.model_dump(mode="json")
        for ligand in data["ligands"]:
            ligand.pop("vdw", None)
        for atom in data["atoms"]:
            atom["xyz"] = [round(c, HASH_DECIMALS) + 0.0 for c in atom["xyz"]]
        text = json.dumps(data, separators=(",", ":"), sort_keys=True)
        return "sha256:" + hashlib.sha256(text.encode()).hexdigest()
