"""Run one case with the engine. Only this module of the package needs PySCF.

It calls the functions of the job runner (runner/periodic), so a case measures the code that
computes a job. It leaves out what the tier does not compare, such as the gradients of an
equation of state, because those take most of a job's time. A gpu case runs whether or not the
method is enabled on the GPU, because its result is what decides that.
"""

import json
import os
import platform
import sys
import time
import traceback
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import numpy as np

from ... import __version__
from ...core.crystal import PeriodicStructure
from ...core.units import BOHR_IN_ANGSTROM
from .cases import RESULT_SCHEMA, Case
from .structures import scaled

# Γ, a zone-boundary point and a general point.
BAND_KPOINTS = ((0.0, 0.0, 0.0), (0.5, 0.0, 0.5), (0.13, 0.21, 0.37))
EMPTY_BANDS_COMPARED = 4
STEP_BOHR = 1e-3
STRAIN = 1e-3
DIRECTION_SEED = 20261223
PACKAGES = ("pyscf", "gpu4pyscf-cuda12x", "gpu4pyscf", "pyscf-dispersion", "ase", "spglib",
            "numpy", "scipy")


def _scf(case: Case, structure: PeriodicStructure, mesh=None, *, hybrid_step=False):
    from ...runner.periodic.scf import build_cell, build_kscf, run_kscf

    resolved = case.resolved()
    cell = build_cell(structure, resolved)
    if mesh is not None:
        cell.mesh = mesh
    mf = build_kscf(cell, resolved, case.device, hybrid_step=hybrid_step)
    return mf, run_kscf(mf, resolved)


def _mesh(case: Case):
    from ...runner.periodic.scf import build_cell

    if case.mesh_volume_ratio is None:
        return None
    return [int(n) for n in build_cell(scaled(case.structure, case.mesh_volume_ratio),
                                       case.resolved()).mesh]


def _with_dispersion(mf, energy: float, case: Case) -> float:
    from ...runner.periodic.forces import dispersion

    term = dispersion(mf.cell, case.resolved().method)
    return energy + (0.0 if term is None else term.energy)


def _sizes(mf) -> dict:
    return {"atoms": int(mf.cell.natm), "basis_functions": int(mf.cell.nao),
            "pw_mesh": [int(n) for n in mf.cell.mesh], "kpoints": len(mf.kpts)}


def energy(case: Case, note) -> dict:
    from ...runner.periodic.bands import band_edges

    mf, scf_energy = _scf(case, case.structure, _mesh(case))
    return {"energy_hartree": _with_dispersion(mf, scf_energy, case),
            "band_edges": band_edges(mf).model_dump(mode="json"),
            "volume_angstrom3": case.structure.volume_angstrom3, **_sizes(mf)}


def gap(case: Case, note) -> dict:
    from ...runner.periodic.bands import band_edges, band_path

    resolved = case.resolved()
    hybrid = resolved.band_gap is not None
    mf, scf_energy = _scf(case, case.structure, hybrid_step=hybrid)
    edges = band_edges(mf)
    values = {"energy_hartree": scf_energy, "mesh_gap_ev": edges.gap_ev, "gap_ev": edges.gap_ev,
              "band_edges": edges.model_dump(mode="json"), **_sizes(mf)}
    if not hybrid:
        path = band_path(mf, case.structure, resolved.value("band_points_per_inverse_angstrom"),
                         resolved.value("overlap_threshold"), edges.vbm_ev)
        occupied = mf.cell.nelectron // 2
        rows = np.array(path.energies_ev)
        # The mesh and the path together, because either can miss a band edge.
        top = max(edges.vbm_ev, float(rows[:, occupied - 1].max()))
        values["gap_ev"] = min(edges.cbm_ev, float(rows[:, occupied].min())) - top
    return values


def derivatives(case: Case, note) -> dict:
    from ...runner.periodic.bands import band_edges, band_energies
    from ...runner.periodic.forces import energy_forces_stress

    resolved = case.resolved()
    mf, scf_energy = _scf(case, case.structure)
    found = energy_forces_stress(mf, scf_energy, resolved.method)
    shown = mf.cell.nelectron // 2 + EMPTY_BANDS_COMPARED
    bands = band_energies(mf, BAND_KPOINTS, resolved.value("overlap_threshold"))
    return {"energy_hartree": found.energy_hartree,
            "forces_hartree_per_bohr": found.forces_hartree_per_bohr.tolist(),
            "stress_hartree_per_bohr3": found.stress_hartree_per_bohr3.tolist(),
            "gap_ev": band_edges(mf).gap_ev, "bands_ev": [e[:shown].tolist() for e in bands],
            **_sizes(mf)}


