"""Hydrogens and protonation states for proteins in the 3D editor, with PDB2PQR (BSD-3-Clause)
and PROPKA 3 (LGPL-2.1), both imported unmodified (docs/decisions.md, "Dependency licences").

`protonate` writes the protein residues as PDB without their hydrogens, asks PDB2PQR to choose
each titratable residue's state from PROPKA's pKa at the pH and to add every hydrogen with the
Amber names (HID, HIE, HIP, ASH, GLH, LYN, CYX, CYM), and reads the result back. Ligands,
waters and ions are kept as they were. A residue state the researcher sets by hand is written
under its Amber name and PDB2PQR is run without PROPKA, so it keeps every name it is given.
PDB2PQR rebuilds a few missing side-chain atoms; the residues it could not repair are reported.

The default pH is 7.0, provisional until the chemist collaborator's review (docs/decisions.md,
"Quantum regions in the 3D editor"). The run takes about a tenth of a second for a pentapeptide
on the development workstation; PROPKA grows with the protein, and a protonation is refused above
MAX_PROTEIN_ATOMS heavy atoms.
"""

import logging
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from ..core.annotations import Annotations, Residue
from ..editor.errors import EditError
from ..editor.structure import Bond, Structure
from ..structio.common import build, residue_charge
from ..structio.pdb import read_pdb, write_pdb
from ..structio.templates import AMINO_ACIDS

DEFAULT_PH = 7.0  # provisional; see the module's description
MAX_PROTEIN_ATOMS = 15_000
# The Amber name of each titratable state, by the residue a PDB file names, and back.
STATES: dict[str, tuple[str, ...]] = {
    "HIS": ("HID", "HIE", "HIP"), "ASP": ("ASP", "ASH"), "GLU": ("GLU", "GLH"),
    "LYS": ("LYS", "LYN"), "CYS": ("CYS", "CYX", "CYM"), "TYR": ("TYR",), "ARG": ("ARG",),
}
_BASE = {state: base for base, states in STATES.items() for state in states}


@dataclass(frozen=True)
class TitratableState:
    chain: str
    number: int
    insertion: str
    state: str
    pka: float | None


@dataclass(frozen=True)
class Protonation:
    structure: Structure
    states: tuple[TitratableState, ...]
    notes: tuple[str, ...]


@contextmanager
def _quiet():
    """PDB2PQR and PROPKA log every step; the editor reports what matters itself."""
    from pdb2pqr.config import VERSION

    # PDB2PQR's main module logs under "PDB2PQR" with its version appended.
    names = ("pdb2pqr", "propka", "PDB2PQR", f"PDB2PQR{VERSION}")
    loggers = [logging.getLogger(name) for name in names]
    levels = [log.level for log in loggers]
    for log in loggers:
        log.setLevel(logging.CRITICAL)
    try:
        yield
    finally:
        for log, level in zip(loggers, levels, strict=True):
            log.setLevel(level)


def _key(r: Residue) -> tuple[str, int, str]:
    return (r.chain, r.number, r.insertion)


def _split(s: Structure):
    a = s.annotations
    if not a.has_residues or a.atom_names is None:
        raise EditError("protonate needs a protein with residues and atom names, such as one "
                        "read from a PDB or mmCIF file")
    protein = [i for i in range(len(s.elements))
               if a.residues[a.residue_index[i]].name.upper() in AMINO_ACIDS]
    if not protein:
        raise EditError("the structure has no amino-acid residues to protonate")
    return protein, [i for i in range(len(s.elements)) if i not in set(protein)]


def _protein_pdb(s: Structure, atoms: list[int], overrides: dict) -> str:
    a = s.annotations
    keep = [i for i in atoms if s.elements[i] != "H"]
    if len(keep) > MAX_PROTEIN_ATOMS:
        raise EditError(f"protonate works on proteins of at most {MAX_PROTEIN_ATOMS} heavy atoms; "
                        f"this one has {len(keep)}")
    residues = []
    remap: dict[int, int] = {}
    index = []
    for i in keep:
        r = a.residue_index[i]
        if r not in remap:
            res = a.residues[r]
            name = overrides.get(_key(res))
            if name is None:
                name = res.name if overrides else _BASE.get(res.name, res.name)
            residues.append(Residue(chain=res.chain, name=name, number=res.number,
                                    insertion=res.insertion, hetero=False))
            remap[r] = len(residues) - 1
        index.append(remap[r])
    sub = Structure(elements=tuple(s.elements[i] for i in keep),
                    coordinates=tuple(s.coordinates[i] for i in keep),
                    annotations=Annotations(atom_names=tuple(a.atom_names[i] for i in keep),
                                            residue_index=tuple(index),
                                            residues=tuple(residues)))
    return write_pdb(sub)


