"""The classical system of a QM/MM job in OpenMM (QM/MM design, "The energy").

build_mm_system() makes an OpenMM System from a ProteinSystem with Amber ff14SB or ff19SB and
TIP3P, or from the researcher's Amber topology, with no cutoff and no constraints, on OpenMM's
Reference platform (PLATFORM). apply_quantum_region() then takes the quantum region's own terms
out of it: the quantum atoms' charges become zero, every non-bonded pair of two quantum atoms is
excluded, and every bonded term whose atoms are all quantum is removed. What remains is E_MM:
the classical environment, the Lennard-Jones contact between quantum and classical atoms, and
the bonded terms that cross the boundary.

Ligand atoms, which the protein force field has no template for, get a template generated from
the ligand record: charge 0, their Sage van der Waals parameters (core/sage_vdw.py) and no bonded
terms, because a ligand without a topology lies wholly in the quantum region.
"""

import io
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ...core.protein import ProteinSystem
from ...core.units import BOHR_IN_ANGSTROM, HARTREE_TO_KJ_PER_MOL

# The OpenMM force field files of each choice (OpenMM 8.6.1, openmm/app/data).
FORCE_FIELD_FILES: dict[str, tuple[str, ...]] = {
    "amber-ff14sb-tip3p": ("amber14-all.xml", "amber14/tip3p.xml"),
    "amber-ff19sb-tip3p": ("amber19-all.xml", "amber19/tip3p.xml"),
}
# Force groups: the non-bonded force, the bonded terms wholly in the classical region, and the
# bonded terms that cross the boundary.
NONBONDED_GROUP, CLASSICAL_BONDED_GROUP, BOUNDARY_BONDED_GROUP = 0, 1, 2
_BONDED = ("HarmonicBondForce", "HarmonicAngleForce", "PeriodicTorsionForce",
           "CMAPTorsionForce")
# kJ/mol/nm -> hartree/bohr.
KJ_PER_NM_TO_HARTREE_PER_BOHR = BOHR_IN_ANGSTROM / 10 / HARTREE_TO_KJ_PER_MOL


@dataclass
class MmModel:
    system: object  # openmm.System
    topology: object  # openmm.app.Topology
    context: object  # openmm.Context
    charges: np.ndarray  # each particle's force-field charge, in e, before any change
    force_field_files: tuple[str, ...]
    quantum: frozenset[int] = frozenset()
    # Lennard-Jones parameters of each particle (sigma nm, epsilon kJ/mol) and the exceptions
    # that involve a quantum atom, for the quantum-classical Lennard-Jones component.
    sigma: np.ndarray = field(default_factory=lambda: np.zeros(0))
    epsilon: np.ndarray = field(default_factory=lambda: np.zeros(0))
    exceptions: dict[tuple[int, int], tuple[float, float]] = field(default_factory=dict)


def ligand_template_name(ligand) -> str:
    """The name of a ligand's generated template, unique within the system."""
    return f"qcw-{ligand.name}-{ligand.chain}{ligand.residue_number}"


def _ligand_template_xml(system: ProteinSystem) -> str:
    """An OpenMM force field file with one residue template per ligand: each atom has its own
    atom type with charge 0 and its Sage sigma and epsilon, and the template lists the ligand's
    bonds. The Amber files scale 1-4 pairs by 0.8333 and 0.5, and the file uses the same
    factors so OpenMM merges it into the same NonbondedForce."""
    from xml.sax.saxutils import quoteattr

    types, residues, nonbonded = [], [], []
    for ligand in system.ligands:
        members = system.ligand_atoms(ligand)
        if not ligand.vdw:
            raise ValueError(f"the ligand {ligand.name} has no van der Waals parameters; the "
                             "service assigns them when the job is submitted")
        names = {}
        atoms_xml = []
        for k, (index, vdw) in enumerate(zip(members, ligand.vdw, strict=True)):
            atom = system.atoms[index]
            type_name = f"qcw-{ligand.name}-{ligand.chain}{ligand.residue_number}-{k}"
            from openmm.app.element import Element

            mass = Element.getBySymbol(atom.element).mass._value
            types.append(f'<Type name={quoteattr(type_name)} class={quoteattr(type_name)} '
                         f'element={quoteattr(atom.element)} mass="{mass}"/>')
            atoms_xml.append(f'<Atom name={quoteattr(atom.name)} type={quoteattr(type_name)} '
                             'charge="0"/>')
            nonbonded.append(f'<Atom type={quoteattr(type_name)} sigma="{vdw.sigma_nm!r}" '
                             f'epsilon="{vdw.epsilon_kj_per_mol!r}"/>')
            names[index] = atom.name
        bonds_xml = [f'<Bond atomName1={quoteattr(names[a])} atomName2={quoteattr(names[b])}/>'
                     for a, b, _ in system.bonds if a in names and b in names]
        external = [f'<ExternalBond atomName={quoteattr(names[a if a in names else b])}/>'
                    for a, b, _ in system.bonds if (a in names) != (b in names)]
        residues.append(f'<Residue name={quoteattr(ligand_template_name(ligand))}>'
                        + "".join(atoms_xml)
                        + "".join(bonds_xml) + "".join(external) + "</Residue>")
    return ("<ForceField><AtomTypes>" + "".join(types) + "</AtomTypes><Residues>"
            + "".join(residues) + '</Residues><NonbondedForce coulomb14scale="0.8333333333333334"'
            ' lj14scale="0.5"><UseAttributeFromResidue name="charge"/>' + "".join(nonbonded)
            + "</NonbondedForce></ForceField>")


