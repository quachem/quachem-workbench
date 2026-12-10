from pathlib import Path

from qchem_workbench import ENGINE_VERSION
from qchem_workbench.jobs.approval import ApprovalLimits
from qchem_workbench.service.audit import read_changes, record_change
from qchem_workbench.service.home import Home, resolve_home
from qchem_workbench.service.settings import Settings, SettingsStore


def test_qcw_home_chooses_the_data_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("QCW_HOME", str(tmp_path / "data"))
    home = resolve_home()
    assert home.root == tmp_path / "data"
    assert home.index == tmp_path / "data" / "index.sqlite3"
    assert home.token == tmp_path / "data" / "token"


def test_an_explicit_folder_wins_over_qcw_home(monkeypatch, tmp_path):
    monkeypatch.setenv("QCW_HOME", str(tmp_path / "env"))
    assert resolve_home(tmp_path / "arg").root == tmp_path / "arg"


def test_missing_settings_give_the_defaults(tmp_path):
    settings = SettingsStore(tmp_path / "settings.json").load()
    assert settings == Settings()
    assert settings.engine_image == f"qcw-engine:{ENGINE_VERSION}"
    assert settings.approval == ApprovalLimits(max_jobs_per_submission=20, max_atoms=50)
    assert settings.notifications.desktop is True and settings.notifications.email is None


def test_updated_settings_are_saved_and_load_back(tmp_path):
    store = SettingsStore(tmp_path / "settings.json")
    store.update(port=48211, approval=ApprovalLimits(max_jobs_per_submission=5))
    assert SettingsStore(tmp_path / "settings.json").load().port == 48211
    assert store.load().approval.max_jobs_per_submission == 5


def test_each_recorded_change_keeps_its_route_and_actor(tmp_path):
    path = tmp_path / "changes.jsonl"
    record_change(path, route="cli", actor="agent-1", kind="target", data={"name": "local"})
    record_change(path, route="interface", actor=None, kind="settings", data={"port": 1})
    assert [(c["route"], c["actor"], c["kind"]) for c in read_changes(path)] == [
        ("cli", "agent-1", "target"), ("interface", None, "settings")]


def test_ensure_creates_the_data_folder_and_its_log_folder(tmp_path):
    home = Home(tmp_path / "data")
    home.ensure()
    assert home.root.is_dir() and home.logs.is_dir()
    assert isinstance(home.root, Path)


# --- data handling -----------------------------------------------------------------------

import json  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
from datetime import datetime  # noqa: E402

import pytest  # noqa: E402

from qchem_workbench.service import home as home_module  # noqa: E402
from qchem_workbench.service.settings import SettingsError, SettingsUnusable  # noqa: E402,F401


