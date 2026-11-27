"""Editor structures as RDKit molecules, for the force-field clean-up, adding hydrogens and the
chemistry checks.

An editor structure has bonds and a total charge but no charges on single atoms, and RDKit's
valence model and force fields need those. formal_charges() assigns them by a rule
(provisional until the chemist collaborator reviews it; docs/decisions.md, "Chemistry in the 3D
editor: formal charges, clean-up, hydrogens and checks"): an N, P, O or S atom with one bond
more than its lowest usual valence carries +1 and a B atom with four bonds carries -1, as in
ammonium, hydronium, a nitro group or tetrafluoroborate. Any charge of the structure those do
not account for is placed, one unit at a time, on atoms with one bond fewer than their lowest
usual valence: negative charges on O, then S, N and C, and positive charges on C, as in
hydroxide, a carboxylate, a nitro group's oxygen or a carbocation.
"""

from ..editor.structure import Structure

_RDKIT_BOND = {1.0: "SINGLE", 1.5: "AROMATIC", 2.0: "DOUBLE", 3.0: "TRIPLE"}
_ONIUM = {"N", "P", "O", "S"}
_NEGATIVE_ORDER = ("O", "S", "N", "C")


def _skeleton(s: Structure):
    """The atoms and bonds as an RWMol without hydrogens added, charges or a conformer."""
    from rdkit import Chem

    mol = Chem.RWMol()
    for symbol in s.elements:
        atom = Chem.Atom(symbol)
        atom.SetNoImplicit(True)
        mol.AddAtom(atom)
    for bond in s.bonds:
        mol.AddBond(bond.a, bond.b, getattr(Chem.BondType, _RDKIT_BOND[bond.order]))
        if bond.order == 1.5:
            mol.GetBondBetweenAtoms(bond.a, bond.b).SetIsAromatic(True)
            mol.GetAtomWithIdx(bond.a).SetIsAromatic(True)
            mol.GetAtomWithIdx(bond.b).SetIsAromatic(True)
    mol.UpdatePropertyCache(strict=False)
    return mol


def _valence(atom) -> int:
    return round(sum(b.GetBondTypeAsDouble() for b in atom.GetBonds()))


def formal_charges(s: Structure) -> list[int]:
    """The charge of each atom by the rule in the module's description; their sum equals the
    structure's charge when the rule can place it."""
    from rdkit import Chem

    table = Chem.GetPeriodicTable()
    mol = _skeleton(s)
    charges = [0] * len(s.elements)
    deficient = []
    for atom in mol.GetAtoms():
        symbol, i = atom.GetSymbol(), atom.GetIdx()
        valences = [v for v in table.GetValenceList(atom.GetAtomicNum()) if v >= 0]
        if not valences:
            continue
        lowest, v = min(valences), _valence(atom)
        if symbol in _ONIUM and v == lowest + 1:
            charges[i] = 1
        elif symbol == "B" and v == 4:
            charges[i] = -1
        elif v == lowest - 1:
            deficient.append(i)
    residual = s.charge - sum(charges)
    if residual < 0:
        order = sorted(deficient, key=lambda i: (_NEGATIVE_ORDER.index(s.elements[i])
                                                 if s.elements[i] in _NEGATIVE_ORDER else 9, i))
        for i in order[:-residual]:
            if s.elements[i] in _NEGATIVE_ORDER:
                charges[i] = -1
    elif residual > 0:
        for i in [i for i in deficient if s.elements[i] == "C"][:residual]:
            charges[i] = 1
    return charges


def to_rdkit(s: Structure, *, implicit_hydrogens: bool = False):
    """The structure as an RDKit Mol with its coordinates as a conformer and the formal charges
    above. With implicit_hydrogens, RDKit may fill each atom's valence with hydrogens it adds
    itself (for adding hydrogens); otherwise every atom has exactly the bonds the structure
    gives it, and RDKit reports missing ones as unpaired electrons."""
    from rdkit import Chem
    from rdkit.Geometry import Point3D

    mol = _skeleton(s)
    for atom, charge in zip(mol.GetAtoms(), formal_charges(s), strict=True):
        atom.SetFormalCharge(charge)
        atom.SetNoImplicit(not implicit_hydrogens)
    conformer = Chem.Conformer(len(s.elements))
    for i, (x, y, z) in enumerate(s.coordinates):
        conformer.SetAtomPosition(i, Point3D(x, y, z))
    mol.AddConformer(conformer, assignId=True)
    return mol
