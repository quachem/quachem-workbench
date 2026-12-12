"""The UV-Vis step: its own SCF, with IEF-PCM when the job names a solvent, then the excited
states by TDDFT or the Tamm-Dancoff approximation (for Hartree-Fock, TDHF or CIS).

The step computes `extra_states` more states per spin than it reports, because a Davidson solver
can miss a weak root (docs/evidence/2026-11-28-uv-vis-pcm-probe). With a solvent, the
excitations use non-equilibrium solvation, the default of the engines' TDDFT() and TDA() on a
PCM object, which takes the optical dielectric constant n² for the response (the same probe).
"""

import math
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Literal

import numpy as np

from ..core.methods import UV_VIS_METHODS
from ..core.molecule import Molecule
from ..core.result import (
    ExcitedState,
    ExcitedStates,
    ExcitedStatesRetry,
    OrbitalPair,
    Solvation,
)
from ..core.setting import ResolvedSetting
from ..core.spectrum import ev_to_nm, nm_to_ev
from ..core.units import HARTREE_TO_EV
from .engine import _mole, composite_3c_scf, run_scf, to_numpy
from .errors import CalculationFailed
from .overlap import overlap_lambda

Spin = Literal["singlet", "triplet"]


def labels_wanted(step: dict[str, ResolvedSetting]) -> bool:
    """True when a validation job asks for state labels (validation_symmetry)."""
    setting = step.get("validation_symmetry")
    return setting is not None and setting.value is True


def build_uv_vis_scf(molecule: Molecule, step: dict[str, ResolvedSetting], device: str):
    """The step's SCF: the UV-Vis method in its basis, with equilibrium IEF-PCM when a solvent
    is named (with_solvent.method = "IEF-PCM", with_solvent.solvent = <name>). A validation job
    that asks for state labels gets a molecule built with point-group symmetry, in the same
    coordinates, so the energies do not change."""
    m = UV_VIS_METHODS[step["method"].value]
    symmetry = labels_wanted(step)
    if m.kind == "composite-3c":
        mf = composite_3c_scf(molecule, m.pyscf_xc, m.name, device, symmetry)
        # The block records step["basis"]; the molecule's basis comes from dft3c.
        if str(mf.mol.basis).lower() != step["basis"].value:
            raise RuntimeError(f"{m.display} ran in {mf.mol.basis}, but the step resolved "
                               f"{step['basis'].value}")
    else:
        mol = _mole(molecule, step["basis"].value, symmetry)
        if m.kind == "hf":
            if device == "cpu":
                from pyscf import scf

                mf = scf.RHF(mol)
            else:
                from gpu4pyscf import scf as gscf

                mf = gscf.RHF(mol)
        elif device == "cpu":
            from pyscf import dft

            mf = dft.RKS(mol, xc=m.pyscf_xc)
        else:
            from gpu4pyscf.dft import rks

            mf = rks.RKS(mol, xc=m.pyscf_xc)
    mf.conv_tol = step["scf_conv_tol"].value
    mf.max_cycle = step["scf_max_cycle"].value
    if hasattr(mf, "grids"):
        mf.grids.level = step["grid_level"].value
    if step["solvent"].value is not None:
        # The Task 2 probe ran mf.PCM() on both engines' SCF objects.
        mf = mf.PCM()
        mf.with_solvent.method = "IEF-PCM"
        mf.with_solvent.solvent = step["solvent"].value
    return mf


# The lowest TDA root the step reports, in hartree. Both engines' TDA pickeig drop the roots at
# or below positive_eig_threshold (PySCF 2.15.1 TDBase.positive_eig_threshold,
# pyscf/tdscf/rhf.py, which GPU4PySCF 1.9.2 gpu4pyscf/tdscf/rhf.py copies). The step turns
# that filter off and fails the job itself when the lowest root is below this value
# (check_tda_lowest_root). The workbench keeps the engines' value; provisional.
TDA_THRESHOLD = 1e-3


