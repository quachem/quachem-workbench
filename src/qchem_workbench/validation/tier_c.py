"""Tier C: harmonic frequencies, geometries and dipole moments against experiment.

Each molecule is optimised and its frequencies computed (opt-freq) with each method, starting
from CCCBDB's experimental Cartesian coordinates, or from the workbench's SMILES embedding when
CCCBDB gives none. The fitted scale factor uses only results that are minima.
"""

import math
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..core.methods import METHODS
from ..core.molecule import Molecule
from ..core.scale_factors import PUBLISHED_FACTORS_FILE as CORE_PUBLISHED_FACTORS_FILE
from .cccbdb import (
    GEOMETRY_URL,
    PROPERTIES_URL,
    ExperimentalDipole,
    ExperimentalGeometry,
    parse_geometry_page,
    parse_properties_page,
    record_checksum,
)
from .fetch import ChecksumMismatch, Fetcher
from .geometry import compare_geometry, is_linear
from .jobs import JobOutcome, JobSpec, job_problems
from .shimanouchi import FrequencyMolecule, match_by_order
from .stats import deviation_stats, fit_scale_factor

# The published factors are in core/data/published_scale_factors.toml, where each is annotated
# with the table, row and URL it was checked against on 2026-11-24; the job page reads the same
# file (core/scale_factors.py).
PUBLISHED_FACTORS_FILE = CORE_PUBLISHED_FACTORS_FILE
# Flags for the chemist from the Shimanouchi transcription (docs/decisions.md). Both values stay
# in the fit as the table prints them, and the report shows the flag beside each mode.
CHEMIST_FLAGS = {
    ("allene", 4): "Shimanouchi prints 865 cm-1 for this b1 mode, which is IR-inactive in D2d, "
                   "in the gas IR column; kept as printed, flagged for the chemist",
    ("carbon-dioxide", 1): "a deperturbed Fermi-resonance value (comment FR); kept as printed, "
                           "flagged for the chemist",
}


@dataclass(frozen=True)
class CccbdbData:
    geometries: dict[str, ExperimentalGeometry]
    dipoles: dict[str, ExperimentalDipole | None]
    checksums: dict[str, str]


def load_cccbdb(fetcher: Fetcher, molecules: list[FrequencyMolecule], lock: dict[str, str],
                update_lock: bool) -> CccbdbData:
    """Read each molecule's CCCBDB pages and check what the suite reads from them against the
    lock, unless ``update_lock`` asks for new checksums."""
    geometries, dipoles, checksums = {}, {}, {}
    for molecule in molecules:
        casno = molecule.cccbdb_casno
        geometry = parse_geometry_page(fetcher.page(
            GEOMETRY_URL.format(casno=casno), f"cccbdb/expgeom2x-{casno}.html").read_text(
            encoding="utf-8"))
        dipole = parse_properties_page(fetcher.page(
            PROPERTIES_URL.format(casno=casno), f"cccbdb/exp2x-{casno}.html").read_text(
            encoding="utf-8"))
        for key, record in ((f"geometry-{casno}", geometry), (f"dipole-{casno}", dipole)):
            checksums[key] = record_checksum(record)
            if not update_lock and lock.get(key) != checksums[key]:
                raise ChecksumMismatch(
                    f"CCCBDB {key} ({molecule.id}) reads as {checksums[key]}, but "
                    f"data/cccbdb.lock.toml records {lock.get(key)}. Compare the cached page "
                    "with the report of the earlier run before updating the lock.")
        if geometry.elements:
            n = len(geometry.elements)
            expected = 3 * n - (5 if is_linear(geometry.coordinates_angstrom) else 6)
            if expected != molecule.mode_count:
                raise ValueError(f"{molecule.id}: CCCBDB CAS {casno} lists {n} atoms, which "
                                 f"give {expected} modes, but the Shimanouchi transcription "
                                 f"has {molecule.mode_count}")
        elif molecule.smiles is None:
            raise ValueError(f"{molecule.id}: CCCBDB gives no coordinates and the selection "
                             "names no SMILES string to start from")
        geometries[molecule.id], dipoles[molecule.id] = geometry, dipole
    return CccbdbData(geometries, dipoles, checksums)


def load_published_factors(path: Path = PUBLISHED_FACTORS_FILE) -> list[dict]:
    return tomllib.loads(Path(path).read_text(encoding="utf-8"))["factor"]


def _start(molecule: FrequencyMolecule, geometry: ExperimentalGeometry) -> Molecule | str:
    if geometry.elements:
        return Molecule(name=molecule.id, elements=geometry.elements,
                        coordinates_angstrom=geometry.coordinates_angstrom)
    return molecule.smiles


