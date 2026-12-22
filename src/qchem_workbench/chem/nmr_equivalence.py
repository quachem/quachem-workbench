"""Groups of chemically equivalent atoms for NMR shifts, computed with RDKit on the host.

The rules (docs/decisions.md, "NMR shifts, groups and conformers"; provisional):

1. The RDKit molecule uses the structure's bonds. A structure without bonds gets them from its
   coordinates (rdDetermineBonds); when bond orders cannot be assigned, the connectivity alone is
   used and rule 3 is skipped with a warning.
2. Topological classes come from RDKit's canonical ranking without tie-breaking, on a copy whose
   bonds are all single and whose atoms carry no charge, so resonance forms such as the two
   oxygens of a carboxylate fall into one class.
3. Diastereotopic atoms are split: each atom of a class is labelled with the canonical isomeric
   SMILES of the molecule with that atom isotope-substituted, together with the SMILES of the
   substituted mirror image, with stereochemistry assigned from the 3D coordinates. Homotopic and
   enantiotopic atoms get equal labels and stay together; diastereotopic atoms do not.
4. The three hydrogens of a methyl group always form one group.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from ..core.molecule import Molecule

GROUPING_SOURCE = (
    "Workbench choice, provisional until the chemist collaborator's review (design 2026-11-28 "
    "section 3.3 and chemist question 7): topological symmetry from RDKit's canonical ranking "
    "without tie-breaking, methyl hydrogens always averaged, and diastereotopic atoms kept "
    "separate by an isotope-substitution test with 3D stereochemistry."
)

NO_BOND_ORDERS_WARNING = (
    "The workbench could not assign bond orders to this structure, so atoms that differ only by "
    "stereochemistry are averaged together."
)

Reason = Literal["single", "symmetry", "methyl", "symmetry and methyl", "researcher"]

_BOND_TYPE = {1.0: "SINGLE", 1.5: "AROMATIC", 2.0: "DOUBLE", 3.0: "TRIPLE"}


@dataclass(frozen=True)
class EquivalenceGroup:
    key: str
    element: str
    atoms: tuple[int, ...]
    reason: Reason


@dataclass(frozen=True)
class EquivalenceResult:
    groups: tuple[EquivalenceGroup, ...]
    rdkit_version: str
    warnings: tuple[str, ...] = ()


def _group(element: str, atoms: Sequence[int], reason: Reason) -> EquivalenceGroup:
    atoms = tuple(sorted(atoms))
    return EquivalenceGroup(f"{element}{atoms[0] + 1}", element, atoms, reason)


def _rdkit_molecule(molecule: Molecule):
    """(RDKit molecule with a conformer, whether its bond orders are known)."""
    from rdkit import Chem
    from rdkit.Chem import rdDetermineBonds
    from rdkit.Geometry import Point3D

    mol = Chem.RWMol()
    for symbol in molecule.elements:
        atom = Chem.Atom(symbol)
        atom.SetNoImplicit(True)
        mol.AddAtom(atom)
    conformer = Chem.Conformer(len(molecule.elements))
    for i, (x, y, z) in enumerate(molecule.coordinates_angstrom):
        conformer.SetAtomPosition(i, Point3D(x, y, z))
    mol.AddConformer(conformer, assignId=True)
    orders_known = True
    if molecule.bonds is not None:
        for a, b, order in molecule.bonds:
            mol.AddBond(a, b, getattr(Chem.BondType, _BOND_TYPE.get(order, "SINGLE")))
            if order == 1.5:
                mol.GetBondBetweenAtoms(a, b).SetIsAromatic(True)
                mol.GetAtomWithIdx(a).SetIsAromatic(True)
                mol.GetAtomWithIdx(b).SetIsAromatic(True)
    else:
        try:
            rdDetermineBonds.DetermineBonds(mol, charge=molecule.charge)
        except Exception:  # RDKit raises ValueError or RuntimeError for bond orders it cannot fit
            mol = Chem.RWMol(mol)
            for bond in list(mol.GetBonds()):
                mol.RemoveBond(bond.GetBeginAtomIdx(), bond.GetEndAtomIdx())
            rdDetermineBonds.DetermineConnectivity(mol)
            orders_known = False
    mol.UpdatePropertyCache(strict=False)
    Chem.FastFindRings(mol)
    return mol.GetMol(), orders_known


def _topological_ranks(mol) -> list[int]:
    from rdkit import Chem

    plain = Chem.RWMol(mol)
    for bond in plain.GetBonds():
        bond.SetBondType(Chem.BondType.SINGLE)
        bond.SetIsAromatic(False)
    for atom in plain.GetAtoms():
        atom.SetIsAromatic(False)
        atom.SetFormalCharge(0)
        atom.SetIsotope(0)
    plain.UpdatePropertyCache(strict=False)
    return list(Chem.CanonicalRankAtoms(plain, breakTies=False, includeChirality=False))


def _flatten_terminal_resonance(mol, ranks: list[int]):
    """A copy with single bonds from each atom to its terminal neighbours when two or more of them
    share a topological class."""
    from rdkit import Chem

    flat = Chem.RWMol(mol)
    for atom in flat.GetAtoms():
        terminal: dict[int, list[int]] = {}
        for n in atom.GetNeighbors():
            if n.GetDegree() == 1 and n.GetAtomicNum() != 1:
                terminal.setdefault(ranks[n.GetIdx()], []).append(n.GetIdx())
        for same in terminal.values():
            if len(same) > 1:
                for n in same:
                    bond = flat.GetBondBetweenAtoms(atom.GetIdx(), n)
                    bond.SetBondType(Chem.BondType.SINGLE)
                    bond.SetIsAromatic(False)
    flat.UpdatePropertyCache(strict=False)
    return flat.GetMol()


def _substituted_smiles(mol, atom_index: int, mirror: bool) -> str:
    from rdkit import Chem
    from rdkit.Geometry import Point3D

    copy = Chem.RWMol(mol)
    atom = copy.GetAtomWithIdx(atom_index)
    if atom.GetAtomicNum() == 1:
        isotope = 2
    elif atom.GetAtomicNum() == 6:
        isotope = 13
    else:
        isotope = round(Chem.GetPeriodicTable().GetMostCommonIsotope(atom.GetAtomicNum())) + 1
    atom.SetIsotope(isotope)
    if mirror:
        conf = copy.GetConformer()
        for i in range(copy.GetNumAtoms()):
            p = conf.GetAtomPosition(i)
            conf.SetAtomPosition(i, Point3D(p.x, p.y, -p.z))
    for a in copy.GetAtoms():
        a.SetChiralTag(Chem.ChiralType.CHI_UNSPECIFIED)
    copy.UpdatePropertyCache(strict=False)
    Chem.AssignStereochemistryFrom3D(copy)
    return Chem.MolToSmiles(copy, isomericSmiles=True, canonical=True)


def equivalence_groups(
    molecule: Molecule, *, split_diastereotopic: bool = True
) -> EquivalenceResult:
    """Every atom in exactly one group, by the rules of the module's description."""
    import rdkit

    mol, orders_known = _rdkit_molecule(molecule)
    elements = molecule.elements
    warnings = () if orders_known else (NO_BOND_ORDERS_WARNING,)
    ranks = _topological_ranks(mol)
    flat = _flatten_terminal_resonance(mol, ranks)

    # Methyl rotors: a carbon with exactly three hydrogens and one heavy neighbour.
    methyl_of: dict[int, int] = {}
    for atom in mol.GetAtoms():
        if atom.GetSymbol() != "C":
            continue
        hs = [n.GetIdx() for n in atom.GetNeighbors() if n.GetAtomicNum() == 1]
        heavy = [n for n in atom.GetNeighbors() if n.GetAtomicNum() != 1]
        if len(hs) == 3 and len(heavy) == 1:
            for h in hs:
                methyl_of[h] = atom.GetIdx()

    classes: dict[int, list[int]] = {}
    for i, r in enumerate(ranks):
        classes.setdefault(r, []).append(i)

    groups: list[EquivalenceGroup] = []
    for members in classes.values():
        if len(members) == 1:
            subsets = [members]
        elif split_diastereotopic and orders_known:
            # Hydrogens of one methyl share the label of the methyl's first hydrogen, which keeps
            # each methyl whole (rule 4).
            first_h = {}
            for h, c in sorted(methyl_of.items()):
                first_h.setdefault(c, h)
            labels: dict[int, frozenset[str]] = {}
            by_label: dict[frozenset[str], list[int]] = {}
            for a in members:
                rep = first_h[methyl_of[a]] if a in methyl_of else a
                if rep not in labels:
                    labels[rep] = frozenset(
                        {
                            _substituted_smiles(flat, rep, False),
                            _substituted_smiles(flat, rep, True),
                        }
                    )
                by_label.setdefault(labels[rep], []).append(a)
            subsets = list(by_label.values())
        else:
            subsets = [members]
        for subset in subsets:
            carbons = {methyl_of[a] for a in subset if a in methyl_of}
            if len(subset) == 1:
                reason: Reason = "single"
            elif carbons and all(a in methyl_of for a in subset):
                reason = "methyl" if len(carbons) == 1 else "symmetry and methyl"
            else:
                reason = "symmetry"
            groups.append(_group(elements[subset[0]], subset, reason))
    groups.sort(key=lambda g: g.atoms[0])
    return EquivalenceResult(tuple(groups), rdkit.__version__, warnings)


