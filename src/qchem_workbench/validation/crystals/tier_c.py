"""Tier C for crystals: relaxed structures against experiment. Lattice constants (Hao et al., Phys.
Rev. B 2012, 85, 014111), and the lattice energies and cell volumes of the molecular crystals of the
X23 set (Dolgonos, Hoja and Boese, Phys. Chem. Chem. Phys. 2019, 21, 24333)."""

import tomllib
from pathlib import Path

from ...core.crystal import PeriodicStructure
from ...core.units import HARTREE_TO_KJ_PER_MOL, KCAL_TO_KJ
from ...structio.crystals import read_crystal_file
from ..sources import DATA_DIR, load_sources
from .cases import Case
from .forms import mean_statistics, statistics_rows, table
from .structures import first_molecule, from_prototype, in_box

LATTICE_FILE = DATA_DIR / "crystals_c_lattice.toml"
X23_FILE = DATA_DIR / "crystals_c_x23.toml"
SOURCES_FILE = DATA_DIR / "crystals_sources.toml"
METHODS = {"pbe": "PBE", "pbesol": "PBEsol", "pbe-d3bj": "PBE-D3(BJ)"}
BOX_ANGSTROM = 20.0


def load_solids(path=LATTICE_FILE) -> list[dict]:
    return tomllib.loads(path.read_text(encoding="utf-8"))["solid"]


def load_x23(path=X23_FILE) -> list[dict]:
    return tomllib.loads(path.read_text(encoding="utf-8"))["crystal"]


def structure_sources() -> list:
    """The files of the X23 structures, which `fetch` downloads."""
    sources = load_sources(SOURCES_FILE)
    return [sources[entry["file"]] for entry in load_x23()]


def crystal_structure(entry: dict, cache: Path) -> PeriodicStructure:
    path = Path(cache) / entry["file"]
    record, origin = read_crystal_file(path.name, path.read_bytes())
    return PeriodicStructure.from_record(record, name=entry["id"], origin=origin)


def x23_cases(cache: Path) -> list[Case]:
    """The relaxation of each crystal, and of each molecule in a box, from the downloaded
    structures. The two forms of oxalic acid share the molecule of the first."""
    found, molecules = [], {}
    for entry in load_x23():
        crystal = crystal_structure(entry, cache)
        found.append(Case(f"c-x23/{entry['id']}", "relax", crystal,
                          {"task": "relax-cell", "method": "pbe-d3bj"}))
        if entry["molecule"] not in molecules:
            molecule = first_molecule(crystal, entry["molecules"], entry["formula"])
            box = in_box(entry["molecule"], *molecule, BOX_ANGSTROM)
            molecules[entry["molecule"]] = Case(
                f"c-x23-molecule/{entry['molecule']}", "relax", box,
                {"task": "relax-atoms", "method": "pbe-d3bj", "kmesh": (1, 1, 1)})
    return found + list(molecules.values())


def cases(cache=None) -> list[Case]:
    found = []
    for solid in load_solids():
        structure = from_prototype(solid["id"], solid["prototype"], solid["elements"], solid["a"])
        found += [Case(f"c-lattice/{solid['id']}/{method}", "relax", structure,
                       {"task": "relax-cell", "method": method}) for method in METHODS]
    if cache is not None and all((Path(cache) / s.key).is_file() for s in structure_sources()):
        found += x23_cases(cache)
    return found


def lattice_constant(volume: float) -> float:
    """The cubic lattice constant of a crystal whose primitive cell is a quarter of the cube."""
    return (4 * volume) ** (1 / 3)


def relative_error_percent(computed: float, measured: float) -> float:
    """Positive when the computed value is larger."""
    return 100 * (computed / measured - 1)


def lattice_energy_kj_mol(crystal_hartree: float, molecules: int, molecule_hartree: float) -> float:
    """The energy of a crystal per molecule minus that of the molecule alone; negative when the
    crystal is bound."""
    return (crystal_hartree / molecules - molecule_hartree) * HARTREE_TO_KJ_PER_MOL


