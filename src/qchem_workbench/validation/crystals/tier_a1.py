"""Tier A1 for crystals: does the workbench reproduce PBE? Equations of state against the average
of two all-electron codes (Bosoni et al., Nat. Rev. Phys. 2024, 6, 45)."""

import tomllib

from ...core.crystal import kmesh_for
from ...core.defaults import PERIODIC_DEFAULTS
from ...core.eos import EV_PER_ANGSTROM3_TO_GPA
from ...core.gth import BASIS_DISPLAY, basis_elements
from ...core.units import HARTREE_TO_EV
from ..sources import DATA_DIR
from .cases import Case
from .eos import EquationOfState, epsilon, fit, nu
from .forms import mean_statistics, statistics_rows, table
from .structures import from_volume, scaled

A1_FILE = DATA_DIR / "crystals_a1.toml"
RATIOS = (0.94, 0.96, 0.98, 1.0, 1.02, 1.04, 1.06)
# The default basis set first; the larger one separates the basis error from the method's.
BASES = ("gth-dzvp-molopt-sr", "gth-tzv2p-molopt")
VOLUME_TOLERANCE_PERCENT = 1.5
MIN_GAP_EV = 0.1
TOLERANCE_SOURCE = "periodic DFT design, section 8 (provisional)"


def load_crystals(path=A1_FILE) -> list[dict]:
    return tomllib.loads(path.read_text(encoding="utf-8"))["crystal"]


def _name(crystal: dict, basis: str, ratio: float) -> str:
    return f"a1/{crystal['id']}/{basis.removeprefix('gth-')}/{ratio:.2f}"


def _covered(crystal: dict, basis: str) -> bool:
    return set(crystal["elements"]) <= basis_elements(basis)


def cases(cache=None) -> list[Case]:
    found = []
    for crystal in load_crystals():
        middle = from_volume(crystal["id"], crystal["prototype"], crystal["elements"],
                             crystal["volume"])
        kmesh = kmesh_for(middle, PERIODIC_DEFAULTS["kpoint_density_angstrom"].value)[0]
        for basis in (b for b in BASES if _covered(crystal, b)):
            for ratio in RATIOS:
                found.append(Case(
                    _name(crystal, basis, ratio), "energy", scaled(middle, ratio),
                    {"method": "pbe", "basis": basis, "kmesh": kmesh},
                    # The mesh of the largest cell, for all seven volumes.
                    mesh_volume_ratio=max(RATIOS) / ratio, tags={"volume_ratio": ratio}))
    return found


def score(crystal: dict, points: dict[float, dict]) -> dict:
    """The row of one crystal and basis set. points: the values of its seven cases by volume
    ratio."""
    row = {"crystal": crystal["id"], "gap_ev": points[1.0]["band_edges"]["gap_ev"]}
    if row["gap_ev"] < MIN_GAP_EV:
        return {**row, "excluded": f"its PBE gap is {row['gap_ev']:.2f} eV, below "
                                   f"{MIN_GAP_EV:g} eV"}
    reference = EquationOfState(crystal["volume"], crystal["bulk_modulus"],
                                crystal["bulk_derivative"])
    try:
        ours = fit([points[r]["volume_angstrom3"] for r in RATIOS],
                   [points[r]["energy_hartree"] * HARTREE_TO_EV for r in RATIOS])
    except ValueError as exc:
        return {**row, "problem": str(exc), "passed": False}

    def against(other: EquationOfState) -> dict:
        return {"volume": other.volume,
                "bulk_modulus_gpa": other.bulk_modulus * EV_PER_ANGSTROM3_TO_GPA,
                "volume_percent": 100 * (other.volume / reference.volume - 1),
                "epsilon": epsilon(other, reference), "nu": nu(other, reference)}

    row |= against(ours) | {
        "reference_volume": reference.volume,
        "reference_bulk_modulus_gpa": reference.bulk_modulus * EV_PER_ANGSTROM3_TO_GPA}
    if "cp2k" in crystal:
        row["cp2k"] = against(EquationOfState(*crystal["cp2k"]))
    return {**row, "passed": abs(row["volume_percent"]) <= VOLUME_TOLERANCE_PERCENT}


