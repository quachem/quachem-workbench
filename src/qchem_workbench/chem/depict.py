"""2D drawings of a structure with RDKit: an SVG image for the interface and a MOL block with
2D coordinates for the sketcher. The interface shows the SVG through an <img> element, so no
script in it runs; RDKit writes none."""

DARK_INK = (0.88, 0.90, 0.93)
LIGHT_INK = (0.12, 0.14, 0.17)


def depiction_svg(mol, *, dark: bool, size: int = 240) -> str:
    from rdkit import Chem
    from rdkit.Chem import rdDepictor
    from rdkit.Chem.Draw import rdMolDraw2D

    m = Chem.RemoveHs(Chem.Mol(mol))
    rdDepictor.Compute2DCoords(m)
    drawer = rdMolDraw2D.MolDraw2DSVG(size, size)
    options = drawer.drawOptions()
    options.clearBackground = False
    ink = DARK_INK if dark else LIGHT_INK
    # One ink colour for every element, so the picture reads on the interface's own background
    # in either theme.
    options.updateAtomPalette({z: ink for z in range(0, 119)})
    options.setSymbolColour(ink)
    options.setAnnotationColour(ink)
    drawer.DrawMolecule(m)
    drawer.FinishDrawing()
    return drawer.GetDrawingText()


def molblock_2d(mol) -> str:
    from rdkit import Chem
    from rdkit.Chem import rdDepictor

    m = Chem.RemoveHs(Chem.Mol(mol))
    rdDepictor.Compute2DCoords(m)
    return Chem.MolToMolBlock(m)


def rdkit_molecule(fmt: str, text: str):
    """The structure as an RDKit molecule for drawing. A SMILES string and a MOL block carry
    their bonds; an XYZ file has atoms only, so its bonds are found from the distances. Raises
    ValueError with a plain reason when RDKit cannot read the text."""
    from rdkit import Chem

    if fmt == "smiles":
        mol = Chem.MolFromSmiles(text.strip())
    elif fmt == "mol":
        mol = Chem.MolFromMolBlock(text.split("$$$$")[0], removeHs=False)
    elif fmt == "xyz":
        from rdkit.Chem import rdDetermineBonds

        mol = Chem.MolFromXYZBlock(text)
        if mol is not None:
            rdDetermineBonds.DetermineConnectivity(mol)
    else:
        raise ValueError(f"cannot draw the format {fmt!r}")
    if mol is None:
        raise ValueError("RDKit could not read this structure")
    return mol
