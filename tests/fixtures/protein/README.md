# Protein fixtures

- `ala-dipeptide-water.system.json` and `asp-dipeptide-water.system.json` are Ace-Ala-NMe and Ace-Asp-NMe (the Asp side chain charged), each with two waters, as ProteinSystem records with Amber atom names. `make_fixtures.py` writes them with RDKit (ETKDG with a fixed seed and an MMFF94 minimisation).
- `alanine-dipeptide-implicit.prmtop` and `.inpcrd` are OpenMM's own test data for alanine dipeptide (MIT licence), from https://github.com/openmm/openmm/tree/b399af4725573963b46d6c1083fdcf7a37615857/wrappers/python/tests/systems, the commit of OpenMM's tag 8.6.1. The prmtop file's SHA-256 is 2ce81216c7e18fd4d354fac44e22ba3843d89e297884bd6389a4cd57c74ecf6e.
- `1l2y.pdb` is Trp-cage, PDB 1L2Y (RCSB, CC0), model 1 with its heavy atoms only and the NZ atom of Lys 8 deleted, for the preparation tests.
- `1le1.pdb` is the trpzip2 β-hairpin, PDB 1LE1 (RCSB, CC0; Cochran, Skelton and Starovasnik, PNAS 2001, 98, 5578), model 1 with its heavy atoms only and its SHEET records left out. The deposited records name strands Trp 2–Glu 5 and Lys 8–Trp 11, against which the secondary-structure assignment is tested; the deposited 1L2Y records name an α-helix Asn 1–Asp 9.