def _molecule_record(molecule: FrequencyMolecule, method: str, outcome: JobOutcome,
                     geometry: ExperimentalGeometry, dipole: ExperimentalDipole | None) -> dict:
    record = {"molecule": molecule.id, "status": outcome.status,
              "started_from": "CCCBDB coordinates" if geometry.elements else "SMILES"}
    result = outcome.result
    if result is not None:
        record["device"] = result.provenance.device
    problems = job_problems({f"{molecule.id} {method}": outcome}, check_device=False)
    if not problems and (result.vibrations is None):
        problems = [f"the {molecule.id} {method} result has no vibrations"]
    if problems:
        record["problems"] = problems
        record["failure"] = outcome.failure
        return record
    vibrations = result.vibrations
    record["is_minimum"] = vibrations.is_minimum
    if not vibrations.is_minimum:
        why = []
        if vibrations.imaginary_count:
            why.append(f"has an imaginary frequency ({vibrations.imaginary_count} found)")
        if not vibrations.residual_gradient.is_stationary:
            why.append("is not a stationary point")
        record["not_minimum_reason"] = (
            f"the structure {' and '.join(why) or 'is not a minimum'}, so it is left out of the "
            "fit and every comparison")
        return record
    try:
        pairs = match_by_order(molecule.modes, list(vibrations.frequencies_cm1))
    except ValueError as exc:
        record["frequency_problem"] = str(exc)
    else:
        record["modes"] = [{"n": f.n, "fundamental": f.cm1, "grade": f.grade, "deg": f.deg,
                            "harmonic": w, "included": f.included,
                            "exclusion_reason": f.exclusion_reason,
                            "flag": CHEMIST_FLAGS.get((molecule.id, f.n))} for f, w in pairs]
    if dipole is not None and result.dipole_debye is not None:
        computed = math.sqrt(sum(c * c for c in result.dipole_debye))
        record["dipole"] = {"reference": dipole.total_debye, "computed": computed,
                            "deviation": computed - dipole.total_debye,
                            "reference_source": dipole.reference, "comment": dipole.comment}
    if geometry.elements and result.final_molecule is not None:
        record["geometry"] = [vars(c) | {"deviation": c.deviation}
                              for c in compare_geometry(geometry, result.final_molecule)]
    return record


def run_method(run: Callable[[JobSpec], JobOutcome], method: str,
               molecules: list[FrequencyMolecule], cccbdb: CccbdbData,
               published: list[dict]) -> dict:
    basis = METHODS[method].default_basis
    records = []
    for molecule in molecules:
        geometry = cccbdb.geometries[molecule.id]
        outcome = run(JobSpec.make("c", f"{molecule.id} {method}", _start(molecule, geometry),
                                   task="opt-freq", method=method, device="auto"))
        records.append(_molecule_record(molecule, method, outcome, geometry,
                                        cccbdb.dipoles[molecule.id]))
    pairs = [(m["harmonic"], m["fundamental"]) for r in records if r.get("is_minimum")
             for m in r.get("modes", []) if m["included"]]
    section = {"method": method, "basis": basis, "molecules": records,
               "failed": [r["molecule"] for r in records if "problems" in r],
               "count_mismatch": [r["molecule"] for r in records if "frequency_problem" in r],
               "not_minimum": [r["molecule"] for r in records if r.get("is_minimum") is False],
               "published_factors": [p for p in published
                                     if p["method"] == method and p["basis"] == basis]}
    # The fit needs at least two pairs because the standard error of the factor has n - 1
    # degrees of freedom, which is zero for a single pair.
    if len(pairs) >= 2:
        fit = fit_scale_factor(pairs)
        section["fit"] = vars(fit)
        section["unscaled_stats_cm1"] = vars(deviation_stats([w - v for w, v in pairs]))
        section["scaled_stats_cm1"] = vars(deviation_stats([fit.factor * w - v
                                                            for w, v in pairs]))
    polar = [r["dipole"]["deviation"] for r in records
             if "dipole" in r and r["dipole"]["reference"] > 0]
    section["dipole_stats_debye"] = vars(deviation_stats(polar)) if polar else None
    section["nonpolar_dipoles_debye"] = {r["molecule"]: r["dipole"]["computed"] for r in records
                                         if "dipole" in r and r["dipole"]["reference"] == 0}
    section["geometry_stats"] = _geometry_stats(records)
    return section


def _geometry_stats(records: list[dict]) -> dict:
    out = {}
    for kind, unit in (("distance", "angstrom"), ("angle", "degree")):
        for scope in ("all", "equilibrium"):
            values = [c["deviation"] for r in records for c in r.get("geometry", [])
                      if c["kind"] == kind
                      and (scope == "all" or c["structure_type"] == "equilibrium")]
            out[f"{kind}_{scope}_{unit}"] = vars(deviation_stats(values)) if values else None
    return out
