"""Tier A0 for crystals: does the workbench compute what it says?

(a) the GPU against the CPU, (b) the runner against a direct PySCF call, (c) forces and stress
against central differences of the energy, and (d) the energy at the default k-point density
against a denser mesh. The first three use small meshes, because they compare one computed number
with another at the same settings.
"""

import tomllib

import numpy as np

from ...core.crystal import PeriodicStructure, kmesh_for
from ...core.defaults import PERIODIC_DEFAULTS
from ...core.units import HARTREE_TO_EV
from ..sources import DATA_DIR
from .cases import Case
from .structures import from_entry

A0_FILE = DATA_DIR / "crystals_a0.toml"
TOLERANCES = {
    "energy_hartree_per_atom": 1e-6,
    "forces_hartree_per_bohr": 1e-5,
    "stress_hartree_per_bohr3": 1e-6,
    "bands_ev": 1e-3,
    "direct_energy_hartree": 1e-8,
    "kmesh_ev_per_atom": 1e-3,
}
TOLERANCE_SOURCE = "periodic DFT design, sections 5.3 and 8 (provisional)"
DENSE_ANGSTROM = 40.0


def load_solids(path=A0_FILE) -> list[dict]:
    """The entries of the data file, each with its structure."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return [{**entry, "structure": from_entry(entry)} for entry in data["solid"]]


def off_site(structure: PeriodicStructure) -> PeriodicStructure:
    """The structure with its first atom moved by (0.05, -0.03, 0.02) Å, so that symmetry makes
    neither its forces nor its stress zero."""
    xyz = np.array(structure.coordinates_angstrom)
    xyz[0] += (0.05, -0.03, 0.02)
    return structure.moved(xyz)


def cases(cache=None) -> list[Case]:
    found = []
    default = PERIODIC_DEFAULTS["kpoint_density_angstrom"].value
    for solid in load_solids():
        name, structure, kmesh = solid["id"], solid["structure"], tuple(solid["kmesh"])
        moved = off_site(structure)
        tight = {"kmesh": kmesh, "scf_conv_tol": 1e-10}
        for density in (default, DENSE_ANGSTROM):
            # The dense mesh is not capped, because the cap is part of what the tier tests.
            mesh = kmesh_for(structure, density, *(() if density == default else (100,)))[0]
            found.append(Case(f"a0/{name}/kmesh-{density:g}", "energy", structure,
                              {"kmesh": mesh}, tags={"density": density, "kmesh": list(mesh)}))
        found.append(Case(f"a0/{name}/direct", "direct", moved, {"method": "pbe", **tight}))
        found.append(Case(f"a0/{name}/differences", "differences", moved, tight))
        for device in ("cpu", "gpu"):
            found.append(Case(f"a0/{name}/{device}", "derivatives", moved,
                              {"kmesh": kmesh, "scf_conv_tol": 1e-9, "device": device}))
    return found


def _largest(a, b) -> float:
    return float(np.abs(np.asarray(a) - np.asarray(b)).max())


def device_differences(cpu: dict, gpu: dict) -> dict:
    """The largest differences between the values of a cpu case and a gpu case."""
    atoms = len(cpu["forces_hartree_per_bohr"])
    return {
        "energy_hartree_per_atom": abs(cpu["energy_hartree"] - gpu["energy_hartree"]) / atoms,
        "forces_hartree_per_bohr": _largest(cpu["forces_hartree_per_bohr"],
                                            gpu["forces_hartree_per_bohr"]),
        "stress_hartree_per_bohr3": _largest(cpu["stress_hartree_per_bohr3"],
                                             gpu["stress_hartree_per_bohr3"]),
        "bands_ev": max(_largest(a, b) for a, b in zip(cpu["bands_ev"], gpu["bands_ev"],
                                                       strict=True)),
    }


def _row(solid: str, differences: dict) -> dict:
    return {"solid": solid, "differences": differences,
            "passed": all(value <= TOLERANCES[key] for key, value in differences.items())}


def score(solid: str, values: dict[str, dict]) -> dict[str, dict]:
    """The rows of one solid by check: device, direct, differences and kmesh. values: the values
    of its finished cases by the last part of their id. A check whose cases have not all
    finished has no row."""
    rows = {}
    if {"cpu", "gpu"} <= values.keys():
        rows["device"] = _row(solid, device_differences(values["cpu"], values["gpu"]))
    if "direct" in values:
        v = values["direct"]
        rows["direct"] = _row(solid, {"direct_energy_hartree": abs(
            v["energy_hartree"] - v["direct_energy_hartree"])})
    if "differences" in values:
        v = values["differences"]
        rows["differences"] = _row(solid, {
            "forces_hartree_per_bohr": abs(v["force_analytic"] - v["force_numeric"]),
            "stress_hartree_per_bohr3": abs(v["stress_analytic"] - v["stress_numeric"])})
    pair = [values.get(f"kmesh-{d:g}") for d in (
        PERIODIC_DEFAULTS["kpoint_density_angstrom"].value, DENSE_ANGSTROM)]
    if None not in pair:
        usual, dense = pair
        rows["kmesh"] = _row(solid, {"kmesh_ev_per_atom": abs(
            usual["energy_hartree"] - dense["energy_hartree"]) * HARTREE_TO_EV / usual["atoms"]})
    return rows


CHECKS = {
    "device": "The GPU against the CPU: energy, forces, stress and band energies at three "
              "k-points, with PBE-D3(BJ) on a small k-mesh",
    "direct": "The runner's SCF energy against a direct PySCF call",
    "differences": "Forces and stress, with D3(BJ), against central differences of the energy "
                   "along a fixed direction",
    "kmesh": "The energy per atom at the default k-point density against a density of "
             f"{DENSE_ANGSTROM:g} Å",
}
QUANTITY = {"energy_hartree_per_atom": "Energy (hartree/atom)",
            "forces_hartree_per_bohr": "Forces (hartree/bohr)",
            "stress_hartree_per_bohr3": "Stress (hartree/bohr³)", "bands_ev": "Bands (eV)",
            "direct_energy_hartree": "Energy (hartree)", "kmesh_ev_per_atom": "Energy (eV/atom)"}


def section(values: dict[str, dict]) -> dict:
    """The scored tier. values: the values of its finished cases by case id."""
    rows: dict[str, list[dict]] = {check: [] for check in CHECKS}
    for solid in load_solids():
        prefix = f"a0/{solid['id']}/"
        own = {key.removeprefix(prefix): v for key, v in values.items() if key.startswith(prefix)}
        for check, row in score(solid["id"], own).items():
            rows[check].append(row)
    return {"tolerances": TOLERANCES, "tolerance_source": TOLERANCE_SOURCE, "checks": rows}


def render(found: dict) -> list[str]:
    lines = ["## Tier A0: the workbench against itself and against PySCF", "",
             f"Tolerances: {found['tolerance_source']}.", ""]
    for check, rows in found["checks"].items():
        lines += [f"### {CHECKS[check]}", ""]
        if not rows:
            lines += ["Not run.", ""]
            continue
        keys = list(rows[0]["differences"])
        lines += ["| Solid | " + " | ".join(QUANTITY[k] for k in keys) + " | Result |",
                  "|" + "---|" * (len(keys) + 2),
                  "| Tolerance | " + " | ".join(f"{found['tolerances'][k]:.0e}" for k in keys)
                  + " | |"]
        lines += [f"| {row['solid']} | "
                  + " | ".join(f"{row['differences'][k]:.1e}" for k in keys)
                  + f" | {'pass' if row['passed'] else 'FAIL'} |" for row in rows]
        lines.append("")
    return lines + ["The solids and the sources of their structures:", ""] + [
        f"- {solid['id']}: {solid['source']}." for solid in load_solids()] + [""]
