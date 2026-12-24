import importlib.util
import json
from importlib import metadata, resources

import pytest

# PySCF 2.15 added the solvent table; on older versions the runner refuses UV-Vis with a solvent
# (core/engine_features.py).
_solvent_data = pytest.importorskip("pyscf.solvent._solvent_data")


def _shipped():
    path = resources.files("qchem_workbench.core").joinpath("solvents.json")
    return json.loads(path.read_text("utf-8"))


def test_the_shipped_solvent_table_matches_the_engines_table():
    shipped = _shipped()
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


@pytest.mark.skipif(importlib.util.find_spec("gpu4pyscf") is None,
                    reason="the cpu images have no GPU4PySCF")
def test_the_shipped_solvent_table_matches_the_gpu_engines_table():
    # gpu4pyscf's package __init__ needs a CUDA driver, so the data module is loaded by path.
    path = next(f.locate() for f in metadata.files("gpu4pyscf-cuda12x")
                if f.as_posix() == "gpu4pyscf/solvent/_solvent_data.py")
    spec = importlib.util.spec_from_file_location("gpu_solvent_data", path)
    gpu = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gpu)
    shipped = _shipped()
    assert shipped["solvents"] == {k: {"refractive_index": v[0], "epsilon": v[5]}
                                   for k, v in gpu.solvent_db.items()}
    assert shipped["aliases"] == gpu._alias
    assert shipped["keys"] == gpu._solvent_keys
