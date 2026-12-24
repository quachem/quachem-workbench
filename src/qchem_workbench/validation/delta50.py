"""NMR tier C: the measured 1H and 13C shifts of DELTA50 (Cohen et al., Molecules 2023, 28, 2449,
CC BY 4.0), the workbench's own regressions fitted to them, and the transcription check against
the paper's supporting information.

Each compound starts from the lowest force-field conformer of the workbench's conformer search on
its SMILES (seeded, so the same RDKit gives the same structure), is optimised with the geometry
method, and has its shieldings computed with the NMR step in the same job, at the first level.
The other levels compute shieldings at that optimised structure in single points with the same
ground-state method, so that every level describes a job a researcher would run (an optimisation
with the geometry method, then the NMR step). TMS is computed the same way.
"""

import math
import re
import tomllib
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..core.bundle import engine_key
from ..core.nmr import fit_shielding_regression
from ..core.nmr_level import TMS_SMILES, level_of_result
from .jobs import JobOutcome, JobSpec, job_problems
from .sources import DATA_DIR

DELTA50_FILE = DATA_DIR / "nmr_delta50.toml"
SI_ZIP_KEY = "delta50/molecules-28-02449-s001.zip"
SI_XLSX = "DELTA50_benchmark.xlsx"
SHEETS = {"C": "13C Functional", "H": "1H Functional"}
GEOMETRY_METHOD = "r2scan-3c"
TIER = "nmr-c"
LEVEL_SOURCE = ("NMR plan, Task 25: the default level and three others at r2SCAN-3c structures; "
                "workbench choice, provisional")
EXPECTED_SCALE = ("DELTA50 reports probe-set RMSDs of 0.07 to 0.19 ppm for 1H and 0.5 to 2.9 ppm "
                  "for 13C with its best methods (PCM chloroform, linear scaling).")
SOLVENT_NOTE = ("The measured shifts are in CDCl3 and the computed shieldings are gas-phase, so "
                "the fitted line absorbs part of the solvent effect.")

_ATOM = re.compile(r"^(\d+)(H(a|b)?)?$")


@dataclass(frozen=True)
class Delta50Shift:
    nucleus: str  # "C" or "H"
    atoms: tuple[str, ...]  # map numbers, "3H" for the hydrogens on atom 3, "1Ha"/"1Hb"
    value_ppm: float
    note: str | None = None


@dataclass(frozen=True)
class CisRule:
    """Two atoms that the SMILES cannot tell apart (the methyls of an amide's nitrogen, or of one
    end of a trisubstituted alkene) take their measured shifts by geometry: ``atom`` is the one
    on the same side as ``reference`` across the bond ``bond`` (reference on bond[0], the two
    atoms on bond[1]), as in the supporting information's coordinates. Map numbers."""

    atom: int
    partner: int
    reference: int
    bond: tuple[int, int]


@dataclass(frozen=True)
class ConformerRule:
    """The dihedral of four atoms (map numbers) that the starting conformer must have, as the
    supporting information's dominant conformer has it: |dihedral| at least ``min_abs_degrees``
    and at most ``max_abs_degrees``."""

    atoms: tuple[int, int, int, int]
    min_abs_degrees: float = 0.0
    max_abs_degrees: float = 180.0
    # For a rotor the force field has no minimum at (a nitro group's eclipsed orientation): the
    # dihedral is set to this value on the chosen conformer, about a bond outside any ring.
    set_degrees: float | None = None


@dataclass(frozen=True)
class HydrogenCisRule:
    """Two hydrogens on one carbon reported apart ("1Ha", "1Hb"): ``label``'s hydrogen is the one
    on the same side as ``reference`` across ``bond`` (reference on bond[0], the carbon is
    bond[1]), as in the supporting information's coordinates. Map numbers."""

    carbon: int
    label: str
    reference: int
    bond: tuple[int, int]


