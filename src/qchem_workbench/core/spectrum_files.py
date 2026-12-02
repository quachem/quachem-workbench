"""A job's spectra as files: the broadened UV-Vis spectrum (CSV and JCAMP-DX), the table of
excited states (CSV) and the broadened IR spectrum (CSV and JCAMP-DX). GET /jobs/{job_id}/spectrum,
`qcw jobs spectrum` and the download for a paper write them with the width, shift and scale
factor saved with the job, and every file states them in its header.

A UV-Vis file is written only for a result whose UV-Vis step finished with states
(methods_text.finished_excited_states); asked for one of another result, the functions raise
NoSpectrum with the reason, so no caller writes an empty file.
"""

from collections.abc import Sequence

from .methods import BASIS_DISPLAY, UV_VIS_METHODS
from .methods_text import finished_excited_states
from .result import ExcitedStates, Result, is_stub
from .scale_factors import StartingFactor
from .setting import ResolvedSetting
from .spectrum import Stick, UvVisDisplay, jcamp_xydata, uvvis_csv, uvvis_jcamp
from .spectrum_match import GRID_FROM_CM1, GRID_STEP_CM1, GRID_TO_CM1, predicted_curve

STAND_IN_LINE = ("STAND-IN DATA: no calculation was run; these values must not be reported as "
                 "results.")
DEFAULT_IR_FWHM_CM1 = 10.0  # the IR tab's starting line width (web/app/src/chem/spectrum.ts)


class NoSpectrum(LookupError):
    """The result holds no data for the spectrum asked for."""


def _block(name: str, result: Result) -> ExcitedStates:
    block = finished_excited_states(result)
    if block is not None:
        return block
    if result.excited_states is None or not result.excited_states.states:
        reason = "it has no computed excited states"
    else:
        reason = "its UV-Vis step failed, so its excited states are incomplete"
    raise NoSpectrum(f"{name} has no UV-Vis spectrum: {reason}")


def uv_vis_level(block: ExcitedStates) -> str:
    """The UV-Vis step's method and basis set as researchers write them, such as
    CAM-B3LYP/def2-TZVP."""
    method = UV_VIS_METHODS[block.method]
    if method.basis_fixed:
        return method.display
    return f"{method.display}/{BASIS_DISPLAY.get(block.basis, block.basis)}"


def uv_vis_description(settings: dict[str, ResolvedSetting]) -> str:
    """A short plain description of a resolved UV-Vis step, such as "UV-Vis, 10 singlet states,
    CAM-B3LYP/def2-TZVP, in ethanol (IEF-PCM)". It is shown beside the job's ground-state
    calculation. The solvent is named as phase_label names it; a gas-phase step names none."""
    spin = settings["spin"].value
    kind = "singlet and triplet" if spin == "both" else spin
    reach = settings["min_wavelength_nm"].value
    states = (f"{kind} states down to {reach:g} nm" if reach is not None
              else f"{settings['states'].value} {kind} states")
    method = UV_VIS_METHODS[settings["method"].value]
    basis = settings["basis"].value
    level = (method.display if method.basis_fixed
             else f"{method.display}/{BASIS_DISPLAY.get(basis, basis)}")
    text = f"UV-Vis, {states}, {level}"
    solvent = settings["solvent"].value
    if solvent is not None:
        text += f", in {solvent} ({settings['solvent_model'].value})"
    return text


def phase_label(block: ExcitedStates) -> str:
    """Gas phase or the continuum model, with what the model leaves out."""
    if block.solvation is None:
        return ("gas phase; solvent effects and vibronic structure, which move measured band "
                "maxima, are not modelled")
    return (f"IEF-PCM ({block.solvation.solvent}); vibronic structure and specific interactions "
            "with the solvent, such as hydrogen bonds, are not modelled")


def _sticks(block: ExcitedStates) -> list[Stick]:
    return [Stick(st.energy_ev, st.oscillator_strength) for st in block.states]


def _stub_lines(result: Result) -> list[str]:
    return [STAND_IN_LINE] if is_stub(result) else []


def uv_vis_csv(name: str, result: Result, display: UvVisDisplay) -> str:
    """The broadened UV-Vis spectrum as CSV, wavelength from 190 to 800 nm in 1 nm steps."""
    block = _block(name, result)
    name = _flat(name)
    header = [*_stub_lines(result),
              f"{name}: computed UV-Vis spectrum, {uv_vis_level(block)}, {phase_label(block)}; "
              "epsilon in L mol-1 cm-1"]
    return uvvis_csv(_sticks(block), display.fwhm_ev, display.shift_ev, header=header)


def uv_vis_jcamp(name: str, result: Result, display: UvVisDisplay) -> str:
    """The broadened UV-Vis spectrum as JCAMP-DX, wavelength from 190 to 800 nm in 1 nm steps."""
    block = _block(name, result)
    stub = is_stub(result)
    title = ("STAND-IN DATA - " if stub else "") + name
    comments = [*_stub_lines(result),
                f"Computed UV-Vis spectrum, {uv_vis_level(block)}, {phase_label(block)}",
                "Y values are molar absorption coefficients in L mol-1 cm-1"]
    return uvvis_jcamp(_sticks(block), display.fwhm_ev, display.shift_ev, title=title,
                       comments=comments)