def directions(atoms: int) -> tuple[np.ndarray, np.ndarray]:
    """A fixed direction in the space of the atoms' positions and one in the space of symmetric
    strains, each of length 1, along which every component of the forces and the stress counts."""
    rng = np.random.default_rng(DIRECTION_SEED)
    u, e = rng.normal(size=(atoms, 3)), rng.normal(size=(3, 3))
    e = (e + e.T) / 2
    return u / np.linalg.norm(u), e / np.linalg.norm(e)


def differences(case: Case, note) -> dict:
    """The derivatives of the energy along two directions, from the forces and the stress and
    from central differences on the same plane-wave mesh."""
    from ...runner.periodic.forces import energy_forces_stress

    s = case.structure
    mf, scf_energy = _scf(case, s)
    found = energy_forces_stress(mf, scf_energy, case.resolved().method)
    mesh, volume = [int(n) for n in mf.cell.mesh], float(mf.cell.vol)
    xyz, lattice = np.array(s.coordinates_angstrom), np.array(s.lattice_vectors_angstrom)
    u, strain = directions(len(xyz))

    def at(structure) -> float:
        moved, value = _scf(case, structure, mesh)
        return _with_dispersion(moved, value, case)

    ends = [at(s.moved(xyz + sign * STEP_BOHR * BOHR_IN_ANGSTROM * u)) for sign in (1, -1)]
    note({"displaced_energies_hartree": ends})
    deformed = [np.eye(3) + sign * STRAIN * strain for sign in (1, -1)]
    stretched = [at(s.moved(xyz @ d, lattice @ d)) for d in deformed]
    return {"energy_hartree": found.energy_hartree,
            "force_analytic": float((found.forces_hartree_per_bohr * u).sum()),
            "force_numeric": -(ends[0] - ends[1]) / (2 * STEP_BOHR),
            "stress_analytic": float((found.stress_hartree_per_bohr3 * strain).sum()),
            "stress_numeric": (stretched[0] - stretched[1]) / (2 * STRAIN) / volume,
            **_sizes(mf)}


def direct(case: Case, note) -> dict:
    """The same energy from PySCF's own interface, written out without the runner."""
    from pyscf.pbc import dft, gto

    mf, scf_energy = _scf(case, case.structure)
    resolved, s = case.resolved(), case.structure
    cell = gto.Cell()
    cell.unit, cell.a = "Angstrom", np.array(s.lattice_vectors_angstrom)
    cell.atom = [[e, xyz] for e, xyz in zip(s.elements, s.coordinates_angstrom, strict=True)]
    cell.basis, cell.pseudo = resolved.value("basis"), "gth-pbe"
    cell.precision, cell.verbose = 1e-8, 0
    cell.build()
    own = dft.KRKS(cell, cell.make_kpts(list(resolved.value("kmesh"))), xc="pbe")
    own.conv_tol, own.max_cycle = resolved.value("scf_conv_tol"), 100
    return {"energy_hartree": scf_energy, "direct_energy_hartree": float(own.kernel()),
            **_sizes(mf)}


def relax(case: Case, note) -> dict:
    """The relaxation, which notes every step, so that a job stopped by its time limit goes on
    from the last structure."""
    from ...runner.periodic.relax import Evaluator
    from ...runner.periodic.relax import relax as run_relaxation

    resolved, start, earlier = case.resolved(), case.structure, note.resumed
    steps = list(earlier.get("steps", []))
    if "last_structure" in earlier:
        start = PeriodicStructure.model_validate(earlier["last_structure"])

    def on_step(step, reached) -> None:
        steps.append(step.model_dump(mode="json"))
        note({"steps": steps, "last_structure": reached.model_dump(mode="json")})

    found = run_relaxation(start, resolved, Evaluator(resolved, case.device), on_step)
    return {"energy_hartree": found.values.energy_hartree,
            "structure": found.structure.model_dump(mode="json"),
            "lattice": found.structure.lattice_parameters().model_dump(mode="json"),
            "volume_angstrom3": found.structure.volume_angstrom3, "steps": steps,
            "restarted": bool(earlier), **_sizes(found.mf)}


