"""Crystals the unit and engine tests of periodic jobs share."""

from datetime import UTC, datetime

import numpy as np

from qchem_workbench.core.bundle import EngineImage
from qchem_workbench.core.crystal import PeriodicStructure
from qchem_workbench.core.magnetism import StartingMoments
from qchem_workbench.core.periodic import PeriodicRequest, resolve_periodic
from qchem_workbench.core.periodic_result import (
    BandEdges,
    BandGapStep,
    BandPath,
    Dos,
    Magnetism,
    PeriodicProvenance,
    PeriodicResult,
    RelaxationStep,
    SpaceGroup,
    SpinDos,
    phase_of,
)

# Silicon's primitive cell at the experimental a = 5.431 Å, as in the engine probe
# (docs/evidence/2026-12-08-periodic-probe).
SILICON = PeriodicStructure(
    name="silicon",
    lattice_vectors_angstrom=((0.0, 2.7155, 2.7155), (2.7155, 0.0, 2.7155),
                              (2.7155, 2.7155, 0.0)),
    elements=("Si", "Si"),
    coordinates_angstrom=((0.0, 0.0, 0.0), (1.35775, 1.35775, 1.35775)))

# Silicon with its second atom 0.1 Å off its site and a sheared, stretched cell, so that no force
# or stress component is zero by symmetry.
_SHEAR = np.eye(3) + np.array([[0.010, 0.004, 0.000], [0.004, -0.006, 0.003],
                               [0.000, 0.003, 0.002]])
DISTORTED_SILICON = SILICON.moved(
    (np.array(SILICON.coordinates_angstrom) + [[0, 0, 0], [0.10, -0.05, 0.03]]) @ _SHEAR,
    np.array(SILICON.lattice_vectors_angstrom) @ _SHEAR)


def cubic(a: float, atoms, **fields) -> PeriodicStructure:
    """A cubic cell of side a Å with atoms at fractional coordinates."""
    return PeriodicStructure(
        lattice_vectors_angstrom=((a, 0.0, 0.0), (0.0, a, 0.0), (0.0, 0.0, a)),
        elements=tuple(e for e, _ in atoms),
        coordinates_angstrom=tuple(tuple(a * x for x in f) for _, f in atoms), **fields)


def slab(c=(0.0, 0.0, 20.0), z=(0.0, 1.36), **fields) -> PeriodicStructure:
    """Two silicon atoms in a 3.84 Å square cell with vacuum along c."""
    return PeriodicStructure(
        lattice_vectors_angstrom=((3.84, 0.0, 0.0), (0.0, 3.84, 0.0), c),
        periodic=fields.pop("periodic", (True, True, False)), elements=("Si", "Si"),
        coordinates_angstrom=((0.0, 0.0, z[0]), (1.92, 1.92, z[1])), **fields)


# Aluminium's conventional cell: the primitive cell has 13 electrons, an odd number.
ALUMINIUM = cubic(4.05, [("Al", (0, 0, 0)), ("Al", (0, 0.5, 0.5)), ("Al", (0.5, 0, 0.5)),
                         ("Al", (0.5, 0.5, 0))], name="aluminium")

# Two AA' layers of hexagonal boron nitride (a = 2.504 Å, c = 6.661 Å).
_A = 2.504
HBN = PeriodicStructure(
    name="h-BN",
    lattice_vectors_angstrom=((_A, 0.0, 0.0), (-_A / 2, _A * 0.8660254037844386, 0.0),
                              (0.0, 0.0, 6.661)),
    elements=("B", "N", "B", "N"),
    coordinates_angstrom=((0.0, _A / 3**0.5, 1.66525), (_A / 2, _A / (2 * 3**0.5), 1.66525),
                          (_A / 2, _A / (2 * 3**0.5), 4.99575), (0.0, _A / 3**0.5, 4.99575)))


def off_site(structure: PeriodicStructure) -> PeriodicStructure:
    """The structure with its first atom moved by (0.05, -0.03, 0.02) Å, so that its forces and
    stress are not zero by symmetry."""
    xyz = np.array(structure.coordinates_angstrom)
    xyz[0] += (0.05, -0.03, 0.02)
    return structure.moved(xyz)


