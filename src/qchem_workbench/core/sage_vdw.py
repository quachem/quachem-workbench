"""Van der Waals parameters of ligand atoms from the OpenFF Sage 2.3.0 force field, assigned with
RDKit (docs/superpowers/specs/2026-12-08-qmmm-design.md, decision 5).

A ligand in the quantum region carries no classical charges, but its contact with the protein
needs Lennard-Jones parameters. The workbench reads only the <vdW> section of Sage 2.3.0
(core/data/sage-2.3.0-vdw.offxml, copied unchanged from openff-forcefields 2026.11.0 under
CC BY 4.0) and assigns it as the SMIRNOFF specification says: the molecule takes the MDL
aromaticity model, each SMIRKS pattern is matched in file order, and the last pattern that
matches an atom assigns its parameters. tests/unit/test_sage_vdw.py compares the result atom by
atom with the OpenFF toolkit's own assignment (docs/evidence/2026-12-08-sage-vdw-fixtures).

RDKit is a dependency of the application and not of the engine image, so the service assigns the
parameters when a job is submitted, and the job's ProteinSystem carries them (Ligand.vdw).
"""

import re
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from .protein import LigandVdw
from .units import KCAL_TO_KJ

SAGE_VDW_FILE = Path(__file__).parent / "data" / "sage-2.3.0-vdw.offxml"
_QUANTITY = re.compile(r"^\s*([-+0-9.eE]+)\s*\*")


@dataclass(frozen=True)
class VdwType:
    smirks: str
    parameter_id: str
    epsilon_kj_per_mol: float
    rmin_half_angstrom: float


def _number(text: str) -> float:
    match = _QUANTITY.match(text)
    if match is None:
        raise ValueError(f"cannot read the quantity {text!r}")
    return float(match.group(1))


@cache
def vdw_types(path: Path = SAGE_VDW_FILE) -> tuple[VdwType, ...]:
    """The <Atom> entries of the <vdW> section, in file order. Epsilon is converted from
    kcal/mol to kJ/mol, and an entry given as sigma takes rmin_half = sigma 2^(1/6) / 2."""
    root = ET.parse(path).getroot()
    section = root.find("vdW")
    if section is None:
        raise ValueError(f"{path} has no <vdW> section")
    types = []
    for atom in section.findall("Atom"):
        epsilon = atom.get("epsilon", "")
        if "kilocalorie" not in epsilon:
            raise ValueError(f"the vdW entry {atom.get('id')} gives epsilon in other units")
        if atom.get("rmin_half") is not None:
            rmin_half = _number(atom.get("rmin_half"))
        else:
            rmin_half = _number(atom.get("sigma")) * 2 ** (1 / 6) / 2
        types.append(VdwType(smirks=atom.get("smirks"), parameter_id=atom.get("id"),
                             epsilon_kj_per_mol=_number(epsilon) * KCAL_TO_KJ,
                             rmin_half_angstrom=rmin_half))
    return tuple(types)


def _rdkit_molecule(elements: Sequence[str], formal_charges: Sequence[int],
                    bonds: Sequence[tuple[int, int, float]]):
    from rdkit import Chem

    kinds = {1.0: Chem.BondType.SINGLE, 1.5: Chem.BondType.AROMATIC,
             2.0: Chem.BondType.DOUBLE, 3.0: Chem.BondType.TRIPLE}
    mol = Chem.RWMol()
    for symbol, charge in zip(elements, formal_charges, strict=True):
        atom = Chem.Atom(symbol)
        atom.SetFormalCharge(int(charge))
        atom.SetNoImplicit(True)
        mol.AddAtom(atom)
    for a, b, order in bonds:
        mol.AddBond(int(a), int(b), kinds[float(order)])
        if float(order) == 1.5:
            mol.GetAtomWithIdx(int(a)).SetIsAromatic(True)
            mol.GetAtomWithIdx(int(b)).SetIsAromatic(True)
    mol = mol.GetMol()
    Chem.SanitizeMol(mol, Chem.SANITIZE_ALL ^ Chem.SANITIZE_ADJUSTHS
                     ^ Chem.SANITIZE_SETAROMATICITY)
    Chem.SetAromaticity(mol, Chem.AromaticityModel.AROMATICITY_MDL)
    return mol


def assign_vdw(elements: Sequence[str], formal_charges: Sequence[int],
               bonds: Sequence[tuple[int, int, float]],
               types: Sequence[VdwType] | None = None) -> tuple[LigandVdw, ...]:
    """The Sage van der Waals parameters of each atom of a molecule with explicit hydrogens,
    given by its elements, formal charges and bonds (atom indices from 0, orders 1, 1.5, 2
    or 3). Raises ValueError when a pattern matches no parameter for some atom."""
    from rdkit import Chem

    mol = _rdkit_molecule(elements, formal_charges, bonds)
    chosen: list[VdwType | None] = [None] * mol.GetNumAtoms()
    for vdw in types if types is not None else vdw_types():
        query = Chem.MolFromSmarts(vdw.smirks)
        tagged = [a.GetIdx() for a in query.GetAtoms() if a.GetAtomMapNum() == 1]
        for match in mol.GetSubstructMatches(query, uniquify=False, useChirality=True,
                                             maxMatches=100_000):
            chosen[match[tagged[0]]] = vdw
    missing = [i for i, c in enumerate(chosen) if c is None]
    if missing:
        raise ValueError(f"no Sage van der Waals parameter matches the atoms {missing}")
    return tuple(LigandVdw(parameter_id=c.parameter_id, epsilon_kj_per_mol=c.epsilon_kj_per_mol,
                           rmin_half_angstrom=c.rmin_half_angstrom) for c in chosen)
