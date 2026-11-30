import json
from importlib import resources

from pyscf.solvent import _solvent_data


def test_the_shipped_solvent_table_matches_the_engines_table():
    path = resources.files("qchem_workbench.core").joinpath("solvents.json")
    shipped = json.loads(path.read_text("utf-8"))
    for name, row in _solvent_data.solvent_db.items():
        assert shipped["solvents"][name] == {"refractive_index": row[0], "epsilon": row[5]}
    assert len(shipped["solvents"]) == len(_solvent_data.solvent_db)
    assert shipped["aliases"] == _solvent_data._alias
    assert shipped["keys"] == _solvent_data._solvent_keys


def test_the_engine_resolves_every_shipped_spelling_to_the_shipped_name():
    for spelling, name in json.loads(
            resources.files("qchem_workbench.core").joinpath("solvents.json").read_text("utf-8")
    )["keys"].items():
        assert _solvent_data.resolve_solvent_name(spelling) == name
