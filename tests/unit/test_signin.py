import os
import sys
from pathlib import Path

import pytest

from qchem_workbench.service.auth import CODE_SECONDS, UnsafeTokenFile, check_private_file
from qchem_workbench.service.signin import SignInFiles, default_signin_folder, safe_next


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def files(tmp_path):
    clock = Clock()
    return SignInFiles(tmp_path / "signin", port=8765, clock=clock), clock


def test_the_sign_in_file_redirects_to_the_service_with_the_code_and_the_next_path(files):
    signin, _ = files
    page = signin.write("abc-DEF_123", "/approvals").read_text(encoding="utf-8")
    assert "http://127.0.0.1:8765/auth/browser?code=abc-DEF_123&amp;next=/approvals" in page


def test_the_sign_in_file_is_readable_by_its_owner_only(files):
    signin, _ = files
    check_private_file(signin.write("code-1", "/approvals"))


def test_the_code_is_not_part_of_the_sign_in_file_name(files):
    signin, _ = files
    assert "code-1" not in signin.write("code-1", "/approvals").name


def test_a_next_path_is_url_encoded_and_html_escaped_in_the_sign_in_file(files):
    signin, _ = files
    page = signin.write("c", '/a b"><script>x</script>').read_text(encoding="utf-8")
    assert "<script" not in page and "x</script" not in page and page.count('"') == 8
    assert "next=/a%20b%22%3E%3Cscript%3Ex%3C/script%3E" in page


@pytest.mark.parametrize("bad", ["//evil.example/", "/\\evil.example", "\\\\evil",
                                 "https://evil.example/", "javascript:alert(1)", "evil", "",
                                 "/a\nb", "/a\tb", "/%2F%2Fevil", "/%5cevil",
                                 "/" + "a" * 2048])
def test_a_next_path_that_is_not_a_relative_path_of_this_service_becomes_approvals(bad):
    assert safe_next(bad) == "/"


def test_a_relative_path_of_this_service_is_kept():
    assert safe_next("/approvals") == "/approvals"
    assert safe_next("/jobs/j1") == "/jobs/j1"


def test_forgetting_a_code_deletes_its_sign_in_file(files):
    signin, _ = files
    path = signin.write("c1", "/approvals")
    signin.forget("c1")
    assert not path.exists()
    signin.forget("c1")


def test_a_sign_in_file_is_deleted_when_the_next_one_is_written_after_it_expired(files):
    signin, clock = files
    old = signin.write("c1", "/approvals")
    clock.now += CODE_SECONDS + 1
    signin.write("c2", "/approvals")
    assert not old.exists()


def test_removing_all_sign_in_files_deletes_leftovers_from_an_earlier_run(files, tmp_path):
    signin, _ = files
    signin.write("c1", "/approvals")
    (tmp_path / "signin" / "notes.txt").write_text("keep")
    fresh = SignInFiles(tmp_path / "signin", port=8765)
    fresh.remove_all()
    assert [p.name for p in (tmp_path / "signin").iterdir()] == ["notes.txt"]


def test_the_default_folder_has_a_visible_name_in_the_users_home(monkeypatch, tmp_path):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    folder = default_signin_folder(tmp_path / "data")
    assert folder.parent == tmp_path / "qchem-workbench-signin" and len(folder.name) == 12
    assert not folder.parent.name.startswith(".")


def test_each_data_folder_has_its_own_sign_in_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert default_signin_folder(tmp_path / "a") != default_signin_folder(tmp_path / "b")
    assert default_signin_folder(tmp_path / "a") == default_signin_folder(tmp_path / "a")


def test_removing_the_files_of_one_data_folder_leaves_those_of_another(monkeypatch, tmp_path):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    first = SignInFiles(default_signin_folder(tmp_path / "a"), port=1)
    second = SignInFiles(default_signin_folder(tmp_path / "b"), port=2)
    kept = second.write("c", "/approvals")
    first.write("c", "/approvals")
    first.remove_all()
    assert kept.exists()


def test_a_folder_made_by_another_process_a_moment_ago_is_used_not_an_error(tmp_path):
    folder = tmp_path / "signin"
    folder.mkdir()
    if sys.platform != "win32":
        os.chmod(folder, 0o700)
    assert SignInFiles(folder, port=8765).write("c", "/approvals").parent == folder


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits")
def test_the_sign_in_folder_is_created_with_mode_0700(tmp_path):
    SignInFiles(tmp_path / "signin", port=8765).write("c", "/approvals")
    assert os.stat(tmp_path / "signin").st_mode & 0o777 == 0o700


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits")
def test_an_existing_sign_in_folder_that_others_can_read_is_refused(tmp_path):
    (tmp_path / "signin").mkdir()
    os.chmod(tmp_path / "signin", 0o755)
    with pytest.raises(UnsafeTokenFile):
        SignInFiles(tmp_path / "signin", port=8765).write("c", "/approvals")
