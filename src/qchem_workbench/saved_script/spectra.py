"""The property steps in a saved script: UV-Vis, as runner/excited.py runs it, and NMR
shieldings, as runner/nmr.py does."""

from ..core.basis import display_name
from ..core.methods import BASIS_DISPLAY, NMR_METHODS, UV_VIS_METHODS
from ..core.methods_text import missing_states_note
from ..core.molecule import Molecule
from ..core.result import ExcitedStates, Result
from ..core.setting import ResolvedSetting
from ..core.spectrum import HC_EV_NM
from ..core.units import HARTREE_TO_EV
from ..core.uvvis import MIN_SPACE_INC, RETRY_EXTRA_STATES, SPACE_INC_FACTOR
from .agreement import (
    excitation_tolerance,
    ground_tolerances,
    moves_atoms,
    shielding_tolerance,
)
from .ground import (
    RUN_SCF,
    TO_NUMPY,
    basis_ecp,
    composite_lines,
    molecule_lines,
    scf_lines,
    scf_settings,
)
from .writer import Script, ScriptRefused, comment, literal, setting


def _level(method, basis: str) -> str:
    """The step's level of theory, such as CAM-B3LYP/def2-TZVP or ωB97X-3c."""
    if method.kind == "composite-3c":
        return method.display
    return f"{method.display}/{BASIS_DISPLAY.get(basis) or display_name(basis)}"


def _step_scf(script: Script, function: str, what: str, method, step: dict[str, ResolvedSetting],
              molecule: Molecule, device: str) -> list[str]:
    """The step's own SCF object (runner/property_scf.py), without its return line."""
    basis = step["basis"]
    script.imports |= {"import numpy as np", "from pyscf import gto"}
    script.need("pyscf")
    if device == "gpu":
        script.need("gpu4pyscf")
    lines = [f"def {function}(atoms):",
             f'    """The {_level(method, basis.value)} calculation that the {what} start from, '
             f'on the {device.upper()}."""']
    if method.kind == "composite-3c":
        lines += molecule_lines(script, molecule, None, {}, method.name)
        lines += composite_lines(method.pyscf_xc, method.name, device, molecule.elements, script)
    else:
        lines += molecule_lines(script, molecule, basis,
                                basis_ecp(basis.value, molecule.elements))
        lines += scf_lines(method.kind, method.pyscf_xc, device, script, meaning=method.display)
    if step["density_fitting"].value:
        raise ScriptRefused(f"the {what} ran with density fitting, which the script cannot write")
    lines += comment("No density fitting: exact Coulomb and exchange integrals, the workbench's "
                     "choice for this step.", 4)
    script.helper("to_numpy", TO_NUMPY)
    script.helper("run_scf", RUN_SCF)
    return lines + scf_settings(step, grid=method.kind != "hf")


def _wider(result: Result, step_device: str) -> str:
    """The device whose tolerances a step takes: the GPU's when the step ran there or when it
    follows an optimisation that did."""
    after_gpu = moves_atoms(result.provenance.task) and result.provenance.device == "gpu"
    return "gpu" if after_gpu else step_device


def write_uv_vis(script: Script, molecule: Molecule, result: Result) -> None:
    block, step = result.excited_states, result.provenance.settings_uv_vis
    method = UV_VIS_METHODS[step["method"].value]
    lines = _step_scf(script, "make_uv_vis_scf", "excited states", method, step, molecule,
                      block.device)
    if step["solvent"].value is not None:
        lines += ["    mf = mf.PCM()  # polarisable continuum solvent",
                  *setting(f"mf.with_solvent.method = {literal(step['solvent_model'].value)}",
                           step["solvent_model"], "solvent model"),
                  *setting(f"mf.with_solvent.solvent = {literal(step['solvent'].value)}",
                           step["solvent"], "solvent"),
                  *comment(f"PySCF takes the solvent's dielectric constant, "
                           f"{step['epsilon'].value:g}, for the ground state and its optical "
                           f"one, {step['epsilon_optical'].value:g}, for the excitations "
                           f"({step['solvation'].value} solvation).", 4),
                  *setting("mf.with_solvent.lebedev_order = "
                           f"{literal(step['pcm_lebedev_order'].value)}",
                           step["pcm_lebedev_order"], "cavity grid"),
                  *comment(f"The cavity uses PySCF's defaults: {step['pcm_radii'].value} radii "
                           f"and {step['pcm_discretisation'].value} discretisation.", 4)]
    else:
        lines += comment("No solvent: the gas phase.", 4)
    script.helper("make_uv_vis_scf", "\n".join([*lines, "    return mf"]))
    _write_excitations(script, step, block.device, hartree_fock=method.kind == "hf")
    spin = step["spin"].value
    spins = ("singlet", "triplet") if spin == "both" else (spin,)
    code = ["uv_vis_mf = make_uv_vis_scf(atoms)", "uv_vis_energy = run_scf(uv_vis_mf)"]
    script.results.append(
        'report("UV-Vis ground-state energy", uv_vis_energy, 10, "hartree")')
    task, moved = result.provenance.task, moves_atoms(result.provenance.task)
    script.record("UV-Vis ground-state energy", block.ground_state_energy_hartree,
                  ground_tolerances(task, _wider(result, block.device)).energy)
    tolerance = excitation_tolerance(_wider(result, block.device), moved=moved)
    for s in spins:
        retried = _retried_run(script, block, step, s)
        code.append(f"{s}s = excited_states(uv_vis_mf, singlet={s == 'singlet'}{retried})")
        script.results += [
            f"for i, (ev, strength) in enumerate({s}s):",
            f'    report("{s.capitalize()}", ev, 6, "eV", i)',
            f'    print(f"{s.capitalize()} {{i + 1}} wavelength: {{EV_NM / ev:.3f}} nm")']
        states = [state for state in block.states if state.spin == s]
        script.record(s.capitalize(), [state.energy_ev for state in states], tolerance)
        if s == "singlet":
            script.results.append(
                '    report("Oscillator strength", strength, 6, "", i)')
            script.record("Oscillator strength",
                          [state.oscillator_strength for state in states], tolerance)
    script.section("UV-Vis: excited states at the final structure", "\n".join(code))
    script.note("The workbench also stops a UV-Vis step whose ground state is unstable, and "
                "found no instability in this job. The script leaves that check out, with the "
                "charge-transfer diagnostic and the broadened spectrum.")
    if missing_states_note(result):
        script.note("The job ran on a GPU with a workbench version before 0.9.0, whose solver "
                    "could leave out states. The script does not leave them out, so its states "
                    "can differ from the job's.")
    if step["approximation"].value != "tda":
        script.note("The solver's trial vectors can become linearly dependent, and PySCF then "
                    "loses states. The workbench checks for this and carries on without them. The "
                    "script does not check, so it can then stop with an error from PySCF, such as "
                    "\"could not broadcast input array\".")


