import shutil
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from qchem_workbench.jobs.model import JobState
from qchem_workbench.jobs.statemachine import CorruptJobHistory, IllegalTransition
from qchem_workbench.storage.base import NotFound, ProjectExists
from qchem_workbench.storage.folders import FolderStorage
from qchem_workbench.storage.records import JobSetRecord

FIXED_TIME = datetime(2026, 11, 23, 12, 0, 0, tzinfo=UTC)  # the conftest fixture time


@pytest.fixture
def storage(tmp_path):
    store = FolderStorage(tmp_path / "home" / "index.sqlite3", tmp_path / "home" / "projects.json",
                          clock=lambda: FIXED_TIME)
    yield store
    store.close()


@pytest.fixture
def project(storage, tmp_path):
    return storage.create_project("Isomers", tmp_path / "isomers", route="cli", actor="agent-1")


def test_a_new_project_folder_holds_project_json_and_empty_jobs_and_sets_folders(project):
    assert sorted(p.name for p in project.path.iterdir()) == ["jobs", "project.json", "sets"]
    assert project.record.name == "Isomers" and project.record.actor == "agent-1"


def test_creating_a_project_in_a_folder_that_holds_files_raises_project_exists(storage, tmp_path):
    folder = tmp_path / "used"
    folder.mkdir()
    (folder / "notes.txt").write_text("x")
    with pytest.raises(ProjectExists, match="not empty"):
        storage.create_project("Used", folder, route="cli")


def test_two_projects_cannot_share_a_name_in_any_letter_case(storage, project, tmp_path):
    with pytest.raises(ProjectExists, match="'Isomers' already exists"):
        storage.create_project("isomers", tmp_path / "other", route="cli")


def test_created_jobs_are_written_to_job_json_and_their_created_event(storage, project, job_spec):
    spec = job_spec(project_id=project.record.project_id)
    [status] = storage.create_jobs([spec])
    folder = storage.job_path(spec.job_id)
    assert sorted(p.name for p in folder.iterdir()) == ["events.jsonl", "job.json"]
    assert status.state == JobState.QUEUED
    assert storage.spec(spec.job_id) == spec


def test_an_appended_event_updates_the_status_in_the_index_and_on_disk(storage, project, job_spec):
    spec = job_spec(project_id=project.record.project_id)
    storage.create_jobs([spec])
    storage.append(spec.job_id, "state", route="service", data={"state": "running"})
    assert storage.status(spec.job_id).state == JobState.RUNNING
    events = (storage.job_path(spec.job_id) / "events.jsonl").read_text().splitlines()
    assert len(events) == 2


def test_an_illegal_transition_writes_nothing(storage, project, job_spec):
    spec = job_spec(project_id=project.record.project_id)
    storage.create_jobs([spec])
    storage.append(spec.job_id, "state", route="service", data={"state": "cancelled"})
    path = storage.job_path(spec.job_id) / "events.jsonl"
    before = path.read_bytes()
    with pytest.raises(IllegalTransition):
        storage.append(spec.job_id, "state", route="service", data={"state": "running"})
    assert path.read_bytes() == before


def test_job_queries_filter_by_project_state_and_set(storage, project, job_spec):
    pid = project.record.project_id
    a = job_spec(job_id="a", project_id=pid, set_id="s1")
    b = job_spec(job_id="b", project_id=pid, set_id="s1", created_at=FIXED_TIME + timedelta(1))
    c = job_spec(job_id="c", project_id=pid)
    storage.create_jobs([a, b], JobSetRecord(set_id="s1", project_id=pid, name="pair",
                                             created_at=FIXED_TIME, route="cli",
                                             job_ids=("a", "b")))
    storage.create_jobs([c])
    storage.append("b", "state", route="service", data={"state": "running"})
    assert [s.job_id for s, _ in storage.jobs(set_id="s1")] == ["a", "b"]
    assert [s.job_id for s, _ in storage.jobs(states=[JobState.QUEUED])] == ["a", "c"]
    assert storage.job_set("s1").job_ids == ("a", "b")