# Magnesium oxide's primitive rock-salt cell at a = 4.21 Å.
MGO = PeriodicStructure(
    name="MgO",
    lattice_vectors_angstrom=((0.0, 2.105, 2.105), (2.105, 0.0, 2.105), (2.105, 2.105, 0.0)),
    elements=("Mg", "O"), coordinates_angstrom=((0.0, 0.0, 0.0), (2.105, 2.105, 2.105)))


# Aluminium nitride in the zinc-blende structure: a polar solid whose nitrogen needs a mesh with 6
# times the points of silicon's. The tests only compare the two devices on it.
ALN = PeriodicStructure(
    name="AlN",
    lattice_vectors_angstrom=((0.0, 2.19, 2.19), (2.19, 0.0, 2.19), (2.19, 2.19, 0.0)),
    elements=("Al", "N"), coordinates_angstrom=((0.0, 0.0, 0.0), (1.095, 1.095, 1.095)))

# Silicon carbide in the zinc-blende structure, for the hybrids, whose cost on the CPU grows faster
# with the mesh.
SIC = PeriodicStructure(
    name="SiC",
    lattice_vectors_angstrom=((0.0, 2.174, 2.174), (2.174, 0.0, 2.174), (2.174, 2.174, 0.0)),
    elements=("Si", "C"), coordinates_angstrom=((0.0, 0.0, 0.0), (1.087, 1.087, 1.087)))


def _urea() -> PeriodicStructure:
    """A urea crystal in its space group P-42_1m, close to the measured structure. The tests only
    compare the two devices on it, so it is not reference data."""
    a, c = 5.565, 4.684
    sites = [("C", 0.0, 0.5, 0.3260), ("O", 0.0, 0.5, 0.5953), ("N", 0.1459, 0.6459, 0.1766),
             ("H", 0.2575, 0.7575, 0.2827), ("H", 0.1441, 0.6441, -0.0380)]
    operations = [lambda x, y, z: (x, y, z), lambda x, y, z: (-x, -y, z),
                  lambda x, y, z: (y, -x, -z), lambda x, y, z: (-y, x, -z)]
    atoms: list[tuple[str, tuple[float, ...]]] = []
    for element, *site in sites:
        for operation in operations:
            f = tuple(round(v % 1.0, 6) for v in operation(*site))
            if (element, f) not in atoms:
                atoms.append((element, f))
    return PeriodicStructure(
        name="urea", lattice_vectors_angstrom=((a, 0, 0), (0, a, 0), (0, 0, c)),
        elements=tuple(e for e, _ in atoms),
        coordinates_angstrom=tuple((a * x, a * y, c * z) for _, (x, y, z) in atoms))


UREA = _urea()

# A boron nitride monolayer with 12 Å of vacuum along c.
BN_LAYER = PeriodicStructure(
    name="BN layer", periodic=(True, True, False),
    lattice_vectors_angstrom=((_A, 0.0, 0.0), (-_A / 2, _A * 0.8660254037844386, 0.0),
                              (0.0, 0.0, 12.0)),
    elements=("B", "N"),
    coordinates_angstrom=((0.0, _A / 3**0.5, 6.0), (_A / 2, _A / (2 * 3**0.5), 6.0)))

# Zinc sulfide in the zinc-blende structure, whose zinc has 3d electrons and f functions.
ZNS = PeriodicStructure(
    name="ZnS",
    lattice_vectors_angstrom=((0.0, 2.705, 2.705), (2.705, 0.0, 2.705), (2.705, 2.705, 0.0)),
    elements=("Zn", "S"), coordinates_angstrom=((0.0, 0.0, 0.0), (1.3525, 1.3525, 1.3525)))

# Lithium fluoride with fluorine first, the atom that off_site moves.
LIF = PeriodicStructure(
    name="LiF",
    lattice_vectors_angstrom=((0.0, 2.01, 2.01), (2.01, 0.0, 2.01), (2.01, 2.01, 0.0)),
    elements=("F", "Li"), coordinates_angstrom=((0.0, 0.0, 0.0), (2.01, 2.01, 2.01)))

