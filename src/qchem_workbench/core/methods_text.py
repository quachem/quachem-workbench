import re
from collections.abc import Sequence
from typing import TYPE_CHECKING

from .basis import display_name, pyscf_key
from .calculation import Task
from .citations import CITATIONS, ECP_CITATIONS, Citation
from .elements import ATOMIC_NUMBER
from .methods import BASIS_DISPLAY, METHODS, NMR_METHODS, UV_VIS_METHODS
from .result import ExcitedState, ExcitedStates, Result, is_stub
from .spectrum import UvVisDisplay

if TYPE_CHECKING:
    from .nmr_shifts import NmrDisplay
    from .script_result import ScriptResult

_TOKEN = re.compile(r"\{cite:([a-z0-9-]+)\}")
_RUN = re.compile(r"\{cite:[a-z0-9-]+\}(?:\s+\{cite:[a-z0-9-]+\})*")


def _sci(x: float) -> str:
    mantissa, exponent = f"{x:.6e}".split("e")
    if "." in mantissa:
        mantissa = mantissa.rstrip("0").rstrip(".")
    return f"{mantissa}e{exponent}"


def _join(items: list[str]) -> str:
    if len(items) <= 2:
        return " and ".join(items)
    return ", ".join(items[:-1]) + ", and " + items[-1]


def _ecp_sentences(ecp: dict[str, str]) -> list[str]:
    """One sentence per effective core potential name, naming the elements it replaced the core
    electrons of; def2 potentials carry the citations that basis-set-exchange gives for them."""
    sentences = []
    for name in dict.fromkeys(ecp.values()):
        elements = sorted((e for e, n in ecp.items() if n == name), key=ATOMIC_NUMBER.get)
        family = next((f for f in ECP_CITATIONS if pyscf_key(name).startswith(f)), None)
        groups: dict[str, list[str]] = {}
        for element in elements:
            key = ECP_CITATIONS[family].get(element) if family else None
            groups.setdefault(key or "", []).append(element)
        phrases = [f"{_join(group)} {{cite:{key}}}" if key else _join(group)
                   for key, group in groups.items()]
        label = family or display_name(name)
        sentences.append(f"The {label} effective core potentials replaced the core electrons of "
                         + " and of ".join(phrases) + ".")
    return sentences


def gpu4pyscf_version(versions: dict[str, str]) -> str:
    """GPU4PySCF's version under the name it was installed with: gpu4pyscf-cuda12x from PyPI
    (the engine image) or gpu4pyscf from a cluster's wheel collection."""
    return versions.get("gpu4pyscf-cuda12x") or versions.get("gpu4pyscf") or "(version unknown)"


def _engine(result: Result, patched: bool | None = None, whose: str = "the job's") -> str:
    """The programs and their versions. When the engine image patched any of them (its record
    is in Provenance.engine_patches; docs/decisions.md, "The engine image patches PySCF's
    per-root Krylov fallback"), one clause says so and points to the provenance. `patched`
    overrides the result's own record, for a job set's paragraph."""
    prov = result.provenance
    v = prov.engine_versions
    engine = f"PySCF {v['pyscf']} {{cite:pyscf}}"
    if prov.device == "gpu":
        engine += (f" and GPU4PySCF {gpu4pyscf_version(v)} "
                   "{cite:gpu4pyscf-2024a} {cite:gpu4pyscf-2024b}")
    if patched if patched is not None else bool(prov.engine_patches):
        engine += f", with the workbench's patches listed in {whose} provenance"
    return engine


def _thermo_sentence(result: Result, subject: str = "") -> str:
    s = {k: v.value for k, v in result.provenance.settings.items()}
    return (f"Thermochemical corrections{subject} at {s['temperature_k']:.10g} K and "
            f"{s['pressure_pa']:.10g} Pa use the rigid-rotor harmonic-oscillator "
            "approximation, with the rotational symmetry number of the point group found "
            f"within {s['symmetry_tolerance_bohr']:.10g} bohr.")