@dataclass(frozen=True)
class Delta50Compound:
    id: str
    number: int
    name: str
    xlsx_name: str
    formula: str  # Hill formula of the supporting information's coordinate table
    set: str  # "benchmark" or "probe"
    smiles: str
    shifts: tuple[Delta50Shift, ...]
    cis: tuple[CisRule, ...] = ()
    conformer: tuple[ConformerRule, ...] = ()
    cis_h: tuple[HydrogenCisRule, ...] = ()


@dataclass(frozen=True)
class NmrCLevel:
    nmr_method: str
    nmr_basis: str

    def label(self) -> str:
        return f"{self.nmr_method}/{self.nmr_basis}"


DEFAULT_LEVEL = NmrCLevel("b3lyp", "pcsseg-2")
WORKSTATION_LEVELS = (DEFAULT_LEVEL, NmrCLevel("b3lyp", "pcsseg-1"), NmrCLevel("pbe0", "pcsseg-2"),
                      NmrCLevel("cam-b3lyp", "pcsseg-2"))


def load_delta50(path: Path = DELTA50_FILE) -> list[Delta50Compound]:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    return [Delta50Compound(
        c["id"], c["number"], c["name"], c["xlsx_name"], c["formula"], c["set"], c["smiles"],
        tuple(Delta50Shift(s["nucleus"], tuple(str(a) for a in s["atoms"]), s["value_ppm"],
                           s.get("note")) for s in c["shift"]),
        tuple(CisRule(r["atom"], r["partner"], r["reference"], tuple(r["bond"]))
              for r in c.get("cis", [])),
        tuple(ConformerRule(tuple(r["atoms"]), r.get("min_abs_degrees", 0.0),
                            r.get("max_abs_degrees", 180.0), r.get("set_degrees"))
              for r in c.get("conformer", [])),
        tuple(HydrogenCisRule(r["carbon"], r["label"], r["reference"], tuple(r["bond"]))
              for r in c.get("cis_h", [])))
        for c in data["compound"]]


def dihedral_degrees(p0, p1, p2, p3) -> float:
    """The dihedral angle of four points, in degrees from -180 to 180."""
    def sub(a, b):
        return [x - y for x, y in zip(a, b, strict=True)]

    def dot(a, b):
        return sum(x * y for x, y in zip(a, b, strict=True))

    def cross(a, b):
        return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]

    b0, b1, b2 = sub(p0, p1), sub(p2, p1), sub(p3, p2)
    norm = math.sqrt(dot(b1, b1))
    b1 = [x / norm for x in b1]
    v = sub(b0, [dot(b0, b1) * x for x in b1])
    w = sub(b2, [dot(b2, b1) * x for x in b1])
    return math.degrees(math.atan2(dot(cross(b1, v), w), dot(v, w)))


def _map_indices(smiles: str) -> dict[int, int]:
    from rdkit import Chem

    mol = Chem.AddHs(Chem.MolFromSmiles(smiles))
    return {a.GetAtomMapNum(): a.GetIdx() for a in mol.GetAtoms() if a.GetAtomMapNum()}


def swapped_pairs(compound: Delta50Compound, coordinates) -> list[tuple[int, int]]:
    """The (atom, partner) pairs of the cis rules whose computed structure has them the other
    way round, so their measured shifts swap."""
    idx = _map_indices(compound.smiles)
    out = []
    for rule in compound.cis:
        angle = dihedral_degrees(*(coordinates[idx[m]] for m in
                                   (rule.reference, *rule.bond, rule.atom)))
        if abs(angle) > 90.0:
            out.append((rule.atom, rule.partner))
    return out


