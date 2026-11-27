"""Point groups of RDKit-embedded methane, ammonia and CF4, before and after a HF/def2-SVP
optimisation, and of noisy and distorted optimised methane, at several tolerances (in Å).

Run from this folder in the engine-test image: python optimised.py
"""
import io, contextlib, json, pathlib, sys
import numpy as np
from pyscf import gto, symm
from pyscf.hessian.thermo import rotational_symmetry_number
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.runner.optimise import optimise
from qchem_workbench.runner.engine import _mole
from qchem_workbench.runner.symmetry import point_group_of, symmetrise

def masses(m):
    return _mole(m, "sto-3g").atom_mass_list(isotope_avg=True)

def report(label, m):
    mol = _mole(m, "sto-3g")
    el = list(m.elements); xyz = np.asarray(m.coordinates_angstrom)
    row = {"label": label, "pyscf_group": symm.detect_symm(mol._atom)[0],
           "pyscf_sigma": rotational_symmetry_number(mol)}
    for tol in (1e-4, 1e-3, 0.01 * 0.52917721092, 1e-2, 3e-2):
        s = point_group_of(el, xyz, masses(m), tol)
        row[f"tol {tol}"] = f"{s.point_group} sigma={s.symmetry_number} dev={s.max_deviation_angstrom:.2e}"
    print(json.dumps(row), flush=True)

mols = {n: Molecule.model_validate_json(pathlib.Path(f"{n}.json").read_text()) for n in ("methane", "ammonia", "cf4")}
for n, m in mols.items():
    report(n + " input", m)
    calc = resolve(CalculationRequest(task=Task.OPT, method=sys.argv[1] if len(sys.argv) > 1 else "hf", basis="def2-svp"))
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        opt = optimise(m, calc, "cpu")
    report(n + " optimised", opt)
    if n == "methane":
        rng = np.random.default_rng(0)
        noisy = opt.with_coordinates(np.asarray(opt.coordinates_angstrom) + rng.uniform(-4e-5, 4e-5, (5, 3)))
        report("methane optimised + 4e-5 A noise", noisy)
        xyz = np.asarray(opt.coordinates_angstrom); c = xyz[0]
        for d in (0.005, 0.01, 0.02, 0.05):
            v = xyz.copy(); u = v[1] - c; v[1] = c + u * (1 + d / np.linalg.norm(u))
            report(f"methane, one C-H longer by {d} A (C3v)", opt.with_coordinates(v))
