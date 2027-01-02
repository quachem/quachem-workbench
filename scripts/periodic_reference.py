"""Write the CPU values that the GPU tests of periodic jobs compare with
(tests/engine/test_engine_periodic_gpu.py), one file per case in tests/fixtures/periodic/:

    PYTHONPATH=src:tests python scripts/periodic_reference.py <case> [<case> ...]

It needs the CPU engine and no GPU. Each case is independent, so the cases can run as parallel
jobs. The semilocal cases (silicon, silicon-pbesol, aln, hbn, urea, bn-layer, aluminium, mgo, lif,
zns) hold the energy, forces and stress and the band energies at three k-points, with plane-wave
fitting (FFTDF). The magnetic cases (hydrogen-ferromagnetic, hydrogen-antiferromagnetic, iron,
nickel-oxide) hold the same with the bands of each spin and the atoms' moments. The hybrid cases
(silicon-hse06, silicon-pbe0, sic-hse06, sic-pbe0) hold the energy and the gap twice: with FFTDF,
which is the reference, and with the Gaussian density fitting that jobs use.
"""

import json
import sys
import time
from importlib.metadata import version
from pathlib import Path

from periodic_cases import (
    BAND_KPOINTS,
    CASE_SETTINGS,
    HYBRID_CASES,
    MAGNETIC_CASES,
    SEMILOCAL_CASES,
)

from qchem_workbench.core.periodic import PeriodicRequest, resolve_periodic
from qchem_workbench.runner.periodic.bands import (
    atom_moments,
    band_edges,
    band_energies,
    spin_band_energies,
)
from qchem_workbench.runner.periodic.forces import energy_forces_stress
from qchem_workbench.runner.periodic.scf import build_cell, build_kscf, run_kscf

FOLDER = Path(__file__).parents[1] / "tests" / "fixtures" / "periodic"


def semilocal(name: str) -> dict:
    structure, settings = SEMILOCAL_CASES[name]
    r = resolve_periodic(PeriodicRequest(device="cpu", **{**CASE_SETTINGS, **settings}), structure)
    mf = build_kscf(build_cell(structure, r), r, "cpu", integrator="FFTDF")
    found = energy_forces_stress(mf, run_kscf(mf, r), r.method,
                                 force_cutoff_hartree=r.value("force_cutoff_hartree"))
    bands = band_energies(mf, BAND_KPOINTS, r.value("overlap_threshold"))
    shown = mf.cell.nelectron // 2 + 4
    return {"structure_hash": structure.content_hash, "energy_hartree": found.energy_hartree,
            "forces_hartree_per_bohr": found.forces_hartree_per_bohr.tolist(),
            "stress_hartree_per_bohr3": found.stress_hartree_per_bohr3.tolist(),
            "gap_ev": band_edges(mf).gap_ev, "bands_ev": [e[:shown].tolist() for e in bands],
            "pw_mesh": [int(n) for n in mf.cell.mesh]}


def magnetic(name: str) -> dict:
    structure, moments, settings = MAGNETIC_CASES[name]
    r = resolve_periodic(PeriodicRequest(device="cpu", **{**CASE_SETTINGS, **settings}),
                         structure, moments)
    mf = build_kscf(build_cell(structure, r), r, "cpu", integrator="FFTDF")
    found = energy_forces_stress(mf, run_kscf(mf, r), r.method,
                                 force_cutoff_hartree=r.value("force_cutoff_hartree"),
                                 starting_moments=moments.atom_moments)
    shown = mf.cell.nelectron // 2 + 4
    return {"structure_hash": structure.content_hash, "energy_hartree": found.energy_hartree,
            "forces_hartree_per_bohr": found.forces_hartree_per_bohr.tolist(),
            "stress_hartree_per_bohr3": found.stress_hartree_per_bohr3.tolist(),
            "gap_ev": band_edges(mf).gap_ev, "atom_moments": list(atom_moments(mf)),
            "bands_ev": [[e[:shown].tolist() for e in spin] for spin in spin_band_energies(
                mf, BAND_KPOINTS, r.value("overlap_threshold"))],
            "pw_mesh": [int(n) for n in mf.cell.mesh]}


def hybrid(name: str) -> dict:
    from pyscf.pbc import dft

    structure, method, settings = HYBRID_CASES[name]
    r = resolve_periodic(PeriodicRequest(device="cpu", **CASE_SETTINGS, **settings,
                                         band_gap={"method": method, "kmesh": settings["kmesh"]}),
                         structure)
    cell = build_cell(structure, r)
    job = build_kscf(cell, r, "cpu", hybrid_step=True)
    plane_wave = dft.KRKS(cell, job.kpts, xc=job.xc)
    plane_wave.conv_tol, plane_wave.max_cycle = job.conv_tol, job.max_cycle
    values = {"structure_hash": structure.content_hash,
              "pw_mesh": [int(n) for n in cell.mesh]}
    for label, mf in (("fftdf", plane_wave), ("gdf", job)):
        values[label] = {"energy_hartree": run_kscf(mf, r), "gap_ev": band_edges(mf).gap_ev}
    return values


def main(names: list[str]) -> int:
    known = [*SEMILOCAL_CASES, *MAGNETIC_CASES, *HYBRID_CASES]
    unknown = [n for n in names if n not in known]
    if unknown or not names:
        print(f"name one or more of: {', '.join(known)}", file=sys.stderr)
        return 1
    FOLDER.mkdir(parents=True, exist_ok=True)
    for name in names:
        start = time.time()
        values = (semilocal(name) if name in SEMILOCAL_CASES else magnetic(name)
                  if name in MAGNETIC_CASES else hybrid(name))
        values = {"case": name, "pyscf": version("pyscf"),
                  "pyscf_dispersion": version("pyscf-dispersion"), **values,
                  "seconds": round(time.time() - start, 1)}
        path = FOLDER / f"{name}.json"
        path.write_text(json.dumps(values, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(path, values["seconds"], "s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
