"""PDB and mmCIF files through gemmi (MPL-2.0, docs/decisions.md, "Dependency licences").

The reader takes the first model, keeps the highest-occupancy location of each atom that has
alternate locations, and reads the chains, residues, atom names, HETATM records, B-factors and
the helices and strands of HELIX and SHEET records (`_struct_conf` and `_struct_sheet_range` in
mmCIF). Bonds come from the distances, with the double bonds of standard residues from their
templates (structio/templates.py). A PDB or mmCIF file's unit cell is not read as a lattice:
a protein crystal is computed as a molecule.

The writer writes residues and atom names as the structure has them; a structure without
residues is written as one residue UNL with atom names of its element and a number.
"""

from ..core.annotations import UNKNOWN_RESIDUE, Residue
from ..editor.errors import FileError
from ..editor.structure import Structure
from .common import ReadResult, build, plural


def _gemmi():
    import gemmi

    return gemmi


def _structure_from_text(text: str, mmcif: bool):
    gemmi = _gemmi()
    try:
        if mmcif:
            document = gemmi.cif.read_string(text)
            return gemmi.make_structure_from_block(document.sole_block())
        return gemmi.read_pdb_string(text)
    except (RuntimeError, ValueError, IndexError) as exc:
        raise FileError(f"gemmi cannot read the file: {exc}") from None


def _secondary(st) -> dict[tuple[str, int, str], str]:
    """The helix or strand of each residue, keyed by (chain, number, insertion code), from the
    file's records. A range that spans chains or runs backwards is skipped."""
    marks: dict[tuple[str, int, str], str] = {}

    def mark(start, end, kind):
        if start.chain_name != end.chain_name:
            return
        first, last = start.res_id.seqid.num, end.res_id.seqid.num
        for n in range(first, last + 1):
            marks[(start.chain_name, n, "")] = kind

    for helix in st.helices:
        mark(helix.start, helix.end, "helix")
    for sheet in st.sheets:
        for strand in sheet.strands:
            mark(strand.start, strand.end, "strand")
    return marks


def _icode(seqid) -> str:
    return seqid.icode.strip() if seqid.icode not in ("\0",) else ""


def read_pdb(text: str, name: str | None = None, *, mmcif: bool = False) -> ReadResult:
    """The first model of a PDB or mmCIF file, with its residues and secondary structure."""
    st = _structure_from_text(text, mmcif)
    notes: list[str] = []
    if len(st) == 0:
        raise FileError("the file holds no model")
    if len(st) > 1:
        notes.append(f"{plural(len(st) - 1, 'later model')} skipped; the editor opened model "
                     f"{st[0].num}")
    marks = _secondary(st)
    elements, coordinates, atom_names, b_factors = [], [], [], []
    residues: list[Residue] = []
    residue_index: list[int] = []
    dropped = 0
    for chain in st[0]:
        for res in chain:
            icode = _icode(res.seqid)
            # The highest-occupancy location of each atom name; the first one on a tie.
            chosen: dict[str, object] = {}
            order: list[str] = []
            for atom in res:
                key = atom.name
                if key not in chosen:
                    chosen[key] = atom
                    order.append(key)
                else:
                    dropped += 1
                    if atom.occ > chosen[key].occ:
                        chosen[key] = atom
            if not order:
                continue
            residues.append(Residue(chain=chain.name[:4], name=res.name[:8], number=res.seqid.num,
                                    insertion=icode[:1], hetero=res.het_flag == "H",
                                    secondary=marks.get((chain.name, res.seqid.num, ""),
                                                        "none")))
            for key in order:
                atom = chosen[key]
                symbol = atom.element.name
                if symbol == "D":
                    symbol = "H"
                if symbol in ("X", ""):
                    raise FileError(f"atom {atom.name} of {res.name} {chain.name}{res.seqid.num} "
                                    "has no element the editor knows")
                elements.append(symbol)
                coordinates.append((atom.pos.x, atom.pos.y, atom.pos.z))
                atom_names.append(atom.name)
                b_factors.append(atom.b_iso)
                residue_index.append(len(residues) - 1)
    if dropped:
        notes.append(f"{plural(dropped, 'alternate location')} dropped; the editor keeps the "
                     "location with the highest occupancy")
    from .secondary import ASSIGNED_NOTE, assign_secondary
    from .templates import AMINO_ACIDS

    if not marks and sum(1 for r in residues if r.name in AMINO_ACIDS) > 1:
        # The file's records always take precedence; only a file without them is assigned.
        assigned = assign_secondary(atom_names, residue_index, residues, coordinates)
        residues = [r.model_copy(update={"secondary": s}) for r, s in zip(residues, assigned,
                                                                          strict=True)]
        notes.append(ASSIGNED_NOTE)
    charge = None
    if "H" not in elements:
        # Without hydrogens the termini and side chains have no known protonation state.
        charge = 0
        notes.append("the file has no hydrogens, so the charge is left at 0; protonate adds "
                     "hydrogens and sets the charge from the residue states")
    structure = build(elements, coordinates, name=name or st.name or None,
                      atom_names=atom_names, residue_index=residue_index, residues=residues,
                      b_factors=b_factors, charge=charge)
    return ReadResult([structure], notes)


def _element_names(s: Structure) -> list[str]:
    counts: dict[str, int] = {}
    names = []
    for e in s.elements:
        counts[e] = counts.get(e, 0) + 1
        names.append(f"{e.upper()}{counts[e]}"[:4])
    return names


def to_gemmi(s: Structure):
    """The structure as a gemmi Structure with one model."""
    gemmi = _gemmi()
    a = s.annotations
    if a.has_residues:
        residues, index = a.residues, a.residue_index
    else:
        residues, index = (Residue(name=UNKNOWN_RESIDUE, number=1, hetero=True),), \
            (0,) * len(s.elements)
    names = list(a.atom_names) if a.atom_names is not None else _element_names(s)
    b = a.b_factors or (0.0,) * len(s.elements)
    st = gemmi.Structure()
    st.name = (s.name or "structure")[:80]
    model = gemmi.Model(1) if hasattr(gemmi.Model, "__init__") else gemmi.Model("1")
    chains: dict[str, object] = {}
    current: dict[int, object] = {}
    for i in range(len(s.elements)):
        r = residues[index[i]]
        if r.chain not in chains:
            chains[r.chain] = gemmi.Chain(r.chain)
        if index[i] not in current:
            res = gemmi.Residue()
            res.name = r.name
            res.seqid = gemmi.SeqId(r.number, r.insertion or " ")
            res.het_flag = "H" if r.hetero else "A"
            current[index[i]] = (r.chain, res)
        atom = gemmi.Atom()
        atom.name = names[i]
        atom.element = gemmi.Element(s.elements[i])
        atom.pos = gemmi.Position(*s.coordinates[i])
        atom.occ = 1.0
        atom.b_iso = float(b[i])
        current[index[i]][1].add_atom(atom)
    # Residues in the order of their first atom, each in its chain.
    for _, (chain_name, res) in sorted(current.items()):
        chains[chain_name].add_residue(res)
    for chain in chains.values():
        model.add_chain(chain)
    st.add_model(model)
    st.setup_entities()
    return st


def write_pdb(s: Structure) -> str:
    if len(s.elements) > 99_999:
        raise FileError("a PDB file holds at most 99,999 atoms; write mmCIF instead")
    return to_gemmi(s).make_pdb_string()


def write_mmcif(s: Structure) -> str:
    return to_gemmi(s).make_mmcif_document().as_string()