def _level_sentences(result: Result, ecp: dict[str, str] | None) -> list[str]:
    """The sentences that describe the level of theory and its settings: the method, the
    effective core potentials in `ecp`, the SCF, the optimisation and the frequencies."""
    prov = result.provenance
    s = {k: v.value for k, v in prov.settings.items()}
    v = prov.engine_versions
    spec = METHODS[s["method"]]
    parts = []
    method = spec.methods_template.replace(
        "{basis}", BASIS_DISPLAY.get(s["basis"], s["basis"])
    )
    if s["density_fitting"] and spec.kind != "composite-3c":
        method += ", with density fitting"
    parts.append(method + ".")
    if ecp and not spec.template_states_ecp:
        parts.extend(_ecp_sentences(ecp))
    scf = f"Self-consistent field energies were converged to {_sci(s['scf_conv_tol'])} hartree"
    parts.append(scf + (f" on integration grid level {s['grid_level']}." if spec.kind != "hf"
                        else "."))
    if result.scf_fallback is not None:
        parts.append("The standard solver did not converge, so the self-consistent field was "
                     "solved with a second-order (Newton) solver, and the restricted solution was "
                     "checked for internal stability.")
    if prov.task in (Task.OPT, Task.OPT_FREQ):
        conv = s["opt_convergence"]
        parts.append(
            f"Geometries were optimised with geomeTRIC {v['geometric']} {{cite:geometric}} "
            f"until the energy change fell below {_sci(conv['convergence_energy'])} hartree, "
            f"the RMS and maximum gradients below {_sci(conv['convergence_grms'])} and "
            f"{_sci(conv['convergence_gmax'])} hartree/bohr, and the RMS and maximum "
            f"displacements below {_sci(conv['convergence_drms'])} and "
            f"{_sci(conv['convergence_dmax'])} Å."
        )
    if prov.task in (Task.FREQ, Task.OPT_FREQ):
        parts.append(
            "Harmonic vibrational frequencies and IR intensities were computed from analytic "
            "Hessians. Frequencies are unscaled."
        )
    return parts


_COORDINATE_UNIT = {"distance": "Å", "angle": "°", "dihedral": "°"}


def _coordinate_phrase(kind: str, atoms: Sequence[int]) -> str:
    if kind == "distance":
        return f"distance between atoms {atoms[0]} and {atoms[1]}"
    return f"{kind} {'-'.join(str(a) for a in atoms)}"


def _ts_sentences(result: Result) -> list[str]:
    """The transition-state sentences, from what the result contains (design section 4.8). The
    paragraph never says by itself that the ends correspond to a reactant and a product: only a
    reaction set's comparison can say that."""
    prov, vib, irc = result.provenance, result.vibrations, result.irc
    version = prov.engine_versions.get("geometric", "(version unknown)")
    parts = []
    if vib is None or vib.stationary_point != "first-order saddle":
        parts.append(f"A transition-state search was run with geomeTRIC {version} "
                     "{cite:geometric} using a partitioned rational-function optimisation "
                     "{cite:bofill} started from an analytic Hessian, but the structure it "
                     "reached is not a first-order saddle point.")
        if vib is not None:
            parts.append("Harmonic vibrational frequencies and IR intensities were computed "
                         "from analytic Hessians. Frequencies are unscaled.")
        return parts
    imaginary = -min(vib.frequencies_cm1)
    parts.append(f"The transition state was located with geomeTRIC {version} {{cite:geometric}} "
                 "using a partitioned rational-function optimisation {cite:bofill} started from "
                 "an analytic Hessian, and was characterised by a single imaginary frequency of "
                 f"{imaginary:.1f}i cm⁻¹.")
    parts.append("Harmonic vibrational frequencies and IR intensities were computed from "
                 "analytic Hessians. Frequencies are unscaled.")
    if irc is None:
        parts.append("The intrinsic reaction coordinate was not followed, so the connection to "
                     "a reactant and product was not checked.")
    elif irc.problem is not None:
        parts.append("The intrinsic reaction coordinate was followed {cite:gonzalez-schlegel}, "
                     f"but {irc.problem[0].lower()}{irc.problem[1:]}")
    else:
        parts.append("The intrinsic reaction coordinate was followed in both directions "
                     "{cite:gonzalez-schlegel}, and both ends were optimised.")
    if result.thermochemistry is not None:
        s = {k: v.value for k, v in prov.settings.items()}
        parts.append(f"Thermochemical corrections were computed in the rigid-rotor "
                     f"harmonic-oscillator approximation at {s['temperature_k']:.10g} K and "
                     f"{s['pressure_pa']:.10g} Pa, omitting the imaginary mode at the "
                     "transition state.")
    return parts


def _scan_sentences(result: Result) -> list[str]:
    scan = result.scan
    if scan is None:
        return []
    version = result.provenance.engine_versions.get("geometric", "(version unknown)")
    phrases = []
    for c in scan.coordinates:
        unit = _COORDINATE_UNIT[c.kind]
        space = " " if unit == "Å" else ""
        phrases.append(f"the {_coordinate_phrase(c.kind, c.atoms)} from {c.values[0]:.10g} to "
                       f"{c.values[-1]:.10g}{space}{unit} in {len(c.values)} points")
    if len(phrases) == 1:
        return [f"A relaxed scan of {phrases[0]} was computed with geomeTRIC {version} "
                "{cite:geometric}, each point optimised with that coordinate held fixed."]
    return [f"A relaxed scan over a grid of {phrases[0]} and {phrases[1]} was computed with "
            f"geomeTRIC {version} {{cite:geometric}}.",
            "Each point was optimised with both coordinates held fixed, starting from a "
            "neighbouring point."]