def section(values: dict[str, dict]) -> dict:
    bases = []
    for basis in BASES:
        rows, incomplete = [], []
        for crystal in (c for c in load_crystals() if _covered(c, basis)):
            points = {r: values[_name(crystal, basis, r)] for r in RATIOS
                      if _name(crystal, basis, r) in values}
            if len(points) == len(RATIOS):
                rows.append(score(crystal, points))
            elif points:
                incomplete.append(crystal["id"])
        bases.append({"basis": basis, "rows": rows, "incomplete": incomplete,
                      "volume_percent": mean_statistics([
                          r["volume_percent"] for r in rows if "volume_percent" in r]),
                      "not_covered": [c["id"] for c in load_crystals()
                                      if not _covered(c, basis)]})
    return {"volume_tolerance_percent": VOLUME_TOLERANCE_PERCENT,
            "tolerance_source": TOLERANCE_SOURCE, "bases": bases}


def render(found: dict) -> list[str]:
    lines = ["## Tier A1: PBE equations of state against all-electron codes", "",
             "The reference is the average of FLEUR and WIEN2k (Bosoni et al., Nat. Rev. Phys. "
             "2024, 6, 45). The workbench computes seven volumes within 6% of the reference's "
             "with PBE and fits a Birch-Murnaghan equation. ε compares the two curves and ν "
             "their three parameters. The paper calls ε up to 0.06 and ν up to 0.10 excellent, "
             "and ε up to 0.20 and ν up to 0.33 good. The CP2K columns are the paper's results "
             "with GTH pseudopotentials and TZV2P basis sets, so they show what this kind of "
             "calculation can reach.", "",
             f"Tolerance ({found['tolerance_source']}): the volume within "
             f"{found['volume_tolerance_percent']:g}%.", ""]
    for basis in found["bases"]:
        lines += [f"### {BASIS_DISPLAY[basis['basis']]}", ""]
        scored = [r for r in basis["rows"] if "volume_percent" in r]
        if not basis["rows"]:
            lines += ["Not run.", ""]
        if scored:
            lines += table(
                ["Crystal", "V0 (Å³)", "Reference", "Error (%)", "B0 (GPa)", "Reference", "ε",
                 "ν", "CP2K error (%)", "CP2K ε", "Result"],
                [[r["crystal"], f"{r['volume']:.3f}", f"{r['reference_volume']:.3f}",
                  f"{r['volume_percent']:+.2f}", f"{r['bulk_modulus_gpa']:.1f}",
                  f"{r['reference_bulk_modulus_gpa']:.1f}", f"{r['epsilon']:.2f}",
                  f"{r['nu']:.2f}",
                  *((f"{r['cp2k']['volume_percent']:+.2f}", f"{r['cp2k']['epsilon']:.2f}")
                    if "cp2k" in r else ("n/a", "n/a")),
                  "pass" if r["passed"] else "FAIL"] for r in scored])
            lines += table(["Volume error (%)", "Crystals", "Mean", "Mean absolute", "Largest"],
                           statistics_rows({"all": basis["volume_percent"]}, "+.2f"))
        lines += [f"- {r['crystal']} is left out: {r['excluded']}." for r in basis["rows"]
                  if "excluded" in r]
        lines += [f"- {r['crystal']} FAILED: {r['problem']}." for r in basis["rows"]
                  if "problem" in r]
        lines += [f"- {name} is not complete: some of its volumes have not run."
                  for name in basis["incomplete"]]
        if basis["not_covered"]:
            lines.append(f"- The basis set does not cover {', '.join(basis['not_covered'])}.")
        lines.append("")
    return lines
