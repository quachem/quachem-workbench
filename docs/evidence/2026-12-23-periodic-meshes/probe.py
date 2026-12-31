"""How dense does the plane-wave mesh of a periodic job need to be, and which CPU paths are fast?

    PYTHONPATH=src python docs/evidence/2026-12-23-periodic-meshes/probe.py <part> <crystal>

Parts, each its own process; every line of output is a JSON object:
  cutoff CRYSTAL     the energy, forces, stress and gap on meshes from PySCF's own
                     cutoff down to a fifth of it, and the energy after a rigid shift of all atoms,
                     which only the mesh can change
  multigrid CRYSTAL  PySCF's multigrid SCF against FFTDF: energy, gap, gradient and times
  symmetry CRYSTAL   the SCF on the k-points that time reversal, and then the space group too,
                     leave, against all of them: energy and times
  gradient CRYSTAL   the runner's gradient in blocks against PySCF's own: values, times, memory
  grids silicon      the PBE0 energy and gap with Gaussian density fitting on the uniform mesh and on
                     PySCF's atom-centred grids, against plane-wave fitting
                     (tests/fixtures/periodic/silicon-pbe0.json)

  forces CRYSTAL     the forces of one SCF, at 0.4 of PySCF's cutoff, on meshes from 0.4 to 1.5
                     of it, and averaged over positions of the crystal against the mesh. The
                     net force and the change between positions are errors of the mesh.

Crystals: silicon diamond aln mgo lif lih nacl zno zns cao li2o sio2 (silicon dioxide in the fluorite
structure, a small covalent oxide) lif-f (lithium fluoride with the fluorine off its site). The probe
moves the first atom. The mesh puts no error on the force of a second atom in rock salt.
"""

import json
import resource
import sys
import time
from pathlib import Path

import numpy as np

from qchem_workbench.core.crystal import PeriodicStructure
from qchem_workbench.core.periodic import PeriodicRequest, resolve_periodic
from qchem_workbench.core.periodic_cost import element_cutoff, plane_wave_mesh
from qchem_workbench.runner.periodic.bands import band_edges
from qchem_workbench.runner.periodic.forces import energy_forces_stress
from qchem_workbench.runner.periodic.scf import build_cell, build_kscf, run_kscf
from qchem_workbench.validation.crystals.structures import from_cell, from_prototype
from qchem_workbench.validation.crystals.tier_a0 import off_site

BASIS = "gth-dzvp-molopt-sr"
FRACTIONS = (1.0, 0.8, 0.6, 0.5, 0.4, 0.3, 0.2)  # of PySCF's cutoff
SHIFT = (0.11, 0.07, 0.05)  # Å
CRYSTALS = {
    "silicon": from_prototype("silicon", "diamond", ["Si"], 5.431),
    "diamond": from_prototype("diamond", "diamond", ["C"], 3.567),
    "aln": from_prototype("AlN", "zincblende", ["Al", "N"], 4.38),
    "mgo": from_prototype("MgO", "rocksalt", ["Mg", "O"], 4.21),
    "lif": from_prototype("LiF", "rocksalt", ["Li", "F"], 4.02),
    "lif-f": from_prototype("LiF", "rocksalt", ["F", "Li"], 4.02),
    "lih": from_prototype("LiH", "rocksalt", ["Li", "H"], 4.08),
    "nacl": from_prototype("NaCl", "rocksalt", ["Na", "Cl"], 5.64),
    "cao": from_prototype("CaO", "rocksalt", ["Ca", "O"], 4.80),
    "sio2": from_prototype("SiO2", "fluorite", ["Si", "O"], 4.58),
    "li2o": from_prototype("Li2O", "fluorite", ["O", "Li"], 4.62),
    "zns": from_prototype("ZnS", "zincblende", ["Zn", "S"], 5.41),
    "zno": from_cell("ZnO", (3.25, 3.25, 5.207, 90, 90, 120), [
        ("Zn", 1 / 3, 2 / 3, 0.0), ("Zn", 2 / 3, 1 / 3, 0.5),
        ("O", 1 / 3, 2 / 3, 0.382), ("O", 2 / 3, 1 / 3, 0.882)]),
}


def setting_element(structure: PeriodicStructure) -> str:
    """The element that sets PySCF's own cutoff. The workbench's defaults play no part, so the
    fractions mean the same whatever shares it has."""
    return max(sorted(set(structure.elements)), key=lambda e: element_cutoff(BASIS, e))