def _device_sentence(result: Result) -> str | None:
    prov = result.provenance
    if prov.device == "gpu" and prov.gpu is not None:
        mode = " with synchronous kernel launches" if prov.gpu_mode == "synchronous" else ""
        return f"Calculations ran on an {prov.gpu.name} GPU{mode}."
    if prov.device == "gpu":
        return "Calculations ran on a GPU."
    if prov.device == "cpu":
        return "Calculations ran on the CPU."
    return None


def _actor_sentence(result: Result) -> str | None:
    prov = result.provenance
    if not prov.actor:
        return None
    route = "the command line" if prov.route == "cli" else "the interface"
    return (f'The calculations were submitted through {route} by "{prov.actor}", the actor '
            "label recorded with the job.")


# A global hybrid's states with a Λ below this value get the charge-transfer warning
# (design section 1; provisional).
LAMBDA_WARNING_BELOW = 0.3
SHORTEST_WAVELENGTH_NM = 190

_UV_THEORY = {
    ("dft", "tddft"): "linear-response time-dependent density functional theory {cite:casida}",
    ("dft", "tda"): ("linear-response time-dependent density functional theory in the "
                     "Tamm-Dancoff approximation {cite:tda}"),
    ("hf", "tddft"): "time-dependent Hartree-Fock",
    ("hf", "tda"): "configuration interaction singles",
}


def finished_excited_states(result: Result) -> ExcitedStates | None:
    """The excited-states block when the UV-Vis step finished and holds states; None for a job
    without the step and for one whose step failed, so that no sentence, warning or export
    describes excitations that the result does not hold."""
    block = result.excited_states
    if not result.uv_vis_finished or block is None or not block.states:
        return None
    return block


def _low_lambda_states(result: Result) -> list[ExcitedState]:
    block = finished_excited_states(result)
    if block is None or not UV_VIS_METHODS[block.method].global_hybrid:
        return []
    return [st for st in block.states
            if st.overlap_lambda is not None and st.overlap_lambda < LAMBDA_WARNING_BELOW]


def _uv_vis_sentences(result: Result, display: UvVisDisplay,
                      lambda_checked: bool | None = None) -> list[str]:
    """The UV-Vis sentences of ``result``. ``lambda_checked`` says whether the Λ sentence is
    included; it defaults to whether ``result`` itself has a state with a low Λ."""
    block = finished_excited_states(result)
    if block is None:
        return []
    uv = {k: v.value for k, v in result.provenance.settings_uv_vis.items()}
    method = UV_VIS_METHODS[block.method]
    spin = {"singlet": "singlet", "triplet": "triplet", "both": "singlet and triplet"}[uv["spin"]]
    kind = "hf" if method.kind == "hf" else "dft"
    cites = "".join(f" {{cite:{k}}}" for k in method.citations)
    # The theory names Hartree-Fock already.
    using = "" if kind == "hf" else f" using {method.display}{cites}"
    basis = BASIS_DISPLAY.get(block.basis, block.basis)
    def2 = " {cite:def2}" if pyscf_key(block.basis).startswith("def2") else ""
    v = result.provenance.engine_versions
    engine = f"PySCF {v['pyscf']} {{cite:pyscf}}"
    if block.device == "gpu":
        engine += (f" and GPU4PySCF {gpu4pyscf_version(v)} {{cite:gpu4pyscf-2024a}} "
                   "{cite:gpu4pyscf-2024b}")
    parts = [f"Vertical excitation energies and oscillator strengths of the lowest "
             f"{block.states_requested} {spin} states were computed with "
             f"{_UV_THEORY[(kind, block.approximation)]}{using} in the {basis} basis set{def2}, "
             f"at the structure described above, with {engine}."]
    if block.solvation is not None:
        sv = block.solvation
        parts.append(
            f"Solvent effects of {sv.solvent} (ε = {sv.epsilon:.6g}, n² = "
            f"{sv.epsilon_optical:.6g}) were included with the integral-equation-formalism "
            "polarizable continuum model {cite:iefpcm}, in equilibrium with the ground state "
            "and in the non-equilibrium limit for the excitations {cite:pcm-noneq}, with the "
            "switching Gaussian surface discretisation {cite:swig}.")
    else:
        parts.append("The excitations refer to the gas phase.")
    parts.append("Oscillator strengths are in the length gauge. Spectra were broadened with "
                 f"Gaussian functions of {display.fwhm_ev:g} eV full width at half maximum on "
                 "the energy axis.")
    if display.shift_ev:
        parts.append(f"A uniform empirical shift of {display.shift_ev:+g} eV was applied to "
                     "the excitation energies.")
    if _low_lambda_states(result) if lambda_checked is None else lambda_checked:
        parts.append("Charge-transfer character was checked with the Λ diagnostic "
                     "{cite:peach2008}.")
    return parts


