"""The quantum region of a structure: its boundary bonds with their hydrogen caps, its charge and
electron count, the active-site cluster model cut from it, and, for a QM/MM protein system, the
QmmmSetup a QM/MM job reads (core/qmmm.py).

On a protein system the region is checked with the QM/MM job's own rules (core/qmmm.py,
check_setup): a cut must be a single bond from an sp3 carbon on the quantum side, no bond to a
metal may be cut, and a ligand lies wholly in the quantum region. On any other structure the
editor applies the same cut rules that need no force field: it refuses a cut through a bond
that is not single, a bond to a metal or a bond with an atom other than carbon at either end,
and warns about a cut inside a residue other than CA-CB, CA-C or CA-N.

Caps for the cluster model sit on the bond line at 1.09 Å from the quantum atom (provisional,
the usual C-H length; docs/decisions.md, "Quantum regions in the 3D editor").
"""

from dataclasses import dataclass

from ..core.annotations import Annotations
from ..core.elements import ATOMIC_NUMBER
from ..core.protein import ProteinSystem, template_formal_charge
from ..core.qmmm import QmmmSetup, check_setup
from ..core.validation_status import METALS
from ..editor.errors import EditError
from ..editor.geometry import add, scale, sub, unit
from ..editor.structure import Bond, Structure, Vec3

CAP_DISTANCE_ANGSTROM = 1.09  # provisional; see the module's description
METAL_NOTE = "Metals are unvalidated. Please check your work."
QM_GROUP = "qm"
# A cut inside a residue at one of these bonds keeps the residue's chemistry clear.
_CLEAN_CUTS = ({"CA", "CB"}, {"CA", "C"}, {"CA", "N"})


@dataclass(frozen=True)
class Boundary:
    quantum: int
    classical: int
    order: float
    cap: Vec3


@dataclass(frozen=True)
class QmRegion:
    atoms: tuple[int, ...]
    boundaries: tuple[Boundary, ...]
    charge: int
    electrons: int
    problems: tuple[str, ...]
    warnings: tuple[str, ...]
    has_metal: bool


def _label(s: Structure, i: int) -> str:
    a = s.annotations
    if a.atom_names is not None and a.has_residues:
        r = a.residues[a.residue_index[i]]
        return f"{a.atom_names[i]} of {r.label()} (atom {i + 1})"
    return f"atom {i + 1} ({s.elements[i]})"


def matches_system(s: Structure, system: ProteinSystem) -> bool:
    """True when the structure still holds the system's atoms, in order, at the system's
    positions, so a setup made here names the same system."""
    if len(s.elements) != len(system.atoms):
        return False
    names = s.annotations.atom_names or ()
    return all(e == a.element and tuple(round(c, 9) for c in xyz) ==
               tuple(round(c, 9) for c in a.xyz) and (not names or names[i] == a.name)
               for i, (e, xyz, a) in enumerate(zip(s.elements, s.coordinates, system.atoms,
                                                    strict=True)))


def _formal_charges(s: Structure, system: ProteinSystem | None) -> list[int]:
    if system is not None:
        return system.formal_charges()
    a = s.annotations
    if a.has_residues and a.atom_names is not None:
        members: dict[int, list[int]] = {}
        for i, r in enumerate(a.residue_index):
            members.setdefault(r, []).append(i)
        charges = [0] * len(s.elements)
        for r, atoms in members.items():
            if a.residues[r].formal_charge is not None:
                # The residue's own charge sits on its first atom; qm_region refuses a region
                # that splits such a residue.
                charges[atoms[0]] = a.residues[r].formal_charge
                continue
            names = frozenset(a.atom_names[i] for i in atoms)
            for i in atoms:
                charges[i] = template_formal_charge(a.residues[r].name, a.atom_names[i], names)
        return charges
    from .rdmol import formal_charges

    return formal_charges(s)


