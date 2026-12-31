"""Equations of state: the third-order Birch-Murnaghan fit and the measures ε and ν with which
Bosoni et al., Nat. Rev. Phys. 2024, 6, 45, compare two of them."""

import math
from dataclasses import dataclass

import numpy as np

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
    """The least-squares fit to energies in eV at volumes in Å³. In x = V^(-2/3) the equation is
    a cubic polynomial. Raises ValueError when the energies have no minimum inside the volumes."""
    v, e = np.asarray(volumes, float), np.asarray(energies, float)
    centre = v.mean() ** (-2 / 3)
    x = v ** (-2 / 3) / centre
    poly = np.poly1d(np.polyfit(x, e - e.min(), 3))
    first, second, third = poly.deriv(1), poly.deriv(2), poly.deriv(3)
    minima = [float(r.real) for r in np.atleast_1d(first.roots)
              if abs(r.imag) < 1e-12 and second(r.real) > 0 and x.min() <= r.real <= x.max()]
    if len(minima) != 1:
        raise ValueError("the energies have no minimum between the smallest and largest volume")
    x0 = minima[0]
    volume = (x0 * centre) ** (-3 / 2)
    # Derivatives with respect to V at the minimum, where dE/dx = 0; dx/dV = -2x/(3V).
    d2 = 4 / 9 * x0**2 * second(x0) / volume**2
    d3 = -(20 / 9 * x0**2 * second(x0) + 8 / 27 * x0**3 * third(x0)) / volume**3
    return EquationOfState(volume, volume * d2, -1 - volume * d3 / d2)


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
