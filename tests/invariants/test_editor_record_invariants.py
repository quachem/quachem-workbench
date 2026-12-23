"""The structure record's guarantees (structure record version 2), named in plain English."""

from pathlib import Path

from qchem_workbench.core.molecule import StructureRecord, content_hash_of
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry
from qchem_workbench.structio.pdb import read_pdb

FIXTURE = Path(__file__).parents[1] / "fixtures" / "structures" / "gly_ala.pdb"


def test_a_structure_without_residues_or_a_lattice_keeps_its_version_1_content_hash():
    elements = ("O", "H", "H")
    coordinates = ((0.0, 0.0, 0.1173), (0.0, 0.7572, -0.4692), (0.0, -0.7572, -0.4692))
    record = StructureRecord(elements=elements, coordinates_angstrom=coordinates)
    # The hash version 1 gave this water, before record version 2 existed.
    assert record.content_hash == content_hash_of(elements, coordinates, 0, 1)
    assert record.model_dump()["schema_version"] == 1


def test_every_edit_keeps_residues_names_and_groups_aligned_with_the_atoms():
    s = read_pdb(FIXTURE.read_text(encoding="utf-8")).structures[0]
    session = Session(default_registry(), scene_state([s]))
    for line in ("group site, resi 2", "addh", "delete index 3", "add C, 5", "add Na, 9 9 9",
                 "fragment methyl, 1", "replicate Ci, 1", "delete hydrogens", "undo", "redo"):
        session.run(line)
        current = active_structure(session.state)
        assert current.annotations.problem(len(current.elements)) is None, line