_SCF_STARTS = {"fresh_guess": "a fresh initial guess",
               "unconverged_density": "the unconverged density"}


def scf_warnings(result: Result) -> list[str]:
    """What the second-order solver did when it gave the result's energy, in plain words; empty
    for a job whose first solver converged or whose ground-state task failed."""
    block = result.scf_fallback
    if block is None or not (result.status == "completed" or result.keeps_ground_state):
        return []
    found = []
    for a in block.attempts:
        text = f"from {_SCF_STARTS[a.start]} "
        if not a.converged:
            found.append(text + "it did not converge")
            continue
        text += f"it reached {a.energy_hartree:.6f} hartree"
        if a.instabilities_followed:
            times = ("one instability" if a.instabilities_followed == 1
                     else f"{a.instabilities_followed} instabilities")
            text += f" after following {times}"
        found.append(text + ("" if a.stable else " (not shown to be stable)"))
    n = block.solutions_compared
    compared = ("the only solution it found" if n == 1 else
                f"the lowest of the {n} solutions it compared")
    out = [f"The standard SCF solver did not converge in {block.first_solver_cycles} cycles, so "
           f"the workbench used a second-order solver: {', and '.join(found)}. This result is "
           f"{compared}, and it passed a stability check. Solutions that neither start reached "
           "are possible, so check the energy against related structures."]
    if block.unrestricted_stable is False:
        out.append("A solution with different orbitals for the two spins has a lower energy than "
                   "this restricted one, so the molecule may be a diradical at this structure and "
                   "its restricted energy may be unreliable.")
    return out


def retry_notes(result: Result) -> list[str]:
    """One sentence per spin that the UV-Vis step ran again because a reported state did not
    converge (runner/excited.py, retry_steps), in plain words."""
    block = result.excited_states
    if block is None or not block.retries:
        return []
    first = result.provenance.settings_uv_vis["max_cycle"].value
    notes = []
    for spin in ("singlet", "triplet"):
        runs = [r for r in block.retries if r.spin == spin]
        if not runs:
            continue
        again = " and then ".join(f"with {r.max_cycle} iterations and {r.states_computed} roots"
                                  for r in runs)
        outcome = ("every requested state converged" if runs[-1].converged else
                   f"{runs[-1].unconverged_states} still did not converge")
        notes.append(f"The {spin} excited states did not all converge within {first} "
                     f"iterations, so the workbench ran them again {again}, and {outcome}.")
    return notes


GPU_STATES_MAY_BE_MISSING = (
    "This spectrum was computed on a GPU by a workbench version before 0.9.0, whose solver could "
    "leave out states, bright ones included. We have seen this only in symmetric molecules, such "
    "as benzene. Run the job again to check the spectrum.")


def missing_states_note(result: Result) -> list[str]:
    """The note for a full-response GPU spectrum made before the solver setting of
    davidson_space_inc, which the block records as solver_states. The Tamm-Dancoff
    approximation has a solver of its own, which lost no state of benzene in our test
    (docs/decisions.md, "UV-Vis step: the Davidson solve")."""
    block = result.excited_states
    if (block is None or block.device != "gpu" or block.approximation == "tda"
            or block.solver_states is not None or is_stub(result)):
        return []
    return [GPU_STATES_MAY_BE_MISSING]


NO_IMAGINARY_AT_GUESS = (
    "The starting structure had no imaginary frequency, so it was not near a saddle point, and "
    "the search climbed along the lowest mode. Check that the result is the transition state "
    "you expected.")
IRC_SKIPPED = "The IRC was not run, because this structure is not a first-order saddle point."


