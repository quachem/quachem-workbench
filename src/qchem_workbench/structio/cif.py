"""Crystallographic CIF files (small-molecule and inorganic) through gemmi.

The reader expands each data block's asymmetric unit with the file's symmetry operations, or
with those of its space group when the file lists none, into the atoms of one unit cell, and
sets the lattice from the cell parameters with a along x and b in the xy plane. A site with
partial occupancy is refused with its label, because a disordered crystal has no single
structure to compute (docs/superpowers/specs/2026-12-08-editors-for-rd-design.md, "Reading and
writing files"). Each atom takes its site's label as its atom name.

The writer writes one data block in P 1 with every atom of the cell, so any program reads the
same atoms without applying symmetry.
"""

from ..core.cell import cell_parameters, lattice_from_parameters, to_cartesian, to_fractional
from ..editor.errors import FileError
from ..editor.structure import Structure
from .common import ReadResult, build, plural

# A site whose occupancy is below one by more than this is partial.
OCCUPANCY_TOLERANCE = 1e-3


def is_small_molecule_cif(text: str) -> bool:
    """True when the CIF text gives fractional coordinates (a crystal), False for mmCIF."""
    lowered = text.lower()
    return "_atom_site_fract_x" in lowered or "_atom_site.fract_x" in lowered


def read_cif(text: str, name: str | None = None) -> ReadResult:
    import gemmi

    try:
        document = gemmi.cif.read_string(text)
    except (RuntimeError, ValueError) as exc:
        raise FileError(f"gemmi cannot read the file: {exc}") from None
    structures, notes = [], []
    for block in document:
        if not (block.find_value("_atom_site_fract_x") is not None
                or block.find_loop("_atom_site_fract_x")):
            continue
        try:
            small = gemmi.make_small_structure_from_block(block)
        except (RuntimeError, ValueError) as exc:
            raise FileError(f"data block {block.name}: {exc}") from None
        partial = [f"{s.label} ({s.occ:g})" for s in small.sites
                   if s.occ < 1 - OCCUPANCY_TOLERANCE]
        if partial:
            raise FileError(f"data block {block.name}: the sites {', '.join(partial)} are "
                            "partly occupied, so the crystal is disordered and has no single "
                            "structure to compute; choose an ordered model first")
        if small.spacegroup is None and len(small.symops) == 0:
            notes.append(f"data block {block.name} names no space group or symmetry "
                         "operations, so the editor read it in P 1")
        cell = small.cell
        if not cell.is_crystal():
            raise FileError(f"data block {block.name} has no unit cell")
        lattice = lattice_from_parameters(cell.a, cell.b, cell.c, cell.alpha, cell.beta,
                                          cell.gamma)
        sites = small.get_all_unit_cell_sites()
        if not sites:
            raise FileError(f"data block {block.name} has no atom sites")
        elements, fractional, labels = [], [], []
        for site in sites:
            symbol = site.element.name
            if symbol in ("X", ""):
                raise FileError(f"site {site.label} has no element the editor knows")
            elements.append("H" if symbol == "D" else symbol)
            fractional.append((site.fract.x % 1.0, site.fract.y % 1.0, site.fract.z % 1.0))
            labels.append(site.label[:8] or symbol)
        coordinates = [tuple(float(c) for c in row)
                       for row in to_cartesian(fractional, lattice)]
        label = name if len(document) == 1 else f"{name or 'crystal'} {block.name}"
        structures.append(build(elements, coordinates, name=block.name or label,
                                atom_names=labels, lattice=lattice, pbc=(True, True, True)))
    if not structures:
        raise FileError("the CIF file has no data block with fractional atom coordinates")
    if len(structures) > 1:
        notes.append(f"the file holds {plural(len(structures), 'crystal')}; each is a "
                     "structure in the scene")
    return ReadResult(structures, notes)


def _number(x: float) -> str:
    return f"{x:.10f}"


def write_cif(s: Structure) -> str:
    """The structure as a P 1 CIF with every atom of the cell."""
    if s.lattice is None:
        raise FileError("a crystallographic CIF needs a lattice; set one with cell, or write "
                        "mmCIF for a molecule")
    p = cell_parameters(s.lattice)
    fractional = to_fractional(s.coordinates, s.lattice)
    names = s.annotations.atom_names
    counts: dict[str, int] = {}
    block = (s.name or "structure").replace(" ", "_")
    lines = [f"data_{block}", "_symmetry_space_group_name_H-M 'P 1'",
             "_symmetry_Int_Tables_number 1",
             f"_cell_length_a {_number(p.a)}", f"_cell_length_b {_number(p.b)}",
             f"_cell_length_c {_number(p.c)}", f"_cell_angle_alpha {_number(p.alpha)}",
             f"_cell_angle_beta {_number(p.beta)}", f"_cell_angle_gamma {_number(p.gamma)}",
             "loop_", "_symmetry_equiv_pos_as_xyz", "'x, y, z'", "loop_", "_atom_site_label",
             "_atom_site_type_symbol", "_atom_site_fract_x", "_atom_site_fract_y",
             "_atom_site_fract_z", "_atom_site_occupancy"]
    for i, (symbol, f) in enumerate(zip(s.elements, fractional, strict=True)):
        counts[symbol] = counts.get(symbol, 0) + 1
        label = f"{symbol}{counts[symbol]}"
        if names is not None and names[i] and " " not in names[i]:
            label = f"{names[i]}_{i + 1}" if names.count(names[i]) > 1 else names[i]
        lines.append(f"{label} {symbol} " + " ".join(_number(x) for x in f) + " 1.0")
    return "\n".join(lines) + "\n"