def _td(mf, step: dict[str, ResolvedSetting], spin: Spin):
    """The TD object of the step: TDA, TDDFT, or for Hartree-Fock CIS (TDA) and TDHF (tddft).
    A TDA object keeps every root, so a root below TDA_THRESHOLD reaches
    check_tda_lowest_root."""
    approx = step["approximation"].value
    hf = UV_VIS_METHODS[step["method"].value].kind == "hf"
    td = mf.TDA() if approx == "tda" else (mf.TDHF() if hf else mf.TDDFT())
    td.singlet = spin == "singlet"
    td.conv_tol = step["conv_tol"].value
    td.max_cycle = step["max_cycle"].value
    if approx == "tda":
        # Both engines' TDA pickeig keep the roots above this attribute (PySCF 2.15.1
        # pyscf/tdscf/rhf.py TDA.kernel; GPU4PySCF 1.9.2 gpu4pyscf/tdscf/rhf.py TDA.kernel).
        td.positive_eig_threshold = -np.inf
    return td


_TDA_SUGGESTION = ('Set approximation = "tda" in the [calculation.uv_vis] section; the '
                   "Tamm-Dancoff approximation keeps the excitation energies real when the "
                   "ground state is unstable toward these excitations.")
_CHECK_GROUND_STATE = "Check the ground state: the structure, the charge and the method."


def lr_eig_module(device: str):
    """The engine module of the TD Davidson solvers (eigh for TDA, real_eig for full response),
    which read MAX_SPACE_INC and, in real_eig, TDDFT_subspace_eigen_solver through their
    module-global names (PySCF 2.15.1 pyscf/tdscf/_lr_eig.py; GPU4PySCF 1.9.2
    gpu4pyscf/tdscf/_lr_eig.py)."""
    if device == "cpu":
        from pyscf.tdscf import _lr_eig
    else:
        from gpu4pyscf.tdscf import _lr_eig
    return _lr_eig


# The fewest Ritz vectors the Davidson solve of a TD calculation follows and expands in each
# iteration: PySCF 2.15.1's MAX_SPACE_INC (pyscf/tdscf/_lr_eig.py), which the workbench applies
# on both engines (davidson_space_inc).
MIN_SPACE_INC = 20


def davidson_space_inc(nstates: int) -> int:
    """The MAX_SPACE_INC the step gives the engine's Davidson solver for nstates roots: twice the
    roots, and at least MIN_SPACE_INC. Both engines' solvers follow max(nstates,
    min(MAX_SPACE_INC, half the vector length)) Ritz vectors (eigh and real_eig in
    pyscf/tdscf/_lr_eig.py and gpu4pyscf/tdscf/_lr_eig.py). GPU4PySCF 1.9.2 sets MAX_SPACE_INC
    to None (pyscf/gpu4pyscf pull request 704), so its solver followed only the requested roots,
    and a root whose Ritz value started above them was never expanded: benzene's bright E1u pair
    was missing from GPU spectra (docs/evidence/2026-12-09-uv-vis-davidson-space). Twice the
    roots is a workbench choice, provisional; at ten roots or fewer the value is PySCF's own."""
    return max(MIN_SPACE_INC, 2 * nstates)


@contextmanager
def davidson_space(module, nstates: int):
    """Sets `module.MAX_SPACE_INC` to davidson_space_inc(nstates) while the block runs, and
    restores the engine's value afterwards, also after an error."""
    original = module.MAX_SPACE_INC
    module.MAX_SPACE_INC = davidson_space_inc(nstates)
    try:
        yield
    finally:
        module.MAX_SPACE_INC = original


@dataclass
class SubspaceRecord:
    """What the subspace solves of one full-response TD calculation showed: the number of
    calls, the most roots one call dropped, and the first proven complex instability of A − B
    (a description, or None)."""
    calls: int = 0
    dropped: int = 0
    failure: str | None = None
    # Roots the engine dropped while the projected A + B had no eigenvalue below
    # -A_PLUS_B_TOLERANCE: zero modes of a linearly dependent trial space, not an instability.
    zero_modes: int = 0
    # The lowest placeholder energy (hartree) that _padded put in for a lost zero mode, or None.
    # A reported root at or above it is not a real root (run_excitations).
    placeholder: float | None = None


class UnstableReference(Exception):
    """Raised by the watched solver as soon as a call proves the ground state unstable, so the
    TD calculation stops instead of finishing a spectrum that the step discards."""