def test_rebuilding_the_index_reproduces_every_job_status(storage, project, job_spec):
    pid = project.record.project_id
    storage.create_jobs([job_spec(job_id="a", project_id=pid),
                         job_spec(job_id="b", project_id=pid)])
    storage.append("a", "priority", route="cli", data={"priority": 3})
    before = storage.jobs()
    report = storage.rebuild_index()
    assert (report.projects, report.jobs, report.problems) == (1, 2, ())
    assert storage.jobs() == before


def test_a_corrupt_index_file_is_replaced_and_flagged_for_rebuild(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    (home / "index.sqlite3").write_bytes(b"this is not a database" * 100)
    store = FolderStorage(home / "index.sqlite3", home / "projects.json")
    assert store.index_stale is True
    store.close()


def test_rebuild_reports_a_missing_project_folder_and_continues(storage, project, tmp_path):
    other = storage.create_project("Other", tmp_path / "other", route="cli")
    shutil.rmtree(other.path)
    report = storage.rebuild_index()
    assert report.projects == 1
    assert report.problems == (f"project folder {other.path} is missing (registered as "
                               f"{other.record.project_id})",)


def test_rebuild_reports_a_job_with_a_corrupt_history_and_keeps_the_others(storage, project,
                                                                           job_spec):
    pid = project.record.project_id
    storage.create_jobs([job_spec(job_id="a", project_id=pid),
                         job_spec(job_id="b", project_id=pid)])
    with open(storage.job_path("a") / "events.jsonl", "ab") as fh:
        fh.write(b"garbage\n")
    report = storage.rebuild_index()
    assert report.jobs == 1 and len(report.problems) == 1
    assert "line 2 is not a valid event" in report.problems[0]
    assert [s.job_id for s, _ in storage.jobs()] == ["b"]
    with pytest.raises(CorruptJobHistory, match="line 2"):
        storage.status("a")


def test_a_moved_project_folder_is_found_again_by_registering_its_new_path(storage, project,
                                                                          tmp_path, job_spec):
    storage.create_jobs([job_spec(job_id="a", project_id=project.record.project_id)])
    moved = tmp_path / "moved"
    project.path.rename(moved)
    info = storage.register_project(moved)
    assert info.path == moved.resolve() and info.available
    assert storage.status("a").state == JobState.QUEUED


def test_an_index_write_failure_marks_the_index_stale_and_the_next_query_rebuilds_it(
    storage, project, job_spec, monkeypatch,
):
    spec = job_spec(project_id=project.record.project_id)
    storage.create_jobs([spec])

    def full(*args):
        raise sqlite3.OperationalError("database or disk is full")
    monkeypatch.setattr(storage.index, "upsert_job", full)
    storage.append(spec.job_id, "state", route="service", data={"state": "running"})
    assert storage.index_stale is True
    monkeypatch.undo()
    assert [st.state for _, st in storage.jobs()] == [JobState.RUNNING]
    assert storage.index_stale is False


def test_a_job_id_that_names_a_folder_is_not_found_without_reading_outside_the_jobs_folder(
        storage, project, tmp_path):
    outside = tmp_path / "elsewhere" / "jobs" / "x"
    outside.mkdir(parents=True)
    (outside / "job.json").write_text("{}", encoding="utf-8")
    with pytest.raises(NotFound, match="no job has the identifier"):
        storage.job_path("../../elsewhere/jobs/x")


def test_an_unreadable_job_record_names_its_file(storage, project, job_spec):
    from qchem_workbench.storage.base import CorruptRecord

    storage.create_jobs([job_spec(job_id="a", project_id=project.record.project_id)])
    (storage.job_path("a") / "job.json").write_text("{}", encoding="utf-8")
    storage.index_stale = True
    storage.index.reset()  # the index no longer holds the job, so its folder is read
    storage.index_stale = False
    with pytest.raises(CorruptRecord, match="job.json"):
        storage.spec("a")


def test_job_listings_newest_first_keep_the_order_of_jobs_submitted_together(
        storage, project, job_spec):
    pid = project.record.project_id
    early, late = job_spec().created_at, job_spec().created_at + timedelta(minutes=1)
    # One submission of three molecules: the same created_at, positions in listed order.
    storage.create_jobs([job_spec(job_id="z", project_id=pid, created_at=early, position=1.0),
                         job_spec(job_id="a", project_id=pid, created_at=early, position=1.001),
                         job_spec(job_id="m", project_id=pid, created_at=early, position=1.002)])
    storage.create_jobs([job_spec(job_id="c", project_id=pid, created_at=late, position=2.0)])
    assert [s.job_id for s, _ in storage.jobs(newest_first=True)] == ["c", "z", "a", "m"]
    assert storage.job_count(project_id=pid) == 4


def test_moving_a_job_in_its_queue_does_not_change_its_place_in_listings(storage, project,
                                                                        job_spec):
    pid = project.record.project_id
    storage.create_jobs([job_spec(job_id="z", project_id=pid, position=1.0),
                         job_spec(job_id="a", project_id=pid, position=1.001)])
    storage.append("a", "position", route="cli", data={"position": 0.0})
    assert [s.job_id for s, _ in storage.jobs(newest_first=True)] == ["z", "a"]

def test_a_full_disk_while_writing_the_set_file_leaves_none_of_the_submission(
    storage, project, job_spec, monkeypatch,
):
    from qchem_workbench.storage import folders
    from qchem_workbench.storage.base import StorageFull

    pid = project.record.project_id
    real = folders.write_new_text

    def full_for_sets(path, text):
        if path.parent.name == "sets":
            raise StorageFull("the disk is full")
        return real(path, text)

    monkeypatch.setattr(folders, "write_new_text", full_for_sets)
    with pytest.raises(StorageFull):
        storage.create_jobs([job_spec(job_id="a", project_id=pid, set_id="s1"),
                             job_spec(job_id="b", project_id=pid, set_id="s1")],
                            JobSetRecord(set_id="s1", project_id=pid, name="pair",
                                         created_at=FIXED_TIME, route="cli",
                                         job_ids=("a", "b")))
    assert storage.jobs() == []
    assert sorted(p.name for p in (project.path / "jobs").iterdir()) == []
    assert sorted(p.name for p in (project.path / "sets").iterdir()) == []
    assert storage.rebuild_index().jobs == 0


def test_a_full_disk_while_writing_the_second_job_leaves_none_of_the_submission(
    storage, project, job_spec, monkeypatch,
):
    from qchem_workbench.storage import folders
    from qchem_workbench.storage.base import StorageFull

    pid = project.record.project_id
    real = folders.append_event
    calls = []

    def full_on_second(path, event):
        calls.append(path)
        if len(calls) == 2:
            raise StorageFull("the disk is full")
        return real(path, event)

    monkeypatch.setattr(folders, "append_event", full_on_second)
    with pytest.raises(StorageFull):
        storage.create_jobs([job_spec(job_id="a", project_id=pid),
                             job_spec(job_id="b", project_id=pid)])
    assert storage.jobs() == []
    assert list((project.path / "jobs").iterdir()) == []


def test_rebuild_reports_a_job_whose_event_data_is_malformed_and_keeps_the_others(
    storage, project, job_spec,
):
    pid = project.record.project_id
    storage.create_jobs([job_spec(job_id="a", project_id=pid),
                         job_spec(job_id="b", project_id=pid)])
    with open(storage.job_path("a") / "events.jsonl", "ab") as fh:
        fh.write(b'{"seq": 1, "at": "2026-11-23T12:00:00Z", "kind": "priority", '
                 b'"route": "cli", "data": {"priority": null}}\n')
    report = storage.rebuild_index()
    assert report.jobs == 1 and len(report.problems) == 1
    assert "event 1 (priority) has malformed data: TypeError" in report.problems[0]
    assert [s.job_id for s, _ in storage.jobs()] == ["b"]
