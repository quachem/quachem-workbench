import numpy as np

from ..core.calculation import ResolvedCalculation
from ..core.progress import ProgressWriter
from ..core.result import ResidualGradient, Thermochemistry, Vibrations
from .engine import to_numpy
from .errors import CalculationFailed
from .symmetry import BOHR_IN_ANGSTROM, Symmetry, SymmetryUndetermined, point_group_of


def _ir_unit_km_mol() -> float:
    from scipy.constants import physical_constants

    # Same expression as pyscf.prop.infrared.rhf.kernel_ir (pinned commit 4eee5a43).
    alpha = physical_constants["fine-structure constant"][0]
    amu = physical_constants["atomic mass constant"][0]
    m_e = physical_constants["electron mass"][0]
    n_a = physical_constants["Avogadro constant"][0]
    a_0 = physical_constants["Bohr radius"][0]
    return alpha**2 * (1e-3 / amu) * m_e * n_a * np.pi * a_0 / 3


def _intensities_from_dipole_derivatives(
    dipole_derivatives: np.ndarray, normal_modes: np.ndarray, natm: int
) -> np.ndarray:
    # dipole_derivatives is (natm, 3, 3), indexed [atom, coordinate, dipole component].
    q = normal_modes.reshape(-1, natm * 3)
    de_q = q @ np.asarray(dipole_derivatives).reshape(-1, 3)
    return _ir_unit_km_mol() * np.einsum("qt,qt->q", de_q, de_q)


def _hessian_and_orbital_response(hessian_obj):
    """Return ``hessian_obj.kernel()`` and the nuclear-displacement orbital response it solved.

    The Hessian comes from the unmodified ``kernel()`` of ``mf.Hessian()``, so it keeps every
    term that method adds (density fitting, dispersion, gCP). The wrapper records the result
    of the one coupled-perturbed solve inside ``kernel()``, and the dipole derivatives reuse
    it, which avoids a second solve of the same equations.
    """
    captured = []
    solve_mo1 = hessian_obj.solve_mo1

    def recording_solve_mo1(*args, **kwargs):
        mo1, mo_e1 = solve_mo1(*args, **kwargs)
        captured.append(mo1)
        return mo1, mo_e1

    hessian_obj.solve_mo1 = recording_solve_mo1
    try:
        hessian = to_numpy(hessian_obj.kernel())
    finally:
        del hessian_obj.solve_mo1
    if len(captured) != 1:
        raise CalculationFailed(
            "engine_error",
            f"The Hessian ran {len(captured)} coupled-perturbed solves where the IR "
            "intensities expect exactly one.",
        )
    return hessian, captured[0]


def _h2ao_dipderiv(mol) -> np.ndarray:
    """Core-Hamiltonian derivative of the dipole operator, indexed [atom, coordinate, dipole
    component, AO, AO].

    Ported from pyscf-properties infrared/rhf.py at commit 4eee5a43 (get_h2ao_dipderiv,
    Apache-2.0). Importing that module imports the whole pyscf.prop package, whose other
    modules (EFG, g-tensor, magnetizability and more) each warn at import that they are under
    testing, and the workbench uses none of them.
    """
    natm, nao = mol.natm, mol.nao
    h2ao = np.zeros((natm, 3, 3, nao, nao))
    int1e_irp = mol.intor("int1e_irp").reshape(3, 3, nao, nao).swapaxes(0, 1)
    for a in range(natm):
        _, _, a1, a2 = mol.aoslice_by_atom()[a]
        h2ao[a, :, :, :, a1:a2] = int1e_irp[:, :, :, a1:a2]
    h2ao += h2ao.swapaxes(-1, -2)
    return h2ao


# Ported from pyscf-properties infrared/rhf.py at commit 4eee5a43 (kernel_dipderiv). The
# orbital response comes from the Hessian's own solve, in the AO basis as PySCF returns it,
# so the dipole derivatives use the same (density-fitted where the SCF is) response as the
# Hessian. pyscf-properties' Infrared class would build its own non-density-fitted Hessian
# and solve the equations a second time.


