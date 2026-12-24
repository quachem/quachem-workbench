"""Why does PySCF's multigrid on the CPU differ from FFTDF for magnesium oxide?

    PYTHONPATH=src python docs/evidence/2026-12-24-cpu-multigrid/probe.py <part> <crystal>

Every line of output is a JSON object.
  boxes CRYSTAL   no SCF: which atoms PySCF gives a smaller box of mesh points for each group of
                  functions, and how wide the box is against the one that holds the functions
  terms CRYSTAL   one SCF with PySCF's multigrid without its small boxes, and then the energy
                  terms of that density matrix by FFTDF and by each variant of the multigrid, as
                  differences from FFTDF. The variants change one thing each.
  half CRYSTAL    the multigrid SCF without the small boxes on one k-point of each pair k and -k,
                  against all of them and against FFTDF, with 3 x 3 x 3 k-points

The crystals are those of docs/evidence/2026-12-23-periodic-meshes/probe.py, with the first atom off
its site.
"""

import inspect
import sys
from contextlib import contextmanager
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2026-12-23-periodic-meshes"))
from probe import CRYSTALS, Timer, say, settings  # noqa: E402

from pyscf.pbc.df import FFTDF  # noqa: E402
from pyscf.pbc.dft.multigrid import MultiGridNumInt, MultiGridNumInt2  # noqa: E402
from pyscf.pbc.dft.multigrid import multigrid as source  # noqa: E402
from pyscf.pbc.dft.numint import KNumInt  # noqa: E402
from qchem_workbench.runner.periodic.bands import band_edges  # noqa: E402
from qchem_workbench.runner.periodic.scf import (  # noqa: E402
    build_cell,
    build_kscf,
    overlap_threshold,
    run_kscf,
)
from qchem_workbench.runner.periodic.time_reversal import (  # noqa: E402
    _half_object,
    half_mesh_of,
)
from qchem_workbench.validation.crystals.tier_a0 import off_site  # noqa: E402

XC = "pbe"
PLAIN = {"R_RATIO_SUBLOOP": 0.0}  # no small box is ever used, because every radius is above 0
# FFTDF's energy of the same cell and settings, from the first multigrid probe.
FFTDF_ENERGY = {"mgo": -79.3453097755}


@contextmanager
def constants(**values):
    saved = {name: getattr(source, name) for name in values}
    for name, value in values.items():
        setattr(source, name, value)
    try:
        yield
    finally:
        for name, value in saved.items():
            setattr(source, name, value)


def with_whole_box(function):
    """PySCF's function with a box that holds a sphere in any cell: along each lattice vector the
    half-width is the radius times the length of the reciprocal vector."""
    text = inspect.getsource(function)
    for sign in "-+":
        old = f"b.dot(atom_position {sign} rcut)"
        assert text.count(old) == 1, "PySCF's function has changed"
        text = text.replace(
            old, f"(b.dot(atom_position) {sign} rcut * numpy.linalg.norm(b, axis=1))")
    scope: dict = {}
    exec(text, vars(source), scope)
    return scope[function.__name__]


def terms(ni, cell, dm, kpts, grids=None):
    """The electrons, Coulomb and exchange-correlation energies of the density matrix by one
    integrator, with the matrix of both potentials."""
    electrons, xc, v = ni.nr_rks(cell, grids, XC, dm, 0, 1, kpts)
    if grids is None:
        return float(electrons), float(v.ecoul), float(xc), np.asarray(v).reshape(dm.shape)
    j = FFTDF(cell, kpts).get_jk(dm, 1, kpts, None, with_k=False)[0]
    coulomb = .5 * np.einsum("kij,kji->", dm, j).real / len(kpts)
    return float(electrons), float(coulomb), float(xc), np.asarray(v) + j


def trace(matrix, dm) -> float:
    return float(np.einsum("kij,kji->", np.asarray(matrix).reshape(dm.shape), dm).real / len(dm))


def compare(crystal: str, where: str, cell, dm, kpts, variants) -> None:
    from pyscf.pbc.dft.gen_grid import UniformGrids

    with Timer() as t:
        usual = terms(KNumInt(kpts), cell, dm, kpts, UniformGrids(cell))
    with Timer() as pp:
        nuclear = trace(FFTDF(cell, kpts).get_pp(kpts), dm)
    say(part="terms", crystal=crystal, kpoints=where, variant="FFTDF", electrons=usual[0],
        coulomb=usual[1], xc=usual[2], pseudopotential=nuclear, seconds=t.seconds,
        pseudopotential_seconds=pp.seconds)
    for name, make, changes, precision in variants:
        own = cell.copy()
        own.precision = precision or cell.precision
        own.mesh = cell.mesh
        if precision is not None:
            from pyscf.pbc.gto.cell import estimate_rcut
            own.rcut = estimate_rcut(own)
        with constants(**changes):
            ni = make(own)
            with Timer() as t:
                found = terms(ni, own, dm, kpts)
            with Timer() as pp:
                full = {"return_full": True} if isinstance(ni, MultiGridNumInt2) else {}
                attraction = trace(ni.get_pp(kpts, **full), dm)
        atoms = cell.natm
        say(part="terms", crystal=crystal, kpoints=where, variant=name,
            electrons=found[0] - usual[0], coulomb_per_atom=(found[1] - usual[1]) / atoms,
            xc_per_atom=(found[2] - usual[2]) / atoms,
            pseudopotential_per_atom=(attraction - nuclear) / atoms,
            energy_per_atom=(sum(found[1:3]) - sum(usual[1:3]) + attraction - nuclear) / atoms,
            largest_potential_element=float(abs(found[3] - usual[3]).max()), seconds=t.seconds,
            pseudopotential_seconds=pp.seconds)


