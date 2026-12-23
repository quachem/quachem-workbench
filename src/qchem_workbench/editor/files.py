"""Reading and writing structure files for the editor: XYZ with core/molecule.py's own reader, a
molecule record in JSON (core/molecule.py, StructureRecord) with its bonds, residues, groups and
lattice, MDL molfiles and SD files (V2000 and V3000) with RDKit, PDB and mmCIF, crystallographic
CIF, POSCAR and CONTCAR, and extended XYZ (structio/). A structure from a file may be one that
version 1 cannot compute, such as a radical or a crystal; the editor shows why."""

from pathlib import PurePath

from pydantic import ValidationError

from ..core.molecule import StructureRecord, parse_xyz
from .errors import FileError
from .structure import Bond, Structure, check_atom_limit, from_record, perceive_bonds

FILE_SUFFIXES = (".xyz", ".json", ".sdf", ".mol", ".pdb", ".ent", ".cif", ".mmcif", ".vasp",
                 ".poscar", ".extxyz")
# VASP's own file names, which carry no suffix.
VASP_NAMES = ("POSCAR", "CONTCAR")
# The formats the editor writes, by the name `qcw edit export --format` and the export route take.
WRITE_FORMATS = ("xyz", "json", "sdf", "pdb", "mmcif", "cif", "poscar", "extxyz", "qmmm")

_RDKIT_ORDER = {"SINGLE": 1.0, "DOUBLE": 2.0, "TRIPLE": 3.0, "AROMATIC": 1.5}


def read_xyz(text: str, name: str | None = None) -> Structure:
    try:
        elements, coordinates = parse_xyz(text)
    except ValueError as exc:
        raise FileError(str(exc)) from None
    check_atom_limit(len(elements))
    return Structure(elements=elements, coordinates=coordinates, name=name,
                     bonds=perceive_bonds(elements, coordinates))


def read_record(text: str, name: str | None = None) -> Structure:
    """A molecule record in JSON, such as the starting structure a job keeps from the 3D editor.
    Its bonds keep their orders; a record without bonds gets them from the distances. Its name,
    or else the file's, names the structure."""
    try:
        record = StructureRecord.model_validate_json(text)
    except ValidationError as exc:
        error = exc.errors()[0]
        where = ".".join(str(part) for part in error["loc"])
        raise FileError("the file is not a molecule record: "
                        + (f"{where}: {error['msg']}" if where else error["msg"])) from None
    return from_record(record, name)


def _from_rdkit(mol, record: int) -> Structure:
    check_atom_limit(mol.GetNumAtoms())
    elements = tuple(atom.GetSymbol() for atom in mol.GetAtoms())
    if mol.GetNumConformers() == 0:
        coordinates = tuple((0.0, 0.0, 0.0) for _ in elements)
    else:
        conf = mol.GetConformer()
        coordinates = tuple(tuple(conf.GetAtomPosition(i)) for i in range(len(elements)))
    bonds = []
    for bond in mol.GetBonds():
        order = _RDKIT_ORDER.get(str(bond.GetBondType()))
        if order is None:
            raise FileError(f"record {record}: the bond between atoms "
                            f"{bond.GetBeginAtomIdx() + 1} and {bond.GetEndAtomIdx() + 1} is not "
                            "single, double, triple or aromatic")
        bonds.append(Bond(bond.GetBeginAtomIdx(), bond.GetEndAtomIdx(), order))
    name = mol.GetProp("_Name").strip() if mol.HasProp("_Name") else ""
    charge = sum(atom.GetFormalCharge() for atom in mol.GetAtoms())
    return Structure(elements=elements, coordinates=coordinates, bonds=tuple(bonds),
                     name=name or None, charge=charge)


def read_sdf(text: str) -> list[Structure]:
    """Every record of an SD file, or the one record of a molfile."""
    from rdkit import Chem, RDLogger

    if "$$$$" not in text:
        text = text.rstrip("\r\n") + "\n$$$$\n"
    supplier = Chem.SDMolSupplier()
    RDLogger.DisableLog("rdApp.*")
    try:
        supplier.SetData(text, sanitize=False, removeHs=False, strictParsing=True)
        structures = []
        for i in range(len(supplier)):
            mol = supplier[i]
            if mol is None:
                raise FileError(f"record {i + 1} cannot be read as a molfile")
            structures.append(_from_rdkit(mol, i + 1))
    finally:
        RDLogger.EnableLog("rdApp.*")
    if not structures:
        raise FileError("the file holds no structure")
    return structures