def qm_region(s: Structure, atoms, system: ProteinSystem | None = None,
              multiplicity: int | None = None) -> QmRegion:
    """The quantum region of these atoms, with every problem a job would refuse and the
    warnings the editor shows."""
    chosen = tuple(sorted(set(atoms)))
    if not chosen:
        raise EditError("the quantum region needs atoms")
    quantum = set(chosen)
    boundaries, problems, warnings = [], [], []
    a = s.annotations
    for b in s.bonds:
        if (b.a in quantum) == (b.b in quantum):
            continue
        q, m = (b.a, b.b) if b.a in quantum else (b.b, b.a)
        direction = unit(sub(s.coordinates[m], s.coordinates[q]))
        boundaries.append(Boundary(q, m, b.order,
                                   add(s.coordinates[q], scale(direction, CAP_DISTANCE_ANGSTROM))))
        if system is not None:
            continue
        cut = f"the bond between {_label(s, q)} and {_label(s, m)}"
        if s.elements[q] in METALS or s.elements[m] in METALS:
            problems.append(f"The selection cuts {cut}, a bond to a metal; a metal's whole first "
                            "coordination shell must be in the quantum region.")
        elif b.order != 1:
            problems.append(f"The selection cuts {cut}, of order {b.order:g}; only single bonds "
                            "can be cut.")
        elif s.elements[q] != "C" or s.elements[m] != "C":
            problems.append(f"The selection cuts {cut}, a polar bond; move the boundary to a C-C "
                            "bond such as CA-CB.")
        elif (a.has_residues and a.atom_names is not None
              and a.residue_index[q] == a.residue_index[m]
              and {a.atom_names[q], a.atom_names[m]} not in _CLEAN_CUTS):
            warnings.append(f"The selection cuts {cut} inside a residue; CA-CB, CA-C and CA-N "
                            "keep the residue's chemistry clearer.")
    if system is None and a.has_residues:
        members: dict[int, set[int]] = {}
        for i, r in enumerate(a.residue_index):
            members.setdefault(r, set()).add(i)
        for r, atoms_of in members.items():
            residue = a.residues[r]
            inside = atoms_of & quantum
            if residue.formal_charge is not None and inside and inside != atoms_of:
                problems.append(f"The selection splits {residue.label()}, whose charge of "
                                f"{residue.formal_charge} belongs to the whole residue; put all "
                                "of it in the quantum region or none.")
    if system is None and len(chosen) == len(s.elements):
        charge = s.charge
    else:
        charges = _formal_charges(s, system)
        charge = sum(charges[i] for i in chosen)
    electrons = sum(ATOMIC_NUMBER[s.elements[i]] for i in chosen) + len(boundaries) - charge
    mult = s.multiplicity if multiplicity is None else multiplicity
    if system is not None:
        if not matches_system(s, system):
            problems.append("The structure no longer matches the QM/MM system it was opened from "
                            "(atoms were added, removed or moved); open the system again to "
                            "select its quantum region.")
        else:
            setup = QmmmSetup(system_hash=system.content_hash(), quantum_atoms=chosen,
                              charge=charge, multiplicity=mult)
            problems.extend(check_setup(system, setup))
    elif (electrons - (mult - 1)) % 2 or electrons < mult - 1:
        # A warning: a file without hydrogens gives an odd count until protonate adds them.
        warnings.append(f"The quantum region has {electrons} electrons with its caps, which "
                        f"cannot have multiplicity {mult}; add hydrogens or change the "
                        "multiplicity.")
    has_metal = any(s.elements[i] in METALS for i in chosen)
    return QmRegion(chosen, tuple(boundaries), charge, electrons, tuple(problems),
                    tuple(warnings), has_metal)


def describe(region: QmRegion) -> str:
    caps = len(region.boundaries)
    lines = [f"quantum region: {len(region.atoms)} atoms and {caps} "
             f"cap{'' if caps == 1 else 's'}, charge {region.charge}, "
             f"{region.electrons} electrons"]
    lines += [f"boundary: atom {b.quantum + 1} to atom {b.classical + 1}"
              for b in region.boundaries]
    lines += list(region.problems) + list(region.warnings)
    if region.has_metal:
        lines.append(METAL_NOTE)
    return "\n".join(lines)


def cluster_model(s: Structure, region: QmRegion) -> Structure:
    """The quantum region with a hydrogen cap on each boundary bond, as a new structure: an
    active-site model today's jobs can compute. The caps and the quantum atoms they bond to form
    the `fixed` group, so an optimisation keeps the model's edges where the protein held them.
    Atom names and residues follow the atoms; each cap joins the residue of its quantum atom.
    The model records the structure it was cut from as its parent."""
    keep = list(region.atoms)
    position = {old: new for new, old in enumerate(keep)}
    dropped = [i for i in range(len(s.elements)) if i not in position]
    annotations = Annotations(s.annotations.atom_names, s.annotations.residue_index,
                              s.annotations.residues, s.annotations.b_factors)
    annotations = annotations.removed(dropped, len(s.elements))
    bonds = [Bond(position[b.a], position[b.b], b.order) for b in s.bonds
             if b.a in position and b.b in position]
    elements = [s.elements[i] for i in keep]
    coordinates = [s.coordinates[i] for i in keep]
    partners = []
    for b in region.boundaries:
        cap = len(elements)
        elements.append("H")
        coordinates.append(b.cap)
        bonds.append(Bond(position[b.quantum], cap, 1.0))
        partners.append(position[b.quantum])
    annotations = annotations.appended(["H"] * len(partners), partners)
    fixed = sorted({position[b.quantum] for b in region.boundaries}
                   | set(range(len(keep), len(elements))))
    if fixed:
        annotations = annotations.with_group("fixed", fixed)
    return Structure(elements=tuple(elements), coordinates=tuple(coordinates),
                     bonds=tuple(bonds), name=f"{s.name or 'structure'} active site",
                     charge=region.charge, multiplicity=s.multiplicity,
                     annotations=annotations, parent_hash=s.content_hash)


def qmmm_setup(s: Structure, system: ProteinSystem) -> QmmmSetup:
    """The QM/MM setup of the structure's qm group, naming the system it came from, with the
    `active` group as the atoms an optimisation moves when the researcher made one. Raises
    EditError with every problem a QM/MM job would refuse."""
    atoms = s.annotations.group(QM_GROUP)
    if not atoms:
        raise EditError("the structure has no quantum region; select one with qmregion")
    region = qm_region(s, atoms, system)
    if region.problems:
        raise EditError("\n".join(region.problems))
    active = s.annotations.group("active")
    return QmmmSetup(system_hash=system.content_hash(), quantum_atoms=region.atoms,
                     charge=region.charge, multiplicity=s.multiplicity,
                     movable_atoms=None if active is None else tuple(active))