def _cpu_dipole_derivatives(mf, mo1_ao) -> np.ndarray:
    from pyscf import lib

    mol = mf.mol
    mo_coeff = mf.mo_coeff
    orbo = mo_coeff[:, mf.mo_occ > 0]
    s = mf.get_ovlp()
    mo1 = np.asarray([lib.einsum("up,uv,xvi->xpi", mo_coeff, s, m) for m in mo1_ao])
    h1_dip = lib.einsum("tuv,up,vi->tpi", mol.intor_symmetric("int1e_r"), mo_coeff, orbo)
    de = np.zeros((mol.natm, 3, 3))  # [atom, coordinate, dipole component]
    for a in range(mol.natm):
        de[a] = np.eye(3) * mol.atom_charge(a)
    de += np.einsum("Axtuv,uv->Axt", _h2ao_dipderiv(mol), mf.make_rdm1())
    de -= 4 * np.einsum("tpi,Axpi->Axt", h1_dip, mo1)
    return de


# Ported from gpu4pyscf/properties/ir.py at v1.9.2 (eval_ir_freq_intensity), keeping only the
# mass-independent dipole-derivative part. The mass lookup is deliberately not ported:
# upstream uses elements.MASSES[mol.atom_charges()[i]], and with effective core potentials
# atom_charges() is the reduced charge (6 for oxygen), so oxygen gets carbon's mass.
# atom_charge(ia) below is correct for the dipole term because ECP core electrons are not
# in the density. GPU4PySCF returns the orbital response in the MO basis.


def _gpu_dipole_derivatives(mf, mo1) -> np.ndarray:
    import cupy
    from gpu4pyscf.lib.cupy_helper import contract

    mol = mf.mol
    natm, nao = mol.natm, mol.nao
    dm0 = mf.make_rdm1()
    mo_coeff = cupy.asarray(mf.mo_coeff)
    mo_occ = cupy.asarray(mf.mo_occ)
    mocc = mo_coeff[:, mo_occ > 0]
    atmlst = range(natm)
    mo1 = cupy.asarray(mo1)
    tmp = cupy.empty((3, 3, natm))  # [dipole component, coordinate, atom]
    aoslices = mol.aoslice_by_atom()
    with mol.with_common_orig((0, 0, 0)):
        hmuao = cupy.asarray(mol.intor("int1e_r"))
        hmuao11 = -cupy.asarray(mol.intor("int1e_irp").reshape(3, 3, nao, nao))
    for ia in atmlst:
        p0, p1 = aoslices[ia][2:]
        h11ao = cupy.zeros((3, 3, nao, nao))
        h11ao[:, :, :, p0:p1] += hmuao11[:, :, :, p0:p1]
        h11ao[:, :, p0:p1] += hmuao11[:, :, :, p0:p1].transpose(0, 1, 3, 2)
        dm1 = contract("ypv,up->yuv", contract("ypi,vi->ypv", mo1[ia], mocc), mo_coeff)
        tmp[:, :, ia] = -contract("xuv,yuv->xy", hmuao, dm1) * 4
        tmp[:, :, ia] -= contract("xyuv,vu->xy", h11ao, dm0)
        tmp[:, :, ia] += mol.atom_charge(ia) * cupy.eye(3)
    return to_numpy(tmp).transpose(2, 1, 0)


def hessian_and_dipole_derivatives(mf, device: str, progress: ProgressWriter | None = None
                                   ) -> tuple[np.ndarray, np.ndarray]:
    """Return the Hessian of ``mf.Hessian().kernel()`` and the dipole derivatives.

    The dipole derivatives are indexed [atom, coordinate, dipole component] in atomic units,
    and they reuse the Hessian's orbital response. Like the Hessian, they omit the response of
    the integration grid to nuclear motion, which matters most for meta-GGAs (spec section 9).
    """
    hessian, mo1 = _hessian_and_orbital_response(mf.Hessian())
    if progress is not None:
        progress.stage("ir_intensities")
    if device == "gpu":
        return hessian, _gpu_dipole_derivatives(mf, mo1)
    return hessian, _cpu_dipole_derivatives(mf, mo1)


