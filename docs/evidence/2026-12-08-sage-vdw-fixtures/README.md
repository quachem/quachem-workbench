# Sage van der Waals fixtures

`tests/fixtures/sage/vdw-expected.json` holds the OpenFF toolkit's own van der Waals labels from the Sage 2.3.0 force field (`openff-2.3.0.offxml`) for 30 molecules: carmofur, ATP without a metal, NAD, an FAD fragment, the 20 amino acids as Ace-X-NMe in their usual protonation states, acetate, methylammonium, imidazole, phenol, benzamidine and uracil. Each atom has its element, formal charge, parameter id, epsilon (kJ/mol) and rmin_half (Å), and each molecule its bonds with their orders.

The file was written on 2026-12-21 by `make_fixtures.py` in a throwaway container, which is the only place the toolkit runs:

```bash
docker run --rm -v "$PWD/docs/evidence/2026-12-08-sage-vdw-fixtures":/work mambaorg/micromamba:1.5.10 bash -c \
  "micromamba install -y -q -n base -c conda-forge python=3.12 openff-toolkit-base=0.19.1 openff-forcefields=2026.11.0 rdkit \
   && micromamba run -n base python /work/make_fixtures.py > /work/vdw-expected.json"
```

The container's packages were python 3.12.16, openff-toolkit-base 0.19.1, openff-units 0.5.0, openff-utilities 0.1.18 and rdkit 2026.09.3 from conda-forge.

`tests/unit/test_sage_vdw.py` assigns the parameters with the workbench's own code (`core/sage_vdw.py`, RDKit and the copied van der Waals section) and requires the same parameter id for every atom of every molecule. All 30 molecules matched when the test was added.