def test_reading_a_corrupt_settings_file_names_it_and_leaves_it_in_place(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(SettingsUnusable, match="settings.json"):
        SettingsStore(path).load()
    assert path.read_text(encoding="utf-8") == "{not json"
    assert list(tmp_path.glob("*corrupt*")) == []


def test_recovering_a_corrupt_settings_file_moves_it_aside_and_returns_the_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")
    settings, moved = SettingsStore(path).load_or_recover()
    assert settings == Settings() and not path.exists()
    assert moved.name.startswith("settings.json.corrupt-")
    assert moved.read_text(encoding="utf-8") == "{not json"
    assert SettingsStore(path).load_or_recover() == (Settings(), None)


def test_moving_a_corrupt_settings_file_aside_is_recorded_in_the_change_log(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"port": "high"}', encoding="utf-8")
    SettingsStore(path).load_or_recover()
    changes = read_changes(tmp_path / "changes.jsonl")
    assert [(c["route"], c["kind"]) for c in changes] == [("service", "settings_recovered")]
    assert "corrupt-" in changes[0]["data"]["moved_to"]


def test_writing_settings_over_a_corrupt_file_moves_it_aside_first(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")
    assert SettingsStore(path).update(port=48211).port == 48211
    assert len(list(tmp_path.glob("settings.json.corrupt-*"))) == 1


def test_a_settings_file_from_a_newer_version_is_refused_and_left_untouched(tmp_path):
    path = tmp_path / "settings.json"
    text = json.dumps({"schema_version": 2, "port": 5})
    path.write_text(text, encoding="utf-8")
    with pytest.raises(SettingsError, match="newer version.*upgrade"):
        SettingsStore(path).load()
    assert path.read_text(encoding="utf-8") == text
    assert list(tmp_path.glob("*corrupt*")) == []


_HOLD = ("import sys\n"
         "from qchem_workbench.service.settings import hold_settings_lock\n"
         "from pathlib import Path\n"
         "with hold_settings_lock(Path(sys.argv[1])):\n"
         "    print('locked', flush=True)\n"
         "    sys.stdin.readline()\n")


def test_a_second_process_writing_settings_fails_loudly(tmp_path):
    path = tmp_path / "settings.json"
    other = subprocess.Popen([sys.executable, "-c", _HOLD, str(path)], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, text=True)
    try:
        assert other.stdout.readline().strip() == "locked"
        with pytest.raises(SettingsError, match="another"):
            SettingsStore(path).update(port=9)
    finally:
        other.communicate("\n", timeout=30)
    assert SettingsStore(path).update(port=9).port == 9


def test_a_torn_last_line_of_the_change_log_is_skipped_and_cut_off_before_the_next_entry(
        tmp_path):
    path = tmp_path / "changes.jsonl"
    record_change(path, route="cli", actor=None, kind="target", data={"a": 1})
    with open(path, "ab") as fh:
        fh.write(b'{"at": "2026-11')
    assert len(read_changes(path)) == 1
    record_change(path, route="cli", actor=None, kind="target", data={"a": 2})
    assert [c["data"]["a"] for c in read_changes(path)] == [1, 2]
    assert path.read_bytes().count(b"\n") == 2


def test_recording_a_change_creates_the_missing_parent_folder(tmp_path):
    path = tmp_path / "new" / "changes.jsonl"
    record_change(path, route="cli", actor=None, kind="target", data={})
    assert len(read_changes(path)) == 1


def test_secret_keys_never_reach_the_change_log(tmp_path):
    path = tmp_path / "changes.jsonl"
    record_change(path, route="cli", actor=None, kind="settings",
                  data={"port": 1, "password": "p", "nested": {"Token": "t", "ok": 2},
                        "list": [{"secret": "s", "keep": 3}]})
    assert read_changes(path)[0]["data"] == {"port": 1, "nested": {"ok": 2},
                                             "list": [{"keep": 3}]}
    assert b"password" not in path.read_bytes().lower()


def test_a_change_entry_has_a_utc_time_with_a_timezone(tmp_path):
    path = tmp_path / "changes.jsonl"
    record_change(path, route="cli", actor=None, kind="target", data={})
    at = datetime.fromisoformat(read_changes(path)[0]["at"])
    assert at.utcoffset().total_seconds() == 0


def test_an_invalid_settings_change_leaves_the_file_untouched(tmp_path):
    store = SettingsStore(tmp_path / "settings.json")
    store.update(port=5)
    before = (tmp_path / "settings.json").read_bytes()
    with pytest.raises(ValueError):
        store.update(port=-1)
    assert (tmp_path / "settings.json").read_bytes() == before


def test_with_no_env_and_no_argument_the_platformdirs_folder_is_used(monkeypatch):
    from platformdirs import user_data_dir
    monkeypatch.delenv("QCW_HOME", raising=False)
    assert resolve_home().root == Path(user_data_dir("qchem-workbench", appauthor=False,
                                                     roaming=False))


def test_a_tilde_in_qcw_home_is_expanded(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("QCW_HOME", "~/qcw")
    assert resolve_home().root == tmp_path / "qcw"


def test_ensure_restricts_only_the_folders_it_creates(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(home_module, "RESTRICT_PERMISSIONS", True)
    monkeypatch.setattr(home_module.os, "chmod", lambda p, mode: calls.append((Path(p), mode)))
    existing = tmp_path / "existing"
    existing.mkdir()
    Home(existing).ensure()
    assert calls == [(existing / "logs", 0o700)]
    calls.clear()
    Home(tmp_path / "fresh").ensure()
    assert calls == [(tmp_path / "fresh", 0o700), (tmp_path / "fresh" / "logs", 0o700)]


# Settings saved by earlier versions name the default engine image of their day ------------

def test_a_settings_file_pinned_to_an_early_default_image_runs_the_current_default(tmp_path):
    # Written by 0.1.0.dev0, which saved every setting, the engine image included.
    path = tmp_path / "settings.json"
    path.write_text('{"schema_version": 1, "port": 48211, '
                    '"engine_image": "qcw-engine:0.1.0.dev0"}', encoding="utf-8")
    settings = SettingsStore(path).load()
    assert settings.engine_image == f"qcw-engine:{ENGINE_VERSION}"
    assert settings.port == 48211


def test_a_settings_file_pinned_to_a_released_default_image_runs_the_current_default(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"engine_image": "qcw-engine:0.5.0"}', encoding="utf-8")
    assert SettingsStore(path).load().engine_image == f"qcw-engine:{ENGINE_VERSION}"


def test_an_engine_image_the_researcher_named_is_kept(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"engine_image": "qcw-engine:my-patched-build"}', encoding="utf-8")
    assert SettingsStore(path).load().engine_image == "qcw-engine:my-patched-build"


def test_saved_settings_leave_out_the_default_engine_image_so_an_upgrade_uses_its_own(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"engine_image": "qcw-engine:0.1.0.dev0"}', encoding="utf-8")
    SettingsStore(path).update(port=48211)
    assert "engine_image" not in path.read_text(encoding="utf-8")


def test_saved_settings_keep_an_engine_image_the_researcher_named(tmp_path):
    store = SettingsStore(tmp_path / "settings.json")
    store.update(engine_image="registry.example.org/qcw-engine:lab")
    assert '"engine_image": "registry.example.org/qcw-engine:lab"' in (
        tmp_path / "settings.json").read_text(encoding="utf-8")
