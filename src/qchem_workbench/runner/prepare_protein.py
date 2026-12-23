"""Prepare a protein for QM/MM (QM/MM design, "The preparation job").

1. PDBFixer adds missing heavy atoms of present residues. Missing residues are not built: a
   chain break becomes a pair of termini, and the result lists each break. Heterogens other than
   water and the ions of the Amber water files are removed and listed.
2. PROPKA 3.5.1 predicts residue pKa values; each titratable residue takes its state at the pH,
   unless the researcher chose one.
3. OpenMM's Modeller adds hydrogens for those states, choosing His tautomers by its rule.
4. Modeller fills a box of TIP3P water, and waters more than 8 Å from the protein are removed.
5. OpenMM minimises the energy with every heavy atom of the protein and the crystal waters
   restrained (41.84 kJ/mol/Å²).

The result is a ProteinSystem whose residue names are the force field's template names (HIE,
ASH, CYX and so on), with bond orders for the carbonyl groups and aromatic rings.
"""

import io
import tempfile
from pathlib import Path

import numpy as np

from ..core.molecule import MAX_RECORD_ATOMS
from ..core.prepare import (
    RESTRAINT_KJ_PER_MOL_A2,
    WATER_LAYER_ANGSTROM,
    PrepareRequest,
    state_at_ph,
)
from ..core.prepare_result import ChainBreak, PkaEntry
from ..core.protein import (
    ION_CHARGES,
    WATER_RESIDUES,
    ForceFieldChoice,
    ProteinAtom,
    ProteinSystem,
    Protonation,
    SystemOrigin,
)
from .errors import CalculationFailed
from .qmmm.mm import FORCE_FIELD_FILES

AMINO_ACIDS = frozenset({
    "ALA", "ARG", "ASN", "ASP", "ASH", "CYS", "CYX", "CYM", "GLN", "GLU", "GLH", "GLY", "HIS",
    "HID", "HIE", "HIP", "ILE", "LEU", "LYS", "LYN", "MET", "PHE", "PRO", "SER", "THR", "TRP",
    "TYR", "VAL", "ACE", "NME"})
# Double bonds of the residue templates, by atom names; the backbone carbonyl is in every residue.
_DOUBLE = {"ASP": {("CG", "OD1")}, "ASH": {("CG", "OD1")}, "GLU": {("CD", "OE1")},
           "GLH": {("CD", "OE1")}, "ASN": {("CG", "OD1")}, "GLN": {("CD", "OE1")},
           "ARG": {("CZ", "NH1")}}
_RINGS = {"PHE": {"CG", "CD1", "CD2", "CE1", "CE2", "CZ"},
          "TYR": {"CG", "CD1", "CD2", "CE1", "CE2", "CZ"},
          "TRP": {"CD2", "CE2", "CE3", "CZ2", "CZ3", "CH2"},
          "HIS": {"CG", "ND1", "CD2", "CE1", "NE2"}, "HID": {"CG", "ND1", "CD2", "CE1", "NE2"},
          "HIE": {"CG", "ND1", "CD2", "CE1", "NE2"}, "HIP": {"CG", "ND1", "CD2", "CE1", "NE2"}}


def _template_name(residue, disulfide: set) -> str:
    """The template name of a residue from the hydrogens it carries."""
    name = residue.name
    atoms = {a.name for a in residue.atoms()}
    if name == "HIS":
        return {(True, True): "HIP", (True, False): "HID"}.get(
            ("HD1" in atoms, "HE2" in atoms), "HIE")
    if name == "ASP" and "HD2" in atoms:
        return "ASH"
    if name == "GLU" and "HE2" in atoms:
        return "GLH"
    if name == "LYS" and "HZ3" not in atoms:
        return "LYN"
    if name == "CYS":
        if residue in disulfide:
            return "CYX"
        if "HG" not in atoms:
            return "CYM"
    return name


def _bond_order(res_name: str, a: str, b: str) -> float:
    if {a, b} in ({"C", "O"},):
        return 2.0
    if (a, b) in _DOUBLE.get(res_name, set()) or (b, a) in _DOUBLE.get(res_name, set()):
        return 2.0
    ring = _RINGS.get(res_name, set())
    if a in ring and b in ring:
        return 1.5
    return 1.0