# The GPU-against-CPU cases: name -> (structure, [periodic] settings). The CPU values are in
# tests/fixtures/periodic/<name>.json, which scripts/periodic_reference.py writes on a computer
# with the CPU engine. Γ, a zone-boundary point and a general point test the bands.
SEMILOCAL_CASES = {
    "silicon": (off_site(SILICON), {"kmesh": (3, 3, 3)}),
    "silicon-pbesol": (off_site(SILICON), {"kmesh": (3, 3, 3), "method": "pbesol-d3bj"}),
    "aln": (off_site(ALN), {"kmesh": (3, 3, 3)}),
    "hbn": (off_site(HBN), {"kmesh": (3, 3, 1)}),
    "urea": (off_site(UREA), {"kmesh": (2, 2, 2)}),
    "bn-layer": (off_site(BN_LAYER), {"kmesh": (3, 3, 1)}),
    "aluminium": (off_site(ALUMINIUM), {"kmesh": (3, 3, 3), "smearing": True}),
    "mgo": (off_site(MGO), {"kmesh": (2, 2, 2)}),
    "lif": (off_site(LIF), {"kmesh": (2, 2, 2)}),
    "zns": (off_site(ZNS), {"kmesh": (2, 2, 2)}),
}
HYBRID_CASES = {f"{name}-{method}": (structure, method, {"kmesh": (2, 2, 2)})
                for name, structure in (("silicon", SILICON), ("sic", SIC))
                for method in ("hse06", "pbe0")}

# Magnetic crystals. Hydrogen atoms far apart keep one unpaired electron each, which makes the
# cheapest magnetic insulator there is, and the second atom is off its site, so that no force and
# no stress component is zero by symmetry. Nobody has made this crystal; it is not reference data.
HYDROGEN = PeriodicStructure(
    name="hydrogen atoms",
    lattice_vectors_angstrom=((3.4, 0.0, 0.0), (0.05, 3.4, 0.0), (0.0, 0.03, 3.5)),
    elements=("H", "H"), coordinates_angstrom=((0.0, 0.0, 0.0), (1.80, 1.67, 1.74)))
FERRO = StartingMoments(atom_moments=(1.0, 1.0))
ANTI = StartingMoments(atom_moments=(1.0, -1.0))
# One atom of body-centred cubic iron at a = 2.87 Å.
IRON = PeriodicStructure(
    name="iron",
    lattice_vectors_angstrom=((-1.435, 1.435, 1.435), (1.435, -1.435, 1.435),
                              (1.435, 1.435, -1.435)),
    elements=("Fe",), coordinates_angstrom=((0.0, 0.0, 0.0),))
# Nickel oxide at a = 4.17 Å in the cell of two formula units whose nickel planes along (111) can
# point in turn up and down.
NICKEL_OXIDE = PeriodicStructure(
    name="NiO",
    lattice_vectors_angstrom=((4.17, 2.085, 2.085), (2.085, 4.17, 2.085), (2.085, 2.085, 4.17)),
    elements=("Ni", "Ni", "O", "O"),
    coordinates_angstrom=((0.0, 0.0, 0.0), (4.17, 4.17, 4.17), (2.085, 2.085, 2.085),
                          (6.255, 6.255, 6.255)))
# The GPU-against-CPU cases of magnetic crystals: name -> (structure, moments, settings).
MAGNETIC_CASES = {
    "hydrogen-ferromagnetic": (HYDROGEN, FERRO, {"kmesh": (2, 2, 2)}),
    "hydrogen-antiferromagnetic": (HYDROGEN, ANTI, {"kmesh": (2, 2, 2)}),
    "iron": (IRON, StartingMoments(atom_moments=(2.0,)), {"kmesh": (3, 3, 3), "smearing": True}),
    "nickel-oxide": (off_site(NICKEL_OXIDE), StartingMoments(atom_moments=(2.0, -2.0, 0.0, 0.0)),
                     {"kmesh": (2, 2, 2)}),
}
BAND_KPOINTS = ((0.0, 0.0, 0.0), (0.5, 0.0, 0.5), (0.13, 0.21, 0.37))
CASE_SETTINGS = {"method": "pbe-d3bj", "scf_conv_tol": 1e-9}


# A made-up result with every part, for the tests of what reads a result. No engine computed it.
EDGES = BandEdges(vbm_ev=6.4, vbm_kpoint=(0, 0, 0), cbm_ev=7.1, cbm_kpoint=(0.5, 0, 0.5),
                  gap_ev=0.7, direct=False)
