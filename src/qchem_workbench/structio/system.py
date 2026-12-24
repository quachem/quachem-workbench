"""QM/MM protein systems (core/protein.py, ProteinSystem) opened in the 3D editor, where the
researcher selects the quantum region. The structure keeps every atom with its name and residue,
the system's bonds with their orders and the total of the formal charges; the scene keeps the
system itself, so the quantum region becomes a QmmmSetup that names the system's content hash
(chem/qmregion.py)."""

from pydantic import ValidationError

from ..core.annotations import Annotations, Residue
from ..core.protein import ION_CHARGES, WATER_RESIDUES, ProteinSystem
from ..editor.errors import FileError
from ..editor.structure import Bond, Structure
from .common import ReadResult
from .secondary import assign_secondary
from .templates import AMINO_ACIDS, NUCLEOTIDES


def is_system_json(text: str) -> bool:
    """True when JSON text is an object with atoms and no elements: a protein system, not a
    molecule record."""
    import json

    try:
        data = json.loads(text)
    except ValueError:
        return False
    return isinstance(data, dict) and "atoms" in data and "elements" not in data


def structure_of(system: ProteinSystem, name: str | None = None) -> Structure:
    residues: list[Residue] = []
    residue_index = [0] * len(system.atoms)
    ligands = {(lig.chain, lig.residue_number, lig.name) for lig in system.ligands}
    for members in system.residues():
        a = system.atoms[members[0]]
        hetero = (a.residue in WATER_RESIDUES or a.residue in ION_CHARGES
                  or (a.chain, a.residue_number, a.residue) in ligands
                  or a.residue not in AMINO_ACIDS | NUCLEOTIDES)
        residues.append(Residue(chain=a.chain[:4], name=a.residue[:8], number=a.residue_number,
                                insertion=a.insertion_code, hetero=hetero))
        for i in members:
            residue_index[i] = len(residues) - 1
    # A protein system carries no secondary structure, so the editor assigns it for the cartoon.
    names = tuple(a.name for a in system.atoms)
    assigned = assign_secondary(names, residue_index, residues, [a.xyz for a in system.atoms])
    residues = [r.model_copy(update={"secondary": s}) for r, s in zip(residues, assigned,
                                                                      strict=True)]
    annotations = Annotations(atom_names=names, residue_index=tuple(residue_index),
                              residues=tuple(residues))
    return Structure(elements=tuple(a.element for a in system.atoms),
                     coordinates=tuple(tuple(a.xyz) for a in system.atoms),
                     bonds=tuple(Bond(a, b, order) for a, b, order in system.bonds),
                     name=name, charge=sum(system.formal_charges()), annotations=annotations)


def read_system(text: str, name: str | None = None) -> ReadResult:
    try:
        system = ProteinSystem.model_validate_json(text)
    except ValidationError as exc:
        error = exc.errors()[0]
        where = ".".join(str(part) for part in error["loc"])
        raise FileError("the file is not a QM/MM protein system: "
                        + (f"{where}: {error['msg']}" if where else error["msg"])) from None
    notes = [f"QM/MM protein system {system.content_hash()}; select the quantum region "
             "with qmregion and write the setup with the qmmm format"]
    return ReadResult([structure_of(system, name)], notes + list(system.warnings), [system])