def split_at_breaks(pdb_text: str, cutoff: float = 2.0) -> tuple[str, list[ChainBreak]]:
    """The PDB text with a TER record wherever the backbone C of one residue lies more than
    `cutoff` Å from the N of the next residue of its chain, so each side becomes its own chain
    with termini, and the breaks found."""
    lines = pdb_text.splitlines()
    records = [(i, line) for i, line in enumerate(lines) if line.startswith(("ATOM", "HETATM"))]

    def key(line):
        return (line[21], int(line[22:26]), line[26])

    def xyz(line):
        return np.array([float(line[30:38]), float(line[38:46]), float(line[46:54])])

    residues: dict = {}
    order = []
    for i, line in records:
        k = key(line)
        if k not in residues:
            residues[k] = {"last": i, "atoms": {}}
            order.append(k)
        residues[k]["last"] = i
        residues[k]["atoms"][line[12:16].strip()] = xyz(line)
    breaks, insert_after = [], []
    for a, b in zip(order, order[1:], strict=False):
        if a[0] != b[0]:
            continue
        c, n = residues[a]["atoms"].get("C"), residues[b]["atoms"].get("N")
        if c is not None and n is not None and np.linalg.norm(c - n) > cutoff:
            breaks.append(ChainBreak(chain=a[0], after_residue=a[1], before_residue=b[1]))
            insert_after.append(residues[a]["last"])
    for i in sorted(insert_after, reverse=True):
        lines.insert(i + 1, "TER")
    return "\n".join(lines) + "\n", breaks


def _propka(pdb_text: str) -> dict[tuple[str, int], tuple[str, float]]:
    """PROPKA's pKa of each titratable residue, keyed by (chain, residue number)."""
    import propka.run

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "protein.pdb"
        path.write_text(pdb_text, encoding="utf-8")
        molecule = propka.run.single(str(path), optargs=["--quiet"], write_pka=False)
    found = {}
    for group in molecule.conformations["AVR"].groups:
        residue = group.residue_type
        if residue in ("ASP", "GLU", "LYS", "HIS", "CYS"):
            found[(group.atom.chain_id, int(group.atom.res_num))] = (residue,
                                                                     float(group.pka_value))
    return found


