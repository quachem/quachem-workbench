"""The QM/MM energy and gradient (QM/MM design, "The energy").

E = E_QM(embedded) + E_MM. QmmmModel places the link atoms and the embedding charges from the
coordinates of every atom, runs the embedded quantum region (qm.py) and the classical system
(mm.py), and carries every gradient back onto real atoms: a link atom's onto its Q1 and M1, an
RCD midpoint charge's onto its M1 and M2 (core/boundary.py).
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ...core.boundary import (
    EmbeddingCharges,
    add_link_gradients,
    balance_cut_residues,
    boundary_charges,
    distribute_charge_gradient,
    link_positions,
)
from ...core.protein import ProteinSystem
from ...core.qmmm import QmmmSetup, ResolvedQmmm, boundary_bonds, movable_atoms
from .mm import MmModel, apply_quantum_region, build_mm_system, mm_energy
from .qm import embedded_energy_and_gradients, embedded_scf, quantum_atoms


@dataclass(frozen=True)
class QmmmEnergyParts:
    """The energy and its parts in hartree."""

    total: float
    embedded_quantum: float
    classical: float
    classical_environment: float
    quantum_classical_lj: float
    boundary_bonded: float


@dataclass
class Evaluation:
    energy: float
    gradient: np.ndarray  # hartree/bohr, one row per atom of the system
    parts: QmmmEnergyParts
    mf: object
    links: np.ndarray  # ångström
    embedding: EmbeddingCharges


class QmmmModel:
    """One QM/MM setup on one system, ready to evaluate at any coordinates."""

    def __init__(self, system: ProteinSystem, setup: QmmmSetup, resolved: ResolvedQmmm,
                 device: str, prmtop: Path | None = None, mm: MmModel | None = None):
        self.system = system
        self.setup = setup
        self.resolved = resolved
        self.device = device
        self.quantum = list(setup.quantum_atoms)
        self.quantum_set = set(self.quantum)
        self.boundary = [(q, m) for q, m, _ in boundary_bonds(system, self.quantum_set)]
        self.ratio = float(resolved.value("link_ratio"))
        self.scheme = resolved.value("boundary_charges")
        self.neighbours = [[j for j, _ in row] for row in system.neighbours()]
        self.elements = [a.element for a in system.atoms]
        self.movable = movable_atoms(system, setup, resolved.value("movable_radius_angstrom"))
        base = mm if mm is not None else build_mm_system(system, prmtop)
        self.mm = apply_quantum_region(base, self.quantum)
        residue_of = [0] * len(system.atoms)
        for k, members in enumerate(system.residues()):
            for i in members:
                residue_of[i] = k
        self.charges = balance_cut_residues(base.charges, self.quantum_set, self.boundary,
                                            residue_of, system.formal_charges())
        self.coordinates = np.array([a.xyz for a in system.atoms], dtype=float)
        self._dm = None

    def evaluate(self, coords: np.ndarray) -> Evaluation:
        """The energy, its parts and the gradient on every atom at these coordinates
        (ångström)."""
        coords = np.asarray(coords, dtype=float)
        links = link_positions(coords, self.boundary, self.ratio)
        atoms = quantum_atoms(self.elements, coords, self.quantum, links, self.setup.charge,
                              self.setup.multiplicity)
        embedding = boundary_charges(self.charges, coords, self.quantum_set, self.boundary,
                                     self.neighbours, self.scheme)
        mf = embedded_scf(atoms, embedding.positions, embedding.charges,
                          self.resolved.calculation, self.device)
        e_qm, g_qm, g_charges = embedded_energy_and_gradients(mf, self._dm)
        self._dm = mf.make_rdm1()
        mm = mm_energy(self.mm, coords)
        gradient = mm.gradient.copy()
        nq = len(self.quantum)
        gradient[self.quantum] += g_qm[:nq]
        add_link_gradients(gradient, g_qm[nq:], self.boundary, self.ratio)
        gradient += distribute_charge_gradient(g_charges, embedding, len(coords))
        parts = QmmmEnergyParts(
            total=e_qm + mm.total, embedded_quantum=e_qm, classical=mm.total,
            classical_environment=mm.environment, quantum_classical_lj=mm.quantum_classical_lj,
            boundary_bonded=mm.boundary_bonded)
        return Evaluation(energy=parts.total, gradient=gradient, parts=parts, mf=mf, links=links,
                          embedding=embedding)

    def full_coordinates(self, movable_coords: np.ndarray) -> np.ndarray:
        """Every atom's coordinates, with the movable atoms at `movable_coords` (ångström)."""
        coords = self.coordinates.copy()
        coords[self.movable] = np.asarray(movable_coords, dtype=float).reshape(-1, 3)
        return coords

    def energy_and_gradient(self, movable_coords: np.ndarray
                            ) -> tuple[float, np.ndarray, QmmmEnergyParts]:
        """The energy in hartree, the gradient on the movable atoms only (hartree/bohr) and the
        energy's parts, with the fixed atoms at their coordinates in the system."""
        result = self.evaluate(self.full_coordinates(movable_coords))
        return result.energy, result.gradient[self.movable], result.parts
