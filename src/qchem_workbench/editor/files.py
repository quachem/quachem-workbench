"""Reading structure files into editor structures: XYZ with core/molecule.py's own reader,
and MDL molfiles and SD files (V2000 and V3000) with RDKit. A structure from a file may be
one that version 1 cannot compute, such as a radical; the editor shows why."""

from pathlib import PurePath

from ..core.molecule import parse_xyz
from .errors import FileError
from .structure import Bond, Structure, check_atom_limit, perceive_bonds

FILE_SUFFIXES = (".xyz", ".sdf", ".mol")

_RDKIT_ORDER = {"SINGLE": 1.0, "DOUBLE": 2.0, "TRIPLE": 3.0, "AROMATIC": 1.5}


def read_xyz(text: str, name: str | None = None) -> Structure:
    try:
        elements, coordinates = parse_xyz(text)
    except ValueError as exc:
        raise FileError(str(exc)) from None
    check_atom_limit(len(elements))
    return Structure(elements=elements, coordinates=coordinates, name=name,
                     bonds=perceive_bonds(elements, coordinates))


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


def read_structures(file_name: str, text: str) -> list[Structure]:
    """The structures in a file, chosen by its suffix: .xyz, .sdf or .mol."""
    path = PurePath(file_name)
    suffix = path.suffix.lower()
    if suffix == ".xyz":
        return [read_xyz(text, name=path.stem)]
    if suffix in (".sdf", ".mol"):
        return read_sdf(text)
    raise FileError(f"{file_name}: the editor opens .xyz, .sdf and .mol files")
