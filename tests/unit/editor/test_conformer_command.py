"""The conformers command (editor/builtin/chemistry.py) on butane."""

from qchem_workbench.chem.smiles import molecule_from_smiles
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import scene_state
from qchem_workbench.editor.structure import from_molecule
from qchem_workbench.editor.vocabulary import default_registry


def test_butane_gives_anti_then_gauche_conformers_in_energy_order():
    butane = from_molecule(molecule_from_smiles("CCCC", name="butane"))
    session = Session(default_registry(), scene_state([butane]))
    out = session.run("conformers 5")
    assert out.ok, out.error
    names = [e.structure.name for e in session.state.entries[1:]]
    assert len(names) == 2
    assert names[0] == "butane conformer 1, +0.0 kJ/mol (MMFF94)"
    assert names[1].startswith("butane conformer 2, +")
    assert session.state.active == 1