def _run(pdb_text: str, ph: float | None):
    from pdb2pqr.main import run_pdb2pqr

    with tempfile.TemporaryDirectory(prefix="qcw-pdb2pqr-") as folder:
        d = Path(folder)
        (d / "in.pdb").write_text(pdb_text, encoding="utf-8")
        args = ["--ff=AMBER", "--ffout=AMBER", "--keep-chain", "--log-level=CRITICAL",
                "--pdb-output", d / "out.pdb", d / "in.pdb", d / "out.pqr"]
        if ph is not None:
            args[:0] = ["--titration-state-method=propka", f"--with-ph={ph}"]
        try:
            with _quiet():
                missed, pkas, _ = run_pdb2pqr(args)
        except (RuntimeError, ValueError, KeyError, IndexError) as exc:
            raise EditError(f"PDB2PQR could not protonate the protein: {exc}") from None
        return read_pdb((d / "out.pdb").read_text(encoding="utf-8")).structures[0], \
            missed or [], pkas or []


def protonate(s: Structure, ph: float | None = DEFAULT_PH,
              overrides: dict[tuple[str, int, str], str] | None = None) -> Protonation:
    """The structure with every protein hydrogen and a state for each titratable residue.
    With overrides ({(chain, number, insertion): Amber name}) the protein keeps its current
    residue names, the overrides replace theirs, and PROPKA is not run (ph is ignored)."""
    if ph is not None and not 0 <= ph <= 14:
        raise EditError("the pH is 0 to 14")
    protein, others = _split(s)
    overrides = overrides or {}
    out, missed, pkas = _run(_protein_pdb(s, protein, overrides),
                             None if overrides else ph)
    oa, a = out.annotations, s.annotations
    # The protein's chains and numbers come back as written; the others follow unchanged.
    residues = list(oa.residues)
    index = list(oa.residue_index)
    names = list(oa.atom_names)
    elements, coordinates = list(out.elements), list(out.coordinates)
    old_b = {(_key(a.residues[a.residue_index[i]]), a.atom_names[i]): (a.b_factors or ())[i]
             for i in protein if a.b_factors is not None}
    b_factors = [old_b.get((_key(residues[index[k]]), names[k]), 0.0)
                 for k in range(len(elements))]
    remap: dict[int, int] = {}
    for i in others:
        r = a.residue_index[i]
        if r not in remap:
            residues.append(a.residues[r])
            remap[r] = len(residues) - 1
        index.append(remap[r])
        names.append(a.atom_names[i])
        elements.append(s.elements[i])
        coordinates.append(s.coordinates[i])
        b_factors.append((a.b_factors or (0.0,) * len(s.elements))[i])
    # Groups keep their heavy atoms, found again by residue and atom name.
    where = {(_key(residues[index[k]]), names[k]): k for k in range(len(elements))}
    groups = {}
    for name, atoms in a.groups:
        kept = [where[(_key(a.residues[a.residue_index[i]]), a.atom_names[i])] for i in atoms
                if (_key(a.residues[a.residue_index[i]]), a.atom_names[i]) in where]
        if kept:
            groups[name] = kept
    structure = build(elements, coordinates, name=s.name, atom_names=names,
                      residue_index=index, residues=residues,
                      b_factors=b_factors if a.b_factors is not None else None, groups=groups,
                      charge=residue_charge(names, index, residues))
    # Ligands, waters and ions keep their own bonds and bond orders; the distance perception
    # gives the protein's bonds and any bond between the protein and the rest.
    protein_count = len(out.elements)
    position = {old: protein_count + k for k, old in enumerate(others)}
    kept_bonds = tuple(b for b in structure.bonds if b.a < protein_count or b.b < protein_count)
    kept_bonds += tuple(Bond(position[b.a], position[b.b], b.order, b.image) for b in s.bonds
                        if b.a in position and b.b in position)
    structure = s.derive(elements=structure.elements, coordinates=structure.coordinates,
                         bonds=kept_bonds, charge=structure.charge,
                         annotations=structure.annotations)
    pka = {(p["chain_id"], int(p["res_num"]), p["ins_code"].strip()): float(p["pKa"])
           for p in pkas if p.get("group_type") not in ("N+", "C-")}
    states = tuple(TitratableState(r.chain, r.number, r.insertion, r.name,
                                   pka.get(_key(r)))
                   for r in residues if r.name in _BASE)
    notes = []
    if missed:
        notes.append("PDB2PQR could not repair " + ", ".join(str(m) for m in missed)
                     + "; their missing atoms stay missing")
    return Protonation(structure, states, tuple(notes))


def describe(result: Protonation, ph: float | None) -> str:
    before = f"at pH {ph:g}" if ph is not None else "as set"
    lines = [f"protonated {before}: {len(result.structure.elements)} atoms, charge "
             f"{result.structure.charge}"]
    for t in result.states:
        pka = f", pKa {t.pka:.2f}" if t.pka is not None else ""
        lines.append(f"{t.state} {t.chain}{t.number}{t.insertion}{pka}")
    return "\n".join(lines + list(result.notes))