def is_vasp_name(file_name: str) -> bool:
    stem = PurePath(file_name).name.upper()
    return any(stem == n or stem.startswith(n + ".") or stem.startswith(n + "_")
               for n in VASP_NAMES)


def read_file(file_name: str, text: str):
    """The structures in a file and the reader's notes (structio/common.py, ReadResult), chosen
    by its suffix or, for POSCAR and CONTCAR, its name. A .cif file with fractional coordinates
    is a crystal; one with Cartesian coordinates is mmCIF. An .xyz file whose comment line
    gives Lattice= is extended XYZ."""
    from ..structio import cif, extxyz, pdb, poscar
    from ..structio.common import ReadResult

    path = PurePath(file_name)
    suffix = path.suffix.lower()
    if is_vasp_name(file_name) or suffix in (".vasp", ".poscar"):
        return poscar.read_poscar(text, name=path.stem if suffix else None)
    if suffix == ".extxyz" or (suffix == ".xyz" and "lattice=" in
                               (text.splitlines()[1].lower() if text.count("\n") >= 1 else "")):
        return extxyz.read_extxyz(text, name=path.stem)
    if suffix == ".xyz":
        return ReadResult([read_xyz(text, name=path.stem)])
    if suffix == ".json":
        from ..structio import system

        if system.is_system_json(text):
            return system.read_system(text, name=path.stem.removesuffix(".system"))
        return ReadResult([read_record(text, name=path.stem)])
    if suffix in (".sdf", ".mol"):
        return ReadResult(read_sdf(text))
    if suffix in (".pdb", ".ent"):
        return pdb.read_pdb(text, name=path.stem)
    if suffix in (".cif", ".mmcif"):
        if suffix == ".cif" and cif.is_small_molecule_cif(text):
            return cif.read_cif(text, name=path.stem)
        return pdb.read_pdb(text, name=path.stem, mmcif=True)
    raise FileError(f"{file_name}: the editor opens .xyz, .json, .sdf, .mol, .pdb, .cif, "
                    ".mmcif, .vasp, .extxyz, POSCAR and CONTCAR files")


def read_structures(file_name: str, text: str) -> list[Structure]:
    """The structures in a file (read_file without its notes)."""
    return read_file(file_name, text).structures


def write_sdf(s: Structure) -> str:
    from rdkit import Chem

    from ..chem.rdmol import to_rdkit

    if s.lattice is not None:
        raise FileError("an SD file has no lattice; write CIF, POSCAR or extended XYZ")
    mol = to_rdkit(s)
    if s.name:
        mol.SetProp("_Name", s.name)
    return Chem.MolToMolBlock(mol, kekulize=False) + "$$$$\n"


def write_file(s: Structure, fmt: str, system=None) -> str:
    """The structure as text in one of WRITE_FORMATS; FileError when the format cannot hold it,
    such as POSCAR for a structure without a lattice. qmmm writes the QM/MM setup of the qm
    group (core/qmmm.py, QmmmSetup) for a structure opened from a QM/MM protein system, which
    `system` gives."""
    from ..structio import cif, extxyz, pdb, poscar

    if not s.elements:
        raise FileError("the structure has no atoms to write")
    match fmt:
        case "xyz":
            if s.lattice is not None:
                return extxyz.write_extxyz(s)
            return s.to_xyz()
        case "json":
            return s.to_record().model_dump_json(indent=2) + "\n"
        case "sdf":
            return write_sdf(s)
        case "pdb":
            return pdb.write_pdb(s)
        case "mmcif":
            return pdb.write_mmcif(s)
        case "cif":
            return cif.write_cif(s)
        case "poscar":
            return poscar.write_poscar(s)
        case "extxyz":
            return extxyz.write_extxyz(s)
        case "qmmm":
            from ..chem.qmregion import qmmm_setup

            if system is None:
                raise FileError("a QM/MM setup names a protein system; open the system the "
                                "preparation job wrote (qcw jobs system) and select its quantum "
                                "region there")
            return qmmm_setup(s, system).model_dump_json(indent=2) + "\n"
    raise FileError(f"{fmt} is not a format the editor writes; use one of "
                    f"{', '.join(WRITE_FORMATS)}")
