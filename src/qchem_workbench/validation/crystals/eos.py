"""The measures ε and ν with which Bosoni et al., Nat. Rev. Phys. 2024, 6, 45, compare two
equations of state."""

import math
from dataclasses import dataclass

import numpy as np

from ...core.eos import EV_PER_ANGSTROM3_TO_GPA, fit_birch_murnaghan
from ...core.units import HARTREE_TO_EV

# The range of volumes the measures compare, around the mean of the two equilibrium volumes.
RANGE = 0.06
NU_WEIGHTS = (1.0, 1 / 20, 1 / 400)


@dataclass(frozen=True)
class EquationOfState:
    volume: float  # Å³
    bulk_modulus: float  # eV/Å³
    bulk_derivative: float

    def energy(self, volume):
        """The energy in eV above the minimum."""
        r = (self.volume / np.asarray(volume, float)) ** (2 / 3)
        return 9 / 16 * self.bulk_modulus * self.volume * (
            (r - 1) ** 3 * self.bulk_derivative + (r - 1) ** 2 * (6 - 4 * r))


def fit(volumes, energies) -> EquationOfState:
    """The workbench's own fit (core/eos.py) to energies in eV at volumes in Å³."""
    found = fit_birch_murnaghan(volumes, [e / HARTREE_TO_EV for e in energies])
    return EquationOfState(found.v0_angstrom3, found.b0_gpa / EV_PER_ANGSTROM3_TO_GPA, found.b1)


def epsilon(a: EquationOfState, b: EquationOfState) -> float:
    """The root-mean-square difference of the two curves over the volume range, divided by the
    geometric mean of their standard deviations there."""
    middle = (a.volume + b.volume) / 2
    nodes, weights = np.polynomial.legendre.leggauss(40)
    volumes, weights = middle * (1 + RANGE * nodes), weights / 2
    ea, eb = a.energy(volumes), b.energy(volumes)

    def variance(e) -> float:
        return float(weights @ (e - weights @ e) ** 2)

    return math.sqrt(float(weights @ (ea - eb) ** 2) / math.sqrt(variance(ea) * variance(eb)))


def nu(a: EquationOfState, b: EquationOfState) -> float:
    """The length of the weighted relative differences of the three parameters, in percent."""
    pairs = ((a.volume, b.volume), (a.bulk_modulus, b.bulk_modulus),
             (a.bulk_derivative, b.bulk_derivative))
    return 100 * math.sqrt(sum((w * 2 * (x - y) / (x + y)) ** 2
                               for w, (x, y) in zip(NU_WEIGHTS, pairs, strict=True)))
