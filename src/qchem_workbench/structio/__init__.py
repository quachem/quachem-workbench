"""Reading and writing structure files for the 3D editor: PDB and mmCIF (pdb.py), crystallographic
CIF (cif.py), POSCAR (poscar.py) and extended XYZ (extxyz.py), and fetching entries from the RCSB
(rcsb.py). Each reader returns editor structures with their residues, groups or lattice
(core/molecule.py, structure record version 2) and the notes the editor shows about what it left
out."""
