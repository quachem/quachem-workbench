"""Tier C: harmonic frequencies, geometries, dipole moments, entropies and IR intensities
against experiment.

Each molecule is optimised and its frequencies computed (opt-freq) with each method, starting
from CCCBDB's experimental Cartesian coordinates, or from the workbench's SMILES embedding when
CCCBDB gives none. The fitted scale factor uses only results that are minima.

Entropies are the workbench's rigid-rotor harmonic-oscillator values, with unscaled frequencies,
converted from its 1 atm to the 1 bar of the reference values. IR intensities are harmonic.
Experiment and calculation can order close bands differently, so intensities are compared as
sums over groups of neighbouring fundamentals (BAND_GROUP_GAP_CM1).
"""

import math
import tomllib
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from ..core.methods import METHODS
from ..core.molecule import Molecule
from ..core.result import Thermochemistry
from ..core.scale_factors import PUBLISHED_FACTORS_FILE as CORE_PUBLISHED_FACTORS_FILE
from ..core.units import HARTREE_TO_KJ_PER_MOL
from .cccbdb import (
    GEOMETRY_URL,
    PROPERTIES_URL,
    ExperimentalBand,
    ExperimentalDipole,
    ExperimentalEntropy,
    ExperimentalGeometry,
    parse_bands,
    parse_entropy,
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
# Fundamentals closer than this to their neighbour share a group, whose summed IR intensity is
# compared. Workbench choice, provisional.
BAND_GROUP_GAP_CM1 = 80.0
GAS_CONSTANT_J = 8.31446261815324  # exact in the SI since 2019
BAR_PA = 100000.0
# Molecules with a methyl or hydroxyl rotor, which the rigid-rotor harmonic-oscillator model
# treats as a vibration. The report gives the entropy errors with and without them.
INTERNAL_ROTORS = frozenset({"methanol", "methylamine", "acetaldehyde", "ethane",
                             "dimethyl-ether"})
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
    entropies: dict[str, ExperimentalEntropy | None] = field(default_factory=dict)
    bands: dict[str, tuple[ExperimentalBand, ...]] = field(default_factory=dict)


def load_cccbdb(fetcher: Fetcher, molecules: list[FrequencyMolecule], lock: dict[str, str],
                update_lock: bool) -> CccbdbData:
    """Read each molecule's CCCBDB pages and check what the suite reads from them against the
    lock, unless ``update_lock`` asks for new checksums."""
    geometries, dipoles, checksums = {}, {}, {}
    entropies, bands = {}, {}
    for molecule in molecules:
        casno = molecule.cccbdb_casno
        geometry = parse_geometry_page(fetcher.page(
            GEOMETRY_URL.format(casno=casno), f"cccbdb/expgeom2x-{casno}.html").read_text(
            encoding="utf-8"))
        properties = fetcher.page(
            PROPERTIES_URL.format(casno=casno), f"cccbdb/exp2x-{casno}.html").read_text(
            encoding="utf-8")
        dipole = parse_properties_page(properties)
        entropies[molecule.id] = parse_entropy(properties)
        bands[molecule.id] = parse_bands(properties)
        for key, record in ((f"geometry-{casno}", geometry), (f"dipole-{casno}", dipole),
                            (f"entropy-{casno}", entropies[molecule.id]),
                            (f"bands-{casno}", bands[molecule.id])):
            checksums[key] = record_checksum(record)
            if not update_lock and lock.get(key) != checksums[key]:
                raise ChecksumMismatch(
                    f"CCCBDB {key} ({molecule.id}) reads as {checksums[key]}, but "
                    f"data/cccbdb.lock.toml records {lock.get(key)}. Compare the cached page "
                    "with the report of the earlier run before updating the lock.")
        if geometry.elements:
            # CCCBDB answers an unknown registry number with the page of another molecule.
            if Counter(geometry.elements) != molecule.element_counts:
                raise ValueError(f"{molecule.id}: CCCBDB CAS {casno} gives the atoms "
                                 f"{' '.join(geometry.elements)}, not {molecule.formula}")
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
    return CccbdbData(geometries, dipoles, checksums, entropies, bands)


def load_published_factors(path: Path = PUBLISHED_FACTORS_FILE) -> list[dict]:
    return tomllib.loads(Path(path).read_text(encoding="utf-8"))["factor"]


def _start(molecule: FrequencyMolecule, geometry: ExperimentalGeometry) -> Molecule | str:
    if geometry.elements:
        return Molecule(name=molecule.id, elements=geometry.elements,
                        coordinates_angstrom=geometry.coordinates_angstrom)
    return molecule.smiles


def entropy_at_1_bar(thermochemistry: Thermochemistry) -> float:
    """The result's entropy in J/(mol K), moved from its pressure to 1 bar."""
    return (thermochemistry.entropy_hartree_per_k * HARTREE_TO_KJ_PER_MOL * 1000
            + GAS_CONSTANT_J * math.log(thermochemistry.pressure_pa / BAR_PA))


def compare_bands(bands: tuple[ExperimentalBand, ...], frequencies_cm1: list[float],
                  intensities: list[float]) -> list[dict]:
    """The measured and computed IR intensity of each group of neighbouring fundamentals.

    The computed modes are taken in order of frequency, each fundamental taking as many as its
    degeneracy. A group is compared when at least one of its bands has a measured intensity and
    every other is forbidden by symmetry. A page whose bands do not add up to the computed
    modes gives no comparison.
    """
    if sum(b.degeneracy for b in bands) != len(frequencies_cm1):
        return []
    computed = [i for _, i in sorted(zip(frequencies_cm1, intensities, strict=True))]
    groups: list[list[ExperimentalBand]] = []
    for band in sorted(bands, key=lambda b: b.cm1):
        if groups and band.cm1 - groups[-1][-1].cm1 <= BAND_GROUP_GAP_CM1:
            groups[-1].append(band)
        else:
            groups.append([band])
    rows, taken = [], 0
    for group in groups:
        count = sum(b.degeneracy for b in group)
        value = sum(computed[taken:taken + count])
        taken += count
        measured = [b for b in group if b.intensity_km_per_mol is not None]
        if not measured or any(b.intensity_km_per_mol is None and not b.ir_forbidden
                               for b in group):
            continue
        reference = sum(b.intensity_km_per_mol for b in measured)
        rows.append({"bands": [f"{b.symmetry} {b.cm1:g}" for b in measured],
                     "reference": reference, "computed": value, "deviation": value - reference,
                     "reference_source": "; ".join(sorted({b.reference for b in measured}
                                                          - {""})) or "none given"})
    return rows


def _molecule_record(molecule: FrequencyMolecule, method: str, outcome: JobOutcome,
                     geometry: ExperimentalGeometry, dipole: ExperimentalDipole | None,
                     entropy: ExperimentalEntropy | None = None,
                     bands: tuple[ExperimentalBand, ...] = ()) -> dict:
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
    if entropy is not None and result.thermochemistry is not None:
        computed = entropy_at_1_bar(result.thermochemistry)
        record["entropy"] = {"reference": entropy.joule_per_mol_kelvin, "computed": computed,
                             "deviation": computed - entropy.joule_per_mol_kelvin,
                             "internal_rotor": molecule.id in INTERNAL_ROTORS,
                             "symmetry_number": result.thermochemistry.symmetry_number,
                             "reference_source": entropy.reference}
    record["ir_intensities"] = compare_bands(bands, list(vibrations.frequencies_cm1),
                                             list(vibrations.ir_intensities_km_mol))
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
                                        cccbdb.dipoles[molecule.id],
                                        cccbdb.entropies.get(molecule.id),
                                        cccbdb.bands.get(molecule.id, ())))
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
    entropies = [r["entropy"] for r in records if "entropy" in r]
    section["entropy_stats"] = {
        "all": _stats([e["deviation"] for e in entropies]),
        "without_rotors": _stats([e["deviation"] for e in entropies
                                  if not e["internal_rotor"]])}
    section["ir_stats_km_mol"] = _stats([b["deviation"] for r in records
                                         for b in r.get("ir_intensities", [])])
    return section


def _stats(deviations: list[float]) -> dict | None:
    return vars(deviation_stats(deviations)) if deviations else None


def _geometry_stats(records: list[dict]) -> dict:
    out = {}
    for kind, unit in (("distance", "angstrom"), ("angle", "degree")):
        for scope in ("all", "equilibrium"):
            values = [c["deviation"] for r in records for c in r.get("geometry", [])
                      if c["kind"] == kind
                      and (scope == "all" or c["structure_type"] == "equilibrium")]
            out[f"{kind}_{scope}_{unit}"] = vars(deviation_stats(values)) if values else None
    return out