# A projected A − B with a lowest eigenvalue below -1e-5 hartree is taken as not positive
# definite. This is a fixed 1e-5 hartree (the default TD conv_tol), a workbench choice,
# provisional: it is well
# above the rounding error of an m × m matrix of hartree-sized entries (about 1e-12) and
# below the -1e-4 at which GPU4PySCF 1.9.2 itself raises for the same matrix.
A_MINUS_B_TOLERANCE = 1e-5
# A root that the engine dropped (omega² ≤ 0) shows an instability only when the projected
# A + B has an eigenvalue below -1e-5 hartree. A trial space that has become linearly dependent
# gives A + B eigenvalues of about +1e-15 and drops their roots without any negative direction
# (docs/evidence/2026-12-08-cluster-uv-vis, diazirine B3LYP/def2-TZVP singlets at 4 threads).
# The same fixed 1e-5 hartree as A_MINUS_B_TOLERANCE, a workbench choice, provisional.
A_PLUS_B_TOLERANCE = 1e-5


def lowest_a_minus_b(a, b, sign: int = -1) -> float | None:
    """The lowest eigenvalue of the projected A − B (or of A + B with sign=+1), or None when it
    cannot be computed. A matrix with NaN or inf entries gives None: eigvalsh raises no error
    for one and may return NaN or a finite but meaningless value, and diverged vectors are an
    engine error."""
    try:
        m = to_numpy(a) + sign * to_numpy(b)
        if not np.all(np.isfinite(m)):
            return None
        lowest = float(np.linalg.eigvalsh(m)[0])
    except (np.linalg.LinAlgError, ValueError, TypeError):
        return None
    return lowest if np.isfinite(lowest) else None


def failed_operation(exc: Exception) -> str:
    """Names the operation that a linear-algebra error of the subspace solve came from."""
    text = str(exc).lower()
    if "positive definite" in text:
        return "Cholesky factorisation"
    if "singular" in text:
        return "inverse"
    return "linear-algebra operation"


# The energy (hartree) of a root that a dependent trial space lost and _padded put back: about
# 27 keV, above any excitation a TD step computes in every symmetry sector, so real_eig, which
# sorts the roots of all sectors together, places it after every real root.
PLACEHOLDER_ROOT = 1e3


def _padded(omega, x, y, nroots: int):
    """The first nroots roots, with the roots a dependent trial space lost put back last.
    real_eig asks each symmetry sector for all of its roots and stores them in a slice of
    that size (PySCF 2.15.1 and GPU4PySCF 1.9.2 pyscf/tdscf/_lr_eig.py, real_eig), so a short
    answer would not fit. A lost root comes back above every kept one, with zero vectors, and
    the solver, which follows the lowest roots, never expands it."""
    missing = nroots - len(omega)
    if missing <= 0:
        return omega[:nroots], x[:, :nroots], y[:, :nroots]
    xp = sys.modules["cupy"] if type(omega).__module__.startswith("cupy") else np
    fill = xp.asarray([PLACEHOLDER_ROOT] * missing, dtype=omega.dtype)
    zeros = xp.zeros((x.shape[0], missing), dtype=x.dtype)
    return (xp.concatenate([omega, fill]), xp.concatenate([x, zeros], axis=1),
            xp.concatenate([y, zeros], axis=1))