def atom_groups(compound: Delta50Compound, swaps: list[tuple[int, int]] = ()
                ) -> list[tuple[int, ...] | tuple[str, int]]:
    """For each shift, the 0-based atom indices of the molecule the workbench embeds from the
    SMILES (heavy atoms in SMILES order, then the hydrogens RDKit adds). A hydrogen reported
    apart from its partner ("1Ha") gives ("a", carbon index) instead: the pair is assigned by
    order of shielding when the shieldings are known (pair_hydrogens)."""
    from rdkit import Chem

    mol = Chem.AddHs(Chem.MolFromSmiles(compound.smiles))
    by_map = {a.GetAtomMapNum(): a for a in mol.GetAtoms() if a.GetAtomMapNum()}
    for a, b in swaps:
        by_map[a], by_map[b] = by_map[b], by_map[a]
    groups: list = []
    for shift in compound.shifts:
        indices: list[int] = []
        for label in shift.atoms:
            m = _ATOM.match(label)
            if m is None or int(m[1]) not in by_map:
                raise ValueError(f"{compound.id}: atom {label!r} is not in the SMILES")
            atom = by_map[int(m[1])]
            if m[2] is None:
                if atom.GetSymbol() != shift.nucleus:
                    raise ValueError(f"{compound.id}: atom {label} is {atom.GetSymbol()}, "
                                     f"not {shift.nucleus}")
                indices.append(atom.GetIdx())
            elif m[3]:
                groups.append((m[3], atom.GetIdx()))
                break
            else:
                hs = [n.GetIdx() for n in atom.GetNeighbors() if n.GetSymbol() == "H"]
                if not hs:
                    raise ValueError(f"{compound.id}: atom {m[1]} has no hydrogens")
                indices += hs
        else:
            groups.append(tuple(indices))
    return groups


def hydrogens_on(smiles: str, carbon: int) -> list[int]:
    from rdkit import Chem

    mol = Chem.AddHs(Chem.MolFromSmiles(smiles))
    return [n.GetIdx() for n in mol.GetAtomWithIdx(carbon).GetNeighbors()
            if n.GetSymbol() == "H"]


def shift_shieldings(compound: Delta50Compound, isotropic: list[float],
                     coordinates=None) -> list[float]:
    """The computed shielding of each measured shift: the mean over the atoms it names. Of two
    hydrogens reported apart, "a" (the larger measured shift) takes the smaller shielding. A
    compound with cis rules needs the computed structure's coordinates."""
    if (compound.cis or compound.cis_h) and coordinates is None:
        raise ValueError(f"{compound.id}: its cis rules need the computed coordinates")
    swaps = swapped_pairs(compound, coordinates) if compound.cis else []
    idx = _map_indices(compound.smiles)
    h_rules = {idx[r.carbon]: r for r in compound.cis_h}
    out = []
    for group in atom_groups(compound, swaps):
        if group and isinstance(group[0], str):
            letter, carbon = group
            hs = hydrogens_on(compound.smiles, carbon)
            if len(hs) != 2:
                raise ValueError(f"{compound.id}: atom {carbon + 1} has {len(hs)} hydrogens, "
                                 "not the pair a and b describe")
            rule = h_rules.get(carbon)
            if rule is None:
                pair = sorted(isotropic[i] for i in hs)
                out.append(pair[0] if letter == "a" else pair[1])
                continue
            ref, b0, b1 = (coordinates[idx[m]] for m in (rule.reference, *rule.bond))
            cis = [h for h in hs if abs(dihedral_degrees(ref, b0, b1, coordinates[h])) < 90.0]
            if len(cis) != 1:
                raise ValueError(f"{compound.id}: no single hydrogen on atom {rule.carbon} is on "
                                 f"atom {rule.reference}'s side")
            chosen = cis[0] if letter == rule.label else next(h for h in hs if h != cis[0])
            out.append(isotropic[chosen])
        else:
            out.append(sum(isotropic[i] for i in group) / len(group))
    return out


# The transcription check against DELTA50_benchmark.xlsx, read with the standard library.

_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
       "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
       "rel": "http://schemas.openxmlformats.org/package/2006/relationships"}