def ts_warnings(result: Result) -> list[str]:
    """The plain-language warnings of a ts or scan job."""
    from .stationary import stationary_message

    out = []
    vib = result.vibrations
    if result.provenance.task is Task.TS and vib is not None:
        message = stationary_message(vib.frequencies_cm1, vib.residual_gradient.is_stationary)
        if message:
            out.append(message)
        settings = result.provenance.settings_ts or {}
        if ("irc" in settings and settings["irc"].value
                and vib.stationary_point != "first-order saddle"):
            out.append(IRC_SKIPPED)
    if result.ts_search is not None and result.ts_search.guess_imaginary_count == 0:
        out.append(NO_IMAGINARY_AT_GUESS)
    if result.irc is not None:
        if result.irc.problem:
            out.append(result.irc.problem)
        for end in result.irc.ends:
            if end.problem:
                out.append(f"The {end.direction} end of the IRC: {end.problem}")
    if result.scan is not None and result.scan.guess_warning:
        out.append(result.scan.guess_warning)
    return out


def uv_vis_warnings(result: Result) -> list[str]:
    """The warnings that go with a UV-Vis spectrum, in plain words; empty for a result without
    finished excited states."""
    block = finished_excited_states(result)
    if block is None:
        return []
    method = UV_VIS_METHODS[block.method]
    out = missing_states_note(result)
    out += [f"State {st.index} ({st.wavelength_nm:.0f} nm) has little overlap between the "
           f"orbitals it moves an electron between (Λ = {st.overlap_lambda:.2f}), which suggests "
           f"charge-transfer character. {method.display} underestimates the energy of such "
           "states; CAM-B3LYP is more reliable for them."
           for st in _low_lambda_states(result)]
    out += retry_notes(result)
    singlets = [st for st in block.states if st.spin == "singlet"]
    if singlets:
        highest = min(st.wavelength_nm for st in singlets)
        if highest > SHORTEST_WAVELENGTH_NM:
            out.append(f"The highest computed state lies at {highest:.0f} nm, so bands at "
                       "shorter wavelengths are missing from the spectrum. To compute states "
                       f"down to {SHORTEST_WAVELENGTH_NM} nm, set min_wavelength_nm = "
                       f"{SHORTEST_WAVELENGTH_NM} in the job's [calculation.uv_vis] section.")
    vib = result.vibrations
    if vib is not None and not vib.is_minimum:
        out.append("The structure is not a minimum, so this spectrum belongs to a structure the "
                   "molecule does not settle in.")
    if block.solvation is None:
        out.append("These are gas-phase vertical excitations. Solvent effects and vibronic "
                   "structure, which move measured band maxima, are not modelled.")
    else:
        out.append(f"These are vertical excitations in a continuum model of "
                   f"{block.solvation.solvent}. Vibronic structure and specific interactions "
                   "with the solvent, such as hydrogen bonds, are not modelled.")
    return out


def finished_nmr(result: Result):
    """The NMR block when the step finished; None for a job without one or whose step failed
    (the runner keeps no shieldings from a failed step)."""
    return result.nmr


def _signed(x: float, digits: int) -> str:
    """A number with a minus sign (U+2212) when negative, for the regression sentences."""
    text = f"{abs(x):.{digits}f}"
    return f"−{text}" if x < 0 else text


def _nmr_sentences(result: Result, display: "NmrDisplay | None",
                   structures: str = "structure") -> list[str]:
    """The NMR sentences of ``result`` (design 2026-11-28 section 3.8)."""
    block = finished_nmr(result)
    if block is None:
        return []
    method = NMR_METHODS[block.method]
    cites = "".join(f" {{cite:{k}}}" for k in method.citations)
    basis = display_name(block.basis)
    pcs = " {cite:pcsseg}" if "pcsseg" in pyscf_key(block.basis) else (
        " {cite:def2}" if pyscf_key(block.basis).startswith("def2") else "")
    v = result.provenance.engine_versions
    if block.device == "gpu":
        engine = (f"GPU4PySCF {gpu4pyscf_version(v)} {{cite:gpu4pyscf-2024a}} "
                  "{cite:gpu4pyscf-2024b}")
    else:
        engine = "pyscf-properties at commit 4eee5a4 {cite:pyscf-properties}"
    parts = [f"NMR shielding tensors were computed with gauge-including atomic orbitals "
             f"{{cite:ditchfield}} {{cite:wolinski}} using {method.display}{cites} in the "
             f"{basis} basis set{pcs}, at the {structures} described above, with {engine}."]
    conversions = display.conversions if display is not None else None
    if not conversions:
        parts.append("Shieldings were converted to shifts as stated with the shift table.")
    else:
        from .nmr_shifts import TmsConversion

        kinds = {n: c for n, c in conversions.items() if n in ("H", "C")}
        if kinds and all(isinstance(c, TmsConversion) for c in kinds.values()):
            parts.append("Chemical shifts were obtained relative to tetramethylsilane optimised "
                         "and computed at the same levels.")
        else:
            for nucleus, c in kinds.items():
                name = "1H" if nucleus == "H" else "13C"
                if isinstance(c, TmsConversion):
                    parts.append(f"{name} chemical shifts were obtained relative to "
                                 "tetramethylsilane optimised and computed at the same levels.")
                    continue
                formula = (f"δ = (σ − {_signed(c.intercept, 2)})/({_signed(c.slope, 4)}) for "
                           f"{name}")
                if c.kind == "published":
                    parts.append(f"Chemical shifts were obtained from the linear regression "
                                 f"{formula} published by {c.citation}.")
                else:
                    error = (f" (leave-one-out RMSD {c.loo_rmsd_ppm:.2f} ppm over "
                             f"{c.n} shifts)" if c.loo_rmsd_ppm is not None and c.n else "")
                    parts.append(f"Chemical shifts were obtained from the linear regression "
                                 f"{formula}, fitted by the workbench against the measured "
                                 "shifts of the DELTA50 data set {cite:delta50}" + error + ".")
    parts.append("All shieldings refer to the gas phase.")
    return parts