def _ligand_matcher(system: ProteinSystem, files: tuple[str, ...]):
    """An OpenMM template matcher that gives each ligand residue its own generated template,
    and every other residue the template the force field's own files match, so a generated
    template never claims a standard residue whose atoms and bonds it happens to share (a
    water-shaped ligand and water, for example). It uses ForceField._getResidueTemplateMatches
    of the pinned OpenMM 8.6.1 (tests/engine/test_engine_qmmm_mm.py covers it)."""
    from openmm import app

    plain = app.ForceField(*files)
    ligands = {(ligand.name, ligand.chain, str(ligand.residue_number)):
               ligand_template_name(ligand) for ligand in system.ligands}

    def matcher(forcefield, residue, bonded_to_atom, ignore_external_bonds,
                ignore_extra_particles):
        name = ligands.get((residue.name, residue.chain.id, residue.id))
        if name is not None:
            return forcefield._templates[name]
        template, _ = plain._getResidueTemplateMatches(
            residue, bonded_to_atom, ignoreExternalBonds=ignore_external_bonds,
            ignoreExtraParticles=ignore_extra_particles)
        return template

    return matcher


def topology_of(system: ProteinSystem):
    """An OpenMM Topology with the record's chains, residues, atoms and bonds, in record order,
    and the positions in nm."""
    from openmm import Vec3, unit
    from openmm.app import Element, Topology

    topology = Topology()
    chains: dict[str, object] = {}
    atoms = []
    for members in system.residues():
        first = system.atoms[members[0]]
        chain = chains.get(first.chain)
        if chain is None:
            chain = chains[first.chain] = topology.addChain(first.chain)
        residue = topology.addResidue(first.residue, chain, str(first.residue_number),
                                      first.insertion_code)
        for i in members:
            a = system.atoms[i]
            atoms.append(topology.addAtom(a.name, Element.getBySymbol(a.element), residue))
    for a, b, _ in system.bonds:
        topology.addBond(atoms[a], atoms[b])
    positions = [Vec3(*(c / 10 for c in a.xyz)) for a in system.atoms] * unit.nanometer
    return topology, positions


# OpenMM's Reference platform computes in double precision. The CPU platform's energy of a
# 20,001-atom TIP3P water box without cutoff differed from it by 16.6 kJ/mol, and on the capped
# alanine fixture its energy differences disagreed with its forces by 3.5e-6 hartree/bohr, where
# the Reference platform agrees to 4e-10 (docs/evidence/2026-12-08-qmmm-probe). A QM/MM energy
# difference is read in kJ/mol, so the classical part runs on the Reference platform; one energy
# and force evaluation of 20,001 atoms took 11 s.
PLATFORM = "Reference"


def _context(openmm_system, positions):
    import openmm

    platform = openmm.Platform.getPlatformByName(PLATFORM)
    integrator = openmm.VerletIntegrator(0.001)
    context = openmm.Context(openmm_system, integrator, platform)
    context.setPositions(positions)
    return context