def terms_part(name: str) -> None:
    structure = off_site(CRYSTALS[name])
    resolved = settings(structure, (2, 2, 1))
    cell = build_cell(structure, resolved)
    mf = build_kscf(cell, resolved, "cpu", integrator="FFTDF").multigrid_numint()
    with constants(**PLAIN), Timer() as t:
        energy = run_kscf(mf, resolved)
    known = FFTDF_ENERGY.get(name)
    say(part="terms", crystal=name, done="scf without the small boxes", energy_hartree=energy,
        energy_per_atom_from_fftdf=None if known is None else (energy - known) / cell.natm,
        gap_ev=band_edges(mf).gap_ev, cycles=int(mf.cycles), seconds=t.seconds,
        mesh=[int(n) for n in cell.mesh])
    dm, kpts = np.asarray(mf.make_rdm1()), np.asarray(mf.kpts)
    whole = {f.__name__: with_whole_box(f) for f in (source._eval_rho_bra, source._eval_rho_ket)}
    compare(name, "2x2x1", cell, dm, kpts, [
        ("as PySCF ships it", MultiGridNumInt, {}, None),
        ("no small boxes", MultiGridNumInt, PLAIN, None),
        ("small boxes that hold the sphere", MultiGridNumInt, whole, None),
        ("as shipped, precision 1e-11", MultiGridNumInt, {}, 1e-11),
        ("no small boxes, precision 1e-11", MultiGridNumInt, PLAIN, 1e-11),
        ("no small boxes, EXTRA_PREC 1e-6", MultiGridNumInt, {**PLAIN, "EXTRA_PREC": 1e-6}, None),
        ("no small boxes, two meshes", MultiGridNumInt, {**PLAIN, "KE_RATIO": 1e6}, None)])
    assert abs(kpts[0]).max() < 1e-9
    compare(name, "gamma", cell, dm[:1].real.copy(), kpts[:1], [
        ("as PySCF ships it", MultiGridNumInt, {}, None),
        ("no small boxes", MultiGridNumInt, PLAIN, None),
        ("MultiGridNumInt2", MultiGridNumInt2, {}, None)])


def boxes(name: str) -> None:
    structure = off_site(CRYSTALS[name])
    cell = build_cell(structure, settings(structure, (2, 2, 1)))
    lattice = cell.lattice_vectors()
    b = np.linalg.inv(lattice.T)
    for dense, sparse in source.multi_grids_tasks(cell, cell.mesh):
        radius = float(dense.cell.rcut)
        base = dict(part="boxes", crystal=name, mesh=[int(n) for n in dense.mesh],
                    radius_bohr=round(radius, 3))
        if sparse is None or radius > lattice.max() * source.R_RATIO_SUBLOOP:
            say(**base, small_box=False)
            continue
        for atom in sorted(set(dense.cell._bas[:, 0].tolist())):
            low, high = (b.dot(cell.atom_coord(atom) + sign * radius) for sign in (-1, 1))
            say(**base, atom=f"{cell.atom_symbol(atom)}{atom + 1}",
                small_box=bool((low > 0).all() and (high < 1).all()),
                width_against_needed=((high - low) / 2
                                      / (radius * np.linalg.norm(b, axis=1))).round(3).tolist())


def half(name: str) -> None:
    structure = off_site(CRYSTALS[name])
    resolved = settings(structure, (3, 3, 3))
    cell = build_cell(structure, resolved)
    usual = build_kscf(cell, resolved, "cpu", integrator="FFTDF")
    with Timer() as t:
        reference = run_kscf(usual, resolved)
    say(part="half", crystal=name, scf="FFTDF on half of the k-points", energy_hartree=reference,
        seconds=t.seconds, cycles=int(usual.cycles))
    whole = build_kscf(cell, resolved, "cpu", integrator="FFTDF").multigrid_numint()
    small = _half_object(whole, half_mesh_of(whole))
    small._numint = MultiGridNumInt(cell)
    for label, mf in (("multigrid on all k-points", whole),
                      ("multigrid on half of the k-points", small)):
        with constants(**PLAIN), overlap_threshold(resolved.value("overlap_threshold")), \
                Timer() as t:
            energy = float(mf.kernel())
        say(part="half", crystal=name, scf=label,
            energy_per_atom_change=(energy - reference) / cell.natm, seconds=t.seconds,
            cycles=int(mf.cycles), converged=bool(mf.converged))


if __name__ == "__main__":
    {"boxes": boxes, "terms": terms_part, "half": half}[sys.argv[1]](sys.argv[2])
