"""Tier C for crystals: relaxed structures against experiment. Lattice constants (Hao et al., Phys.
Rev. B 2012, 85, 014111), and the lattice energies and cell volumes of the molecular crystals of the
X23 set (Dolgonos, Hoja and Boese, Phys. Chem. Chem. Phys. 2019, 21, 24333).

Each part has a full route and a cheap one, because the stress takes most of the time of a
relaxation of the cell:

- c-lattice relaxes the cell, as a researcher's job does. c-eos finds the same lattice constant from
  energies at seven volumes, which is enough for these cubic crystals, whose atoms symmetry holds in
  place. PBE and PBE-D3(BJ) share one SCF there, because the dispersion term does not change it.
- c-x23 relaxes each molecular crystal with its cell. c-x23-cell relaxes the atoms in the measured
  cell, which gives a lattice energy and no volume, with the molecule in a smaller box.
"""

import tomllib
from pathlib import Path

from ...core.crystal import PeriodicStructure, kmesh_for
from ...core.defaults import PERIODIC_DEFAULTS
from ...core.eos import fit_birch_murnaghan
from ...core.units import HARTREE_TO_KJ_PER_MOL, KCAL_TO_KJ
from ...structio.crystals import read_crystal_file
from ..sources import DATA_DIR, load_sources
from .cases import Case
from .forms import mean_statistics, statistics_rows, table
from .structures import first_molecule, from_prototype, in_box, scaled

LATTICE_FILE = DATA_DIR / "crystals_c_lattice.toml"
X23_FILE = DATA_DIR / "crystals_c_x23.toml"
SOURCES_FILE = DATA_DIR / "crystals_sources.toml"
METHODS = {"pbe": "PBE", "pbesol": "PBEsol", "pbe-d3bj": "PBE-D3(BJ)"}
# The volumes of an equation of state, relative to the paper's all-electron volume. They reach
# further down than up, because D3(BJ) contracts a crystal. Provisional.
EOS_RATIOS = (0.90, 0.93, 0.96, 0.99, 1.02, 1.05, 1.08)
# The functional of an equation of state's SCF, and the methods whose energies its cases hold.
EOS_METHODS = {"pbe-d3bj": ("pbe", "pbe-d3bj"), "pbesol": ("pbesol",)}
# The boxes of the molecules. Provisional. The energy of a molecule with a dipole p in a cube of
# side L is wrong by about 2πp²/3L³ (Makov and Payne, Phys. Rev. B 1995, 51, 4014): 0.1 kJ/mol for
# ammonia with a gap of 12 Å.
GAP_ANGSTROM = 12.0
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
    """The structure that save_structures wrote, or the CIF file's, which needs gemmi."""
    path = Path(cache) / entry["file"]
    saved = path.with_suffix(".json")
    if saved.is_file():
        return PeriodicStructure.model_validate_json(saved.read_text(encoding="utf-8"))
    record, origin = read_crystal_file(path.name, path.read_bytes())
    return PeriodicStructure.from_record(record, name=entry["id"], origin=origin)


def save_structures(cache: Path) -> None:
    """Write each downloaded structure as JSON beside its CIF file, because the engine's packages
    do not include gemmi, which reads CIF."""
    for entry in load_x23():
        saved = (Path(cache) / entry["file"]).with_suffix(".json")
        saved.unlink(missing_ok=True)
        structure = crystal_structure(entry, cache)
        saved.write_text(structure.model_dump_json(indent=1) + "\n", encoding="utf-8",
                         newline="\n")


def x23_cases(cache: Path) -> list[Case]:
    """The relaxations of each crystal, and of each molecule in a box, for the two routes, from
    the downloaded structures. The two forms of oxalic acid share the molecule of the first."""
    found, molecules = [], {}
    for entry in load_x23():
        crystal = crystal_structure(entry, cache)
        for route, task in (("c-x23", "relax-cell"), ("c-x23-cell", "relax-atoms")):
            found.append(Case(f"{route}/{entry['id']}", "relax", crystal,
                              {"task": task, "method": "pbe-d3bj"}))
        if entry["molecule"] not in molecules:
            molecule = first_molecule(crystal, entry["molecules"], entry["formula"])
            molecules[entry["molecule"]] = [Case(
                f"{route}-molecule/{entry['molecule']}", "relax",
                in_box(entry["molecule"], *molecule, GAP_ANGSTROM, smallest),
                {"task": "relax-atoms", "method": "pbe-d3bj", "kmesh": (1, 1, 1)})
                for route, smallest in (("c-x23", BOX_ANGSTROM), ("c-x23-cell", 0.0))]
    return found + [case for pair in molecules.values() for case in pair]


