"""The UV-Vis step: its own SCF, with IEF-PCM when the job names a solvent, then the excited
states by TDDFT or the Tamm-Dancoff approximation (for Hartree-Fock, TDHF or CIS).

The step computes `extra_states` more states per spin than it reports, because a Davidson solver
can miss a weak root (docs/evidence/2026-11-28-uv-vis-pcm-probe). With a solvent, the
excitations use non-equilibrium solvation, the default of the engines' TDDFT() and TDA() on a
PCM object, which takes the optical dielectric constant n² for the response (the same probe).
"""

import math
from typing import Literal

import numpy as np

from ..core.methods import UV_VIS_METHODS
from ..core.molecule import Molecule
from ..core.result import ExcitedState, ExcitedStates, OrbitalPair, Solvation
from ..core.setting import ResolvedSetting
from ..core.spectrum import ev_to_nm, nm_to_ev
from ..core.units import HARTREE_TO_EV
from .engine import _mole, composite_3c_scf, run_scf, to_numpy
from .errors import CalculationFailed
from .overlap import overlap_lambda

Spin = Literal["singlet", "triplet"]


def build_uv_vis_scf(molecule: Molecule, step: dict[str, ResolvedSetting], device: str):
    """The step's SCF: the UV-Vis method in its basis, with equilibrium IEF-PCM when a solvent
    is named (with_solvent.method = "IEF-PCM", with_solvent.solvent = <name>)."""
    m = UV_VIS_METHODS[step["method"].value]
    if m.kind == "composite-3c":
        mf = composite_3c_scf(molecule, m.pyscf_xc, m.name, device)
        # The block records step["basis"]; the molecule's basis comes from dft3c.
        if str(mf.mol.basis).lower() != step["basis"].value:
            raise RuntimeError(f"{m.display} ran in {mf.mol.basis}, but the step resolved "
                               f"{step['basis'].value}")
    else:
        mol = _mole(molecule, step["basis"].value)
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


def _td(mf, step: dict[str, ResolvedSetting], spin: Spin):
    """The TD object of the step: TDA, TDDFT, or for Hartree-Fock CIS (TDA) and TDHF (tddft)."""
    approx = step["approximation"].value
    hf = UV_VIS_METHODS[step["method"].value].kind == "hf"
    td = mf.TDA() if approx == "tda" else (mf.TDHF() if hf else mf.TDDFT())
    td.singlet = spin == "singlet"
    td.conv_tol = step["conv_tol"].value
    td.max_cycle = step["max_cycle"].value
    return td


def run_excitations(mf, step: dict[str, ResolvedSetting], *, spin: Spin, nstates: int):
    """(energies in hartree, oscillator strengths, transition dipoles (n, 3), xy, converged,
    the dielectric constant of the TD calculation's solvent object or None in the gas phase)
    for nstates states; TDA, TDDFT, or for Hartree-Fock CIS (TDA) and TDHF (tddft); the
    excitations use non-equilibrium PCM when the SCF has a solvent (TDA() and TDDFT()
    defaults), so that dielectric constant is the optical one, n² (Task 2 probe)."""
    td = _td(mf, step, spin)
    td.nstates = nstates
    td.kernel()
    e = to_numpy(td.e)
    if not np.all(np.isfinite(e)):
        # The full-response solvers factorise A − B, which fails when A − B is not positive
        # definite; PySCF raises, and CuPy's factorisation can return NaN without an error.
        raise RuntimeError(f"the {spin} TD calculation returned non-finite excitation energies")
    f = to_numpy(td.oscillator_strength(gauge="length")) if spin == "singlet" else np.zeros_like(e)
    dip = to_numpy(td.transition_dipole()) if spin == "singlet" else np.zeros((len(e), 3))
    xy = [(to_numpy(x), to_numpy(y) if not isinstance(y, int) else None) for x, y in td.xy]
    solvent = getattr(td, "with_solvent", None)
    eps = None if solvent is None else engine_eps(solvent)
    return e, f, dip, xy, np.atleast_1d(to_numpy(td.converged)).astype(bool), eps