def _sheet_rows(book: zipfile.ZipFile, name: str) -> list[dict[str, str]]:
    """The rows of one worksheet as {column letter: text}."""
    strings = []
    if "xl/sharedStrings.xml" in book.namelist():
        for si in ET.fromstring(book.read("xl/sharedStrings.xml")).findall("m:si", _NS):
            strings.append("".join(t.text or "" for t in si.iter(f"{{{_NS['m']}}}t")))
    workbook = ET.fromstring(book.read("xl/workbook.xml"))
    rels = ET.fromstring(book.read("xl/_rels/workbook.xml.rels"))
    targets = {r.get("Id"): r.get("Target") for r in rels.findall("rel:Relationship", _NS)}
    for sheet in workbook.find("m:sheets", _NS):
        if sheet.get("name") == name:
            target = targets[sheet.get(f"{{{_NS['r']}}}id")].lstrip("/")
            path = target if target.startswith("xl/") else f"xl/{target}"
            break
    else:
        raise ValueError(f"the spreadsheet has no sheet {name!r}")
    rows = []
    for row in ET.fromstring(book.read(path)).iter(f"{{{_NS['m']}}}row"):
        cells = {}
        for c in row.findall("m:c", _NS):
            v = c.find("m:v", _NS)
            if v is None or v.text is None:
                continue
            text = strings[int(v.text)] if c.get("t") == "s" else v.text
            cells[re.match(r"[A-Z]+", c.get("r"))[0]] = text
        rows.append(cells)
    return rows


def spreadsheet_shifts(xlsx: bytes, nucleus: str) -> list[tuple[str, list[tuple[str, float]]]]:
    """(compound name, [(atom list, measured shift)]) in the order of the "Functional" sheet of
    the nucleus. A name the sheet wraps onto a second line ("(3,3-Dimethyl-") is not a new
    compound."""
    import io

    with zipfile.ZipFile(io.BytesIO(xlsx)) as book:
        rows = _sheet_rows(book, SHEETS[nucleus])
    out: list = []
    started = False
    for cells in rows:
        if cells.get("A") == "Compound":
            started = True
            continue
        if not started:
            continue
        name = cells.get("A")
        if name and not name.startswith("(") and not name.endswith(")"):
            out.append((name, []))
        if out and "B" in cells and "C" in cells:
            out[-1][1].append((cells["B"], float(cells["C"])))
    return out


def _count(label: str) -> int:
    """How many atoms a spreadsheet atom list names: "1,4" is 2, "5-10" is 6."""
    n = 0
    for part in label.split(","):
        a, _, b = part.partition("-")
        n += int(b) - int(a) + 1 if b else 1
    return n


def _transcribed_count(compound: Delta50Compound, shift: Delta50Shift) -> int:
    from rdkit import Chem

    if shift.nucleus == "C":
        return len(shift.atoms)
    mol = Chem.AddHs(Chem.MolFromSmiles(compound.smiles))
    by_map = {a.GetAtomMapNum(): a for a in mol.GetAtoms() if a.GetAtomMapNum()}
    n = 0
    for label in shift.atoms:
        m = _ATOM.match(label)
        n += 1 if m[3] else sum(1 for x in by_map[int(m[1])].GetNeighbors()
                                if x.GetSymbol() == "H")
    return n


def check_delta50(compounds: list[Delta50Compound], si_zip: Path) -> list[str]:
    """Every problem of the transcription against the supporting information: each benchmark
    compound must have, per nucleus, exactly the spreadsheet's measured values, each naming as
    many atoms as the spreadsheet's row does. The atom numbers themselves follow the coordinate
    tables of the PDF where the two differ, as the notes say, so they are not compared."""
    with zipfile.ZipFile(si_zip) as z:
        xlsx = z.read(SI_XLSX)
    problems = []
    bench = [c for c in compounds if c.set == "benchmark"]
    for nucleus in ("C", "H"):
        sheet = spreadsheet_shifts(xlsx, nucleus)
        if len(sheet) != len(bench):
            problems.append(f"the {SHEETS[nucleus]} sheet has {len(sheet)} compounds and the "
                            f"transcription {len(bench)} benchmark compounds")
        for compound, (name, rows) in zip(sorted(bench, key=lambda c: c.number), sheet,
                                          strict=False):
            if nucleus == "C" and name != compound.xlsx_name:
                problems.append(f"{compound.id}: the spreadsheet names compound "
                                f"{compound.number} {name!r}, not {compound.xlsx_name!r}")
            ours = sorted((round(s.value_ppm, 2), _transcribed_count(compound, s))
                          for s in compound.shifts if s.nucleus == nucleus)
            theirs = sorted((round(v, 2), _count(label)) for label, v in rows)
            if ours != theirs:
                problems.append(f"{compound.id} {nucleus}: transcribed (value, atoms) {ours}, "
                                f"spreadsheet {theirs}")
    return problems