def _eos_name(solid: dict, method: str, ratio: float) -> str:
    return f"c-eos/{solid['id']}/{method}/{ratio:.2f}"


def eos_cases() -> list[Case]:
    found = []
    for solid in load_solids():
        for method, (functional, *_) in EOS_METHODS.items():
            middle = from_prototype(solid["id"], solid["prototype"], solid["elements"],
                                    solid[f"paper_{functional}"])
            kmesh = kmesh_for(middle, PERIODIC_DEFAULTS["kpoint_density_angstrom"].value)[0]
            found += [Case(_eos_name(solid, method, ratio), "energy", scaled(middle, ratio),
                           {"method": method, "kmesh": kmesh},
                           # The mesh of the largest cell, for all seven volumes.
                           mesh_volume_ratio=max(EOS_RATIOS) / ratio, tags={"volume_ratio": ratio})
                      for ratio in EOS_RATIOS]
    return found


def cases(cache=None) -> list[Case]:
    found = []
    for solid in load_solids():
        structure = from_prototype(solid["id"], solid["prototype"], solid["elements"], solid["a"])
        found += [Case(f"c-lattice/{solid['id']}/{method}", "relax", structure,
                       {"task": "relax-cell", "method": method}) for method in METHODS]
    found += eos_cases()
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


def eos_lattice_constants(solid: dict, values: dict[str, dict]) -> tuple[dict, list[str]]:
    """The lattice constant of each method whose seven volumes have all run, and the problems."""
    own, problems = {}, []
    for method, holds in EOS_METHODS.items():
        points = [values[key] for r in EOS_RATIOS
                  if (key := _eos_name(solid, method, r)) in values]
        if len(points) < len(EOS_RATIOS):
            if points:
                problems.append(f"{solid['id']} with {METHODS[method]} is not complete: "
                                f"{len(points)} of {len(EOS_RATIOS)} volumes have run")
            continue
        for m in holds:
            energy = "scf_energy_hartree" if m == "pbe" else "energy_hartree"
            try:
                own[m] = lattice_constant(fit_birch_murnaghan(
                    [p["volume_angstrom3"] for p in points],
                    [p[energy] for p in points]).v0_angstrom3)
            except ValueError as exc:
                problems.append(f"{solid['id']} with {METHODS[m]} FAILED: {exc}")
    return own, problems


def _lattice_row(solid: dict, own: dict[str, float]) -> dict:
    return {"solid": solid["id"], "measured": solid["a"], "computed": own,
            "paper": {m: solid[f"paper_{m}"] for m in ("pbe", "pbesol")}}


def _lattice_statistics(rows: list[dict]) -> dict:
    statistics = {}
    for m, name in METHODS.items():
        done = [r for r in rows if m in r["computed"]]
        statistics[name] = mean_statistics([
            relative_error_percent(r["computed"][m], r["measured"]) for r in done])
        if m != "pbe-d3bj":
            statistics[f"{name}, the paper"] = mean_statistics([
                relative_error_percent(r["paper"][m], r["measured"]) for r in done])
    return statistics


def _x23_rows(values: dict[str, dict], route: str) -> list[dict]:
    rows = []
    for entry in load_x23():
        crystal = values.get(f"{route}/{entry['id']}")
        molecule = values.get(f"{route}-molecule/{entry['molecule']}")
        if crystal is None or molecule is None:
            continue
        measured = crystal["start_volume_angstrom3"]
        rows.append({
            "crystal": entry["id"],
            "lattice_energy_kj_mol": lattice_energy_kj_mol(
                crystal["energy_hartree"], entry["molecules"], molecule["energy_hartree"]),
            "reference_kj_mol": -entry["lattice_energy"] * KCAL_TO_KJ,
            "volume": crystal["volume_angstrom3"], "measured_volume": measured,
            "volume_percent": relative_error_percent(crystal["volume_angstrom3"], measured)})
    return rows


