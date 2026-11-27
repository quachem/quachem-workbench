import pytest

from qchem_workbench.storage.files import replace_text, write_new_text


def test_write_new_text_never_overwrites_an_existing_file(tmp_path):
    path = tmp_path / "job.json"
    write_new_text(path, "first")
    with pytest.raises(FileExistsError):
        write_new_text(path, "second")
    assert path.read_text(encoding="utf-8") == "first"


def test_replace_text_replaces_the_whole_file(tmp_path):
    path = tmp_path / "projects.json"
    replace_text(path, "one")
    replace_text(path, "two")
    assert path.read_text(encoding="utf-8") == "two"
    assert [p.name for p in tmp_path.iterdir()] == ["projects.json"]