# Tier C.

def _spec(compound_id: str, molecule, level: NmrCLevel, task: str) -> JobSpec:
    return JobSpec.make(TIER, f"{compound_id} {level.label()} {task}", molecule,
                        nmr={"method": level.nmr_method, "basis": level.nmr_basis},
                        task=task, method=GEOMETRY_METHOD)


def starting_structure(smiles: str, name: str, rules: tuple[ConformerRule, ...] = ()):
    """The lowest force-field conformer of the workbench's conformer search on the SMILES. A
    single seeded embedding can land in a higher conformer (N-methylpiperidine's embeds 3.3
    kcal/mol above its lowest MMFF conformer with RDKit 2026.09). With conformer rules, the
    lowest MMFF conformer of 50 seeded embeddings that satisfies them: MMFF94 puts
    N-methylpiperidine's axial methyl lowest, and the supporting information's dominant
    conformer has it equatorial."""
    from ..chem.conformers import search_conformers
    from ..chem.smiles import EMBED_SEED, molecule_from_smiles

    molecule = molecule_from_smiles(smiles, name=name)
    if not rules:
        return search_conformers(molecule).conformers[0].molecule
    from rdkit import Chem
    from rdkit.Chem import AllChem

    mol = Chem.AddHs(Chem.MolFromSmiles(smiles))
    params = AllChem.ETKDGv3()
    params.randomSeed = EMBED_SEED
    ids = list(AllChem.EmbedMultipleConfs(mol, numConfs=50, params=params))
    energies = AllChem.MMFFOptimizeMoleculeConfs(mol, maxIters=2000)
    idx = _map_indices(smiles)
    from rdkit.Chem import rdMolTransforms

    select = [r for r in rules if r.set_degrees is None]
    for _, cid in sorted((e, cid) for (_, e), cid in zip(energies, ids, strict=True)):
        conf = mol.GetConformer(cid)
        coords = [tuple(conf.GetAtomPosition(i)) for i in range(mol.GetNumAtoms())]
        if all(r.min_abs_degrees <= abs(dihedral_degrees(*(coords[idx[m]] for m in r.atoms)))
               <= r.max_abs_degrees for r in select):
            for r in rules:
                if r.set_degrees is not None:
                    rdMolTransforms.SetDihedralDeg(conf, *(idx[m] for m in r.atoms),
                                                   r.set_degrees)
            coords = [tuple(conf.GetAtomPosition(i)) for i in range(mol.GetNumAtoms())]
            return molecule.model_copy(update={"coordinates_angstrom": tuple(coords)})
    raise ValueError(f"{name}: no conformer of 50 embeddings satisfies its conformer rules")


def _structures(run, molecules: dict[str, tuple[str, tuple]], levels):
    """Each molecule's outcome per level: the optimisation with the NMR step at the first level,
    and single points at its optimised structure for the others. Returns {id: {level: outcome}}
    and {id: problem} for molecules whose optimisation failed."""
    out: dict = {}
    for mid, (smiles, rules) in molecules.items():
        first = run(_spec(mid, starting_structure(smiles, mid, rules), levels[0], "opt"))
        out[mid] = {levels[0]: first}
        problems = job_problems({"opt": first}, check_device=False)
        if problems:
            continue
        structure = first.result.final_molecule
        for level in levels[1:]:
            out[mid][level] = run(_spec(mid, structure, level, "single-point"))
    return out


def _not_run(outcome: JobOutcome) -> bool:
    return (outcome.status == "failed" and outcome.result is None
            and (outcome.failure or {}).get("reason") == "not_run")


def _missing(first: JobOutcome | None, what: str) -> str:
    """Why a level has no outcome: its optimisation at the first level has not run yet, or
    failed."""
    if first is not None and _not_run(first):
        return f"{what} at the first level has not run yet"
    return f"{what} at the first level failed"