def build_mm_system(system: ProteinSystem, prmtop: Path | None = None) -> MmModel:
    """The classical system with every atom of the record, in record order."""
    import openmm
    from openmm import app

    if system.force_field.name == "amber-prmtop":
        if prmtop is None:
            raise ValueError("an amber-prmtop system needs its topology file")
        topology_file = app.AmberPrmtopFile(str(prmtop))
        names = [a.name for a in topology_file.topology.atoms()]
        if names != [a.name for a in system.atoms]:
            raise ValueError("the topology file's atoms do not match the system's atoms in "
                             "number, order or name")
        topology = topology_file.topology
        openmm_system = topology_file.createSystem(nonbondedMethod=app.NoCutoff,
                                                   constraints=None, rigidWater=False)
        _, positions = topology_of(system)
        files = (prmtop.name,)
    else:
        files = FORCE_FIELD_FILES[system.force_field.name]
        forcefield = app.ForceField(*files)
        if system.ligands:
            forcefield.loadFile(io.StringIO(_ligand_template_xml(system)))
            forcefield.registerTemplateMatcher(_ligand_matcher(system, files))
        topology, positions = topology_of(system)
        openmm_system = forcefield.createSystem(topology, nonbondedMethod=app.NoCutoff,
                                                constraints=None, rigidWater=False,
                                                removeCMMotion=False)
    for i in reversed(range(openmm_system.getNumForces())):
        if isinstance(openmm_system.getForce(i), openmm.CMMotionRemover):
            openmm_system.removeForce(i)
    nonbonded = _nonbonded(openmm_system)
    charges = np.array([nonbonded.getParticleParameters(i)[0]._value
                        for i in range(openmm_system.getNumParticles())])
    for force in openmm_system.getForces():
        force.setForceGroup(NONBONDED_GROUP if force is nonbonded else CLASSICAL_BONDED_GROUP)
    context = _context(openmm_system, positions)
    return MmModel(system=openmm_system, topology=topology, context=context, charges=charges,
                   force_field_files=files)


def _nonbonded(openmm_system):
    import openmm

    found = [f for f in openmm_system.getForces() if isinstance(f, openmm.NonbondedForce)]
    if len(found) != 1:
        raise ValueError(f"the classical system has {len(found)} NonbondedForce objects, not 1")
    return found[0]


def _split_bonded(force, quantum: frozenset[int]):
    """Copies of a bonded force: the terms wholly classical, and the terms that cross the
    boundary. Terms whose atoms are all quantum are left out of both."""
    import openmm

    name = type(force).__name__
    classical, boundary = type(force)(), type(force)()

    def place(atoms):
        inside = sum(a in quantum for a in atoms)
        if inside == len(atoms):
            return None
        return boundary if inside else classical

    if name == "HarmonicBondForce":
        for k in range(force.getNumBonds()):
            a, b, length, kb = force.getBondParameters(k)
            if (target := place((a, b))) is not None:
                target.addBond(a, b, length, kb)
    elif name == "HarmonicAngleForce":
        for k in range(force.getNumAngles()):
            a, b, c, angle, ka = force.getAngleParameters(k)
            if (target := place((a, b, c))) is not None:
                target.addAngle(a, b, c, angle, ka)
    elif name == "PeriodicTorsionForce":
        for k in range(force.getNumTorsions()):
            a, b, c, d, n, phase, kt = force.getTorsionParameters(k)
            if (target := place((a, b, c, d))) is not None:
                target.addTorsion(a, b, c, d, n, phase, kt)
    elif name == "CMAPTorsionForce":
        for target in (classical, boundary):
            for m in range(force.getNumMaps()):
                size, energy = force.getMapParameters(m)
                target.addMap(size, energy)
        for k in range(force.getNumTorsions()):
            m, *atoms = force.getTorsionParameters(k)
            if (target := place(tuple(atoms))) is not None:
                target.addTorsion(m, *atoms)
    else:  # pragma: no cover - the caller passes only the four bonded kinds
        raise ValueError(name)
    for f in (classical, boundary):
        if isinstance(f, openmm.Force):
            f.setUsesPeriodicBoundaryConditions(False)
    return classical, boundary