def say(**values) -> None:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    print(json.dumps({**values, "peak_memory_mb": peak}), flush=True)


class Timer:
    def __enter__(self):
        self.start = time.time()
        return self

    def __exit__(self, *_):
        self.seconds = round(time.time() - self.start, 1)


def settings(structure: PeriodicStructure, kmesh, method="pbe", **request):
    return resolve_periodic(PeriodicRequest(device="cpu", basis=BASIS, kmesh=kmesh, method=method,
                                            scf_conv_tol=1e-10, **request), structure)


def solve(structure, resolved, mesh=None, dm0=None, multigrid=False, hybrid_step=False):
    cell = build_cell(structure, resolved)
    if mesh is not None:
        cell.mesh = list(mesh)
    mf = build_kscf(cell, resolved, "cpu", hybrid_step=hybrid_step, integrator="FFTDF")
    if multigrid:
        mf = mf.multigrid_numint()
    with Timer() as t:
        energy = run_kscf(mf, resolved, dm0)
    return mf, energy, t.seconds


def cutoff(name: str) -> None:
    structure = off_site(CRYSTALS[name])
    resolved = settings(structure, (2, 2, 1))
    element = setting_element(structure)
    shifted = structure.moved(np.array(structure.coordinates_angstrom) + SHIFT)
    reference = dm0 = None
    for fraction in FRACTIONS:
        hartree = fraction * element_cutoff(BASIS, element)
        mesh = plane_wave_mesh(structure.lattice_vectors_angstrom, hartree)
        mf, energy, scf_seconds = solve(structure, resolved, mesh, dm0)
        dm0 = mf.make_rdm1()
        with Timer() as t:
            found = energy_forces_stress(mf, energy, resolved.method)
        moved = solve(shifted, resolved, mesh)[1]
        values = {"energy": energy, "forces": found.forces_hartree_per_bohr,
                  "stress": found.stress_hartree_per_bohr3, "gap": band_edges(mf).gap_ev}
        reference = reference or values
        say(part="cutoff", crystal=name, set_by=element, fraction=fraction,
            cutoff_hartree=round(hartree, 1), mesh=mesh, energy_hartree=energy,
            energy_per_atom_change=(energy - reference["energy"]) / len(structure.elements),
            shift_changes_energy_per_atom=(moved - energy) / len(structure.elements),
            forces_change=float(abs(values["forces"] - reference["forces"]).max()),
            forces_change_by_atom=dict(zip(
                (f"{e}{i}" for i, e in enumerate(structure.elements, 1)),
                abs(values["forces"] - reference["forces"]).max(axis=1).tolist())),
            net_force=float(abs(values["forces"].sum(axis=0)).max()),
            stress_change=float(abs(values["stress"] - reference["stress"]).max()),
            gap_change_ev=values["gap"] - reference["gap"], scf_seconds=scf_seconds,
            cycles=int(getattr(mf, "cycles", 0)), derivatives_seconds=t.seconds)


def forces(name: str) -> None:
    from qchem_workbench.runner.periodic.gradient import periodic_gradient

    structure = off_site(CRYSTALS[name])
    resolved = settings(structure, (2, 2, 1))
    estimate = element_cutoff(BASIS, setting_element(structure))

    def mesh_at(fraction):
        return plane_wave_mesh(structure.lattice_vectors_angstrom, fraction * estimate)

    mf, _, seconds = solve(structure, resolved, mesh_at(0.4))
    say(part="forces", crystal=name, done="scf", seconds=seconds)
    lattice = mf.cell.lattice_vectors()
    halves = [np.array(n) / 2 for n in np.ndindex(2, 2, 2)]
    for fraction, positions in ((0.4, halves), (0.6, halves[::7]), (0.8, halves[::7]),
                                (1.0, halves[::7]), (1.25, halves[:1]), (1.5, halves[:1])):
        mesh = mesh_at(fraction)
        found = []
        for half in positions:  # by half a mesh step along the lattice vectors
            with Timer() as t:
                found.append(-periodic_gradient(mf, mesh, (half / mesh) @ lattice))
            say(part="forces", crystal=name, fraction=fraction, mesh=mesh, position=list(half),
                forces=found[-1].round(9).tolist(),
                net_force=float(abs(found[-1].sum(axis=0)).max()), seconds=t.seconds)
        if len(found) > 1:
            mean = np.mean(found, axis=0)
            say(part="forces", crystal=name, fraction=fraction, mesh=mesh,
                position=f"mean of {len(found)}", forces=mean.round(9).tolist(),
                net_force=float(abs(mean.sum(axis=0)).max()),
                spread=float(np.ptp(found, axis=0).max()))


