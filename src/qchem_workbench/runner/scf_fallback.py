"""The second-order (Newton) solver that the runner tries when the ground-state SCF of a single
point or a frequency job does not converge (docs/decisions.md, "When the SCF does not converge").

A Newton solver converges to any stationary point of the energy, which can be an excited solution.
The runner therefore solves from two starts, checks each solution for an internal instability,
follows an instability downhill, and accepts only a stable solution that is the lowest it saw.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..core.result import ScfAttempt, ScfFallback
from .errors import CalculationFailed

# Provisional workbench choices (docs/chemist-review.md, B3).
# Newton iterations per solve, and never more than the job's own scf_max_cycle. 50 is PySCF
# 2.15.1's default max_cycle; each Newton iteration builds several Fock matrices.
NEWTON_MAX_CYCLE = 50
# How often one start may follow an instability to a lower solution.
MAX_FOLLOWED = 3
# Two energies closer than this (hartree) belong to the same solution.
SAME_ENERGY_HARTREE = 1e-6
# An eigenvalue of the orbital Hessian below this is an instability: the threshold of PySCF
# 2.15.1 (pyscf/scf/stability.py, rhf_internal) and GPU4PySCF 1.9.2 (gpu4pyscf/scf/stability.py).
UNSTABLE_BELOW = -1e-5
# GPU4PySCF's convergence threshold for the lowest eigenvalue (STAB_TOL), used on both devices.
STABILITY_TOL = 1e-6
STABILITY_ROOTS = 3

START_TEXT = {"fresh_guess": "a fresh initial guess",
              "unconverged_density": "the density the first solver had reached"}


@dataclass
class Solution:
    """One Newton solve: its orbitals, whether it converged, and its (last) energy."""

    converged: bool
    energy: float
    mo_coeff: Any
    mo_occ: Any
    mo_energy: Any
    stable: bool | None = None

    def put_in(self, mf) -> None:
        """Make this the solution that the SCF object holds, so the properties, the gradient and
        the Hessian use it."""
        mf.mo_coeff, mf.mo_occ, mf.mo_energy = self.mo_coeff, self.mo_occ, self.mo_energy
        mf.e_tot, mf.converged = self.energy, self.converged


def newton_solve(mf, *, density=None, mo_coeff=None, mo_occ=None) -> Solution:
    """Solve the SCF with the engine's Newton solver from a density or from orbitals. ``mf`` keeps
    its own orbitals. GPU4PySCF 1.9.2 ignores dm0 while the solver holds orbitals
    (gpu4pyscf/scf/soscf.py, kernel), so the ones copied from ``mf`` are removed first."""
    solver = mf.newton()
    solver.max_cycle = min(mf.max_cycle, NEWTON_MAX_CYCLE)
    solver.mo_coeff = solver.mo_occ = None
    if density is not None:
        energy = solver.kernel(dm0=density)
    else:
        energy = solver.kernel(mo_coeff, mo_occ)
    return Solution(bool(solver.converged), float(energy), solver.mo_coeff, solver.mo_occ,
                    solver.mo_energy)


def lowest_rotation_cpu(mf) -> tuple[bool, float, Any]:
    """The lowest eigenvalue of the orbital Hessian among restricted rotations, whether it
    converged, and its rotation (virtual x occupied, flat).

    It is PySCF 2.15.1's rhf_internal with three differences, which GPU4PySCF 1.9.2's version has
    too: the response includes the VV10 term, the search starts from several single excitations,
    so it also finds an instability that breaks the molecule's symmetry, and it reports whether
    the eigenvalue converged, because one that did not can hide an instability."""
    import numpy as np
    from pyscf import lib

    mo_coeff, mo_occ = mf.mo_coeff, mf.mo_occ
    occupied, virtual = mo_coeff[:, mo_occ > 0], mo_coeff[:, mo_occ == 0]
    shape = (virtual.shape[1], occupied.shape[1])
    fock = mf.get_fock(dm=mf.make_rdm1())
    f_occ, f_vir = occupied.T @ fock @ occupied, virtual.T @ fock @ virtual
    diagonal = 4 * (f_vir.diagonal()[:, None] - f_occ.diagonal()).ravel()
    response = mf.gen_response(mo_coeff, mo_occ, singlet=None, hermi=1)

    def hessian(vectors):
        products = []
        for vector in vectors:
            x = vector.reshape(shape)
            density = virtual @ (2 * x) @ occupied.T
            change = f_vir @ x - x @ f_occ
            change += virtual.T @ response(density + density.T) @ occupied
            products.append(4 * change.ravel())
        return products

    def precondition(residual, eigenvalue, _vector):
        gap = diagonal - eigenvalue
        gap[abs(gap) < 1e-8] = 1e-8
        return residual / gap

    size = diagonal.size
    roots = min(STABILITY_ROOTS, size)
    guesses = np.zeros((min(2 * roots, size), size))
    usable = abs(diagonal) > 1e-8
    guesses[0, usable] = 1 / diagonal[usable]
    for row, column in enumerate(np.argsort(diagonal)[:len(guesses)]):
        guesses[row, column] = 1
    converged, values, vectors = lib.davidson1(
        hessian, list(guesses), precondition, tol=STABILITY_TOL, nroots=roots,
        verbose=mf.verbose)
    return bool(converged[0]), float(values[0]), vectors[0]


def _cpu_internal_stability(mf) -> tuple[bool | None, Any]:
    import scipy.linalg
    from pyscf.scf import hf

    converged, value, rotation = lowest_rotation_cpu(mf)
    print(f"[qcw] stability: lowest eigenvalue of the orbital Hessian {value:.6g}, "
          f"converged: {converged}")
    # An approximate eigenvalue is an upper bound, so a negative one proves the instability
    # whether or not it converged.
    if value < UNSTABLE_BELOW:
        return False, mf.mo_coeff @ scipy.linalg.expm(hf.unpack_uniq_var(rotation, mf.mo_occ))
    return (True if converged else None), None


def _rotations(mf) -> int:
    """The number of rotations between an occupied and a virtual orbital."""
    return int((mf.mo_occ == 0).sum()) * int((mf.mo_occ > 0).sum())


def internal_stability(mf, device: str) -> tuple[bool | None, Any]:
    """Whether the solution ``mf`` holds is a minimum among restricted solutions (None: the check
    itself did not converge), and for an unstable one the orbitals rotated along the instability."""
    size = _rotations(mf)
    if size == 0:
        return True, None
    try:
        if device == "cpu":
            return _cpu_internal_stability(mf)
        rotated, _, stable, _ = mf.stability(
            return_status=True, tol=STABILITY_TOL,
            nroots=min(STABILITY_ROOTS, size))
        return bool(stable), None if stable else rotated
    except RuntimeError as exc:  # the eigenvalue solver stopped without the lowest root
        print(f"[qcw] stability check failed: {exc}")
        return None, None


def unrestricted_stability(mf) -> bool | None:
    """Whether the restricted solution is also stable when the two spins may differ (None: the
    check did not finish)."""
    size = _rotations(mf)
    if size == 0:
        return True
    try:
        return bool(mf.stability(internal=False, external=True, return_status=True,
                                 nroots=min(STABILITY_ROOTS, size))[3])
    except RuntimeError as exc:
        print(f"[qcw] unrestricted stability check failed: {exc}")
        return None


def solve_from(mf, device: str, start: str, **starting_point
               ) -> tuple[ScfAttempt, Solution | None, float]:
    """Solve from one start and follow instabilities to lower solutions. Returns the record, the
    converged solution (None without one) and the lowest energy any solve reached, converged or
    not."""
    solution = newton_solve(mf, **starting_point)
    lowest, followed = solution.energy, 0
    while solution.converged:
        solution.put_in(mf)
        solution.stable, rotated = internal_stability(mf, device)
        if solution.stable is not False or followed == MAX_FOLLOWED:
            break
        followed += 1
        print(f"[qcw] the solution at {solution.energy:.8f} hartree is unstable; following the "
              "instability")
        lower = newton_solve(mf, mo_coeff=rotated, mo_occ=solution.mo_occ)
        lowest = min(lowest, lower.energy)
        if not lower.converged or lower.energy > solution.energy - SAME_ENERGY_HARTREE:
            break  # no lower solution found: the unstable one stays, marked unstable
        solution = lower
    attempt = ScfAttempt(start=start, converged=solution.converged,
                         energy_hartree=solution.energy, stable=solution.stable,
                         instabilities_followed=followed)
    print(f"[qcw] second-order solver from {START_TEXT[start]}: {attempt}")
    return attempt, solution if solution.converged else None, lowest


def _failed(reason: str, message: str, energy: float) -> CalculationFailed:
    more = ["Increase scf_max_cycle in the [calculation] section."]
    return CalculationFailed(reason, message, last_energy_hartree=energy, suggestions=[
        *(more if reason == "scf_not_converged" else []),
        "Check the structure for overlapping atoms or a wrong charge.",
        "Try another method or basis set; a molecule with nearly degenerate orbitals may need an "
        "unrestricted or multireference method, which a script job can run."])


def _accept(solutions: list[Solution], lowest: float, cycles: int) -> Solution:
    """The solution to report: stable, and the lowest energy seen. Raises CalculationFailed
    otherwise. Every energy seen belongs to a real set of orbitals, so a lower one proves that a
    solution above it is not the ground state, even when that solve did not converge."""
    first = f"The SCF did not converge in {cycles} cycles"
    if not solutions:
        raise _failed("scf_not_converged", f"{first}, and the second-order solver did not "
                      "converge either.", lowest)
    best = min(solutions, key=lambda s: s.energy)
    same = [s for s in solutions if s.energy <= best.energy + SAME_ENERGY_HARTREE]
    best = next((s for s in same if s.stable), best)
    found = f"{first}. The second-order solver found a solution at {best.energy:.8f} hartree"
    if best.stable is False:
        raise _failed("ground_state_unstable", f"{found}, but it is unstable: a lower solution "
                      "exists, and the workbench could not converge to it.", best.energy)
    if best.stable is None:
        raise _failed("scf_not_converged", f"{found}, but the check that it is stable did not "
                      "converge, so it may be an excited solution.", best.energy)
    if lowest < best.energy - SAME_ENERGY_HARTREE:
        raise _failed("scf_not_converged", f"{found}, but another run reached the lower energy "
                      f"{lowest:.8f} hartree without converging, so the solution found is not "
                      "the ground state.", lowest)
    return best


def second_order_scf(mf, device: str, failure: CalculationFailed,
                     record: Callable[[ScfFallback], None]) -> float:
    """Try the second-order solver after the SCF of ``mf`` raised ``failure``, leave the accepted
    solution in ``mf`` and return its energy, or raise CalculationFailed. ``record`` receives the
    record of the attempts before either happens."""
    if not (callable(getattr(mf, "newton", None)) and callable(getattr(mf, "stability", None))):
        raise failure  # an older engine in a cluster's own environment
    print(f"[qcw] {failure.message} Trying a second-order solver.")
    cycles, lowest = mf.max_cycle, float(mf.e_tot)
    starts = (("fresh_guess", mf.get_init_guess(mf.mol, mf.init_guess)),
              ("unconverged_density", mf.make_rdm1()))
    attempts: list[ScfAttempt] = []
    solutions: list[Solution] = []
    for start, density in starts:
        attempt, solution, reached = solve_from(mf, device, start, density=density)
        attempts.append(attempt)
        lowest = min(lowest, reached)
        if solution is not None:
            solutions.append(solution)
    fallback = ScfFallback(first_solver_cycles=cycles, attempts=tuple(attempts))
    record(fallback)
    best = _accept(solutions, lowest, cycles)
    best.put_in(mf)
    record(fallback.model_copy(update={"unrestricted_stable": unrestricted_stability(mf)}))
    return best.energy
