"""What the protein residues' standard templates say about their bonds and classes, for files
that give atoms and residues but no bond orders (PDB and mmCIF). Bonds are found from the
distances (editor/structure.py, perceive_bonds); these tables give the double bonds of the
standard amino-acid residues in one Kekulé form, so the editor draws them and RDKit reads them.

The atom names are the PDB's (wwPDB Chemical Component Dictionary). Histidine without its
hydrogens is written as HIE (hydrogen on NE2), the state PDB2PQR and Amber take by default.
"""

# Double bonds besides the backbone C=O, by residue.
_SIDE_DOUBLES: dict[str, tuple[tuple[str, str], ...]] = {
    "ASP": (("CG", "OD1"),), "ASH": (("CG", "OD1"),),
    "GLU": (("CD", "OE1"),), "GLH": (("CD", "OE1"),),
    "ASN": (("CG", "OD1"),), "GLN": (("CD", "OE1"),),
    "ARG": (("CZ", "NH2"),),
    "PHE": (("CG", "CD1"), ("CE1", "CZ"), ("CE2", "CD2")),
    "TYR": (("CG", "CD1"), ("CE1", "CZ"), ("CE2", "CD2")),
    "TRP": (("CG", "CD1"), ("CE2", "CZ2"), ("CH2", "CZ3"), ("CD2", "CE3")),
    "HIS": (("CG", "CD2"), ("ND1", "CE1")), "HIE": (("CG", "CD2"), ("ND1", "CE1")),
    "HID": (("CG", "CD2"), ("CE1", "NE2")), "HIP": (("CG", "CD2"), ("CE1", "NE2")),
}

AMINO_ACIDS = frozenset({
    "ALA", "ARG", "ASN", "ASP", "CYS", "GLN", "GLU", "GLY", "HIS", "ILE", "LEU", "LYS", "MET",
    "PHE", "PRO", "SER", "THR", "TRP", "TYR", "VAL",
    # Amber's names for protonation states, and selenomethionine and the capping groups.
    "HID", "HIE", "HIP", "ASH", "GLH", "LYN", "CYX", "CYM", "MSE", "ACE", "NME", "NMA",
})
NUCLEOTIDES = frozenset({"A", "C", "G", "U", "I", "DA", "DC", "DG", "DT", "DI"})
WATERS = frozenset({"HOH", "WAT", "DOD", "H2O", "TIP3", "TIP", "SOL"})
BACKBONE_ATOMS = frozenset({"N", "CA", "C", "O", "OXT", "H", "H1", "H2", "H3", "HA", "HA2",
                            "HA3"})


def double_bonds(residue: str) -> tuple[tuple[str, str], ...]:
    """The double bonds of a standard residue by atom name, the backbone carbonyl included;
    empty for any other residue."""
    if residue not in AMINO_ACIDS or residue in ("NME", "NMA"):
        return ()
    return (("C", "O"),) + _SIDE_DOUBLES.get(residue, ())
