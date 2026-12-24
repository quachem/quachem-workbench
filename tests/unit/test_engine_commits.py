import json

from qchem_workbench.core.engine_commits import (
    UNKNOWN_COMMIT,
    commit_from_direct_url,
    engine_commits,
)

COMMIT = "4eee5a430fb47eca5962f36fdcaf75c2b87e7ede"
# What pip and uv write for container/engine/requirements.lock's archive URL.
ARCHIVE = json.dumps({"url": f"https://github.com/pyscf/properties/archive/{COMMIT}.tar.gz",
                      "archive_info": {"hash": "sha256=abc", "hashes": {"sha256": "abc"}}})


def test_the_commit_in_the_lock_files_archive_url_is_recorded():
    assert commit_from_direct_url(ARCHIVE) == COMMIT


def test_a_git_install_records_its_vcs_commit():
    text = json.dumps({"url": "https://github.com/pyscf/properties",
                       "vcs_info": {"vcs": "git", "commit_id": COMMIT.upper()}})
    assert commit_from_direct_url(text) == COMMIT


def test_a_local_directory_install_names_no_commit():
    text = json.dumps({"url": "file:///home/someone/properties", "dir_info": {}})
    assert commit_from_direct_url(text) is None


def test_an_archive_url_without_a_commit_names_none():
    text = json.dumps({"url": "https://example.org/properties-main.tar.gz", "archive_info": {}})
    assert commit_from_direct_url(text) is None


def test_a_repository_package_without_direct_url_json_records_the_commit_as_unknown():
    assert engine_commits({"pyscf-properties": None, "pyscf": None}) == {
        "pyscf-properties": UNKNOWN_COMMIT}


def test_only_the_commit_is_recorded_never_the_url_or_a_path():
    text = json.dumps({"url": f"https://user:token@github.com/x/y/archive/{COMMIT}.tar.gz",
                       "archive_info": {}})
    recorded = engine_commits({"pyscf-properties": ARCHIVE, "geometric": text,
                               "numpy": None, "scipy": json.dumps(
                                   {"url": "file:///wheels/scipy.whl", "archive_info": {}})})
    assert recorded == {"geometric": COMMIT, "pyscf-properties": COMMIT}


def test_a_damaged_direct_url_json_gives_an_unknown_commit():
    assert engine_commits({"pyscf-properties": "{not json"}) == {
        "pyscf-properties": UNKNOWN_COMMIT}


class _Dist:
    def __init__(self, text):
        self.text = text

    def read_text(self, name):
        return self.text if name == "direct_url.json" else None


def test_the_runner_reads_each_engine_packages_direct_url_json(monkeypatch):
    from importlib.metadata import PackageNotFoundError

    from qchem_workbench.runner import run

    installed = {"pyscf": _Dist(None), "pyscf-properties": _Dist(ARCHIVE)}

    def distribution(name):
        if name not in installed:
            raise PackageNotFoundError(name)
        return installed[name]

    monkeypatch.setattr(run, "distribution", distribution)
    assert run._engine_commits() == {"pyscf-properties": COMMIT}
    installed["pyscf-properties"] = _Dist(None)
    assert run._engine_commits() == {"pyscf-properties": UNKNOWN_COMMIT}


def _nmr_result(commits):
    from helpers import nmr_block, nmr_result_for

    from qchem_workbench.chem.smiles import molecule_from_smiles

    molecule = molecule_from_smiles("C", name="methane")
    result = nmr_result_for(molecule, nmr_block(molecule, [195.0] + [31.0] * 4))
    return result.model_copy(update={"provenance": result.provenance.model_copy(
        update={"engine_commits": commits})})


def test_two_results_without_a_recorded_commit_are_not_the_same_level():
    from qchem_workbench.core.nmr_level import level_of_result, same_level

    old = level_of_result(_nmr_result({}))
    assert dict(old.engine_commits) == {"pyscf-properties": UNKNOWN_COMMIT}
    assert not same_level(old, old)


def test_results_with_the_same_recorded_commit_are_the_same_level():
    from qchem_workbench.core.nmr_level import level_of_result, same_level

    new = level_of_result(_nmr_result({"pyscf-properties": COMMIT}))
    assert same_level(new, new)


def test_a_tms_conversion_is_refused_for_a_result_without_a_commit():
    import pytest

    from qchem_workbench.core.nmr_level import level_of_result
    from qchem_workbench.core.nmr_shifts import tms_conversion

    with pytest.raises(ValueError, match="another level"):
        tms_conversion(_nmr_result({"pyscf-properties": COMMIT}), "J",
                       level_of_result(_nmr_result({})))