def apply_quantum_region(model: MmModel, quantum) -> MmModel:
    """A new MmModel whose energy is E_MM for this quantum region."""
    import openmm

    quantum = frozenset(int(i) for i in quantum)
    system = openmm.XmlSerializer.deserialize(openmm.XmlSerializer.serialize(model.system))
    nonbonded = _nonbonded(system)
    n = system.getNumParticles()
    sigma, epsilon = np.zeros(n), np.zeros(n)
    for i in range(n):
        charge, s, e = nonbonded.getParticleParameters(i)
        sigma[i], epsilon[i] = s._value, e._value
        if i in quantum:
            nonbonded.setParticleParameters(i, 0.0, s, e)
    exceptions: dict[tuple[int, int], tuple[float, float]] = {}
    existing = set()
    for k in range(nonbonded.getNumExceptions()):
        a, b, qq, s, e = nonbonded.getExceptionParameters(k)
        existing.add((min(a, b), max(a, b)))
        if a in quantum and b in quantum:
            nonbonded.setExceptionParameters(k, a, b, 0.0, s, 0.0)
        elif a in quantum or b in quantum:
            nonbonded.setExceptionParameters(k, a, b, 0.0, s, e)
            exceptions[(min(a, b), max(a, b))] = (s._value, e._value)
    ordered = sorted(quantum)
    for x, a in enumerate(ordered):
        for b in ordered[x + 1:]:
            if (a, b) not in existing:
                nonbonded.addException(a, b, 0.0, 1.0, 0.0)
    for i in reversed(range(system.getNumForces())):
        force = system.getForce(i)
        if type(force).__name__ in _BONDED:
            classical, boundary = _split_bonded(force, quantum)
            system.removeForce(i)
            classical.setForceGroup(CLASSICAL_BONDED_GROUP)
            boundary.setForceGroup(BOUNDARY_BONDED_GROUP)
            system.addForce(classical)
            system.addForce(boundary)
    state = model.context.getState(getPositions=True)
    context = _context(system, state.getPositions())
    return MmModel(system=system, topology=model.topology, context=context,
                   charges=model.charges, force_field_files=model.force_field_files,
                   quantum=quantum, sigma=sigma, epsilon=epsilon, exceptions=exceptions)


@dataclass(frozen=True)
class MmEnergy:
    """E_MM and its parts in hartree, and the gradient in hartree/bohr, one row per atom."""

    total: float
    environment: float
    quantum_classical_lj: float
    boundary_bonded: float
    gradient: np.ndarray


def _quantum_classical_lj(model: MmModel, xyz_nm: np.ndarray) -> float:
    """The Lennard-Jones energy between quantum and classical atoms in kJ/mol, with the force
    field's exceptions (1-2 and 1-3 pairs excluded, 1-4 pairs scaled) applied."""
    if not model.quantum:
        return 0.0
    q = np.array(sorted(model.quantum))
    c = np.array([i for i in range(len(xyz_nm)) if i not in model.quantum])
    if c.size == 0:
        return 0.0
    r = np.linalg.norm(xyz_nm[q][:, None] - xyz_nm[c][None], axis=-1)
    s = 0.5 * (model.sigma[q][:, None] + model.sigma[c][None])
    e = np.sqrt(model.epsilon[q][:, None] * model.epsilon[c][None])
    column = {int(j): k for k, j in enumerate(c)}
    row = {int(i): k for k, i in enumerate(q)}
    for (a, b), (es, ee) in model.exceptions.items():
        i, j = (a, b) if a in model.quantum else (b, a)
        s[row[i], column[j]] = es
        e[row[i], column[j]] = ee
    x6 = (s / r) ** 6
    return float(np.sum(4 * e * (x6 * x6 - x6)))


def mm_energy(model: MmModel, xyz_angstrom: np.ndarray) -> MmEnergy:
    """E_MM, its components and its gradient at these coordinates (ångström, record order)."""
    from openmm import unit

    xyz_nm = np.asarray(xyz_angstrom, dtype=float) / 10
    model.context.setPositions(xyz_nm * unit.nanometer)
    groups = {NONBONDED_GROUP, CLASSICAL_BONDED_GROUP, BOUNDARY_BONDED_GROUP}
    state = model.context.getState(getEnergy=True, getForces=True, groups=groups)
    total = state.getPotentialEnergy().value_in_unit(unit.kilojoule_per_mole)
    forces = state.getForces(asNumpy=True).value_in_unit(unit.kilojoule_per_mole / unit.nanometer)
    boundary = model.context.getState(getEnergy=True, groups={BOUNDARY_BONDED_GROUP}
                                      ).getPotentialEnergy().value_in_unit(
                                          unit.kilojoule_per_mole)
    lj = _quantum_classical_lj(model, xyz_nm)
    to_hartree = 1 / HARTREE_TO_KJ_PER_MOL
    if not math.isfinite(total):
        raise ValueError("the classical energy is not finite; check the structure for "
                         "overlapping atoms")
    return MmEnergy(total=total * to_hartree, environment=(total - lj - boundary) * to_hartree,
                    quantum_classical_lj=lj * to_hartree, boundary_bonded=boundary * to_hartree,
                    gradient=-np.asarray(forces) * KJ_PER_NM_TO_HARTREE_PER_BOHR)


def openmm_version() -> str:
    import openmm

    return openmm.version.short_version
