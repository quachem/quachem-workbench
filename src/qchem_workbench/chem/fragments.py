"""The separate molecules of one RDKit structure: a sketch of two molecules, a SMILES string
with a dot, or the records of an SDF file. The interface asks the researcher what to do with
them; the service never drops one."""


def split_fragments(mol) -> list:
    """The connected pieces of `mol`, each as its own RDKit molecule with its conformer, largest
    first by heavy-atom count, ties in the order their first atom appears."""
    from rdkit import Chem

    pieces = list(Chem.GetMolFrags(mol, asMols=True, sanitizeFrags=True))
    order = sorted(range(len(pieces)),
                   key=lambda i: (-pieces[i].GetNumHeavyAtoms(), i))
    return [pieces[i] for i in order]