def _flat(text: str) -> str:
    """One line: a job name with a line break must not push a non-comment line above the
    column header."""
    return " ".join(text.split())


def _quoted(text: str) -> str:
    return '"' + text.replace('"', '""') + '"'


def uv_vis_states_csv(name: str, result: Result) -> str:
    """Each computed excited state: its energy and wavelength without any display shift, its
    oscillator strength, its Λ when the step computed one, whether it converged and its orbital
    pairs of weight 0.1 or more."""
    block = _block(name, result)
    name = _flat(name)
    lines = [*(f"# {x}" for x in _stub_lines(result)),
             f"# {name}: computed vertical excitations, {uv_vis_level(block)}, "
             f"{phase_label(block)}",
             "# Energies are the computed ones, without any display shift; oscillator strengths "
             "in the length gauge",
             "state,spin,energy_ev,wavelength_nm,oscillator_strength,lambda,converged,pairs"]
    for st in block.states:
        pairs = "; ".join(f"{p.label} ({p.weight:.2f})" for p in st.pairs)
        lam = "" if st.overlap_lambda is None else f"{st.overlap_lambda:.4f}"
        lines.append(f"{st.index},{st.spin},{st.energy_ev:.6f},{st.wavelength_nm:.2f},"
                     f"{st.oscillator_strength:.6g},{lam},{'true' if st.converged else 'false'},"
                     f"{_quoted(pairs)}")
    return "\n".join(lines) + "\n"


# The IR spectrum -----------------------------------------------------------------------------

def _ir_curve(name: str, result: Result, factor: float, fwhm: float
              ) -> tuple[list[float], list[float]]:
    vib = result.vibrations
    if vib is None:
        raise NoSpectrum(f"{name} has no IR spectrum: its result has no frequencies")
    count = round((GRID_TO_CM1 - GRID_FROM_CM1) / GRID_STEP_CM1) + 1
    grid = [GRID_FROM_CM1 + GRID_STEP_CM1 * i for i in range(count)]
    modes = list(zip(vib.frequencies_cm1, vib.ir_intensities_km_mol, strict=True))
    return grid, predicted_curve(modes, factor, fwhm, grid)


def _ir_settings(factor: StartingFactor, fwhm: float) -> list[str]:
    return [f"Scale factor {factor.factor:g} ({factor.source})",
            f"Lorentzian line width {fwhm:g} cm-1 (full width at half maximum)"]


def ir_csv(name: str, result: Result, factor: StartingFactor, fwhm: float) -> str:
    """The broadened IR spectrum as CSV on a 2 cm-1 grid from 400 to 4000 cm-1, scaled by
    `factor`, imaginary modes left out."""
    x, y = _ir_curve(name, result, factor.factor, fwhm)
    name = _flat(name)
    lines = [*(f"# {s}" for s in _stub_lines(result)),
             f"# {name}: predicted IR spectrum (Lorentzian bands, imaginary modes left out); "
             "gas-phase values; intensity in km/mol",
             *(f"# {s}" for s in _ir_settings(factor, fwhm)),
             "wavenumber_cm1,intensity_km_mol"]
    lines += [f"{a:.1f},{b:.6g}" for a, b in zip(x, y, strict=True)]
    return "\n".join(lines) + "\n"


def ir_jcamp(name: str, result: Result, factor: StartingFactor, fwhm: float) -> str:
    """The broadened IR spectrum as JCAMP-DX, as ir_csv computes it, with the factor and width
    in ##$QCW SCALE FACTOR and ##$QCW LINE WIDTH labels and in comment lines."""
    x, y = _ir_curve(name, result, factor.factor, fwhm)
    stub = is_stub(result)
    title = ("STAND-IN DATA - " if stub else "") + name
    comments: Sequence[str] = [*_stub_lines(result),
                               "Predicted IR spectrum (Lorentzian bands, imaginary modes left "
                               "out); gas-phase values", *_ir_settings(factor, fwhm)]
    return "\n".join([
        f"##TITLE={' '.join(title.split())}",
        "##JCAMP-DX=4.24",
        "##DATA TYPE=INFRARED SPECTRUM",
        "##ORIGIN=Quachem Workbench (predicted harmonic frequencies, broadened)",
        "##OWNER=",
        *(f"$$ {c}" for c in comments),
        f"##$QCW SCALE FACTOR={factor.factor:g}",
        f"##$QCW LINE WIDTH={fwhm:g} cm-1",
        "##XUNITS=1/CM",
        "##YUNITS=INTENSITY (KM/MOL)",
        "##XFACTOR=1",
        "##YFACTOR=1",
        *jcamp_xydata(x, y, 1),
        "##END=",
    ]) + "\n"