def response_stability(mf, step: dict[str, ResolvedSetting], *, spin: Spin, device: str,
                       xy=()) -> tuple[float, bool, float]:
    """(the lowest eigenvalue in hartree, whether it converged, the engine's threshold) of the
    real symmetric matrix whose positive definiteness makes every root of the step's
    eigenproblem real and positive: A for TDA and A + B for TDDFT and TDHF, for one spin, from
    the TD object's own matrix-vector product, so the solvent response, the exchange-correlation
    kernel and the spin are those of the step. A + B of a spin is the stability matrix of the
    restricted ground state against real orbital rotations of that spin (Bauernschmitt and
    Ahlrichs, J. Chem. Phys. 1996, 104, 9047). The engines' solvers drop roots at or below
    zero (TDA: below positive_eig_threshold) without an error (PySCF 2.15.1
    pyscf/tdscf/_lr_eig.py, TDDFT_subspace_eigen_solver, and the TDA pickeig; GPU4PySCF 1.9.2
    the same), which is why
    the step runs this check (docs/decisions.md, "A failed UV-Vis step"). `xy` holds the
    amplitudes of the roots the TD calculation found, which start the search with the unit
    vectors the TD calculation starts from."""
    td = _td(mf, step, spin)
    vind, hdiag = td.gen_vind(td._scf)
    if device == "cpu":
        import numpy as xp
        from pyscf.tdscf._lr_eig import eigh
        verbose = td  # PySCF's eigh builds its logger from an object with stdout and verbose
    else:
        import cupy as xp
        from gpu4pyscf.tdscf._lr_eig import eigh
        verbose = td.verbose  # GPU4PySCF's eigh takes its own Logger or a level
    hdiag = xp.asarray(hdiag).ravel()
    if step["approximation"].value == "tda":
        op, diag = vind, hdiag
    else:
        # vind maps (X, Y) to (AX + BY, −(BX + AY)), so X = Y = x gives (A + B)x on top.
        half = hdiag.size // 2
        diag = hdiag[:half]

        def op(xs):
            xs = xp.asarray(xs).reshape(-1, half)
            return vind(xp.hstack([xs, xs]))[:, :half]
    # The start vectors: unit vectors on the lowest diagonal entries, as many as the TD
    # calculation starts from; the TD calculation's roots (X for TDA, X + Y for full response,
    # since (A + B)(X + Y) = ω(X − Y)); and one random vector with a fixed seed. A Davidson
    # solver for one root seldom leaves the symmetry blocks its start vectors touch: in the
    # probe of 2026-12-01, unit vectors alone missed the lowest CIS singlet of pyridine
    # (docs/evidence/2026-12-01-uv-vis-stability). The eigenvalue is variational, so with the
    # TD roots among the start vectors it is never above what those roots imply.
    n = diag.size
    guesses = min(n, step["states"].value + step["extra_states"].value)
    roots = [np.ravel(x) if y is None else np.ravel(x) + np.ravel(y) for x, y in xy]
    x0 = np.zeros((guesses + len(roots) + 1, n))
    x0[np.arange(guesses), to_numpy(xp.argsort(diag))[:guesses]] = 1.0
    for k, z in enumerate(roots):
        x0[guesses + k] = z / np.linalg.norm(z)
    x0[-1] = np.random.default_rng(0).standard_normal(n)
    x0[-1] /= np.linalg.norm(x0[-1])
    x0 = xp.asarray(x0)

    def precond(r, e, *args):
        d = diag - xp.asarray(e).reshape(-1, 1) if r.ndim == 2 else diag - e
        d[abs(d) < 1e-8] = 1e-8
        return r / d

    def keep_all(w, v, nroots, envs):
        return w, v, np.arange(len(w))

    # At least 100 iterations (the step's default max_cycle), so a job that lowers max_cycle
    # fails on its excited states, which the researcher asked about, and not on this check.
    conv, e, _ = eigh(op, x0, precond, tol_residual=step["conv_tol"].value, nroots=1,
                      pick=keep_all, max_cycle=max(100, step["max_cycle"].value),
                      verbose=verbose)
    return (float(to_numpy(e)[0]), bool(to_numpy(conv)[0]), float(td.positive_eig_threshold))


