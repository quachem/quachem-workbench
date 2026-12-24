"""Call geomeTRIC's run_optimizer with PySCF's engine, as PySCF's geometric_solver.kernel does,
but pass a Hessian file through unchanged and return geomeTRIC's own path.

PySCF 2.15.1's kernel (pyscf/geomopt/geometric_solver.py) sends any `hessian` option through
_make_hessian, which computes the analytic Hessian again and overwrites the file it is given.
The transition-state search and the IRC already have the Hessian at their starting structure
(the frequency code computed it), so the workbench builds the engine itself and passes
hessian="file:<path>" to geomeTRIC directly (docs/decisions.md, "Transition-state engine
routes"). Everything else follows PySCF's kernel: the gradient scanner, the copied molecule,
the explicit point group, assert_convergence and the log configuration.
"""

import os
import tempfile
from dataclasses import dataclass


@dataclass
class GeometricRun:
    converged: bool
    mol: object  # the engine's pyscf Mole at geomeTRIC's last structure
    progress: object | None  # geomeTRIC's Molecule of the path; None when it did not finish
    xyzout: str | None  # the path file geomeTRIC wrote while it ran, read before the folder goes
    path_text: str | None


def _log_ini() -> str | None:
    import geometric.optimize
    from pyscf.geomopt import geometric_solver

    if os.path.exists(os.path.join(os.path.dirname(geometric.optimize.__file__), "log.ini")):
        return None
    return os.path.join(os.path.dirname(geometric_solver.__file__), "log.ini")


def run_geometric(mf, *, callback=None, maxsteps: int, assert_convergence: bool = True,
                  **kwargs) -> GeometricRun:
    """Run geomeTRIC on the SCF object `mf` with these options (transition, irc, hessian,
    constraints and the convergence thresholds). The run's files are written in a temporary
    folder; the path file (<prefix>_irc.xyz or <prefix>_optim.xyz) is read back as text before
    the folder is removed, so a run that stops early still leaves its path."""
    import geometric.optimize
    from geometric.errors import GeomOptNotConvergedError
    from pyscf.geomopt.geometric_solver import PySCFEngine

    g_scanner = mf.nuc_grad_method().as_scanner()
    engine = PySCFEngine(g_scanner)
    engine.callback = callback
    engine.mol = g_scanner.mol.copy()
    if engine.mol.symmetry:
        engine.mol.symmetry = engine.mol.topgroup
    engine.assert_convergence = assert_convergence
    log_ini = _log_ini()
    if log_ini is not None:
        kwargs.setdefault("logIni", log_ini)
    kwargs["maxiter"] = maxsteps
    with tempfile.TemporaryDirectory() as folder:
        prefix = os.path.join(folder, "run")
        progress = None
        try:
            progress = geometric.optimize.run_optimizer(customengine=engine, input=prefix,
                                                        **kwargs)
            converged = True
        except GeomOptNotConvergedError:
            converged = False
        suffix = "_irc.xyz" if kwargs.get("irc") else "_optim.xyz"
        path = prefix + suffix
        text = None
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
    return GeometricRun(converged=converged, mol=engine.mol, progress=progress, xyzout=path,
                        path_text=text)