def apply_overrides(
    groups: Sequence[EquivalenceGroup], merges: Sequence[Sequence[int]], splits: Sequence[int]
) -> tuple[EquivalenceGroup, ...]:
    """The groups after the researcher's choices: each split puts one atom (0-based) in a group of
    its own, then each merge joins the groups that hold the named atoms, which must be of one
    element."""
    current = list(groups)

    def holding(atom: int) -> EquivalenceGroup:
        for g in current:
            if atom in g.atoms:
                return g
        raise ValueError(f"atom {atom + 1} is not in the structure")

    for atom in splits:
        g = holding(atom)
        if len(g.atoms) == 1:
            continue
        current.remove(g)
        rest = [a for a in g.atoms if a != atom]
        current.append(_group(g.element, [atom], "researcher"))
        current.append(_group(g.element, rest, "researcher" if len(rest) > 1 else "single"))
    for atoms in merges:
        joined = {id(holding(a)): holding(a) for a in atoms}.values()
        if len({g.element for g in joined}) > 1:
            raise ValueError(
                "a merged group must hold atoms of one element; atoms "
                + ", ".join(str(a + 1) for a in atoms)
                + " are not"
            )
        if len(joined) < 2:
            continue
        for g in joined:
            current.remove(g)
        element = next(iter(joined)).element
        current.append(_group(element, [a for g in joined for a in g.atoms], "researcher"))
    current.sort(key=lambda g: g.atoms[0])
    return tuple(current)


def rotatable_bonds(molecule: Molecule) -> int:
    """RDKit's count of rotatable bonds (its strict definition) of the structure without its
    hydrogens, so the rotation of a methyl or hydroxyl group does not count."""
    from rdkit import Chem
    from rdkit.Chem import rdMolDescriptors

    mol, _ = _rdkit_molecule(molecule)
    heavy = Chem.RemoveHs(mol, sanitize=False)
    heavy.UpdatePropertyCache(strict=False)
    Chem.FastFindRings(heavy)
    return int(rdMolDescriptors.CalcNumRotatableBonds(heavy))
