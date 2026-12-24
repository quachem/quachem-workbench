"""Energy unit conversions, from one source.

Source: CODATA 2022 (NIST, https://physics.nist.gov/cgi-bin/cuu/Value?hr). The Hartree energy
is 4.3597447222060e-18 J; the Avogadro constant is 6.02214076e23 mol^-1 (exact); the
thermochemical calorie is 4.184 J (exact). So 1 hartree = 4.3597447222060e-18 J x
6.02214076e23 mol^-1 / 1000 = 2625.499639479 kJ/mol.

The browser interface converts with the same values in web/app/src/chem/units.ts, and a test
(tests/unit/test_units.py) fails when the two differ.
"""

KCAL_TO_KJ = 4.184
HARTREE_TO_KJ_PER_MOL = 2625.499639479
HARTREE_TO_KCAL_PER_MOL = HARTREE_TO_KJ_PER_MOL / KCAL_TO_KJ
# CODATA 2022, https://physics.nist.gov/cgi-bin/cuu/Value?threv
HARTREE_TO_EV = 27.211386245981
# The bohr in ångström as PySCF 2.15.1 uses it (pyscf/lib/parameters.py, BOHR; CODATA 2010), so
# QM/MM gradients convert between PySCF and OpenMM with PySCF's own length unit.
BOHR_IN_ANGSTROM = 0.52917721092