def _isotropic(outcome: JobOutcome) -> list[float] | str:
    if _not_run(outcome):
        return "the job has not run yet"
    problems = job_problems({"job": outcome}, check_device=False)
    if problems:
        return "; ".join(problems)
    if outcome.result.nmr is None:
        return "the result has no NMR shieldings"
    return [a.isotropic_ppm for a in outcome.result.nmr.atoms]


def _loo_errors(pairs: list[tuple[float, float]]) -> list[float]:
    """Each shift's error (predicted minus measured) from the line fitted without it."""
    from ..core.nmr import _ols

    out = []
    for i, (d, s) in enumerate(pairs):
        m, b = _ols([p for j, p in enumerate(pairs) if j != i])
        out.append((s - b) / m - d)
    return out


def _stats(errors: list[float]) -> dict:
    if not errors:
        return {"rmsd_ppm": None, "mae_ppm": None, "n": 0}
    return {"rmsd_ppm": math.sqrt(sum(e * e for e in errors) / len(errors)),
            "mae_ppm": sum(abs(e) for e in errors) / len(errors), "n": len(errors)}


def run_nmr_c(run: Callable[[JobSpec], JobOutcome], compounds: list[Delta50Compound],
              levels: tuple[NmrCLevel, ...]) -> dict:
    """Per level and nucleus: the regression fitted on the benchmark compounds (slope,
    intercept, RMSD, leave-one-out RMSD), the probe compounds' RMSD and MAE with that fit, and
    for comparison the shifts against the computed TMS on both sets. No pass or fail."""
    molecules = {"tms": (TMS_SMILES, ())} | {c.id: (c.smiles, c.conformer) for c in compounds}
    outcomes = _structures(run, molecules, levels)
    rows, left_out, level_records, relabelled = [], [], [], []
    for level in levels:
        tms = outcomes["tms"].get(level)
        tms_iso = (_isotropic(tms) if tms is not None
                   else _missing(outcomes["tms"][levels[0]], "the TMS optimisation"))
        tms_ref = {}
        if isinstance(tms_iso, list):
            elements = tms.result.final_molecule.elements
            for nucleus in ("H", "C"):
                values = [v for e, v in zip(elements, tms_iso, strict=True) if e == nucleus]
                tms_ref[nucleus] = sum(values) / len(values)
            level_records.append({"level": level.label(),
                                  "nmr_level": level_of_result(tms.result).model_dump(),
                                  "engine": engine_key(tms.result.provenance)})
        else:
            left_out.append({"compound": "tms", "level": level.label(), "reason": tms_iso})
        points = {"H": [], "C": []}  # (set, compound, measured, shielding)
        for c in compounds:
            outcome = outcomes[c.id].get(level)
            iso = (_isotropic(outcome) if outcome is not None
                   else _missing(outcomes[c.id][levels[0]], "the optimisation"))
            if isinstance(iso, str):
                left_out.append({"compound": c.id, "level": level.label(), "reason": iso})
                continue
            coordinates = outcome.result.final_molecule.coordinates_angstrom
            if c.cis and level == levels[0]:
                swaps = swapped_pairs(c, coordinates)
                relabelled.append({"compound": c.id, "rules": len(c.cis),
                                   "swapped": [list(s) for s in swaps]})
            for shift, sigma in zip(c.shifts, shift_shieldings(c, iso, coordinates),
                                    strict=True):
                points[shift.nucleus].append((c.set, c.id, shift.value_ppm, sigma))
        for nucleus in ("H", "C"):
            row: dict = {"level": level.label(), "nucleus": nucleus}
            bench = [(d, s) for st, _, d, s in points[nucleus] if st == "benchmark"]
            probe = [(d, s) for st, _, d, s in points[nucleus] if st == "probe"]
            if len(bench) < 3:
                row["problem"] = f"{len(bench)} benchmark shifts computed; a fit needs 3"
                rows.append(row)
                continue
            fit = fit_shielding_regression(bench)
            row.update(slope=fit.slope, intercept=fit.intercept, rmsd_ppm=fit.rmsd_ppm,
                       loo_rmsd_ppm=fit.loo_rmsd_ppm, n=fit.n)
            fitted = [(s - fit.intercept) / fit.slope - d for d, s in bench]
            loo = _loo_errors(bench)
            row.update(mae_ppm=_stats(fitted)["mae_ppm"], max_abs_ppm=max(map(abs, fitted)),
                       loo_mae_ppm=_stats(loo)["mae_ppm"], loo_max_abs_ppm=max(map(abs, loo)))
            named = [(cid, d, e) for (st, cid, d, _), e in
                     zip([p for p in points[nucleus] if p[0] == "benchmark"], loo, strict=True)]
            row["largest_loo_errors"] = [
                {"compound": cid, "measured_ppm": d, "error_ppm": e}
                for cid, d, e in sorted(named, key=lambda x: -abs(x[2]))[:5]]
            probe_stats = _stats([(s - fit.intercept) / fit.slope - d for d, s in probe])
            row.update(probe_rmsd_ppm=probe_stats["rmsd_ppm"], probe_mae_ppm=probe_stats["mae_ppm"],
                       probe_n=probe_stats["n"])
            if nucleus in tms_ref:
                ref = tms_ref[nucleus]
                for name, pairs in (("benchmark", bench), ("probe", probe)):
                    stats = _stats([(ref - s) - d for d, s in pairs])
                    row[f"tms_{name}_rmsd_ppm"] = stats["rmsd_ppm"]
                    row[f"tms_{name}_mae_ppm"] = stats["mae_ppm"]
                row["tms_benchmark_max_abs_ppm"] = max(abs((ref - s) - d) for d, s in bench)
            row["points"] = [{"set": st, "compound": cid, "measured_ppm": d, "shielding_ppm": s}
                             for st, cid, d, s in points[nucleus]]
            rows.append(row)
    return {"geometry_method": GEOMETRY_METHOD, "levels": [lv.label() for lv in levels],
            "level_source": LEVEL_SOURCE, "nmr_levels": level_records, "rows": rows,
            "left_out": left_out, "relabelled": relabelled, "compounds": len(compounds),
            "probe_compounds": sum(c.set == "probe" for c in compounds)}