def residual_gradient(mf, calc: ResolvedCalculation) -> ResidualGradient:
    """The nuclear gradient of the converged SCF ``mf`` at its own geometry.

    ``mf.Gradients()`` reuses the converged orbitals, so the check costs one gradient and no
    SCF. It is the gradient class the optimiser uses (PySCF's geomeTRIC interface calls
    ``mf.nuc_grad_method()``), with the same terms: dispersion and gCP on the CPU, dispersion on
    the GPU, and no integration-grid response, so the thresholds mean the same here as in an
    optimisation. The thresholds come from the resolved opt_convergence setting.
    """
    # PySCF attaches Gradients() to its CPU SCF classes only once pyscf.grad is imported
    # (pyscf/grad/rks.py sets dft.rks.RKS.Gradients); without it, scf.hf raises
    # NotImplementedError. GPU4PySCF's classes define it themselves.
    import pyscf.grad  # noqa: F401

    gradient = to_numpy(mf.Gradients().kernel())
    convergence = calc.value("opt_convergence")
    return ResidualGradient(
        gradient_hartree_per_bohr=[tuple(float(v) for v in row) for row in gradient],
        rms_threshold_hartree_per_bohr=convergence["convergence_grms"],
        max_threshold_hartree_per_bohr=convergence["convergence_gmax"],
        grid_level=mf.grids.level if hasattr(mf, "grids") else None,
    )


def vibrational_analysis(mf, calc: ResolvedCalculation, device: str,
                         progress: ProgressWriter | None = None, *, return_hessian: bool = False):
    """Return the Vibrations of ``mf`` (frequencies, IR intensities, residual gradient and
    normal modes) and the harmonic frequencies in atomic units that RRHO thermochemistry takes,
    and with return_hessian the (natm, natm, 3, 3) Hessian as a third element."""
    from pyscf.hessian import thermo

    mol = mf.mol
    if progress is not None:
        progress.stage("hessian")
    gradient = residual_gradient(mf, calc)
    hessian, dipole_derivatives = hessian_and_dipole_derivatives(mf, device, progress)
    modes = thermo.harmonic_analysis(mol, hessian, imaginary_freq=False)
    frequencies = np.asarray(modes["freq_wavenumber"], dtype=float)
    intensities = _intensities_from_dipole_derivatives(
        dipole_derivatives, np.asarray(modes["norm_mode"]), mol.natm
    )
    # norm_mode is (modes, atoms, 3): Cartesian displacements, in the order of the frequencies.
    norm_mode = np.asarray(modes["norm_mode"], dtype=float).reshape(len(frequencies), mol.natm, 3)
    vibrations = Vibrations(
        frequencies_cm1=[float(f) for f in frequencies],
        ir_intensities_km_mol=[float(i) for i in intensities],
        residual_gradient=gradient,
        normal_modes=[[tuple(float(v) for v in row) for row in mode] for mode in norm_mode],
    )
    if return_hessian:
        return vibrations, modes["freq_au"], hessian
    return vibrations, modes["freq_au"]


def real_mode_frequencies_au(freq_au) -> np.ndarray:
    """The positive real entries of PySCF's harmonic frequencies. With imaginary_freq=False,
    PySCF returns an imaginary mode as a negative real number, and RRHO thermochemistry at a
    first-order saddle leaves that mode out."""
    values = np.asarray(freq_au)
    values = values.real if np.iscomplexobj(values) else values
    return values[values > 0]


def molecular_symmetry(mol, calc: ResolvedCalculation) -> Symmetry:
    """The point group and rotational symmetry number of ``mol``, found within the resolved
    symmetry_tolerance_bohr setting (runner/symmetry.py). Raises SymmetryUndetermined when
    they cannot be determined."""
    tolerance = calc.value("symmetry_tolerance_bohr") * BOHR_IN_ANGSTROM
    elements = [mol.atom_pure_symbol(i) for i in range(mol.natm)]
    return point_group_of(elements, mol.atom_coords(unit="Angstrom"),
                          mol.atom_mass_list(isotope_avg=True), tolerance)


def symmetry_warning(calc: ResolvedCalculation, exc: Exception) -> str:
    """The plain-language warning for a minimum whose symmetry number could not be found."""
    tolerance = calc.value("symmetry_tolerance_bohr")
    return (
        "The rotational symmetry number of this structure could not be determined within the "
        f"symmetry tolerance of {tolerance:.3g} bohr ({exc}), so the thermochemistry was not "
        "computed. The frequencies and IR intensities do not depend on it. Set "
        "symmetry_tolerance_bohr in the [calculation] section, smaller for a structure that "
        "is not symmetric or larger for a symmetric structure with noisy coordinates, and "
        "repeat the frequency calculation."
    )


