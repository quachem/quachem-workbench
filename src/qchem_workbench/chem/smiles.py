from pydantic import ValidationError

from ..core.errors import InputError
from ..core.molecule import Molecule

# Fixed seed so the same SMILES always embeds to the same starting geometry.
# Workbench choice, provisional until the chemist collaborator's review.
EMBED_SEED = 20261123


def molecule_from_smiles(smiles: str, name: str | None = None) -> Molecule:
    from rdkit import Chem
    from rdkit.Chem import AllChem

    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise InputError(f"RDKit could not parse the SMILES string {smiles!r}")
    mol = Chem.AddHs(mol)
    params = AllChem.ETKDGv3()
    params.randomSeed = EMBED_SEED
    if AllChem.EmbedMolecule(mol, params) != 0:
        raise InputError(f"RDKit could not generate 3D coordinates for {smiles!r}")
    # Force-field clean-up with maxIters=2000. Workbench choice, provisional until the
    # chemist collaborator's review. The result status is not checked, because the
    # quantum-chemistry optimisation refines the geometry afterwards.
    if AllChem.MMFFHasAllMoleculeParams(mol):
        AllChem.MMFFOptimizeMolecule(mol, maxIters=2000)
    else:
        AllChem.UFFOptimizeMolecule(mol, maxIters=2000)
    conf = mol.GetConformer()
    elements = tuple(atom.GetSymbol() for atom in mol.GetAtoms())
    coords = tuple(
        (float(p.x), float(p.y), float(p.z))
        for p in (conf.GetAtomPosition(i) for i in range(mol.GetNumAtoms()))
    )
    bonds = tuple(
        (b.GetBeginAtomIdx(), b.GetEndAtomIdx(), float(b.GetBondTypeAsDouble()))
        for b in mol.GetBonds()
    )
    radicals = sum(atom.GetNumRadicalElectrons() for atom in mol.GetAtoms())
    try:
        return Molecule(
            name=name, elements=elements, coordinates_angstrom=coords,
            charge=Chem.GetFormalCharge(mol), multiplicity=radicals + 1, bonds=bonds,
        )
    except ValidationError as exc:
        raise InputError(f"SMILES {smiles!r}: {exc.errors()[0]['msg']}") from exc