def section(values: dict[str, dict]) -> dict:
    rows, eos, problems = [], [], []
    for solid in load_solids():
        own = {m: lattice_constant(values[key]["volume_angstrom3"]) for m in METHODS
               if (key := f"c-lattice/{solid['id']}/{m}") in values}
        if own:
            rows.append(_lattice_row(solid, own))
        own, found = eos_lattice_constants(solid, values)
        problems += found
        if own:
            eos.append(_lattice_row(solid, own))
    x23, cell = _x23_rows(values, "c-x23"), _x23_rows(values, "c-x23-cell")

    def energies(rows: list[dict]) -> dict | None:
        return mean_statistics([r["lattice_energy_kj_mol"] - r["reference_kj_mol"] for r in rows])

    return {"rows": rows, "statistics": _lattice_statistics(rows),
            "eos": eos, "eos_statistics": _lattice_statistics(eos), "eos_problems": problems,
            "x23": x23, "x23_statistics": {
                "Lattice energy (kJ/mol)": energies(x23),
                "Cell volume (%)": mean_statistics([r["volume_percent"] for r in x23])},
            "x23_cell": cell, "x23_cell_statistics": {"Lattice energy (kJ/mol)": energies(cell)}}


def _lattice_tables(rows: list[dict], statistics: dict) -> list[str]:
    if not rows:
        return ["Not run.", ""]

    def shown(row: dict, method: str) -> str:
        value = row["computed"].get(method)
        return "not run" if value is None else f"{value:.3f}"

    return table(["Solid", "Measured (Å)", "PBE", "Paper's PBE", "PBEsol", "Paper's PBEsol",
                  "PBE-D3(BJ)"], [
        [r["solid"], f"{r['measured']:.3f}", shown(r, "pbe"), f"{r['paper']['pbe']:.3f}",
         shown(r, "pbesol"), f"{r['paper']['pbesol']:.3f}", shown(r, "pbe-d3bj")]
        for r in rows]) + table(["Error (%)", "Solids", "Mean", "Mean absolute", "Largest"],
                                statistics_rows(statistics, "+.2f"))


def render(found: dict) -> list[str]:
    lines = ["## Tier C: relaxed structures against experiment", "",
             "### Lattice constants", "",
             "The measured lattice constants have the zero-point expansion removed, and the "
             "paper's PBE and PBEsol values are from the all-electron code BAND (Hao et al., "
             "Phys. Rev. B 2012, 85, 014111). The tier has no tolerance.", "",
             "From relaxations of the cell:", "",
             *_lattice_tables(found["rows"], found["statistics"]),
             f"From Birch-Murnaghan fits to the energies at {len(EOS_RATIOS)} volumes:", "",
             *_lattice_tables(found["eos"], found["eos_statistics"])]
    if found["eos_problems"]:
        lines += [*(f"- {problem}." for problem in found["eos_problems"]), ""]
    lines += ["### Molecular crystals", "",
              "Lattice energies with PBE-D3(BJ) against the revised X23 set (Dolgonos, Hoja and "
              "Boese, Phys. Chem. Chem. Phys. 2019, 21, 24333), read from a published copy of its "
              "values. The energies have no correction for basis-set superposition, which makes a "
              "crystal look too strongly bound. Each cell volume is compared with the measured "
              "cell the relaxation starts from, which includes thermal expansion; the set's "
              "back-corrected volumes could not be read.", "",
              *_x23_tables(found["x23"], found["x23_statistics"]),
              "### Molecular crystals in their measured cells", "",
              "The atoms relax and the cell keeps its measured size, and the molecule's box has a "
              f"gap of {GAP_ANGSTROM:g} Å. The reference belongs to a relaxed cell, so this is a "
              "cheaper and rougher comparison.", ""]
    if not found["x23_cell"]:
        return [*lines, "Not run.", ""]
    return lines + table(["Crystal", "Lattice energy (kJ/mol)", "Reference"], [
        [r["crystal"], f"{r['lattice_energy_kj_mol']:.1f}", f"{r['reference_kj_mol']:.1f}"]
        for r in found["x23_cell"]]) + table(
            ["Error", "Crystals", "Mean", "Mean absolute", "Largest"],
            statistics_rows(found["x23_cell_statistics"], "+.1f"))


def _x23_tables(rows: list[dict], statistics: dict) -> list[str]:
    if not rows:
        return ["Not run.", ""]
    return table(["Crystal", "Lattice energy (kJ/mol)", "Reference", "Volume (Å³)", "Measured",
                    "Difference (%)"], [
        [r["crystal"], f"{r['lattice_energy_kj_mol']:.1f}", f"{r['reference_kj_mol']:.1f}",
         f"{r['volume']:.1f}", f"{r['measured_volume']:.1f}", f"{r['volume_percent']:+.1f}"]
        for r in rows]) + table(["Error", "Crystals", "Mean", "Mean absolute", "Largest"],
                                statistics_rows(statistics, "+.1f"))
