import errno
from datetime import UTC, datetime, timedelta

import pytest

from qchem_workbench.jobs.model import JobEvent
from qchem_workbench.jobs.statemachine import CorruptJobHistory
from qchem_workbench.storage import eventlog
from qchem_workbench.storage.base import StorageFull
from qchem_workbench.storage.eventlog import append_event, read_events
from qchem_workbench.storage.files import replace_text, write_new_text

FIXED_TIME = datetime(2026, 11, 23, 12, 0, 0, tzinfo=UTC)  # the conftest fixture time


def _event(seq):
    return JobEvent(seq=seq, at=FIXED_TIME + timedelta(seconds=seq), kind="priority",
                    route="cli", data={"priority": seq})


def test_appended_events_are_read_back_in_order(tmp_path):
    path = tmp_path / "events.jsonl"
    for seq in range(3):
        append_event(path, _event(seq))
    assert [e.seq for e in read_events(path)] == [0, 1, 2]


def test_a_torn_last_line_is_ignored_when_reading(tmp_path):
    path = tmp_path / "events.jsonl"
    append_event(path, _event(0))
    with open(path, "ab") as fh:
        fh.write(b'{"seq": 1, "at": "2026-11')
    assert [e.seq for e in read_events(path)] == [0]


def test_appending_after_a_torn_last_line_drops_it_and_keeps_the_log_valid(tmp_path):
    path = tmp_path / "events.jsonl"
    append_event(path, _event(0))
    with open(path, "ab") as fh:
        fh.write(b'{"seq": 1, "at": "2026-11')
    append_event(path, _event(1))
    assert [e.seq for e in read_events(path)] == [0, 1]
    assert path.read_bytes().count(b"\n") == 2


def test_a_complete_line_that_is_not_an_event_is_a_corrupt_history(tmp_path):
    path = tmp_path / "events.jsonl"
    append_event(path, _event(0))
    with open(path, "ab") as fh:
        fh.write(b"not json\n")
    with pytest.raises(CorruptJobHistory, match="line 2"):
        read_events(path)


def test_a_full_disk_during_an_append_raises_storage_full(tmp_path, monkeypatch):
    def full(*args, **kwargs):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(eventlog.os, "fsync", full)
    with pytest.raises(StorageFull, match="full"):
        append_event(tmp_path / "events.jsonl", _event(0))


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


def test_an_append_whose_sync_fails_is_cut_off_so_the_retry_leaves_no_duplicate(
    tmp_path, monkeypatch,
):
    path = tmp_path / "events.jsonl"
    append_event(path, _event(0))
    before = path.read_bytes()
    real_fsync = eventlog.os.fsync
    failures = [OSError(errno.ENOSPC, "No space left on device")]

    def fsync_once(fd):
        if failures:
            raise failures.pop()
        real_fsync(fd)

    monkeypatch.setattr(eventlog.os, "fsync", fsync_once)
    with pytest.raises(StorageFull):
        append_event(path, _event(1))
    assert path.read_bytes() == before
    append_event(path, _event(1))
    assert [e.seq for e in read_events(path)] == [0, 1]
