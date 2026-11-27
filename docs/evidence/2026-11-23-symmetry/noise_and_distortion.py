"""Point group and symmetry number of noisy and distorted methane at the 0.01 bohr default.

Run from this folder in the engine-test image: python noise_and_distortion.py
"""
import json, pathlib
import numpy as np
from pyscf import symm
from pyscf.hessian.thermo import rotational_symmetry_number
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.runner.engine import _mole
from qchem_workbench.runner.symmetry import point_group_of
TOL = 0.01 * 0.52917721092
# Ideal Td methane, C-H 1.087 A
a = 1.087 / np.sqrt(3)
ideal = np.array([[0,0,0],[a,a,a],[-a,-a,a],[-a,a,-a],[a,-a,-a]])
el = ["C","H","H","H","H"]
def rep(label, xyz, el=el):
    m = Molecule(elements=el, coordinates_angstrom=[tuple(r) for r in xyz])
    mol = _mole(m, "sto-3g")
    s = point_group_of(el, xyz, mol.atom_mass_list(isotope_avg=True), TOL)
    print(json.dumps({"label": label, "pyscf_detect_symm": symm.detect_symm(mol._atom)[0],
        "pyscf_sigma": rotational_symmetry_number(mol), "workbench": s.point_group,
        "sigma": s.symmetry_number, "max_deviation_A": s.max_deviation_angstrom}))
rep("ideal Td methane", ideal)
rng = np.random.default_rng(1)
for amp in (4e-5, 5e-4, 1e-3):
    rep(f"methane + uniform noise +-{amp} A", ideal + rng.uniform(-amp, amp, ideal.shape))
for dec in (3, 4):
    rep(f"methane rounded to {dec} decimals", np.round(ideal + 0.123456, dec))
for d in (0.005, 0.01, 0.02):
    v = ideal.copy(); v[1] *= (1 + d / np.linalg.norm(v[1]))
    rep(f"methane one C-H longer by {d} A", v)