@contextmanager
def watch_subspace_solver(module):
    """Replaces `module.TDDFT_subspace_eigen_solver` while the block runs, and restores it
    afterwards, also after an error. The replacement calls the engine's function for every
    root of the subspace (nroots = a.shape[0]), checks the result, and returns the first
    `nroots` roots, which are the roots the engine would have returned, so the results of a
    stable TD calculation do not change.

    The engine's function keeps only the roots with ω² > 0 and drops the others without an
    error. In real_eig the projected matrices are a + b = (V+W)ᵀ(A+B)(V+W) and
    a − b = (V−W)ᵀ(A−B)(V−W), and the matrix whose eigenvalues are ω² is congruent to a + b.
    By Sylvester's law of inertia a dropped root therefore gives a vector u with
    uᵀ(A+B)u ≤ 0, so the restricted ground state is unstable toward real orbital rotations of
    the step's spin (Bauernschmitt and Ahlrichs, J. Chem. Phys. 1996, 104, 9047). The wrapper
    records the drop and raises UnstableReference, which stops the TD calculation.

    The engine's function fails when the projected A − B is not positive definite: PySCF
    2.15.1 raises LinAlgError from scipy.linalg.cholesky or from an inverse, which real_eig
    catches (on a fresh start it raises RuntimeError("... a saddle-point solution."), and
    otherwise it restarts from the previous Ritz vectors without an error); GPU4PySCF 1.9.2
    raises RuntimeError("GGT matrix is not positive definite ...") when the lowest eigenvalue
    is below -1e-4 and otherwise continues with inf or NaN from CuPy's inverse. A singular
    trial subspace fails the same way, so the failure alone does not show an instability. The
    wrapper therefore computes the eigenvalues of the small matrix a − b. When the lowest is
    below -A_MINUS_B_TOLERANCE, a − b = (V−W)ᵀ(A−B)(V−W) shows a vector u = (V−W)z with
    uᵀ(A−B)u < 0, an instability toward complex rotations however ill-conditioned the metric
    is; the wrapper records it and raises UnstableReference. Otherwise it raises the original
    error, or a RuntimeError for non-finite roots, and the step reports an engine error
    (docs/evidence/2026-12-01-uv-vis-stability, probe 6)."""
    original = module.TDDFT_subspace_eigen_solver
    record = SubspaceRecord()

    def complex_instability(a, b, what: str, exc: Exception | None):
        lowest = lowest_a_minus_b(a, b)
        if lowest is None or lowest >= -A_MINUS_B_TOLERANCE:
            return
        record.failure = record.failure or (
            f"the projected A − B has a lowest eigenvalue of {lowest:.3g} hartree and {what}")
        raise UnstableReference(record.failure) from exc

    def solver(a, b, sigma, pi, nroots):
        m = a.shape[0]
        record.calls += 1
        try:
            omega, x, y = original(a, b, sigma, pi, m)
        except np.linalg.LinAlgError as exc:  # scipy.linalg.LinAlgError is this class
            complex_instability(a, b, f"the {failed_operation(exc)} failed: {exc}", exc)
            raise
        except RuntimeError as exc:
            if "not positive definite" in str(exc):
                complex_instability(a, b, "the Cholesky factorisation failed", exc)
            raise
        if not np.all(np.isfinite(to_numpy(omega))):
            complex_instability(a, b, "the subspace solve returned non-finite roots", None)
            raise RuntimeError("the subspace solve returned non-finite excitation energies")
        if len(omega) < m:
            lowest = lowest_a_minus_b(a, b, sign=1)
            if lowest is not None and lowest >= -A_PLUS_B_TOLERANCE:
                # No negative direction of A + B: the dropped roots are zero modes of a
                # linearly dependent trial space, and the positive roots stand.
                record.zero_modes += m - len(omega)
                padded = _padded(omega, x, y, nroots)
                if len(padded[0]) > len(omega):
                    fill = float(padded[0][len(omega)])
                    record.placeholder = (fill if record.placeholder is None
                                          else min(record.placeholder, fill))
                return padded
            record.dropped = max(record.dropped, m - len(omega))
            raise UnstableReference(f"the subspace solve dropped {m - len(omega)} root(s)")
        return omega[:nroots], x[:, :nroots], y[:, :nroots]

    module.TDDFT_subspace_eigen_solver = solver
    try:
        yield record
    finally:
        module.TDDFT_subspace_eigen_solver = original


def _instability(spin: Spin, record: SubspaceRecord) -> CalculationFailed:
    """The step's failure for a full-response TD calculation whose record shows an unstable
    ground state."""
    if record.failure is not None:
        return CalculationFailed(
            "ground_state_unstable",
            "The restricted ground state is unstable for this method toward complex orbital "
            f"rotations, so the full linear-response calculation of the {spin} states has no "
            "real solution and the step cannot report them.",
            suggestions=[_TDA_SUGGESTION, _CHECK_GROUND_STATE])
    suggestions = [_CHECK_GROUND_STATE]
    if spin == "triplet":
        suggestions.insert(0, _TDA_SUGGESTION)
    return CalculationFailed(
        "ground_state_unstable",
        f"The restricted ground state is unstable for this method toward {spin} excitations: "
        f"the linear-response calculation found a {spin} excitation whose squared energy is "
        f"zero or negative, so it has no real energy for the lowest {spin} states and the "
        "step cannot report them.",
        suggestions=suggestions)