def rrho_thermochemistry(mf, freq_au, calc: ResolvedCalculation,
                         symmetry: Symmetry | None = None,
                         excluded_imaginary_cm1: float | None = None) -> Thermochemistry:
    """Rigid-rotor harmonic-oscillator thermochemistry from PySCF's ``thermo.thermo``, with the
    workbench's symmetry number.

    ``thermo.thermo`` finds its own symmetry number at 1e-5 bohr (pyscf.symm.geom.TOLERANCE).
    The symmetry number enters only the rotational partition function, as q_rot proportional
    to 1/sigma for linear and nonlinear rotors (and not at all for an atom), so replacing
    PySCF's sigma with the workbench's adds R ln(sigma_pyscf / sigma) to the entropy and
    subtracts T times that from the Gibbs energy, exactly. The enthalpy does not depend on it.
    """
    from pyscf.data import nist
    from pyscf.hessian import thermo

    if symmetry is None:
        symmetry = molecular_symmetry(mf.mol, calc)
    t, p = calc.value("temperature_k"), calc.value("pressure_pa")
    data = thermo.thermo(mf, freq_au, t, p)
    expected_units = {"ZPE": "Eh", "H_tot": "Eh", "G_tot": "Eh", "S_tot": "Eh/K"}
    for key, unit in expected_units.items():
        if data[key][1] != unit:
            raise CalculationFailed(
                "engine_error",
                f"PySCF reported {key} in {data[key][1]!r} where the workbench expects {unit!r}.",
            )
    r_hartree = nist.BOLTZMANN / nist.HARTREE2J  # the gas constant per molecule, as in thermo
    shift = r_hartree * (np.log(float(data["sym_number"][0])) - np.log(symmetry.symmetry_number))
    return Thermochemistry(
        temperature_k=t, pressure_pa=p,
        zpe_hartree=float(data["ZPE"][0]), enthalpy_hartree=float(data["H_tot"][0]),
        gibbs_hartree=float(data["G_tot"][0]) - t * shift,
        entropy_hartree_per_k=float(data["S_tot"][0]) + shift,
        point_group=symmetry.point_group, symmetry_number=symmetry.symmetry_number,
        excluded_imaginary_cm1=excluded_imaginary_cm1,
    )


def harmonic_analysis_with_ir(mf, calc: ResolvedCalculation, device: str,
                              progress: ProgressWriter | None = None, *,
                              saddle_allowed: bool = False, return_hessian: bool = False):
    """Return the Vibrations, the Thermochemistry or None, and a warning that explains why a
    minimum has no thermochemistry, or None; with return_hessian, the (natm, natm, 3, 3)
    Hessian as a fourth element. progress, when given, records the Hessian and IR-intensity
    stages as they start.

    saddle_allowed (ts jobs): a first-order saddle point also gets RRHO thermochemistry, from
    its real modes only, with the imaginary frequency recorded in excluded_imaginary_cm1."""
    vibrations, freq_au, hessian = vibrational_analysis(mf, calc, device, progress,
                                                        return_hessian=True)

    def out(thermo, warning):
        return (vibrations, thermo, warning, hessian) if return_hessian else (
            vibrations, thermo, warning)

    # RRHO thermochemistry assumes a stationary minimum, so it is computed only for a minimum:
    # no imaginary frequency and a residual gradient below the optimiser's thresholds (project
    # lead, 2026-11-23, provisional; docs/decisions.md). A ts job also takes a first-order
    # saddle, without its imaginary mode.
    saddle = saddle_allowed and vibrations.stationary_point == "first-order saddle"
    if not (vibrations.is_minimum or saddle):
        return out(None, None)
    try:
        symmetry = molecular_symmetry(mf.mol, calc)
    except SymmetryUndetermined as exc:
        # The frequencies do not depend on the symmetry number, so only the thermochemistry
        # is withheld.
        return out(None, symmetry_warning(calc, exc))
    if saddle:
        excluded = min(vibrations.frequencies_cm1)
        return out(rrho_thermochemistry(mf, real_mode_frequencies_au(freq_au), calc, symmetry,
                                        excluded_imaginary_cm1=excluded), None)
    return out(rrho_thermochemistry(mf, freq_au, calc, symmetry), None)
