"""The transition-state search: the analytic Hessian at the guess, then geomeTRIC with
transition=True (a partitioned rational-function step after Bofill, with the MSP/Bofill Hessian
update) from that Hessian, with Hessian restarts (docs/decisions.md, "Transition-state engine
routes" and "Transition-state searches").

The runner computes the Hessian at the guess itself, so the guess's imaginary frequencies are
recorded, and passes it to geomeTRIC as a file (runner/hessian_file.py), so the Hessian is
computed once per structure.
"""

import os
import tempfile

from ..core.calculation import ResolvedCalculation
from ..core.molecule import Molecule
from ..core.progress import ProgressWriter
from ..core.result import OptimisationStep, TsSearch
from .engine import build_scf, run_scf, to_numpy
from .errors import CalculationFailed
from .geometric_call import run_geometric
from .hessian_file import write_hessian
from .optimise import step_callback

NOT_CONVERGED_SUGGESTIONS = (
    "Run a relaxed scan along the bond that forms or breaks, and start from its highest point.",
    "Build a guess closer to the saddle point in the 3D editor, for example by setting the "
    "forming and breaking bonds to intermediate lengths.",
    "Set hessian_restarts = 1 in [calculation.ts] to restart from the last structure with a "
    "fresh Hessian.",
)


def guess_analysis(mf):
    """The analytic Hessian of the converged SCF `mf` (natm, natm, 3, 3), the number of
    imaginary frequencies of PySCF's projected harmonic analysis, and its three lowest
    frequencies in cm^-1 (imaginary ones negative)."""
    from pyscf.hessian import thermo

    hessian = to_numpy(mf.Hessian().kernel())
    modes = thermo.harmonic_analysis(mf.mol, hessian, imaginary_freq=False)
    frequencies = sorted(float(f) for f in modes["freq_wavenumber"])
    return hessian, sum(1 for f in frequencies if f < 0), tuple(frequencies[:3])


def _search(molecule: Molecule, calc: ResolvedCalculation, device: str, hessian,
            progress: ProgressWriter | None, steps: list[OptimisationStep]):
    """One geomeTRIC search from `molecule` with `hessian`; (converged, last structure)."""
    mf = build_scf(molecule, calc, device)
    offset = len(steps)
    own: list[OptimisationStep] = []
    callback = step_callback(progress, calc, own, "ts_search") if progress is not None else None
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "guess.hess")
        write_hessian(path, hessian)
        try:
            run = run_geometric(mf, transition=True, hessian=f"file:{path}",
                                maxsteps=calc.value("opt_max_steps"), callback=callback,
                                **calc.value("opt_convergence"))
        except RuntimeError as exc:
            # PySCF's gradient scanner raises RuntimeError('... not converged') when an SCF on
            # the path fails (runner/optimise.py).
            if "not converged" in str(exc):
                raise CalculationFailed(
                    "scf_not_converged",
                    f"The SCF did not converge at a step of the transition-state search ({exc}).",
                    suggestions=["Increase scf_max_cycle.", *NOT_CONVERGED_SUGGESTIONS[:2]],
                ) from exc
            raise
        finally:
            # A restarted search continues the step numbering of the first.
            steps.extend(s.model_copy(update={"step": s.step + offset}) for s in own)
    return run.converged, molecule.with_coordinates(run.mol.atom_coords(unit="Angstrom"))


def search_ts(molecule: Molecule, calc: ResolvedCalculation, device: str,
              progress: ProgressWriter | None, fields: dict) -> Molecule:
    """Search for the saddle point from the guess `molecule`. fields["ts_search"] holds the
    search's block from the first step, so a failure keeps it. Raises
    CalculationFailed("ts_search_not_converged") with the last structure when no search
    converged."""
    if progress is not None:
        progress.stage("ts_hessian")
    mf = build_scf(molecule, calc, device)
    run_scf(mf)
    hessian, imaginary, lowest = guess_analysis(mf)
    steps: list[OptimisationStep] = []

    def block(converged: bool, restarts: int) -> TsSearch:
        return TsSearch(guess_molecule_hash=molecule.content_hash,
                        guess_imaginary_count=imaginary, guess_lowest_frequencies_cm1=lowest,
                        converged=converged, restarts=restarts, trajectory=tuple(steps),
                        hessian_route="file")

    fields["ts_search"] = block(False, 0)
    if progress is not None:
        progress.stage("ts_search")
    restarts_allowed = calc.ts["hessian_restarts"].value
    current, restarts = molecule, 0
    while True:
        try:
            converged, current = _search(current, calc, device, hessian, progress, steps)
        finally:
            fields["ts_search"] = block(False, restarts)
        if converged:
            fields["ts_search"] = block(True, restarts)
            return current
        if restarts >= restarts_allowed:
            break
        restarts += 1
        print(f"[qcw] the transition-state search did not converge; restart {restarts} of "
              f"{restarts_allowed} with a new Hessian at the last structure")
        if progress is not None:
            progress.stage("ts_hessian")
        mf = build_scf(current, calc, device)
        run_scf(mf)
        hessian = guess_analysis(mf)[0]
        if progress is not None:
            progress.stage("ts_search")
    fields["ts_search"] = block(False, restarts)
    tried = "search" if restarts == 0 else f"search and its {restarts} restart(s)"
    raise CalculationFailed(
        "ts_search_not_converged",
        f"The transition-state {tried} did not converge in {calc.value('opt_max_steps')} steps "
        "each.",
        suggestions=NOT_CONVERGED_SUGGESTIONS, partial_molecule=current,
        last_energy_hartree=steps[-1].energy_hartree if steps else None)