def check_stability(spin: Spin, approximation: str, lowest: float, converged: bool,
                    threshold: float) -> None:
    """Fails the step with ground_state_unstable when the lowest eigenvalue (hartree) of the
    step's matrix (A for TDA, A + B for TDDFT and TDHF) is below the engine's threshold for a
    kept root, 1e-3 hartree in PySCF 2.15.1 and GPU4PySCF 1.9.2. The solver would drop those
    roots, so the step would report a spectrum without its lowest states. A Davidson
    eigenvalue is an upper bound of the true lowest one, so an unconverged value below the
    threshold still proves the instability; an unconverged value above it proves nothing and
    raises an error."""
    if lowest >= threshold:
        if not converged:
            raise RuntimeError(f"the {spin} stability check did not converge "
                               f"(lowest eigenvalue {lowest:.6f} hartree so far)")
        return
    ev = lowest * HARTREE_TO_EV
    if approximation == "tda":
        message = (f"The lowest {spin} excitation energy of the Tamm-Dancoff calculation is "
                   f"{ev:.4f} eV, at or near zero, so the restricted ground state is unstable "
                   "for this method and the step cannot report the lowest states.")
        suggestions = ["Check the ground state: the structure, the charge and the method."]
    else:
        message = (f"The restricted ground state is unstable for this method toward {spin} "
                   f"excitations: the stability analysis found an eigenvalue of {ev:.4f} eV, so "
                   f"the lowest {spin} excitation energies are imaginary and the step cannot "
                   "report them.")
        suggestions = ["Check the ground state: the structure, the charge and the method."]
        if spin == "triplet":
            suggestions.insert(0, 'Set approximation = "tda" in the [calculation.uv_vis] '
                                  "section; the Tamm-Dancoff approximation keeps the triplet "
                                  "excitation energies real when the ground state is unstable "
                                  "toward triplet excitations.")
    raise CalculationFailed("ground_state_unstable", message, suggestions=suggestions)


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
    unstable for the step, so the step checks the reference after the TD calculation
    (response_stability and check_stability)."""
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


def _spin_states(mf, step, spin: Spin, device: str) -> tuple[list[ExcitedState], list[bool],
                                                             int, float | None]:
    """The reported states of one spin with their convergence flags, the convergence flags of
    the extra states, the number of states computed and the TD solvent object's dielectric
    constant. With min_wavelength_nm, the state count is raised until the last reported state
    reaches the wavelength or the limit. The extra states are the last `extra_states` roots
    computed; states between the reported ones and those are neither reported nor extra.
    The stability check runs after the last TD calculation and starts from its roots."""
    states = step["states"].value
    extra = step["extra_states"].value
    max_states = step["max_states"].value
    min_nm = step["min_wavelength_nm"].value
    limit = max_states + extra
    n = states + extra
    while True:
        e, f, dip, xy, conv, eps = run_excitations(mf, step, spin=spin, nstates=n)
        order = np.argsort(e, kind="stable")
        e, f, dip, conv = e[order], f[order], dip[order], conv[order]
        xy = [xy[k] for k in order]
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
    check_stability(spin, step["approximation"].value,
                    *response_stability(mf, step, spin=spin, device=device, xy=xy))
    count = min(count, max_states, len(e))
    ok = [k for k in range(count) if conv[k]]
    lam = dict(zip(ok, overlap_lambda(mf, [xy[k] for k in ok], step["approximation"].value),
                   strict=True))
    reported = build_states(spin, e, f, dip, xy, conv, to_numpy(mf.mo_occ), count, lam)
    return reported, [bool(c) for c in conv[n - extra:]], n, eps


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
    min_wavelength_nm, checks convergence of every reported state and raises CalculationFailed
    ("excited_states_not_converged") with the converged states attached.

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
    for s in spins:
        states, extras, n, eps = _spin_states(mf, step, s, device)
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
            device=device, device_reason=choice_reason, gpu=gpu, gpu_mode=gpu_mode)

    n_bad = sum(not s.converged for s in reported)
    if n_bad:
        raise CalculationFailed(
            "excited_states_not_converged",
            f"{n_bad} of the {len(reported)} requested excited states did not converge in "
            f"{step['max_cycle'].value} iterations.",
            suggestions=["Increase max_cycle in the [calculation.uv_vis] section.",
                         'Set approximation = "tda" in the [calculation.uv_vis] section; the '
                         "Tamm-Dancoff approximation is more robust."],
            partial_excited_states=block([s for s in reported if s.converged]))
    return block(reported)
