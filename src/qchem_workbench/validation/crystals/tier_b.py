"""Tier B for crystals: PBE and HSE06 band gaps against measured ones (Borlido et al., J. Chem.
Theory Comput. 2019, 15, 5069), beside the paper's own values for the two functionals."""

import tomllib

from ...core.defaults import PERIODIC_DEFAULTS
from ..sources import DATA_DIR
from .cases import Case
from .forms import mean_statistics, statistics_rows, table
from .structures import from_entry

B_FILE = DATA_DIR / "crystals_b.toml"
METHODS = {"pbe": "PBE", "hse06": "HSE06"}


def load_solids(path=B_FILE) -> list[dict]:
    return tomllib.loads(path.read_text(encoding="utf-8"))["solid"]


def cases(cache=None) -> list[Case]:
    found = []
    for solid in load_solids():
        structure = from_entry(solid)
        found.append(Case(f"b/{solid['id']}/pbe", "gap", structure,
                          {"method": "pbe", "bands": True}))
        found.append(Case(f"b/{solid['id']}/hse06", "gap", structure,
                          {"method": "pbe", "band_gap": {"method": "hse06"}}))
    return found


def section(values: dict[str, dict]) -> dict:
    rows = []
    for solid in load_solids():
        own = {m: values[key]["gap_ev"] for m in METHODS
               if (key := f"b/{solid['id']}/{m}") in values}
        if own:
            rows.append({"solid": solid["id"], "experiment": solid["experiment"], **own,
                         **{f"paper_{m}": solid[f"paper_{m}"] for m in METHODS}})

    def errors(column: str, needs: str) -> dict | None:
        return mean_statistics([r[column] - r["experiment"] for r in rows if needs in r])

    # The paper's errors over the solids that the workbench has computed with the same functional.
    return {"rows": rows, "solids": len(load_solids()), "statistics": {
        **{METHODS[m]: errors(m, m) for m in METHODS},
        **{f"{METHODS[m]}, the paper": errors(f"paper_{m}", m) for m in METHODS}}}


def render(found: dict) -> list[str]:
    density = PERIODIC_DEFAULTS["band_gap_kpoint_density_angstrom"].value
    lines = ["## Tier B: band gaps against experiment", "",
             "The measured gaps and the paper's PBE and HSE06 gaps, without spin-orbit coupling, "
             "are those of Borlido et al., J. Chem. Theory Comput. 2019, 15, 5069. The cells are "
             "measured ones from the Crystallography Open Database, so they can differ slightly "
             "from the paper's. The PBE gap uses the band edges on the k-mesh and the band path; "
             f"the HSE06 gap uses only its k-mesh of density {density:g} Å, so it can miss a band "
             "edge between two k-points and come out too large. The tier has no tolerance.", ""]
    if not found["rows"]:
        return [*lines, "Not run.", ""]
    lines += table(["Solid", "Measured (eV)", "PBE", "Paper's PBE", "HSE06", "Paper's HSE06"], [
        [r["solid"], f"{r['experiment']:.2f}",
         f"{r['pbe']:.2f}" if "pbe" in r else "not run", f"{r['paper_pbe']:.2f}",
         f"{r['hse06']:.2f}" if "hse06" in r else "not run", f"{r['paper_hse06']:.2f}"]
        for r in found["rows"]])
    return lines + table(["Error (eV)", "Solids", "Mean", "Mean absolute", "Largest"],
                         statistics_rows(found["statistics"], "+.2f"))
