"""The third-order Birch-Murnaghan equation of state, fitted to energies at several volumes."""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from .units import HARTREE_TO_EV

# 1 eV/Å³ in GPa: the elementary charge of the SI (exact) times 1e21.
EV_PER_ANGSTROM3_TO_GPA = 160.2176634
MIN_POINTS = 5


@dataclass(frozen=True)
class EosFit:
    """The equilibrium volume, the energy there, the bulk modulus and its pressure derivative."""

    v0_angstrom3: float
    e0_hartree: float
    b0_gpa: float
    b1: float


def fit_birch_murnaghan(volumes_angstrom3: Sequence[float],
                        energies_hartree: Sequence[float]) -> EosFit:
    """The least-squares fit. In x = V^(-2/3) the equation is a cubic polynomial, so the fit is
    linear and needs no starting guess, as in Lejaeghere et al., Science 2016, 351, aad3000, and
    Bosoni et al., Nat. Rev. Phys. 2024, 6, 45. Raises ValueError for fewer than 5 different
    volumes and when the curve has no minimum between the smallest and the largest volume."""
    v = np.asarray(volumes_angstrom3, float)
    e = np.asarray(energies_hartree, float)
    if v.ndim != 1 or v.shape != e.shape:
        raise ValueError("an equation of state needs one energy for each volume")
    if not (np.isfinite(v).all() and np.isfinite(e).all() and (v > 0).all()):
        raise ValueError("an equation of state needs finite energies and positive volumes")
    if len(np.unique(v)) < MIN_POINTS:
        raise ValueError(f"an equation of state needs at least {MIN_POINTS} different volumes")
    # x is scaled to about 1 and the energies are shifted, which keeps the fit well conditioned.
    centre = v.mean() ** (-2 / 3)
    x = v ** (-2 / 3) / centre
    curve = np.poly1d(np.polyfit(x, e - e.min(), 3))
    first, second, third = curve.deriv(1), curve.deriv(2), curve.deriv(3)
    minima = [float(r.real) for r in np.atleast_1d(first.roots)
              if abs(r.imag) < 1e-12 and second(r.real) > 0 and x.min() <= r.real <= x.max()]
    if len(minima) != 1:
        raise ValueError("the energies have no minimum between the smallest and largest volume")
    x0 = minima[0]
    v0 = (x0 * centre) ** (-3 / 2)
    # Derivatives with respect to V at the minimum, where dE/dx = 0; dx/dV = -2x/(3V).
    d2 = 4 / 9 * x0**2 * second(x0) / v0**2
    d3 = -(20 / 9 * x0**2 * second(x0) + 8 / 27 * x0**3 * third(x0)) / v0**3
    return EosFit(v0_angstrom3=float(v0), e0_hartree=float(curve(x0) + e.min()),
                  b0_gpa=float(v0 * d2 * HARTREE_TO_EV * EV_PER_ANGSTROM3_TO_GPA),
                  b1=float(-1 - v0 * d3 / d2))