def render_nmr_c(section: dict | None) -> list[str]:
    lines = ["## NMR, tier C: DELTA50 measured shifts", ""]
    if section is None:
        return lines + ["Tier C did not run.", ""]
    if section.get("failed"):
        return lines + [f"Tier C failed: {section['error']}", ""]
    lines += [f"Structures: {section['geometry_method']} optimisations from the lowest "
              "force-field conformer of the workbench's conformer search. "
              f"Levels ({section['level_source']}): "
              f"{', '.join(section['levels'])}. {section['compounds']} compounds, of which "
              f"{section['probe_compounds']} are in the probe set.", "",
              f"{SOLVENT_NOTE} {EXPECTED_SCALE} The paper's own computed values are not used. "
              "There is no pass or fail.", "",
              "| Level | Nucleus | n | Slope | Intercept (ppm) | RMSD (ppm) | Leave-one-out RMSD | "
              "Probe RMSD | TMS RMSD (benchmark) |", "|---|---|---|---|---|---|---|---|---|"]
    f = lambda v, spec=".3f": "n/a" if v is None else format(v, spec)  # noqa: E731
    for r in section["rows"]:
        if "problem" in r:
            lines.append(f"| {r['level']} | {r['nucleus']} | | | | {r['problem']} | | | |")
            continue
        lines.append(f"| {r['level']} | {r['nucleus']} | {r['n']} | {f(r['slope'], '.4f')} | "
                     f"{f(r['intercept'])} | {f(r['rmsd_ppm'])} | {f(r['loo_rmsd_ppm'])} | "
                     f"{f(r.get('probe_rmsd_ppm'))} | {f(r.get('tms_benchmark_rmsd_ppm'))} |")
    lines += ["", "Errors in ppm (predicted minus measured), over the benchmark shifts: with the "
              "fitted line (in sample), with the line fitted without each shift (leave one "
              "out), and against the computed TMS.", "",
              "| Level | Nucleus | n | MAE fit | Largest fit | MAE leave-one-out | Largest "
              "leave-one-out | MAE TMS | Largest TMS |", "|---|---|---|---|---|---|---|---|---|"]
    for r in section["rows"]:
        if "problem" in r or "mae_ppm" not in r:
            continue
        lines.append(f"| {r['level']} | {r['nucleus']} | {r['n']} | {f(r['mae_ppm'])} | "
                     f"{f(r['max_abs_ppm'])} | {f(r['loo_mae_ppm'])} | {f(r['loo_max_abs_ppm'])} | "
                     f"{f(r.get('tms_benchmark_mae_ppm'))} | "
                     f"{f(r.get('tms_benchmark_max_abs_ppm'))} |")
    lines += ["", "The five largest leave-one-out errors of each row:", ""]
    for r in section["rows"]:
        if r.get("largest_loo_errors"):
            worst = "; ".join(
                f"{x['compound']} {x['measured_ppm']:.2f} ppm ({x['error_ppm']:+.2f})"
                for x in r["largest_loo_errors"])
            lines.append(f"- {r['level']} {r['nucleus']}: {worst}")
    lines.append("")
    for x in section.get("relabelled", []):
        what = (", ".join(f"atoms {a} and {b} swapped" for a, b in x["swapped"])
                or "no swap needed")
        lines.append(f"- {x['compound']}: the measured shifts of atoms the SMILES cannot tell "
                     f"apart follow the computed geometry ({what}).")
    if section.get("relabelled"):
        lines.append("")
    if not section["probe_compounds"]:
        lines += ["The probe set is not transcribed, so the leave-one-out RMSD is the only "
                  "out-of-fit error here. Each left-out shift's molecule still contributes its "
                  "other shifts to the fit, so it is not an error on independent molecules.", ""]
    if section["left_out"]:
        lines += ["Left out:", ""]
        lines += [f"- {x['compound']} at {x['level']}: {x['reason']}" for x in section["left_out"]]
        lines.append("")
    return lines


