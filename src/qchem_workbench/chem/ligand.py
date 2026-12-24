"""Adding a ligand to a structure in the 3D editor: a molecule from SMILES, embedded with RDKit as
the SMILES route does (chem/smiles.py), placed near the selection where it has the fewest close
contacts, and the close-contact check the editor reports (plan Task 34; docs/decisions.md,
"Ligands in the 3D editor").

A close contact is two heavy atoms closer than 2.5 Å, or a pair with a hydrogen closer than
1.8 Å: workbench values, provisional until the chemist collaborator's review, set below typical
van der Waals contacts (about 3.2 Å for C...C and 2.4 Å for H...H) so that only real overlaps are
reported.
"""

import math
from dataclasses import dataclass

import numpy as np

from ..core.annotations import Residue
from ..core.errors import InputError
from ..editor.errors import EditError
from ..editor.structure import Bond, Structure, check_atom_limit
from .smiles import molecule_from_smiles

HEAVY_CONTACT = 2.5  # provisional; see the module's description
HYDROGEN_CONTACT = 1.8
LIGAND_RESIDUE = "LIG"
SHELLS = tuple(float(r) for r in range(0, 9))  # Å from the centre
ORIENTATIONS = 24
MAX_LIGAND_ATOMS = 300


@dataclass(frozen=True)
class Contact:
    a: int  # an atom of the checked set
    b: int  # an atom of the rest
    distance: float


def close_contacts(s: Structure, atoms) -> list[Contact]:
    """Close contacts between the given atoms and every other atom, closest first. Atoms bonded
    to each other are not counted."""
    chosen = sorted(set(atoms))
    if not chosen:
        return []
    others = [i for i in range(len(s.elements)) if i not in set(chosen)]
    if not others:
        return []
    xyz = np.asarray(s.coordinates, dtype=float)
    bonded = {(b.a, b.b) for b in s.bonds} | {(b.b, b.a) for b in s.bonds}
    out = []
    o = xyz[others]
    for i in chosen:
        d = np.linalg.norm(o - xyz[i], axis=1)
        for k in np.nonzero(d < HEAVY_CONTACT)[0]:
            j = others[int(k)]
            limit = HYDROGEN_CONTACT if "H" in (s.elements[i], s.elements[j]) else HEAVY_CONTACT
            if d[k] < limit and (i, j) not in bonded:
                out.append(Contact(i, j, float(d[k])))
    return sorted(out, key=lambda c: c.distance)


def _label(s: Structure, i: int) -> str:
    a = s.annotations
    if a.atom_names is not None and a.has_residues:
        return f"{a.atom_names[i]} of {a.residues[a.residue_index[i]].label()}"
    return f"atom {i + 1} ({s.elements[i]})"


def describe_contacts(s: Structure, contacts: list[Contact], limit: int = 5) -> str:
    if not contacts:
        return "no close contacts"
    lines = [f"{len(contacts)} close contact{'' if len(contacts) == 1 else 's'}:"]
    lines += [f"{_label(s, c.a)} is {c.distance:.2f} Å from {_label(s, c.b)}"
              for c in contacts[:limit]]
    if len(contacts) > limit:
        lines.append(f"and {len(contacts) - limit} more")
    return "\n".join(lines)