def nmr_warnings(result: Result, *, in_nmr_set: bool = False) -> list[str]:
    """The warnings that go with NMR shifts, in plain words; empty for a result without a
    finished NMR block."""
    block = finished_nmr(result)
    if block is None:
        return []
    out = []
    vib = result.vibrations
    if vib is not None and not vib.is_minimum:
        out.append("The structure is not a minimum, so these shieldings belong to a structure "
                   "the molecule does not settle in.")
    if block.cphf_converged is None:
        out.append("The engine does not report whether the shielding calculation's "
                   "coupled-perturbed equations converged.")
    if not in_nmr_set and result.final_molecule is not None:
        from ..chem.nmr_equivalence import rotatable_bonds

        n = rotatable_bonds(result.final_molecule)
        if n:
            bonds = "rotatable bond" if n == 1 else "rotatable bonds"
            out.append(f"This molecule has {n} {bonds}, so its shifts may depend on its "
                       "conformation. An NMR set with a conformer search averages them over its "
                       "conformers.")
    return out


def _template(result: Result, display: UvVisDisplay | None = None,
              nmr_display: "NmrDisplay | None" = None) -> str:
    prov = result.provenance
    block = finished_excited_states(result)
    scope = ("The ground-state calculations are" if block is not None and block.solvation
             else "All calculations are")
    parts = [
        f"{scope} gas-phase calculations performed with {_engine(result)}, run "
        f"through Quachem Workbench {prov.workbench_version}.",
        *_level_sentences(result, prov.ecp),
    ]
    if prov.task is Task.TS:
        parts.extend(_ts_sentences(result))
    if prov.task is Task.SCAN:
        parts.extend(_scan_sentences(result))
    if prov.task in (Task.FREQ, Task.OPT_FREQ):
        if result.thermochemistry is not None:
            parts.append(_thermo_sentence(result))
        elif result.thermochemistry_warning is not None:
            parts.append("Thermochemical corrections were not computed, because the rotational "
                         "symmetry number could not be determined.")
        elif result.vibrations is not None and not result.vibrations.is_minimum:
            parts.append("Thermochemical corrections were not computed, because the structure "
                         "is not a minimum.")
    parts.extend(_uv_vis_sentences(result, display or UvVisDisplay()))
    parts.extend(_nmr_sentences(result, nmr_display))
    parts.extend(x for x in (_device_sentence(result), _actor_sentence(result)) if x)
    return " ".join(parts)


def _group(match: re.Match) -> str:
    keys = _TOKEN.findall(match.group(0))
    return "(" + "; ".join(CITATIONS[k].short for k in keys) + ")"


def with_citations(text: str) -> str:
    """The text with each run of citation tokens written out, as "(Eyring, 1935; Wigner, 1932)"."""
    return _RUN.sub(_group, text)


def citations_in(text: str) -> list[Citation]:
    """The references whose tokens the text holds, in the order it first cites them."""
    return [CITATIONS[k] for k in dict.fromkeys(_TOKEN.findall(text))]


def methods_paragraph(result: Result, uv_vis_display: UvVisDisplay | None = None,
                      nmr_display: "NmrDisplay | None" = None) -> str:
    """The methods paragraph of ``result``, built from its provenance and from whether it has
    thermochemistry, so it never states corrections that were not computed. A stub-engine
    result gets a notice instead, because no calculation was run."""
    if is_stub(result):
        return STAND_IN_PARAGRAPH
    return with_citations(_template(result, uv_vis_display, nmr_display))