def prepare(structure: Path, request: PrepareRequest, job_id: str
            ) -> tuple[ProteinSystem, list[PkaEntry], list[ChainBreak], list[str], list[str]]:
    """Prepare the structure. Returns the system, the pKa table, the chain breaks, the removed
    heterogens and the warnings."""
    import openmm
    from openmm import app, unit
    from pdbfixer import PDBFixer

    warnings: list[str] = []
    breaks: list[ChainBreak] = []
    if structure.suffix.lower() == ".pdb":
        text_in, breaks = split_at_breaks(structure.read_text(encoding="utf-8", errors="replace"))
        fixer = PDBFixer(pdbfile=io.StringIO(text_in))
    else:
        fixer = PDBFixer(filename=str(structure))
    fixer.findMissingResidues()
    fixer.missingResidues = {}
    removed = sorted({f"{r.name} {r.chain.id}{r.id}" for r in fixer.topology.residues()
                      if r.name not in AMINO_ACIDS and r.name not in WATER_RESIDUES
                      and r.name not in ION_CHARGES})
    modeller = app.Modeller(fixer.topology, fixer.positions)
    modeller.delete([r for r in modeller.topology.residues()
                     if r.name not in AMINO_ACIDS and r.name not in ION_CHARGES
                     and (r.name not in WATER_RESIDUES or request.remove_waters)])
    fixer.topology, fixer.positions = modeller.topology, modeller.positions
    fixer.findMissingAtoms()
    fixer.addMissingAtoms()
    if removed:
        warnings.append("Removed heterogens that the force field has no template for: "
                        + ", ".join(removed) + ". Import an Amber topology to keep them.")
    for b in breaks:
        warnings.append(f"Chain {b.chain} has missing residues between {b.after_residue} and "
                        f"{b.before_residue}; the two ends became charged termini.")

    text = io.StringIO()
    app.PDBFile.writeFile(fixer.topology, fixer.positions, text, keepIds=True)
    pkas = _propka(text.getvalue())
    chosen = {(s.chain, s.residue_number): s.state for s in request.states}
    variants, table = [], []
    for residue in fixer.topology.residues():
        key = (residue.chain.id, int(residue.id))
        state = None
        if key in chosen:
            state = chosen[key]
        elif key in pkas:
            state = state_at_ph(residue.name, pkas[key][1], request.ph)
        variants.append(state if residue.name in ("ASP", "GLU", "LYS", "HIS", "CYS") else None)
        if key in pkas or key in chosen:
            table.append((key, residue.name, pkas.get(key, (None, None))[1], key in chosen))

    files = FORCE_FIELD_FILES[request.force_field]
    forcefield = app.ForceField(*files)
    modeller = app.Modeller(fixer.topology, fixer.positions)
    modeller.addHydrogens(forcefield, pH=request.ph, variants=variants)
    crystal_waters = {r.index for r in modeller.topology.residues() if r.name in WATER_RESIDUES}
    protein_xyz = np.array([p.value_in_unit(unit.angstrom) for a, p in
                            zip(modeller.topology.atoms(), modeller.positions, strict=True)
                            if a.residue.name not in WATER_RESIDUES and a.element.symbol != "H"])
    modeller.addSolvent(forcefield, model="tip3p", padding=WATER_LAYER_ANGSTROM * unit.angstrom,
                        neutralize=False)
    modeller.topology.setPeriodicBoxVectors(None)
    from scipy.spatial import cKDTree

    tree = cKDTree(protein_xyz)
    far = []
    for residue in modeller.topology.residues():
        if residue.name in WATER_RESIDUES and residue.index not in crystal_waters:
            oxygen = [a for a in residue.atoms() if a.element.symbol == "O"][0]
            xyz = modeller.positions[oxygen.index].value_in_unit(unit.angstrom)
            if tree.query(xyz)[0] > WATER_LAYER_ANGSTROM:
                far.append(residue)
    modeller.delete(far)
    count = modeller.topology.getNumAtoms()
    if count > MAX_RECORD_ATOMS:
        raise CalculationFailed(
            "engine_error", f"The prepared system has {count} atoms after the water layer, and "
            f"a QM/MM system holds at most {MAX_RECORD_ATOMS}.",
            suggestions=["Remove distant chains, or set remove_waters = true."])

    system = forcefield.createSystem(modeller.topology, nonbondedMethod=app.NoCutoff,
                                     constraints=None, rigidWater=False)
    restraint = openmm.CustomExternalForce("k*((x-x0)^2+(y-y0)^2+(z-z0)^2)")
    restraint.addGlobalParameter("k", RESTRAINT_KJ_PER_MOL_A2 * 100)  # kJ/mol/nm^2
    for name in ("x0", "y0", "z0"):
        restraint.addPerParticleParameter(name)
    for atom in modeller.topology.atoms():
        added = atom.residue.name in WATER_RESIDUES and atom.residue.index not in crystal_waters
        if atom.element.symbol != "H" and not added:
            restraint.addParticle(atom.index, modeller.positions[atom.index]
                                  .value_in_unit(unit.nanometer))
    system.addForce(restraint)
    context = openmm.Context(system, openmm.VerletIntegrator(0.001),
                             openmm.Platform.getPlatformByName("CPU"))
    context.setPositions(modeller.positions)
    openmm.LocalEnergyMinimizer.minimize(context, 10.0, 2000)
    positions = context.getState(getPositions=True).getPositions(asNumpy=True).value_in_unit(
        unit.angstrom)

    disulfide = set()
    for a, b in modeller.topology.bonds():
        if a.name == "SG" and b.name == "SG":
            disulfide.update({a.residue, b.residue})
    names = {r: _template_name(r, disulfide) for r in modeller.topology.residues()}
    atoms = [ProteinAtom(element=a.element.symbol, name=a.name, residue=names[a.residue],
                         residue_number=int(a.residue.id) if str(a.residue.id).lstrip("-")
                         .isdigit() else a.residue.index + 1,
                         insertion_code=(a.residue.insertionCode or "").strip()[:1],
                         chain=a.residue.chain.id or "A",
                         xyz=tuple(round(float(c), 4) for c in positions[a.index]))
             for a in modeller.topology.atoms()]
    bonds = []
    for a, b in modeller.topology.bonds():
        order = _bond_order(names[a.residue], a.name, b.name) if a.residue is b.residue else 1.0
        bonds.append((min(a.index, b.index), max(a.index, b.index), order))
    by_key = {(r.chain.id, int(r.id)): names[r] for r in modeller.topology.residues()
              if str(r.id).lstrip("-").isdigit()}
    pka_entries = [PkaEntry(chain=k[0], residue_number=k[1], residue=res, pka=pka,
                            state=by_key.get(k, res), source="researcher" if mine else "propka")
                   for k, res, pka, mine in table]
    protonation = tuple(Protonation(chain=e.chain, residue_number=e.residue_number,
                                    state=e.state, pka=e.pka, source=e.source)
                        for e in pka_entries)
    result = ProteinSystem(atoms=tuple(atoms), bonds=tuple(sorted(set(bonds))),
                           force_field=ForceFieldChoice(name=request.force_field),
                           protonation=protonation, ph=request.ph,
                           origin=SystemOrigin(preparation_job=job_id),
                           warnings=tuple(warnings))
    return result, pka_entries, breaks, removed, warnings