def run_excitations(mf, step: dict[str, ResolvedSetting], *, spin: Spin, nstates: int,
                    device: str):
    """(energies in hartree, oscillator strengths, transition dipoles (n, 3), xy, converged,
    the dielectric constant of the TD calculation's solvent object or None in the gas phase)
    for nstates states; TDA, TDDFT, or for Hartree-Fock CIS (TDA) and TDHF (tddft); the
    excitations use non-equilibrium PCM when the SCF has a solvent (TDA() and TDDFT()
    defaults), so that dielectric constant is the optical one, n² (Task 2 probe).

    A full-response calculation runs under watch_subspace_solver, and the step fails with
    ground_state_unstable when the record shows a dropped root or a failure of the projected
    A − B, also when the engine then raised an error or ended without one."""
    td = _td(mf, step, spin)
    td.nstates = nstates
    module = lr_eig_module(device)
    if step["approximation"].value == "tda":
        with davidson_space(module, nstates):
            td.kernel()
    else:
        with davidson_space(module, nstates), watch_subspace_solver(module) as record:
            try:
                td.kernel()
            except Exception as exc:
                if record.failure is None and not record.dropped:
                    raise
                raise _instability(spin, record) from exc
        if record.failure is not None or record.dropped:
            raise _instability(spin, record)
        if record.placeholder is not None and np.any(to_numpy(td.e) >= record.placeholder):
            # A placeholder of a lost zero mode reached the reported roots (_padded): the
            # dependent trial space left fewer real roots than the states requested.
            raise RuntimeError(f"the {spin} TD calculation found fewer real roots than the "
                               f"{nstates} states requested: its trial space became linearly "
                               "dependent")
        if record.calls == 0:
            # GPU4PySCF's CasidaTDDFT, used for functionals without exact exchange, solves
            # for ω² without this function (gpu4pyscf/tdscf/rks.py); no offered method uses it.
            raise RuntimeError("the full-response calculation did not call the subspace "
                               "solver that the stability check reads")
    e = to_numpy(td.e)
    if not np.all(np.isfinite(e)):
        raise RuntimeError(f"the {spin} TD calculation returned non-finite excitation energies")
    f = to_numpy(td.oscillator_strength(gauge="length")) if spin == "singlet" else np.zeros_like(e)
    dip = to_numpy(td.transition_dipole()) if spin == "singlet" else np.zeros((len(e), 3))
    xy = [(to_numpy(x), to_numpy(y) if not isinstance(y, int) else None) for x, y in td.xy]
    solvent = getattr(td, "with_solvent", None)
    eps = None if solvent is None else engine_eps(solvent)
    return e, f, dip, xy, np.atleast_1d(to_numpy(td.converged)).astype(bool), eps


def check_tda_lowest_root(spin: Spin, lowest: float) -> None:
    """Fails a TDA step with ground_state_unstable when its lowest root (hartree), the lowest
    eigenvalue of A, is below TDA_THRESHOLD. A root below zero shows that the restricted
    ground state is unstable for the method. A root from zero up to the threshold is too
    close to zero for the step to report reliably. A Davidson root is an upper bound of the
    lowest eigenvalue, so an unconverged root below the threshold fails the step as well, and
    an unconverged root above it is left to the convergence check of the reported states."""
    if lowest >= TDA_THRESHOLD:
        return
    ev = lowest * HARTREE_TO_EV
    if lowest < 0:
        message = (f"The lowest {spin} excitation energy of the Tamm-Dancoff calculation is "
                   f"{ev:.4f} eV, below zero, so the restricted ground state is unstable for "
                   "this method and the step cannot report the lowest states.")
    else:
        message = (f"The lowest {spin} excitation energy of the Tamm-Dancoff calculation is "
                   f"{ev:.4f} eV, below the workbench's limit of "
                   f"{TDA_THRESHOLD * HARTREE_TO_EV:.4f} eV, which is too close to zero for "
                   "the step to report it reliably.")
    raise CalculationFailed("ground_state_unstable", message, suggestions=[_CHECK_GROUND_STATE])