def citations_for(result: Result, uv_vis_display: UvVisDisplay | None = None,
                  nmr_display: "NmrDisplay | None" = None) -> list[Citation]:
    if is_stub(result):
        return []
    return citations_in(_template(result, uv_vis_display, nmr_display))


# A script job's methods sentence. The workbench knows the script, the engine image and the
# programs in it, and nothing of the method the script chose, so the sentence names only those.

STAND_IN_PARAGRAPH = ("These are stand-in values from the workbench's stub engine. No "
                      "calculation was run, so they must not be reported as results.")


def _package(result: "ScriptResult", key: str, package: str) -> str:
    prov = result.provenance
    return prov.engine_versions.get(key) or prov.python_packages.get(package) or "(version unknown)"


def _script_template(result: "ScriptResult") -> str:
    prov = result.provenance
    engine = f"PySCF {_package(result, 'pyscf', 'pyscf')} {{cite:pyscf}}"
    if prov.device == "gpu":
        version = gpu4pyscf_version({**prov.python_packages, **prov.engine_versions})
        engine += f" and GPU4PySCF {version} {{cite:gpu4pyscf-2024a}} {{cite:gpu4pyscf-2024b}}"
        engine += f" on an {prov.gpu.name} GPU" if prov.gpu is not None else " on a GPU"
    if prov.image is not None:
        where = (f"in the engine image of Quachem Workbench {prov.workbench_version} (image "
                 f"{prov.image.digest})")
    else:
        where = (f"by the runner of Quachem Workbench {prov.workbench_version} in "
                 f"{prov.environment.describe()}")
    return (f"The calculation was run with a researcher-supplied Python script "
            f"({prov.script.name}, SHA-256 {prov.script.sha256[:12]}) {where}, with "
            f"{engine}. The method, basis set and settings are those the script sets.")


def script_methods_paragraph(result: "ScriptResult") -> str:
    """The methods sentence of a script job's result: the script by name and the first 12
    hexadecimal digits of its SHA-256, the workbench version and the engine image's digest,
    and the PySCF version, with GPU4PySCF and the GPU for a GPU run. A stub-engine result gets
    the stand-in notice instead."""
    if is_stub(result):
        return STAND_IN_PARAGRAPH
    return _RUN.sub(_group, _script_template(result))


def script_citations(result: "ScriptResult") -> list[Citation]:
    """The references script_methods_paragraph cites: PySCF, and GPU4PySCF for a GPU run."""
    if is_stub(result):
        return []
    return [CITATIONS[k] for k in dict.fromkeys(_TOKEN.findall(_script_template(result)))]


# A job set's methods text: one paragraph per level of theory, each naming its molecules.

_COUNT_WORDS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
                "ten", "eleven", "twelve")


def _names(names: Sequence[str]) -> str:
    """The names as a list in prose: "a", "a and b", "a, b and c"."""
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _subject(names: Sequence[str]) -> str:
    if len(names) == 1:
        return f"the molecule {names[0]}"
    count = _COUNT_WORDS[len(names)] if len(names) < len(_COUNT_WORDS) else str(len(names))
    return f"the {count} molecules {_names(names)}"


def _uv_key(result: Result) -> tuple | None:
    """The UV-Vis step's settings when it finished with states, so that jobs differing only in
    that step are described separately; None for a job without finished excited states."""
    block = finished_excited_states(result)
    if block is None:
        return None
    settings = tuple(sorted((k, repr(v.value))
                            for k, v in result.provenance.settings_uv_vis.items()))
    return (settings, block.method, block.basis, block.approximation, block.states_requested,
            block.device, block.solvation.solvent if block.solvation else None)


def _nmr_key(result: Result) -> tuple | None:
    """The NMR step's settings, method, basis and device; None without finished shieldings."""
    block = finished_nmr(result)
    if block is None:
        return None
    settings = tuple(sorted((k, repr(v.value))
                            for k, v in (result.provenance.settings_nmr or {}).items()))
    return settings, block.method, block.basis, block.device


# One job of a set: its name, its result and the UV-Vis display saved with it (None: the default
# width and no shift).
SetMember = tuple[str, Result, UvVisDisplay | None]


def _level_key(result: Result, display: UvVisDisplay) -> tuple:
    """What two results share when one paragraph can describe both. For results with finished
    excited states this includes the broadening width and the shift the paragraph states, and
    for results with NMR shieldings the step's settings."""
    prov = result.provenance
    settings = tuple(sorted((k, repr(v.value)) for k, v in prov.settings.items()))
    uv = _uv_key(result)
    return (is_stub(result), settings, uv, display if uv is not None else None,
            _nmr_key(result), result.scf_fallback is not None, prov.task, prov.device,
            prov.gpu.name if prov.gpu else None, prov.gpu_mode,
            tuple(sorted(prov.engine_versions.items())), prov.workbench_version)


