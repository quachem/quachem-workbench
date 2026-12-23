# src/qchem_workbench/core/kinetics.py
"""Barrier, rate and quasi-RRHO arithmetic for reaction sets (pure functions, no engine).

R, k_B and h are exact in the SI since 2019 (CODATA 2018 lists the same values); c is exact.
Quasi-RRHO after Grimme, Chem. Eur. J. 2012, 18, 9955: the vibrational entropy of each real
mode is interpolated between a harmonic oscillator and a free rotor with the weight
w = 1 / (1 + (w0/w)^alpha), w0 = 100 cm^-1, alpha = 4, and the rotor's moment of inertia is
limited by B_av = 1e-44 kg m^2 (provisional; docs/decisions.md, "Reaction sets"). The interface
computes the same values in web/app/src/chem/reaction.ts, and both read
tests/fixtures/barrier-arithmetic.json.
"""

import math
from collections.abc import Sequence

R_J_PER_MOL_K = 8.314462618
K_B = 1.380649e-23
H_PLANCK = 6.62607015e-34
C_LIGHT = 299792458.0
HC_OVER_KB_CM_K = H_PLANCK * C_LIGHT / K_B * 100
B_AV_KG_M2 = 1e-44
QRRHO_W0_CM1 = 100.0
QRRHO_ALPHA = 4
STANDARD_CONCENTRATION_MOL_M3 = 1000.0  # 1 mol/L


def standard_state_shift_kj_mol(temperature_k: float, pressure_pa: float) -> float:
    """G(1 mol/L) - G(pressure_pa) of one ideal-gas species, in kJ/mol."""
    rt = R_J_PER_MOL_K * temperature_k
    return rt * math.log(STANDARD_CONCENTRATION_MOL_M3 * rt / pressure_pa) / 1000.0


def eyring_rate_per_s(delta_g_kj_mol: float, temperature_k: float, kappa: float = 1.0) -> float:
    return (
        kappa
        * K_B
        * temperature_k
        / H_PLANCK
        * math.exp(-delta_g_kj_mol * 1000.0 / (R_J_PER_MOL_K * temperature_k))
    )


def half_life_s(rate_per_s: float) -> float:
    return math.log(2.0) / rate_per_s


def wigner_kappa(imaginary_cm1: float, temperature_k: float) -> float:
    u = HC_OVER_KB_CM_K * abs(imaginary_cm1) / temperature_k
    return 1.0 + u * u / 24.0


def harmonic_entropy_j_mol_k(frequency_cm1: float, temperature_k: float) -> float:
    x = HC_OVER_KB_CM_K * frequency_cm1 / temperature_k
    return R_J_PER_MOL_K * (x / math.expm1(x) - math.log(1.0 - math.exp(-x)))


def free_rotor_entropy_j_mol_k(frequency_cm1: float, temperature_k: float) -> float:
    nu = frequency_cm1 * 100.0 * C_LIGHT
    mu = H_PLANCK / (8.0 * math.pi**2 * nu)
    mu_eff = mu * B_AV_KG_M2 / (mu + B_AV_KG_M2)
    return R_J_PER_MOL_K * (
        0.5 + math.log(math.sqrt(8.0 * math.pi**3 * mu_eff * K_B * temperature_k / H_PLANCK**2))
    )


def qrrho_weight(frequency_cm1: float) -> float:
    return 1.0 / (1.0 + (QRRHO_W0_CM1 / frequency_cm1) ** QRRHO_ALPHA)


def qrrho_entropy_correction_j_mol_k(
    frequencies_cm1: Sequence[float], temperature_k: float
) -> float:
    total = 0.0
    for f in frequencies_cm1:
        if f <= 0:
            continue  # an imaginary mode has no vibrational entropy at a saddle point
        w = qrrho_weight(f)
        s_v = harmonic_entropy_j_mol_k(f, temperature_k)
        total += w * s_v + (1.0 - w) * free_rotor_entropy_j_mol_k(f, temperature_k) - s_v
    return total