def engine_eps(solvent) -> float | None:
    """The dielectric constant a solvent object's build() uses. PySCF's PCM stores it in eps
    when the solvent is named. GPU4PySCF 1.9.2's PCM leaves eps as None unless the caller sets
    it, and build() takes get_eps(), which returns eps or else the static constant from the
    solvent table by the solvent's name (gpu4pyscf/solvent/pcm.py, PCM.get_eps and PCM.build;
    docs/evidence/2026-11-28-uv-vis-gpu-agreement)."""
    get_eps = getattr(solvent, "get_eps", None)
    value = get_eps() if callable(get_eps) else solvent.eps
    return None if value is None else float(value)


def _orbital_label(i: int, a: int, homo: int) -> str:
    lumo = homo + 1
    occ = "HOMO" if i == homo else f"HOMO−{homo - i}"
    vir = "LUMO" if a == lumo else f"LUMO+{a - lumo}"
    return f"{occ} → {vir}"


def orbital_pairs(xy, mo_occ: np.ndarray, threshold: float = 0.1) -> list[list[OrbitalPair]]:
    """For each state, the occupied-to-virtual pairs of weight `threshold` or more, strongest
    first. The weight of pair (i, a) is max(X_ia² − Y_ia², 0) / Σ max(X² − Y², 0) for TDDFT and
    X_ia² / ΣX² for TDA (Y is None). The X² − Y² terms of a state can be negative, and
    normalising them as they are can give one pair a weight above 1, so only the positive
    terms count (docs/decisions.md, "UV-Vis display defaults"; provisional)."""
    nocc = int(np.count_nonzero(np.asarray(mo_occ) > 0))
    homo = nocc - 1
    result = []
    for x, y in xy:
        x = np.asarray(x).reshape(nocc, -1)
        w = x ** 2 if y is None else np.maximum(x ** 2 - np.asarray(y).reshape(nocc, -1) ** 2, 0)
        w = w / w.sum()
        pairs = []
        for i, j in zip(*np.nonzero(w >= threshold), strict=True):
            a = nocc + int(j)
            pairs.append(OrbitalPair(occupied=int(i), virtual=a,
                                     label=_orbital_label(int(i), a, homo), weight=float(w[i, j])))
        pairs.sort(key=lambda p: p.weight, reverse=True)
        result.append(pairs)
    return result


def build_states(spin: Spin, e: np.ndarray, f: np.ndarray, dip: np.ndarray, xy, conv: np.ndarray,
                 mo_occ: np.ndarray, count: int, lam: dict[int, float] | None = None
                 ) -> list[ExcitedState]:
    """The first `count` states of one spin from the engine's arrays, in order of energy, with
    orbital pairs for the converged ones. The engines drop the roots of a reference that is
    unstable for the step, so the step checks the reference with each TD calculation
    (run_excitations and check_tda_lowest_root)."""
    converged = [k for k in range(count) if conv[k]]
    pairs = dict(zip(converged, orbital_pairs([xy[k] for k in converged], mo_occ), strict=True))
    e_ev = e * HARTREE_TO_EV
    return [
        ExcitedState(
            index=k + 1, spin=spin, energy_ev=float(e_ev[k]), energy_hartree=float(e[k]),
            wavelength_nm=ev_to_nm(float(e_ev[k])), oscillator_strength=float(f[k]),
            transition_dipole_au=tuple(float(v) for v in dip[k]),
            pairs=tuple(pairs.get(k, ())), overlap_lambda=(lam or {}).get(k),
            converged=bool(conv[k]),
        )
        for k in range(count)
    ]