def multigrid(name: str) -> None:
    from qchem_workbench.runner.periodic.gradient import periodic_gradient

    structure = off_site(CRYSTALS[name])
    resolved = settings(structure, (3, 3, 3) if name == "silicon" else (2, 2, 1))
    usual, energy, seconds = solve(structure, resolved)
    fast, other, fast_seconds = solve(structure, resolved, multigrid=True)
    with Timer() as t:
        change = abs(periodic_gradient(fast) - periodic_gradient(usual)).max()
    say(part="multigrid", crystal=name, mesh=[int(n) for n in usual.cell.mesh],
        energy_per_atom_change=(other - energy) / len(structure.elements),
        gap_change_ev=band_edges(fast).gap_ev - band_edges(usual).gap_ev,
        gradient_change=float(change), fftdf_seconds=seconds, multigrid_seconds=fast_seconds,
        two_gradients_seconds=t.seconds)


def symmetry(name: str) -> None:
    from pyscf.pbc import dft

    structure = CRYSTALS[name]
    resolved = settings(structure, (4, 4, 4))
    reference = None
    for label, group in (("none", None), ("time reversal", False), ("space group", True)):
        cell = build_cell(structure, resolved)
        kpts = cell.make_kpts([4, 4, 4])
        if group is not None:
            if group:
                cell.space_group_symmetry, cell.symmorphic = True, False
                cell.build(False, False)
            kpts = cell.make_kpts([4, 4, 4], space_group_symmetry=group,
                                  time_reversal_symmetry=True)
        mf = dft.KRKS(cell, kpts, xc="pbe")
        mf.conv_tol = 1e-10
        with Timer() as t:
            energy = float(mf.kernel())
        reference = energy if reference is None else reference
        say(part="symmetry", crystal=name, symmetry=label, mesh=[int(n) for n in cell.mesh],
            kpoints=len(mf.mo_energy), energy_per_atom_change=(energy - reference)
            / len(structure.elements), seconds=t.seconds, cycles=int(mf.cycles))


def gradient(name: str) -> None:
    from qchem_workbench.runner.periodic.gradient import periodic_gradient

    structure = off_site(CRYSTALS[name])
    mf, _, seconds = solve(structure, settings(structure, (3, 3, 3)))
    say(part="gradient", crystal=name, done="scf", seconds=seconds)
    with Timer() as t:
        ours = periodic_gradient(mf)
    say(part="gradient", crystal=name, done="blocks", seconds=t.seconds)
    with Timer() as t:
        own = mf.Gradients().kernel()
    say(part="gradient", crystal=name, done="pyscf", seconds=t.seconds,
        largest_difference=float(abs(ours - own).max()))


def grids(name: str) -> None:
    from pyscf.pbc.dft import gen_grid

    fixture = Path("tests/fixtures/periodic/silicon-pbe0.json")
    reference = json.loads(fixture.read_text(encoding="utf-8"))["fftdf"]
    structure = CRYSTALS["silicon"]
    resolved = settings(structure, (2, 2, 2), band_gap={"method": "pbe0", "kmesh": (2, 2, 2)})
    cell = build_cell(structure, resolved)
    for label, level in (("uniform", None), ("atom-centred", 3), ("atom-centred", 5)):
        mf = build_kscf(cell, resolved, "cpu", hybrid_step=True)
        if level is not None:
            mf.grids = gen_grid.BeckeGrids(cell)
            mf.grids.level = level
        with Timer() as t:
            energy = run_kscf(mf, resolved)
        say(part="grids", grids=label, level=level,
            energy_per_atom_difference=(energy - reference["energy_hartree"]) / 2,
            gap_difference_ev=band_edges(mf).gap_ev - reference["gap_ev"], seconds=t.seconds)


if __name__ == "__main__":
    {"cutoff": cutoff, "forces": forces, "multigrid": multigrid, "symmetry": symmetry,
     "gradient": gradient, "grids": grids}[sys.argv[1]](sys.argv[2])
