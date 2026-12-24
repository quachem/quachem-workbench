"""Frequencies, IR intensities and thermochemistry in a saved script, as runner/frequencies.py
computes them."""

from ..core.result import Result
from .agreement import ground_tolerances
from .writer import Script, literal, setting

HESSIAN = '''
def hessian_and_response(mf):
    """The analytic Hessian, and the response of the orbitals to each nuclear displacement,
    which PySCF solves for on the way and the IR intensities need."""
    calculation, responses = mf.Hessian(), []
    solve_mo1 = calculation.solve_mo1

    def keep_response(*args, **kwargs):
        solution = solve_mo1(*args, **kwargs)
        responses.append(solution[0])
        return solution

    calculation.solve_mo1 = keep_response
    hessian = to_numpy(calculation.kernel())
    return hessian, responses[0]
'''

# Both functions give [atom, coordinate, dipole component], as the runner's do.
CPU_DIPOLE = '''
def dipole_derivatives(mf, response):
    """How the dipole moment changes with each nuclear coordinate, indexed [atom, coordinate,
    dipole component]."""
    mol, coefficients, density = mf.mol, mf.mo_coeff, mf.make_rdm1()
    occupied = coefficients[:, mf.mo_occ > 0]
    overlap = mf.get_ovlp()
    dipole = np.einsum("tuv,up,vi->tpi", mol.intor_symmetric("int1e_r"), coefficients, occupied,
                       optimize=True)
    moving = mol.intor("int1e_irp").reshape(3, 3, mol.nao, mol.nao).swapaxes(0, 1)
    result = np.zeros((mol.natm, 3, 3))
    for atom, (_, _, start, stop) in enumerate(mol.aoslice_by_atom()):
        basis = np.zeros_like(moving)
        basis[..., start:stop] = moving[..., start:stop]
        basis += basis.swapaxes(-1, -2)
        orbitals = np.einsum("up,uv,xvi->xpi", coefficients, overlap, response[atom],
                             optimize=True)
        result[atom] = (mol.atom_charge(atom) * np.eye(3)
                        + np.einsum("xtuv,uv->xt", basis, density)
                        - 4 * np.einsum("tpi,xpi->xt", dipole, orbitals))
    return result
'''

GPU_DIPOLE = '''
def dipole_derivatives(mf, response):
    """How the dipole moment changes with each nuclear coordinate, indexed [atom, coordinate,
    dipole component]."""
    mol, coefficients, density = mf.mol, cupy.asarray(mf.mo_coeff), cupy.asarray(mf.make_rdm1())
    occupied = coefficients[:, cupy.asarray(mf.mo_occ) > 0]
    response = cupy.asarray(response)
    with mol.with_common_orig((0, 0, 0)):
        dipole = cupy.asarray(mol.intor("int1e_r"))
        moving = -cupy.asarray(mol.intor("int1e_irp").reshape(3, 3, mol.nao, mol.nao))
    result = np.zeros((mol.natm, 3, 3))
    for atom, (_, _, start, stop) in enumerate(mol.aoslice_by_atom()):
        basis = cupy.zeros_like(moving)
        basis[:, :, :, start:stop] += moving[:, :, :, start:stop]
        basis[:, :, start:stop] += moving[:, :, :, start:stop].transpose(0, 1, 3, 2)
        changed = cupy.einsum("up,ypi,vi->yuv", coefficients, response[atom], occupied,
                              optimize=True)
        change = (-4 * cupy.einsum("xuv,yuv->xy", dipole, changed)
                  - cupy.einsum("xyuv,vu->xy", basis, density))
        result[atom] = to_numpy(change).T + mol.atom_charge(atom) * np.eye(3)
    return result
'''

INTENSITIES = '''
def ir_intensities(mf, response, modes):
    """The IR intensity of each normal mode, in km/mol."""
    fine_structure = constants.value("fine-structure constant")
    to_km_mol = (fine_structure**2 * 1e-3 / constants.value("atomic mass constant")
                 * constants.value("electron mass") * constants.value("Avogadro constant")
                 * np.pi * constants.value("Bohr radius") / 3)
    along_mode = np.asarray(modes).reshape(-1, 3 * mf.mol.natm) @ dipole_derivatives(
        mf, response).reshape(-1, 3)
    return to_km_mol * (along_mode**2).sum(axis=1)
'''

ANALYSIS = '''
gradient = np.linalg.norm(to_numpy(mf.Gradients().kernel()), axis=1)  # one norm per atom
hessian, response = hessian_and_response(mf)
# With imaginary_freq=False, PySCF gives an imaginary frequency as a negative number.
modes = thermo.harmonic_analysis(mf.mol, hessian, imaginary_freq=False)
frequencies = np.asarray(modes["freq_wavenumber"], dtype=float)
intensities = ir_intensities(mf, response, modes["norm_mode"])
'''