def label_states(mf, states: list[ExcitedState]) -> list[ExcitedState]:
    """Each state with its irreducible representation in Mulliken's axis convention, from its
    strongest orbital pair (validation/symmetry_labels.py, state_irrep). A state without pairs,
    whose orbitals have no single label, or whose structure's axes the convention does not fix,
    keeps None."""
    from ..validation.symmetry_labels import state_irrep

    labelled = []
    for state in states:
        label = None
        if state.pairs:
            try:
                label = state_irrep(mf.mol, mf.mo_coeff, state.pairs[0])
            except ValueError:
                label = None
        labelled.append(state.model_copy(update={"symmetry": label}))
    return labelled


def _spin_states(mf, step, spin: Spin, device: str) -> tuple[list[ExcitedState], list[bool],
                                                             int, float | None]:
    """The reported states of one spin with their convergence flags, the convergence flags of
    the extra states, the number of states computed and the TD solvent object's dielectric
    constant. With min_wavelength_nm, the state count is raised until the last reported state
    reaches the wavelength or the limit. The extra states are the last `extra_states` roots
    computed; states between the reported ones and those are neither reported nor extra.
    A TDA step checks its lowest root after each TD calculation (check_tda_lowest_root), and
    run_excitations checks each full-response calculation as it runs."""
    states = step["states"].value
    extra = step["extra_states"].value
    max_states = step["max_states"].value
    min_nm = step["min_wavelength_nm"].value
    limit = max_states + extra
    n = states + extra
    tda = step["approximation"].value == "tda"
    while True:
        e, f, dip, xy, conv, eps = run_excitations(mf, step, spin=spin, nstates=n,
                                                   device=device)
        order = np.argsort(e, kind="stable")
        e, f, dip, conv = e[order], f[order], dip[order], conv[order]
        xy = [xy[k] for k in order]
        if tda:
            check_tda_lowest_root(spin, float(e[0]))
        if min_nm is None:
            count = states
            break
        reached = np.nonzero(e[: n - extra] * HARTREE_TO_EV >= nm_to_ev(min_nm))[0]
        if reached.size:
            count = max(states, int(reached[0]) + 1)
            break
        if n >= limit:
            count = n - extra
            break
        n = min(limit, 2 * n)
    count = min(count, max_states, len(e))
    ok = [k for k in range(count) if conv[k]]
    lam = dict(zip(ok, overlap_lambda(mf, [xy[k] for k in ok], step["approximation"].value),
                   strict=True))
    reported = build_states(spin, e, f, dip, xy, conv, to_numpy(mf.mo_occ), count, lam)
    if labels_wanted(step):
        reported = label_states(mf, reported)
    return reported, [bool(c) for c in conv[n - extra:]], n, eps


# Provisional: when a reported state does not converge within the step's max_cycle Davidson
# iterations, the step runs that spin again with RETRY_CYCLE_FACTOR times as many iterations
# (300 for the default of 100), and if a state still does not converge, once more with
# RETRY_EXTRA_STATES more roots as well, because a root that will not settle is often close to
# one just above the computed window. Only the requested states are reported (docs/decisions.md,
# "Retrying unconverged excited states").
RETRY_CYCLE_FACTOR = 3
RETRY_EXTRA_STATES = 5
_RETRY_SOURCE = ("Workbench retry after a reported state did not converge (runner/excited.py, "
                 "RETRY_CYCLE_FACTOR and RETRY_EXTRA_STATES)")


def retry_steps(step: dict[str, ResolvedSetting]) -> list[dict[str, ResolvedSetting]]:
    """The step's settings for each retry, in order: more iterations, then more iterations and
    more roots."""
    def changed(**values) -> dict[str, ResolvedSetting]:
        return {**step, **{key: ResolvedSetting(value=value, origin="default",
                                                source=_RETRY_SOURCE, provisional=True)
                           for key, value in values.items()}}

    cycles = RETRY_CYCLE_FACTOR * step["max_cycle"].value
    return [changed(max_cycle=cycles),
            changed(max_cycle=cycles,
                    extra_states=step["extra_states"].value + RETRY_EXTRA_STATES)]


def _unconverged(states: list[ExcitedState]) -> int:
    return sum(not s.converged for s in states)