def _retried_run(script: Script, block: ExcitedStates, step: dict[str, ResolvedSetting],
                 spin: str) -> str:
    """The arguments that give the script the last run of a spin whose states the job had to
    compute again (runner/excited.py, retry_steps), with a note; "" when the first run
    converged."""
    runs = [r for r in block.retries if r.spin == spin]
    if not runs:
        return ""
    # The first retry has more iterations, and the second has more states as well.
    extra = step["extra_states"].value + (RETRY_EXTRA_STATES if len(runs) > 1 else 0)
    cycles = runs[-1].max_cycle
    script.note(f"In the job, the {spin} states did not all converge within "
                f"{step['max_cycle'].value} solver cycles, so the workbench computed them again "
                f"until they did. The script uses the settings of the last run from the start: "
                f"at most {cycles} cycles and {extra} extra states.")
    return f", extra_states={extra}, max_cycle={cycles}"


def _write_excitations(script: Script, step: dict[str, ResolvedSetting], device: str, *,
                       hartree_fock: bool) -> None:
    tda = step["approximation"].value == "tda"
    call = "TDA" if tda else ("TDHF" if hartree_fock else "TDDFT")
    meaning = {"TDA": "Tamm-Dancoff approximation", "TDHF": "time-dependent Hartree-Fock",
               "TDDFT": "full linear response"}[call]
    script.helper("ev_constants", f"HARTREE_EV = {HARTREE_TO_EV!r}\nEV_NM = {HC_EV_NM!r}  "
                                  "# energy in eV times wavelength in nm")
    states = [
        *setting(f"STATES = {literal(step['states'].value)}", step["states"],
                 "states to report for each spin", 0),
        *setting(f"EXTRA_STATES = {literal(step['extra_states'].value)}", step["extra_states"],
                 "more states to compute, so the solver misses none", 0),
        *setting(f"MAX_CYCLE = {literal(step['max_cycle'].value)}", step["max_cycle"],
                 "most solver cycles", 0)]
    shortest = step["min_wavelength_nm"]
    if shortest.value is not None:
        states += [*setting(f"SHORTEST_NM = {literal(shortest.value)}", shortest,
                            "report states down to this wavelength", 0),
                   *setting(f"MOST_STATES = {literal(step['max_states'].value)}",
                            step["max_states"], "the most states to report", 0)]
    script.helper("state_constants", "\n".join(states))
    package = "gpu4pyscf" if device == "gpu" else "pyscf"
    script.imports.add(f"from {package}.tdscf import _lr_eig")
    script.helper("solve_states", "\n".join([
        "def solve_states(mf, singlet, count, max_cycle):",
        '    """The energies (hartree), oscillator strengths and convergence of `count` '
        'states."""',
        *setting(f"td = mf.{call}()", step["approximation"], meaning),
        "    td.singlet = singlet",
        "    td.nstates = count",
        *setting(f"td.conv_tol = {literal(step['conv_tol'].value)}", step["conv_tol"],
                 "convergence of the states"),
        "    td.max_cycle = max_cycle",
        *comment(f"The solver follows this many states, as in the workbench: "
                 f"{SPACE_INC_FACTOR} times those it computes, and at least {MIN_SPACE_INC}. "
                 "GPU4PySCF from version 1.7.0 follows only those it computes, and can then miss "
                 "a state, such as benzene's bright pair.", 4),
        f"    _lr_eig.MAX_SPACE_INC = max({MIN_SPACE_INC}, {SPACE_INC_FACTOR} * count)",
        *(["    td.positive_eig_threshold = -np.inf  # keep every root, also a negative one"]
          if tda else []),
        "    td.kernel()",
        "    energies = to_numpy(td.e)",
        "    strengths = (to_numpy(td.oscillator_strength(gauge=\"length\")) if singlet",
        "                 else np.zeros_like(energies))",
        "    converged = np.atleast_1d(to_numpy(td.converged)).astype(bool)",
        '    order = np.argsort(energies, kind="stable")',
        "    return energies[order], strengths[order], converged[order]"]))
    if shortest.value is None:
        solve = ["    energies, strengths, converged = solve_states(mf, singlet, STATES + "
                 "extra_states,",
                 "                                                   max_cycle)",
                 "    count = min(STATES, len(energies))"]
    else:
        solve = ["    limit = MOST_STATES + extra_states",
                 "    solved = STATES + extra_states",
                 "    while True:",
                 "        energies, strengths, converged = solve_states(mf, singlet, solved, "
                 "max_cycle)",
                 "        candidates = energies[:solved - extra_states] * HARTREE_EV",
                 "        reached = np.nonzero(candidates >= EV_NM / SHORTEST_NM)[0]",
                 "        if reached.size or solved >= limit:",
                 "            break",
                 "        solved = min(limit, 2 * solved)",
                 "    count = (max(STATES, int(reached[0]) + 1) if reached.size",
                 "             else solved - extra_states)",
                 "    count = min(count, MOST_STATES, len(energies))"]
    script.helper("excited_states", "\n".join([
        "def excited_states(mf, singlet, extra_states=EXTRA_STATES, max_cycle=MAX_CYCLE):",
        '    """(energy in eV, oscillator strength) of each reported state, lowest first."""',
        *solve,
        "    if not converged[:count].all():",
        '        raise SystemExit("Some excited states did not converge.")',
        "    return list(zip(energies[:count] * HARTREE_EV, strengths[:count]))"]))