DOS = Dos(energies_ev=(5.4, 6.4, 7.4), total=(1.0, 2.0, 0.5),
          per_element={"Si": (1.0, 2.0, 0.5)}, broadening_ev=0.1)
BANDS = BandPath(labels=("G", "X", "U", "K"), label_positions=(0.0, 1.0, 1.0, 1.5),
                 distances=(0.0, 0.5, 1.0, 1.5),
                 energies_ev=((6.4, 9.0), (6.0, 8.0), (5.0, 7.0), (5.2, 7.4)))


def spin_parts(dos: Dos, up: float) -> dict[str, SpinDos]:
    """The parts of a density of states that hold this share of it, and the rest."""
    return {name: SpinDos(total=tuple(share * x for x in dos.total), per_element={
        e: tuple(share * x for x in curve) for e, curve in dos.per_element.items()})
        for name, share in (("spin_up", up), ("spin_down", 1 - up))}


def magnetic_result(start, final, structure=NICKEL_OXIDE, order=None, request=None,
                    **fields) -> PeriodicResult:
    """A made-up result of a magnetic crystal that started and ended with these atom moments. No
    engine computed it."""
    moments = StartingMoments(atom_moments=start, order=order)
    free = bool((request or {}).get("smearing"))
    found = Magnetism(
        starting_moments=start, order=order, total_moment_rule="free" if free else "fixed",
        total_moment=sum(final) if free else moments.total, atom_moments=final,
        spin_up_edges=EDGES.model_copy(update={"gap_ev": 1.1, "cbm_ev": 7.5}),
        spin_down_edges=EDGES.model_copy(update={"gap_ev": 0.9, "vbm_ev": 6.2}))
    return periodic_result(structure, request, magnetism=found, starting=moments, **{
        "dos": DOS.model_copy(update=spin_parts(DOS, 0.75)), **fields})


def periodic_result(structure=SILICON, request=None, job_id="j1", starting=None,
                    **fields) -> PeriodicResult:
    r = resolve_periodic(PeriodicRequest(**(request or {})), structure, starting)
    now = datetime(2026, 12, 23, tzinfo=UTC)
    provenance = PeriodicProvenance(
        workbench_version="0.8.0", engine_versions={"pyscf": "2.15.1"},
        image=EngineImage(reference="qcw-engine:test", digest="sha256:" + "a" * 64),
        task=r.task, settings=r.settings, settings_band_gap=r.band_gap, device="cpu",
        pseudopotential="gth-pbe", basis=r.value("basis"), kmesh=r.value("kmesh"),
        pw_mesh=(27, 27, 27), density_fitting="FFTDF", smearing=r.value("smearing"),
        dropped_basis_functions=0, ase_version="3.30.0", spglib_version="2.8.0",
        structure_hash=structure.content_hash, target="local", route="cli", actor=None,
        started_at=now, finished_at=now)
    lattice = structure.lattice_parameters()
    values = {
        "result_id": "r1", "job_id": job_id, "status": "completed",
        "phase": phase_of(structure), "energy_hartree": -7.84, "energy_per_atom_ev": -106.668634,
        "final_structure": structure, "lattice": lattice, "density_g_per_cm3": 2.329,
        "space_group_final": None if structure.is_slab else SpaceGroup(symbol="Fd-3m",
                                                                       number=227),
        "band_edges": EDGES, "dos": DOS, "scf_converged": True, "provenance": provenance}
    if r.task != "single-point":
        values |= {"relaxation_converged": True, "relaxation_trajectory": (
            RelaxationStep(step=1, energy_hartree=-7.83, max_force_ev_per_angstrom=0.4,
                           max_stress_gpa=5.0, lattice=lattice),
            RelaxationStep(step=2, energy_hartree=-7.84, max_force_ev_per_angstrom=0.01,
                           max_stress_gpa=0.04, lattice=lattice))}
    if r.bands:
        values["bands"] = BANDS
    if r.band_gap is not None:
        values["band_gap_step"] = BandGapStep(
            method=r.band_gap_method.name, settings=r.band_gap, energy_hartree=-7.77,
            band_edges=EDGES.model_copy(update={"gap_ev": 1.2, "cbm_ev": 7.6}),
            density_fitting="GDF", device="cpu", device_reason="the CPU was requested")
    return PeriodicResult(**{**values, **fields})