def _ran(engine_value: float | None, setting: ResolvedSetting, name: str) -> float:
    """The dielectric constant the engine used, after checking that it is the resolved one,
    so the recorded block states what ran."""
    if engine_value is None or not math.isclose(engine_value, setting.value, rel_tol=1e-9):
        raise RuntimeError(f"the engine used {name} = {engine_value}, but the step resolved "
                           f"{setting.value}")
    return engine_value


def excited_states(molecule: Molecule, step: dict[str, ResolvedSetting], device: str,
                   choice_reason: str, gpu, gpu_mode, progress) -> ExcitedStates:
    """Runs the step for each requested spin, fails it with ground_state_unstable when the
    reference is unstable for that spin and approximation, raises the state count for
    min_wavelength_nm, and checks convergence of every reported state. A spin with an
    unconverged reported state runs again with the settings of retry_steps() until its states
    converge or the retries run out, and the block records each retry. A state that still has
    not converged raises CalculationFailed ("excited_states_not_converged") with the converged
    states attached.

    Each spin's states are numbered from 1 in order of energy.
    With min_wavelength_nm, the step reports at least the requested number of states."""
    if progress is not None:
        progress.stage("excited_states")
    mf = build_uv_vis_scf(molecule, step, device)
    ground = run_scf(mf)
    spin = step["spin"].value
    spins: tuple[Spin, ...] = ("singlet", "triplet") if spin == "both" else (spin,)
    reported: list[ExcitedState] = []
    extra_converged: list[bool] = []
    computed = 0
    optical: list[float | None] = []
    retries: list[ExcitedStatesRetry] = []
    for s in spins:
        states, extras, n, eps = _spin_states(mf, step, s, device)
        for again in retry_steps(step):
            if not _unconverged(states):
                break
            print(f"[qcw] {_unconverged(states)} {s} excited states did not converge; running "
                  f"them again with {again['max_cycle'].value} iterations and "
                  f"{again['extra_states'].value} extra roots")
            states, extras, n, eps = _spin_states(mf, again, s, device)
            bad = _unconverged(states)
            retries.append(ExcitedStatesRetry(spin=s, max_cycle=again["max_cycle"].value,
                                              states_computed=n, unconverged_states=bad,
                                              converged=bad == 0))
        reported += states
        extra_converged += extras
        computed = max(computed, n)
        optical.append(eps)
    solvent = step["solvent"].value
    solvation = None if solvent is None else Solvation(
        model=step["solvent_model"].value, solvent=solvent,
        epsilon=_ran(engine_eps(mf.with_solvent), step["epsilon"], "epsilon"),
        epsilon_optical=_ran(optical[0], step["epsilon_optical"], "epsilon_optical"),
        equilibrium=step["solvation"].value)
    if solvent is not None and len(set(optical)) != 1:
        raise RuntimeError(f"the singlet and triplet runs used different optical dielectric "
                           f"constants: {optical}")

    def block(states: list[ExcitedState]) -> ExcitedStates:
        return ExcitedStates(
            method=step["method"].value, basis=step["basis"].value,
            approximation=step["approximation"].value, solvation=solvation,
            states=tuple(states), states_requested=step["states"].value,
            states_computed=computed,
            unconverged_extra_states=sum(not c for c in extra_converged),
            ground_state_energy_hartree=ground, molecule_hash=molecule.content_hash,
            device=device, device_reason=choice_reason, gpu=gpu, gpu_mode=gpu_mode,
            retries=tuple(retries))

    n_bad = _unconverged(reported)
    if n_bad:
        last = retries[-1] if retries else None
        message = (f"{n_bad} of the {len(reported)} requested excited states did not converge "
                   f"in {step['max_cycle'].value} iterations")
        if last is not None:
            message += (f", nor when the workbench ran them again with {last.max_cycle} "
                        f"iterations and {last.states_computed} roots")
        raise CalculationFailed(
            "excited_states_not_converged", message + ".",
            suggestions=['Set approximation = "tda" in the [calculation.uv_vis] section; the '
                         "Tamm-Dancoff approximation is more robust.",
                         "Set a larger max_cycle in the [calculation.uv_vis] section, or ask "
                         "for fewer states."],
            partial_excited_states=block([s for s in reported if s.converged]))
    return block(reported)
