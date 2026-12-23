"""Compare an IRC end with the reactants or products of a reaction set.

Bonds come from the workbench's distance rule (editor/structure.py, perceive_bonds). Each
structure is split into fragments (connected components), and each fragment gets a key: RDKit's
canonical SMILES of its element-labelled graph with every bond single and no implicit hydrogens,
built without sanitising so that the unusual valences of a structure near a saddle point are
kept. Two structures have the same bonding when their fragment keys are equal as multisets
(provisional; docs/decisions.md, "Transition-state searches", and chemist question 12). Each
matched fragment also gets an all-atom, symmetry-aware RMSD from RDKit's GetBestRMS.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict

from ..core.molecule import Molecule, hill_formula
from ..editor.structure import perceive_bonds

# Provisional: an RMSD above this between two fragments with the same bonding gets a note.
CONFORMATION_NOTE_RMSD_ANGSTROM = 0.5


@dataclass(frozen=True)
class Fragment:
    atoms: tuple[int, ...]  # 0-based atom indices, ascending
    key: str
    formula: str


def bond_set(elements, coordinates) -> frozenset[tuple[int, int]]:
    """The perceived bonds as 0-based (i, j) pairs with i < j."""
    return frozenset((b.a, b.b) for b in perceive_bonds(tuple(elements), tuple(coordinates)))


def _graph(elements: Sequence[str], bonds, coordinates=None):
    """An unsanitised RDKit molecule of these atoms with single bonds, and a conformer when
    coordinates are given."""
    from rdkit import Chem
    from rdkit.Geometry import Point3D

    mol = Chem.RWMol()
    for symbol in elements:
        atom = Chem.Atom(symbol)
        atom.SetNoImplicit(True)
        atom.SetNumExplicitHs(0)
        mol.AddAtom(atom)
    for a, b in sorted(bonds):
        mol.AddBond(int(a), int(b), Chem.BondType.SINGLE)
    if coordinates is not None:
        conf = Chem.Conformer(len(elements))
        for i, (x, y, z) in enumerate(coordinates):
            conf.SetAtomPosition(i, Point3D(float(x), float(y), float(z)))
        mol.AddConformer(conf, assignId=True)
    mol.UpdatePropertyCache(strict=False)
    return mol


def _sub(elements, coordinates, bonds, atoms: Sequence[int], with_coordinates: bool):
    index = {a: i for i, a in enumerate(atoms)}
    sub_bonds = [(index[a], index[b]) for a, b in bonds if a in index and b in index]
    coords = [coordinates[a] for a in atoms] if with_coordinates else None
    return _graph([elements[a] for a in atoms], sub_bonds, coords)


def components(elements, coordinates_angstrom) -> tuple[tuple[int, ...], ...]:
    """The connected components of the perceived bonds as 0-based atom tuples, ordered by their
    first atom. Pure Python, so the runner uses it in the engine image, which has no RDKit."""
    elements, coordinates = tuple(elements), tuple(coordinates_angstrom)
    parent = list(range(len(elements)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b in bond_set(elements, coordinates):
        parent[root(a)] = root(b)
    groups: dict[int, list[int]] = {}
    for i in range(len(elements)):
        groups.setdefault(root(i), []).append(i)
    return tuple(sorted(tuple(g) for g in groups.values()))


def fragment_formulas(elements, coordinates_angstrom) -> tuple[str, ...]:
    """The Hill formula of each fragment, in the order of components()."""
    return tuple(hill_formula(elements[a] for a in atoms)
                 for atoms in components(elements, coordinates_angstrom))


def fragments(elements, coordinates_angstrom) -> tuple[Fragment, ...]:
    """The connected components of the perceived bonds, ordered by their first atom, each with
    its RDKit key."""
    from rdkit import Chem

    elements, coordinates = tuple(elements), tuple(coordinates_angstrom)
    bonds = bond_set(elements, coordinates)
    out = []
    for atoms in components(elements, coordinates):
        sub = _sub(elements, coordinates, bonds, atoms, with_coordinates=False)
        out.append(Fragment(atoms, Chem.MolToSmiles(sub, canonical=True),
                            hill_formula(elements[a] for a in atoms)))
    return tuple(out)


def best_rmsd(
    mol_a: Molecule, atoms_a: Sequence[int], mol_b: Molecule, atoms_b: Sequence[int]
) -> float:
    """The all-atom, symmetry-aware RMSD in ångström between two fragments with the same graph."""
    from rdkit.Chem import rdMolAlign

    probe = _sub(
        mol_a.elements,
        mol_a.coordinates_angstrom,
        bond_set(mol_a.elements, mol_a.coordinates_angstrom),
        atoms_a,
        True,
    )
    ref = _sub(
        mol_b.elements,
        mol_b.coordinates_angstrom,
        bond_set(mol_b.elements, mol_b.coordinates_angstrom),
        atoms_b,
        True,
    )
    return float(rdMolAlign.GetBestRMS(probe, ref))


class EndComparison(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    same_bonding: bool
    compared_with: Literal["reactant", "product"]
    job_ids: tuple[str, ...]
    rmsd_angstrom: tuple[float, ...]  # one per matched fragment, in the end's fragment order
    unmatched_end: tuple[str, ...]  # formulas of the end's fragments without a match
    unmatched_reference: tuple[str, ...]  # formulas of reference fragments without a match
    note: str | None = None


def compare_end(
    end: Molecule,
    references: Sequence[tuple[str, Molecule, int]],
    compared_with: Literal["reactant", "product"],
) -> EndComparison:
    """Compare an IRC end with references given as (job id, molecule, count)."""
    pool: list[tuple[Molecule, Fragment]] = []
    for _job, molecule, count in references:
        frags = fragments(molecule.elements, molecule.coordinates_angstrom)
        for _ in range(count):
            pool.extend((molecule, f) for f in frags)
    rmsds: list[float] = []
    unmatched_end: list[str] = []
    note = None
    for frag in fragments(end.elements, end.coordinates_angstrom):
        match = next((i for i, (_m, f) in enumerate(pool) if f.key == frag.key), None)
        if match is None:
            unmatched_end.append(frag.formula)
            continue
        ref_mol, ref_frag = pool.pop(match)
        r = best_rmsd(end, frag.atoms, ref_mol, ref_frag.atoms)
        rmsds.append(r)
        if note is None and r > CONFORMATION_NOTE_RMSD_ANGSTROM:
            note = (
                f"The bonding matches, but fragment {frag.formula} differs by an RMSD of "
                f"{r:.2f} Å, so this end may be another conformation."
            )
    unmatched_reference = tuple(f.formula for _m, f in pool)
    same = not unmatched_end and not unmatched_reference
    return EndComparison(
        same_bonding=same,
        compared_with=compared_with,
        job_ids=tuple(job for job, _m, _c in references),
        rmsd_angstrom=tuple(rmsds),
        unmatched_end=tuple(unmatched_end),
        unmatched_reference=unmatched_reference,
        note=note if same else None,
    )