SYSTEM_JSON = "system.json"


def run_prepare_bundle(bundle, image, bundle_dir: Path) -> int:
    """Run a preparation bundle: write output/system.json and a PreparationResult. 0 for a
    completed result, 2 for a failed one, 1 when no result could be written."""
    import sys
    import traceback
    from datetime import UTC, datetime

    from .. import __version__
    from ..core.bundle import LOG_FILE, OUTPUT_DIR, RESULT_FILE
    from ..core.ids import new_id
    from ..core.prepare import PREPARE_DIR
    from ..core.prepare_result import PreparationProvenance, PreparationResult
    from ..core.result import Failure, write_result
    from .run import _engine_versions, _output_to, runs_in_fields

    out = Path(bundle_dir) / OUTPUT_DIR
    if (out / RESULT_FILE).exists():
        print(f"{out / RESULT_FILE} already exists; a result is never overwritten",
              file=sys.stderr)
        return 1
    out.mkdir(exist_ok=True)
    job = bundle.prepare
    started = datetime.now(UTC)
    with _output_to(out / LOG_FILE):
        fields: dict = {}
        failure = None
        try:
            structure = Path(bundle_dir) / PREPARE_DIR / job.structure.name
            system, table, breaks, removed, warnings = prepare(structure, job.request,
                                                               bundle.job_id)
            (out / SYSTEM_JSON).write_text(system.model_dump_json(indent=1) + "\n",
                                           encoding="utf-8")
            fields = dict(protonation=tuple(table), chain_breaks=tuple(breaks),
                          removed_heterogens=tuple(removed), warnings=tuple(warnings),
                          atom_count=len(system.atoms),
                          water_count=sum(1 for a in system.atoms
                                          if a.residue in WATER_RESIDUES and a.element == "O"),
                          system_hash=system.content_hash())
        except CalculationFailed as exc:
            failure = Failure(reason=exc.reason, message=exc.message,
                              suggestions=tuple(exc.suggestions))
        except Exception as exc:
            traceback.print_exc()
            failure = Failure(reason="engine_error", message=f"{type(exc).__name__}: {exc}",
                              suggestions=("See output/engine.log for the traceback.",))
        try:
            versions = _engine_versions()
            provenance = PreparationProvenance(
                workbench_version=__version__, engine_versions=versions,
                **runs_in_fields(image), request=job.request,
                structure_sha256=job.structure.sha256, target=bundle.target,
                route=bundle.route, actor=bundle.actor, started_at=started,
                finished_at=datetime.now(UTC))
            write_result(out / RESULT_FILE, PreparationResult(
                result_id=new_id(), job_id=bundle.job_id,
                status="failed" if failure else "completed", failure=failure,
                provenance=provenance, **fields))
        except Exception:
            traceback.print_exc()
            return 1
    return 2 if failure else 0