def _levels(results: Sequence[SetMember]
            ) -> list[tuple[list[tuple[str, Result]], UvVisDisplay]]:
    """The completed results grouped by level of theory, each group with its UV-Vis display. A
    transition state and a scan each form their own group, because their sentences state what
    that one job found."""
    groups: dict[tuple, tuple[list[tuple[str, Result]], UvVisDisplay]] = {}
    for i, (name, result, saved) in enumerate(results):
        display = saved or UvVisDisplay()
        if result.status == "completed" or result.keeps_ground_state:
            alone = result.provenance.task in (Task.TS, Task.SCAN)
            key = (i if alone else None, _level_key(result, display))
            groups.setdefault(key, ([], display))[0].append((name, result))
    return list(groups.values())


def _set_template(group: Sequence[tuple[str, Result]], display: UvVisDisplay) -> str:
    names = [n for n, _ in group]
    first = group[0][1]
    prov = first.provenance
    if is_stub(first):
        return (f"The values for {_subject(names)} are stand-in values from the workbench's stub "
                "engine. No calculation was run, so they must not be reported as results.")
    ecp: dict[str, str] = {}
    for _, r in group:
        ecp.update(r.provenance.ecp or {})
    engine = _engine(first, any(r.provenance.engine_patches for _, r in group), "each job's")
    block = finished_excited_states(first)
    solvated = block is not None and block.solvation is not None
    scope = "the ground-state calculations are" if solvated else "all are"
    parts = [f"Calculations on {_subject(names)} used {engine}, run through "
             f"Quachem Workbench {prov.workbench_version}; {scope} gas-phase calculations.",
             *_level_sentences(first, ecp)]
    if prov.task is Task.TS:
        parts.extend(_ts_sentences(first))
    if prov.task is Task.SCAN:
        parts.extend(_scan_sentences(first))
    if prov.task in (Task.FREQ, Task.OPT_FREQ):
        with_thermo = [n for n, r in group if r.thermochemistry is not None]
        no_symmetry = [n for n, r in group
                       if r.thermochemistry is None and r.thermochemistry_warning is not None]
        not_minimum = [n for n, r in group if r.thermochemistry is None
                       and r.thermochemistry_warning is None and r.vibrations is not None
                       and not r.vibrations.is_minimum]
        if with_thermo:
            whole = len(with_thermo) == len(group)
            parts.append(_thermo_sentence(first, "" if whole else f" for {_names(with_thermo)}"))
        if not_minimum:
            reason = ("its structure is not a minimum." if len(not_minimum) == 1
                      else "their structures are not minima.")
            parts.append("Thermochemical corrections were not computed for "
                         f"{_names(not_minimum)}, because {reason}")
        if no_symmetry:
            parts.append("Thermochemical corrections were not computed for "
                         f"{_names(no_symmetry)}, because the rotational symmetry number could "
                         "not be determined.")
    # Every job of the group has the same saved width and shift (_level_key).
    parts.extend(_uv_vis_sentences(
        first, display, lambda_checked=any(_low_lambda_states(r) for _, r in group)))
    parts.extend(_nmr_sentences(first, None, "structure" if len(group) == 1 else "structures"))
    device = _device_sentence(first)
    if device:
        parts.append(device)
    actors = {(r.provenance.route, r.provenance.actor) for _, r in group}
    if len(actors) == 1 and (actor := _actor_sentence(first)):
        parts.append(actor)
    return " ".join(parts)


def set_methods_paragraph(results: Sequence[SetMember]) -> str:
    """The methods text of a job set from each job's name, result and saved UV-Vis display: one
    paragraph naming every molecule when every completed result used the same method, basis and
    settings ("Calculations on the three molecules acetaldehyde, vinyl alcohol and oxirane used
    ..."), and otherwise one paragraph per level of theory, each naming its molecules, separated
    by a blank line. Jobs whose spectra are drawn with different widths or shifts get separate
    paragraphs, so each paragraph states its own, and so do a transition state and a scan.
    Results that did not complete are left out, except a failed result that kept the finished
    ground-state task (Result.keeps_ground_state)."""
    return "\n\n".join(_RUN.sub(_group, _set_template(g, d)) for g, d in _levels(results))


def set_citations(results: Sequence[SetMember]) -> list[Citation]:
    """The references that set_methods_paragraph cites, in the order it first cites them."""
    return citations_in(" ".join(_set_template(g, d) for g, d in _levels(results)))