REGRESSION_PROFILES = ("workstation", "full")


def regression_blockers(results: dict) -> list[str]:
    """Why a results file may not give the app its regressions (empty when it may)."""
    from .report import report_problems

    reasons = []
    if results.get("profile") not in REGRESSION_PROFILES:
        reasons.append(f"the profile is {results.get('profile')}, and only a workstation or full "
                       "run fits the app's regressions")
    section = (results.get("tiers", {}).get("nmr") or {}).get("c")
    if not section or section.get("failed"):
        reasons.append("the results have no NMR tier C section")
    errors, _ = report_problems(results)
    if errors:
        reasons.append(f"{len(errors)} section(s) failed with an error")
    return reasons


def regression_document(results: dict, report_path: str) -> dict:
    """The qcw.nmr-regressions.v1 document core/nmr_regressions.py reads."""
    from ..core.nmr_regressions import SCHEMA

    section = results["tiers"]["nmr"]["c"]
    levels = {r["level"]: r["nmr_level"] for r in section["nmr_levels"]}
    regressions = [{"level": levels[r["level"]], "nucleus": r["nucleus"], "slope": r["slope"],
                    "intercept": r["intercept"], "rmsd_ppm": r["rmsd_ppm"],
                    "loo_rmsd_ppm": r["loo_rmsd_ppm"], "probe_rmsd_ppm": r.get("probe_rmsd_ppm"),
                    "n": r["n"]}
                   for r in section["rows"] if "problem" not in r and r["level"] in levels]
    # The engine the tier C jobs ran on: results gathered from several engines (tier A0's GPU
    # jobs ran in the image) name them all in image_digest.
    engines = {r["engine"] for r in section["nmr_levels"] if r.get("engine")}
    digest = engines.pop() if len(engines) == 1 else results["image_digest"]
    return {"schema": SCHEMA, "report": report_path, "image_digest": digest,
            "workbench_version": results.get("environment", {}).get("workbench_version"),
            "profile": results["profile"], "provisional": True, "regressions": regressions}