def section(values: dict[str, dict]) -> dict:
    rows = []
    for solid in load_solids():
        own = {m: lattice_constant(values[key]["volume_angstrom3"]) for m in METHODS
               if (key := f"c-lattice/{solid['id']}/{m}") in values}
        if own:
            rows.append({"solid": solid["id"], "measured": solid["a"], "computed": own,
                         "paper": {m: solid[f"paper_{m}"] for m in ("pbe", "pbesol")}})
    statistics = {}
    for m, name in METHODS.items():
        done = [r for r in rows if m in r["computed"]]
        statistics[name] = mean_statistics([
            relative_error_percent(r["computed"][m], r["measured"]) for r in done])
        if m != "pbe-d3bj":
            statistics[f"{name}, the paper"] = mean_statistics([
                relative_error_percent(r["paper"][m], r["measured"]) for r in done])
    x23 = []
    for entry in load_x23():
        crystal = values.get(f"c-x23/{entry['id']}")
        molecule = values.get(f"c-x23-molecule/{entry['molecule']}")
        if crystal is None or molecule is None:
            continue
        measured = crystal["start_volume_angstrom3"]
        x23.append({
            "crystal": entry["id"],
            "lattice_energy_kj_mol": lattice_energy_kj_mol(
                crystal["energy_hartree"], entry["molecules"], molecule["energy_hartree"]),
            "reference_kj_mol": -entry["lattice_energy"] * KCAL_TO_KJ,
            "volume": crystal["volume_angstrom3"], "measured_volume": measured,
            "volume_percent": relative_error_percent(crystal["volume_angstrom3"], measured)})
    return {"rows": rows, "statistics": statistics, "x23": x23, "x23_statistics": {
        "Lattice energy (kJ/mol)": mean_statistics([
            r["lattice_energy_kj_mol"] - r["reference_kj_mol"] for r in x23]),
        "Cell volume (%)": mean_statistics([r["volume_percent"] for r in x23])}}


def render(found: dict) -> list[str]:
    lines = ["## Tier C: relaxed structures against experiment", "",
             "### Lattice constants", "",
             "The measured lattice constants have the zero-point expansion removed, and the "
             "paper's PBE and PBEsol values are from the all-electron code BAND (Hao et al., "
             "Phys. Rev. B 2012, 85, 014111). The tier has no tolerance.", ""]
    if found["rows"]:
        def shown(row: dict, method: str) -> str:
            value = row["computed"].get(method)
            return "not run" if value is None else f"{value:.3f}"

        lines += table(["Solid", "Measured (Å)", "PBE", "Paper's PBE", "PBEsol",
                        "Paper's PBEsol", "PBE-D3(BJ)"], [
            [r["solid"], f"{r['measured']:.3f}", shown(r, "pbe"), f"{r['paper']['pbe']:.3f}",
             shown(r, "pbesol"), f"{r['paper']['pbesol']:.3f}", shown(r, "pbe-d3bj")]
            for r in found["rows"]])
        lines += table(["Error (%)", "Solids", "Mean", "Mean absolute", "Largest"],
                       statistics_rows(found["statistics"], "+.2f"))
    else:
        lines += ["Not run.", ""]
    lines += ["### Molecular crystals", "",
              "Lattice energies with PBE-D3(BJ) against the revised X23 set (Dolgonos, Hoja and "
              "Boese, Phys. Chem. Chem. Phys. 2019, 21, 24333), read from a published copy of its "
              "values. The energies have no correction for basis-set superposition, which makes a "
              "crystal look too strongly bound. Each cell volume is compared with the measured "
              "cell the relaxation starts from, which includes thermal expansion; the set's "
              "back-corrected volumes could not be read.", ""]
    if not found["x23"]:
        return [*lines, "Not run.", ""]
    lines += table(["Crystal", "Lattice energy (kJ/mol)", "Reference", "Volume (Å³)", "Measured",
                    "Difference (%)"], [
        [r["crystal"], f"{r['lattice_energy_kj_mol']:.1f}", f"{r['reference_kj_mol']:.1f}",
         f"{r['volume']:.1f}", f"{r['measured_volume']:.1f}", f"{r['volume_percent']:+.1f}"]
        for r in found["x23"]])
    return lines + table(["Error", "Crystals", "Mean", "Mean absolute", "Largest"],
                         statistics_rows(found["x23_statistics"], "+.1f"))
