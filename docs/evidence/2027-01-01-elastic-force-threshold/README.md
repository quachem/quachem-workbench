# The force threshold of elastic constants

A strained cell is relaxed until no atom feels a force above the threshold, and the force that is left changes the stress. These runs measure the effect on C44, which depends on the movement of the atoms in these crystals. `run.py` shears a crystal by ε_yz = 0.5% and 1%, relaxes the atoms to 0.0005 eV/Å and prints C44 at every step (`results.txt`). They used PBE, the default basis set, a 3 × 3 × 3 k-mesh and PySCF 2.15.1 on 8 threads of a university cluster. The k-mesh is coarse, so the values are not predictions of C44.

| Crystal | C44, atoms not relaxed (GPa) | C44, relaxed (GPa) | Largest error at 0.023 eV/Å (GPa) | Largest error at 0.002 eV/Å (GPa) |
|---|---|---|---|---|
| silicon | 102.0 | 80.7 | 5.5 | 0.5 |
| silicon carbide | 258.1 | 244.8 | 5.3 | 0.5 |
| diamond | 580.5 | 573.5 | 3.4 | 0.3 |

The errors are for the strain of 0.5%. They come from the second step of each run, scaled in proportion to the force. At a strain of 1% the same force makes half the error. Diamond's error can have either sign.

Elastic constants therefore use 0.002 eV/Å by default, and ordinary relaxations keep 0.023 eV/Å. Every run went below 0.002 eV/Å at its third step. Silicon carbide needed seven steps for 0.0005 eV/Å at a strain of 1%, because its force went up and down between 0.0005 and 0.005 eV/Å, so a much tighter threshold would cost steps without a gain.
