"""The UV-Vis spectrum from computed states: unit conversions, Gaussian broadening on the
energy axis into the molar absorption coefficient, band matching and the CSV export.

web/app/src/chem/uvvis.ts implements the same arithmetic for the interface, and both are tested
against tests/fixtures/uvvis-spectrum.json.

Sources: hc and e/(hc) are exact from the SI definitions of h, c and e. The relation
f = 4.319e-9 * integral(epsilon d nu~), epsilon in L mol-1 cm-1 and nu~ in cm-1, follows from the
definition of the oscillator strength in Hilborn, Am. J. Phys. 1982, 50, 982 (Eqs. 35 and 36 of the
2002 revision); the constant is 1000 ln 10 / (N_A pi r_e) with CODATA 2022 values.
The 0.3 eV width, the 0.01 matching threshold and the 190 to 800 nm window are provisional
display choices (docs/decisions.md, "UV-Vis display defaults").
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

HC_EV_NM = 1239.8419843320026
EV_TO_CM1 = 8065.543937349211
N_A = 6.02214076e23
R_E_CM = 2.8179403205e-13
F_PER_EPSILON_INTEGRAL = 1000 * math.log(10) / (N_A * math.pi * R_E_CM)
DEFAULT_FWHM_EV = 0.3
DEFAULT_WINDOW_NM = (190.0, 800.0)
MIN_MATCH_F = 0.01
_FWHM_TO_SIGMA = 1 / (2 * math.sqrt(2 * math.log(2)))


def ev_to_nm(e: float) -> float:
    if not e > 0:
        raise ValueError("the energy must be positive, in eV")
    return HC_EV_NM / e


def nm_to_ev(nm: float) -> float:
    if not nm > 0:
        raise ValueError("the wavelength must be positive, in nm")
    return HC_EV_NM / nm


def ev_to_cm1(e: float) -> float:
    return e * EV_TO_CM1


@dataclass(frozen=True)
class UvVisDisplay:
    """How a spectrum is drawn from the computed states: the Gaussian full width at half maximum
    and a uniform energy shift, both in eV. The methods paragraph states both."""

    fwhm_ev: float = DEFAULT_FWHM_EV
    shift_ev: float = 0.0


@dataclass(frozen=True)
class Stick:
    energy_ev: float
    f: float


def epsilon_at(energy_ev: float, sticks: Sequence[Stick], fwhm_ev: float,
               shift_ev: float = 0.0) -> float:
    if not fwhm_ev > 0:
        raise ValueError("the broadening width must be a positive number of eV")
    sigma_ev = fwhm_ev * _FWHM_TO_SIGMA
    sigma_cm1 = ev_to_cm1(sigma_ev)
    total = 0.0
    for s in sticks:
        peak = s.f / (F_PER_EPSILON_INTEGRAL * sigma_cm1 * math.sqrt(2 * math.pi))
        d = energy_ev - (s.energy_ev + shift_ev)
        total += peak * math.exp(-d * d / (2 * sigma_ev * sigma_ev))
    return total


def curve_nm(sticks: Sequence[Stick], fwhm_ev: float, shift_ev: float,
             from_nm: float = DEFAULT_WINDOW_NM[0], to_nm: float = DEFAULT_WINDOW_NM[1],
             step_nm: float = 1.0) -> tuple[list[float], list[float]]:
    if not step_nm > 0:
        raise ValueError("the step must be positive, in nm")
    if not from_nm > 0:
        raise ValueError("the first wavelength must be positive, in nm")
    n = int(round((to_nm - from_nm) / step_nm))
    x = [from_nm + i * step_nm for i in range(n + 1)]
    return x, [epsilon_at(nm_to_ev(w), sticks, fwhm_ev, shift_ev) for w in x]


@dataclass(frozen=True)
class BandMatch:
    measured_nm: float
    state_index: int | None
    difference_ev: float | None
    difference_nm: float | None


def match_bands(measured_nm: Sequence[float], sticks: Sequence[Stick],
                min_f: float = MIN_MATCH_F, shift_ev: float = 0.0) -> list[BandMatch]:
    out = []
    for nm in measured_nm:
        target = nm_to_ev(nm)
        best = min((i for i, s in enumerate(sticks) if s.f >= min_f),
                   key=lambda i: abs(sticks[i].energy_ev + shift_ev - target), default=None)
        if best is None:
            out.append(BandMatch(nm, None, None, None))
            continue
        e = sticks[best].energy_ev + shift_ev
        out.append(BandMatch(nm, best, e - target, ev_to_nm(e) - nm))
    return out


def _g(x: float) -> str:
    return f"{x:.10g}"


def uvvis_csv(sticks: Sequence[Stick], fwhm_ev: float, shift_ev: float, *,
              header: Sequence[str]) -> str:
    lines = [f"# {h}" for h in header]
    lines.append(f"# Gaussian broadening, FWHM {_g(fwhm_ev)} eV, on the energy axis")
    lines.append(f"# Uniform energy shift {_g(shift_ev)} eV (an empirical adjustment)"
                 if shift_ev else "# No energy shift")
    lines.append("wavelength_nm,energy_ev,epsilon_l_per_mol_cm")
    x, y = curve_nm(sticks, fwhm_ev, shift_ev)
    lines += [f"{w:.1f},{nm_to_ev(w):.6f},{v:.6g}" for w, v in zip(x, y, strict=True)]
    return "\n".join(lines) + "\n"


def jcamp_xydata(x: Sequence[float], y: Sequence[float], x_places: int) -> list[str]:
    """The ##FIRSTX to ##XYDATA lines of an equally spaced curve in JCAMP-DX 4.24 (McDonald and
    Wilks, Appl. Spectrosc. 1988, 42, 151): one X and one Y per line, in plain numbers (AFFN),
    so any reader of the format reads the table without decompressing it. ##DELTAX is the
    spacing of the equally spaced abscissa that strict readers expect with (X++(Y..Y))."""
    return [f"##FIRSTX={x[0]:.{x_places}f}", f"##LASTX={x[-1]:.{x_places}f}",
            f"##DELTAX={x[1] - x[0]:.{x_places}f}", f"##NPOINTS={len(x)}",
            f"##FIRSTY={y[0]:.6g}", "##XYDATA=(X++(Y..Y))",
            *(f"{a:.{x_places}f} {b:.6g}" for a, b in zip(x, y, strict=True))]


def uvvis_jcamp(sticks: Sequence[Stick], fwhm_ev: float, shift_ev: float, *, title: str,
                comments: Sequence[str]) -> str:
    """The broadened spectrum as JCAMP-DX: wavelength in nm against ε in L mol-1 cm-1 from 190 to
    800 nm in 1 nm steps. The width and the shift are stated in the ##$QCW BROADENING and
    ##$QCW SHIFT labels and in comment lines, so a reader that skips either still sees them."""
    x, y = curve_nm(sticks, fwhm_ev, shift_ev)
    shift_line = (f"$$ Uniform energy shift {_g(shift_ev)} eV (an empirical adjustment)"
                  if shift_ev else "$$ No energy shift")
    return "\n".join([
        f"##TITLE={' '.join(title.split())}",
        "##JCAMP-DX=4.24",
        "##DATA TYPE=UV/VIS SPECTRUM",
        "##ORIGIN=Quachem Workbench (computed vertical excitations, broadened)",
        "##OWNER=",
        *(f"$$ {' '.join(c.split())}" for c in comments),
        f"$$ Gaussian broadening, FWHM {_g(fwhm_ev)} eV, on the energy axis",
        shift_line,
        f"##$QCW BROADENING={_g(fwhm_ev)} eV",
        f"##$QCW SHIFT={_g(shift_ev)} eV",
        "##XUNITS=NANOMETERS",
        "##YUNITS=MOLAR ABSORPTIVITY",
        "##XFACTOR=1",
        "##YFACTOR=1",
        *jcamp_xydata(x, y, 1),
        "##END=",
    ]) + "\n"