def write_vibrations(script: Script, result: Result) -> None:
    """The harmonic analysis of the energy section's `mf`."""
    gpu = result.provenance.device == "gpu"
    script.imports |= {"import pyscf.grad", "from pyscf.hessian import thermo",
                       "from scipy import constants"}
    if gpu:
        script.imports.add("import cupy")
    script.helper("hessian_and_response", HESSIAN)
    script.helper("dipole_derivatives", GPU_DIPOLE if gpu else CPU_DIPOLE)
    script.helper("ir_intensities", INTENSITIES)
    if gpu:
        script.port("dipole_derivatives is adapted from GPU4PySCF 1.9.2, "
                    "gpu4pyscf/properties/ir.py (Apache-2.0, the PySCF developers).")
    script.port(("ir_intensities is" if gpu else "dipole_derivatives and ir_intensities are")
                + " adapted from pyscf-properties, pyscf/prop/infrared/rhf.py at commit 4eee5a43 "
                "(Apache-2.0, the PySCF developers).")
    script.section("Frequencies and IR intensities", ANALYSIS)
    thresholds = result.provenance.settings["opt_convergence"].value
    script.results += [
        f"# A stationary point has gradients below {literal(thresholds['convergence_grms'])} "
        f"(RMS) and {literal(thresholds['convergence_gmax'])} (largest) in the job.",
        'print(f"RMS gradient: {np.sqrt((gradient**2).mean()):.3e} hartree/bohr")',
        'print(f"Largest gradient: {gradient.max():.3e} hartree/bohr")',
        'print(f"Imaginary frequencies: {(frequencies < 0).sum()}")',
        "for i, (frequency, intensity) in enumerate(zip(frequencies, intensities)):",
        '    report("Frequency", frequency, 3, "cm-1", i)',
        '    report("IR intensity", intensity, 4, "km/mol", i)']
    limits = ground_tolerances(result.provenance.task, result.provenance.device)
    script.record("Frequency", list(result.vibrations.frequencies_cm1), limits.frequency)
    script.record("IR intensity", list(result.vibrations.ir_intensities_km_mol),
                  limits.intensity)
    _write_thermochemistry(script, result)


def _write_thermochemistry(script: Script, result: Result) -> None:
    t = result.thermochemistry
    if t is None:
        script.note("The job has no thermochemistry, so the script has none: " + (
            "the workbench could not determine the molecule's rotational symmetry number."
            if result.thermochemistry_warning else
            "the structure is not a minimum of this method (an imaginary frequency, or a "
            "gradient above the optimiser's thresholds)."))
        return
    settings = result.provenance.settings
    script.imports.add("from pyscf.data import nist")
    script.note(f"The rotational entropy uses the symmetry number {t.symmetry_number} "
                f"({t.point_group}), which the workbench found for the job's final structure "
                f"within {settings['symmetry_tolerance_bohr'].value:g} bohr. PySCF looks for "
                "symmetry within 1e-5 bohr and can find less. Change SYMMETRY_NUMBER when you "
                "change the molecule.")
    lines = [
        *setting(f"TEMPERATURE = {literal(settings['temperature_k'].value)}",
                 settings["temperature_k"], "kelvin", 0),
        *setting(f"PRESSURE = {literal(settings['pressure_pa'].value)}",
                 settings["pressure_pa"], "pascal", 0),
        f"SYMMETRY_NUMBER = {t.symmetry_number}  # of the point group {t.point_group}"]
    if t.excluded_imaginary_cm1 is not None:
        lines += ["# The imaginary mode of the saddle point is left out.",
                  'real_modes = np.real(modes["freq_au"])',
                  "real_modes = real_modes[real_modes > 0]"]
        used = "real_modes"
    else:
        used = 'modes["freq_au"]'
    script.section("Thermochemistry (rigid rotor, harmonic oscillator)", "\n".join([
        *lines, f"data = thermo.thermo(mf, {used}, TEMPERATURE, PRESSURE)",
        "# The entropy with SYMMETRY_NUMBER in place of the number PySCF found",
        'change = nist.BOLTZMANN / nist.HARTREE2J * np.log(data["sym_number"][0] '
        "/ SYMMETRY_NUMBER)",
        'entropy = data["S_tot"][0] + change',
        'gibbs = data["G_tot"][0] - TEMPERATURE * change']))
    script.results += [
        'report("Zero-point energy", data["ZPE"][0], 10, "hartree")',
        'report("Enthalpy", data["H_tot"][0], 10, "hartree")',
        'report("Gibbs energy", gibbs, 10, "hartree")',
        'report("Entropy", entropy, 12, "hartree/K")']
    limits = ground_tolerances(result.provenance.task, result.provenance.device)
    script.record("Zero-point energy", t.zpe_hartree, limits.thermal)
    script.record("Enthalpy", t.enthalpy_hartree, limits.thermal)
    script.record("Gibbs energy", t.gibbs_hartree, limits.gibbs)
    script.record("Entropy", t.entropy_hartree_per_k, limits.entropy)