def write_nmr(script: Script, molecule: Molecule, result: Result) -> None:
    block, step = result.nmr, result.provenance.settings_nmr
    method = NMR_METHODS[step["method"].value]
    lines = _step_scf(script, "make_nmr_scf", "shieldings", method, step, molecule, block.device)
    script.helper("make_nmr_scf", "\n".join([*lines, "    return mf"]))
    code = ["nmr_mf = make_nmr_scf(atoms)", "nmr_energy = run_scf(nmr_mf)",
            "# GIAO shielding tensors in ppm, one 3 x 3 tensor per atom"]
    if block.device == "gpu":
        script.imports.add("from gpu4pyscf.properties import shielding")
        code += ["# GPU4PySCF fixes the convergence of the orbital response itself.",
                 "diamagnetic, paramagnetic = shielding.eval_shielding(nmr_mf)",
                 "tensors = to_numpy(diamagnetic) + to_numpy(paramagnetic)"]
    else:
        script.imports.add("from pyscf.prop import nmr")
        script.need("pyscf-properties")
        code.append(f"shieldings = nmr.{'RHF' if method.kind == 'hf' else 'RKS'}(nmr_mf)")
        meaning = {"conv_tol": "convergence of the orbital response",
                   "max_cycle_cphf": "most cycles of the orbital response",
                   "cphf": "solve the coupled equations"}
        code += [f"shieldings.{key} = {literal(value)}  # {meaning[key]}; the engine's default"
                 for key, value in block.cphf_settings.items() if key in meaning]
        code.append("tensors = np.asarray(shieldings.kernel())")
    script.section("NMR shieldings at the final structure", "\n".join(code))
    script.results += [
        'report("NMR ground-state energy", nmr_energy, 10, "hartree")',
        "for i, ((element, _), tensor) in enumerate(zip(atoms, tensors)):",
        '    report("Shielding", np.trace(tensor) / 3, 4, "ppm", i, f"Shielding {element}{i + 1}")']
    task, device = result.provenance.task, _wider(result, block.device)
    script.record("NMR ground-state energy", block.ground_state_energy_hartree,
                  ground_tolerances(task, device).energy)
    script.record("Shielding", [atom.isotropic_ppm for atom in block.atoms],
                  shielding_tolerance(device, moved=moves_atoms(task)))
    script.note("The script gives shieldings. The workbench turns them into chemical shifts "
                "with a reference or a regression, which the script leaves out.")


def step_display(result: Result) -> list[str]:
    """The property steps for the header's description of the job."""
    texts = []
    for name, block, methods in (("a UV-Vis step", result.excited_states, UV_VIS_METHODS),
                                 ("an NMR step", result.nmr, NMR_METHODS)):
        if block is not None:
            texts.append(f"{name} with {_level(methods[block.method], block.basis)}")
    return texts