KINDS = {"energy": energy, "gap": gap, "relax": relax, "derivatives": derivatives,
         "differences": differences, "direct": direct}


def _write(path: Path, document: dict) -> None:
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8", newline="\n")
    os.replace(part, path)


class Notes:
    """Partial values of a running case, in <case>.partial.json beside its result. A run that
    finds the file of an earlier run of the same case has its values in `resumed`."""

    def __init__(self, case: Case, folder: Path):
        self.case, self.path = case, case.result_path(folder).with_suffix(".partial.json")
        self.resumed: dict = {}
        try:
            found = json.loads(self.path.read_text(encoding="utf-8"))
            if found.get("key") == case.key:
                self.resumed = found["values"]
        except (OSError, ValueError, KeyError, AttributeError):
            pass

    def __call__(self, values: dict) -> None:
        _write(self.path, {"key": self.case.key, "values": values})


def _versions() -> dict[str, str]:
    found = {}
    for name in PACKAGES:
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            continue
    return found


def _peak_memory_mb() -> int | None:
    try:
        import resource
    except ImportError:  # Windows
        return None
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024


def _environment(device: str) -> dict:
    """What the report states about the run. It names no computer, user or folder."""
    from pyscf import lib

    found = {"workbench_version": __version__, "engine_versions": _versions(),
             "python": platform.python_version(), "machine": platform.machine(),
             "threads": lib.num_threads(), "device": device}
    if device == "gpu":
        import cupy

        found["gpu"] = cupy.cuda.runtime.getDeviceProperties(0)["name"].decode()
    return found


def run_case(case: Case, folder: Path) -> dict:
    """Run the case and write its result file, also when it fails."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    document = {"schema": RESULT_SCHEMA, "case": case.id, "key": case.key, "kind": case.kind,
                "tags": case.tags, "started_at": datetime.now(UTC).isoformat()}
    start = time.time()
    note = Notes(case, folder)
    try:
        document["environment"] = _environment(case.device)
        document["values"] = KINDS[case.kind](case, note)
        document["status"] = "completed"
    except Exception as exc:
        traceback.print_exc()
        document["status"] = "failed"
        document["problem"] = f"{getattr(exc, 'reason', type(exc).__name__)}: {exc}"
    document["seconds"] = round(time.time() - start, 1)
    document["peak_memory_mb"] = _peak_memory_mb()
    _write(case.result_path(folder), document)
    if document["status"] == "completed":
        note.path.unlink(missing_ok=True)
    return document


# The SCF of silicon on 27 k-points, 68921 plane-wave points and 26 basis functions took 39.6 s on
# 8 threads (docs/evidence/2026-12-23-periodic-differences).
_SILICON_SCF = 39.6 / (27 * 68921 * 26)


def estimate(case: Case) -> dict:
    """The size of a case and a rough time for one SCF on 8 CPU threads, scaled from silicon by
    the numbers of k-points, plane-wave points and basis functions. It builds the cell and runs
    no SCF. A hybrid step has no estimate."""
    from ...runner.periodic.scf import build_cell

    resolved = case.resolved()
    cell = build_cell(case.structure, resolved)
    mesh = _mesh(case) or [int(n) for n in cell.mesh]
    hybrid = resolved.band_gap is not None
    kpoints = int(np.prod((resolved.band_gap if hybrid else resolved.settings)["kmesh"].value))
    seconds = _SILICON_SCF * kpoints * int(np.prod(mesh)) * cell.nao
    return {"case": case.id, "kind": case.kind, "atoms": int(cell.natm), "kpoints": kpoints,
            "pw_mesh": mesh, "basis_functions": int(cell.nao),
            "scf_minutes_on_8_threads": None if hybrid else round(seconds / 60, 1)}


def print_estimates(cases: list[Case]) -> None:
    for case in cases:
        cell_log, sys.stdout = sys.stdout, open(os.devnull, "w", encoding="utf-8")
        try:
            row = estimate(case)
        finally:
            sys.stdout.close()
            sys.stdout = cell_log
        print(json.dumps(row), flush=True)