def _rotations(count: int) -> list[np.ndarray]:
    """Rotation matrices spread over orientations: the identity first, then turns about axes
    on a Fibonacci sphere by 90°, 180° and 270°."""
    out = [np.eye(3)]
    axes = max(1, (count - 1) // 3)
    for k in range(axes):
        z = 1 - 2 * (k + 0.5) / axes
        r = math.sqrt(1 - z * z)
        phi = k * math.pi * (3 - math.sqrt(5))
        axis = np.array([r * math.cos(phi), r * math.sin(phi), z])
        kx = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
        for angle in (math.pi / 2, math.pi, 3 * math.pi / 2):
            out.append(np.eye(3) + math.sin(angle) * kx + (1 - math.cos(angle)) * kx @ kx)
    return out[:count]


def _directions(count: int) -> list[np.ndarray]:
    out = []
    for k in range(count):
        z = 1 - 2 * (k + 0.5) / count
        r = math.sqrt(1 - z * z)
        phi = k * math.pi * (3 - math.sqrt(5))
        out.append(np.array([r * math.cos(phi), r * math.sin(phi), z]))
    return out


def _count_contacts(ligand: np.ndarray, lig_h: np.ndarray, host: np.ndarray,
                    host_h: np.ndarray) -> int:
    if len(host) == 0:
        return 0
    d = np.linalg.norm(ligand[:, None, :] - host[None, :, :], axis=2)
    either_h = lig_h[:, None] | host_h[None, :]
    return int(np.count_nonzero(np.where(either_h, d < HYDROGEN_CONTACT, d < HEAVY_CONTACT)))


@dataclass(frozen=True)
class Placement:
    structure: Structure
    atoms: tuple[int, ...]
    group: str
    contacts: list[Contact]


def add_ligand(s: Structure, smiles: str, near=()) -> Placement:
    """The structure with the molecule of `smiles` added near the atoms `near` (their centre),
    or beside the structure when `near` is empty, at the position and orientation with the
    fewest close contacts."""
    if s.lattice is not None:
        raise EditError("ligand works on molecules and proteins; this structure has a lattice")
    try:
        molecule = molecule_from_smiles(smiles.strip())
    except InputError as exc:
        raise EditError(str(exc)) from None
    n = len(molecule.elements)
    if n > MAX_LIGAND_ATOMS:
        raise EditError(f"a ligand has at most {MAX_LIGAND_ATOMS} atoms; this one has {n}")
    check_atom_limit(len(s.elements) + n)
    lig = np.asarray(molecule.coordinates_angstrom, dtype=float)
    lig -= lig.mean(axis=0)
    lig_h = np.array([e == "H" for e in molecule.elements])
    host = np.asarray(s.coordinates, dtype=float).reshape(-1, 3)
    host_h = np.array([e == "H" for e in s.elements], dtype=bool)
    if near:
        centre = host[list(near)].mean(axis=0)
        # Only atoms that could touch a placement within the shells matter.
        reach = SHELLS[-1] + float(np.linalg.norm(lig, axis=1).max()) + HEAVY_CONTACT
        keep = np.linalg.norm(host - centre, axis=1) < reach
        host, host_h = host[keep], host_h[keep]
    elif len(host):
        # Beside the structure: past its far side along x, clear of every atom.
        extent = float(np.linalg.norm(lig, axis=1).max())
        centre = np.array([host[:, 0].max() + extent + 4.0, host[:, 1].mean(), host[:, 2].mean()])
    else:
        centre = np.zeros(3)
    best = None
    rotations = _rotations(ORIENTATIONS)
    for radius in SHELLS:
        for direction in (_directions(26) if radius > 0 else [np.zeros(3)]):
            spot = centre + radius * direction
            for rotation in rotations:
                placed = lig @ rotation.T + spot
                count = _count_contacts(placed, lig_h, host, host_h)
                if best is None or count < best[0]:
                    best = (count, placed)
                if count == 0:
                    break
            if best[0] == 0:
                break
        if best[0] == 0:
            break
    placed = best[1]
    start = len(s.elements)
    bonds = s.bonds + tuple(Bond(start + a, start + b, order) for a, b, order in molecule.bonds)
    # The ligand's atoms form one new hetero residue, whatever their bonds to the protein.
    a = s.annotations
    if a.has_residues:
        number = max(r.number for r in a.residues) + 1
        chain = a.residues[a.residue_index[near[0]]].chain if near else a.residues[-1].chain
        residues = a.residues + (Residue(chain=chain, name=LIGAND_RESIDUE, number=number,
                                         hetero=True, formal_charge=molecule.charge),)
        counts: dict[str, int] = {}
        names = []
        for e in molecule.elements:
            counts[e] = counts.get(e, 0) + 1
            names.append(f"{e.upper()}{counts[e]}"[:4])
        annotations = type(a)(atom_names=(a.atom_names or ()) + tuple(names),
                              residue_index=a.residue_index + (len(residues) - 1,) * n,
                              residues=residues,
                              b_factors=None if a.b_factors is None else a.b_factors + (0.0,) * n,
                              groups=a.groups)
    else:
        annotations = a.appended(molecule.elements, [None] * n)
    group = "ligand"
    k = 2
    while annotations.group(group) is not None:
        group, k = f"ligand{k}", k + 1
    new_atoms = tuple(range(start, start + n))
    annotations = annotations.with_group(group, new_atoms)
    structure = s.derive(elements=s.elements + molecule.elements,
                         coordinates=s.coordinates + tuple(tuple(float(c) for c in row)
                                                           for row in placed),
                         bonds=bonds, charge=s.charge + molecule.charge, annotations=annotations)
    return Placement(structure, new_atoms, group, close_contacts(structure, new_atoms))


def smiles_from_molblock(molblock: str) -> str:
    """The SMILES of a sketch's MOL block, with the stereochemistry its wedges give."""
    from rdkit import Chem, RDLogger

    RDLogger.DisableLog("rdApp.*")
    try:
        mol = Chem.MolFromMolBlock(molblock, sanitize=True, removeHs=True)
    finally:
        RDLogger.EnableLog("rdApp.*")
    if mol is None or mol.GetNumAtoms() == 0:
        raise EditError("RDKit cannot read the sketch; draw the molecule again")
    return Chem.MolToSmiles(mol)
