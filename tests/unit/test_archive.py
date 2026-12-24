import io
import json
import os
import threading
import time
import zipfile
from datetime import UTC, datetime

import pytest

from qchem_workbench.api.downloads import MAX_OUTSTANDING, TTL_SECONDS, DownloadTokens
from qchem_workbench.core.bundle import EngineImage
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import Orbitals, Provenance, Result, write_result
from qchem_workbench.storage import archive as module
from qchem_workbench.storage.archive import (
    ArchiveAborted,
    ArchiveChanged,
    ArchiveRefused,
    ArchiveTooLarge,
    export_project,
    is_safe_member,
    plan_export,
    stream_export,
    write_export,
)

WATER = Molecule.from_xyz("O 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692", name="water")
AT = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)


def _result(job_id: str) -> Result:
    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="hf", basis="def2-svp",
                                      device="cpu"))
    prov = Provenance(workbench_version="0.1.0", engine_versions={"pyscf": "2.15.1"},
                      image=EngineImage(reference="qcw-engine:0.1.0",
                                        digest="sha256:" + "a" * 64),
                      task=Task.SINGLE_POINT, settings=calc.settings, device="cpu", gpu=None,
                      gpu_mode=None, molecule_hash=WATER.content_hash, target="local",
                      route="interface", actor=None, started_at=AT, finished_at=AT)
    return Result(result_id=f"r-{job_id}", job_id=job_id, status="completed", energy_hartree=-75.98,
                  final_molecule=WATER, orbitals=Orbitals(homo_hartree=-0.5, lumo_hartree=0.1),
                  scf_converged=True, provenance=prov)


def _project(tmp_path):
    root = tmp_path / "thesis-chapter-3"
    (root / "sets").mkdir(parents=True)
    (root / "project.json").write_text('{"name": "Thesis chapter 3"}')
    for job_id, name in (("job-1", "water"), ("job-2", "water again")):
        job = root / "jobs" / job_id
        (job / "bundle" / "output").mkdir(parents=True)
        (job / "job.json").write_text(json.dumps({"name": name}))
        (job / "events.jsonl").write_text('{"seq": 0}\n')
    write_result(root / "jobs" / "job-1" / "bundle" / "output" / "result.json", _result("job-1"))
    (root / "jobs" / ".tmp-job-3").mkdir()
    (root / "jobs" / ".tmp-job-3" / "job.json").write_text("{}")
    return root


def _export(root, **options):
    out = io.BytesIO()
    report = export_project(root, out, **options)
    return report, zipfile.ZipFile(out)


def test_the_archive_holds_the_project_folder_and_its_methods_paragraphs(tmp_path):
    report, archive = _export(_project(tmp_path))
    assert sorted(archive.namelist()) == [
        "thesis-chapter-3/METHODS.md", "thesis-chapter-3/README.txt",
        "thesis-chapter-3/jobs/job-1/bundle/output/result.json",
        "thesis-chapter-3/jobs/job-1/events.jsonl", "thesis-chapter-3/jobs/job-1/job.json",
        "thesis-chapter-3/jobs/job-2/events.jsonl", "thesis-chapter-3/jobs/job-2/job.json",
        "thesis-chapter-3/project.json"]
    assert (report.files, report.results) == (6, 1)


def test_the_archive_includes_the_measured_peaks_saved_with_a_job(tmp_path):
    from qchem_workbench.storage.annotations import IrAnnotations, IrAnnotationStore, Peak

    root = _project(tmp_path)
    IrAnnotationStore(root / "jobs" / "job-1").save(
        IrAnnotations(peaks=[Peak(wavenumber=1715, label="C=O", intensity="s")]))
    _, archive = _export(root)
    saved = json.loads(archive.read("thesis-chapter-3/jobs/job-1/researcher/ir.json"))
    assert saved["peaks"] == [{"wavenumber": 1715.0, "label": "C=O", "intensity": "s"}]


def test_the_methods_document_names_each_job_and_states_the_gas_phase(tmp_path):
    _, archive = _export(_project(tmp_path))
    methods = archive.read("thesis-chapter-3/METHODS.md").decode()
    assert methods.startswith("# Methods\n\nAll results are gas-phase values.\n")
    assert ("## water (job job-1)\n\nAll calculations are gas-phase calculations performed "
            "with PySCF 2.15.1") in methods
    assert ("References:\n\n1. Q. Sun et al., Recent developments in the PySCF program "
            "package") in methods


def test_unfinished_temporary_folders_are_left_out(tmp_path):
    _, archive = _export(_project(tmp_path))
    assert not any(".tmp-" in n for n in archive.namelist())


def test_files_outside_the_project_layout_are_not_archived(tmp_path):
    root = _project(tmp_path)
    (root / "notes.txt").write_text("private notes")
    (root / "token").write_text("secret")
    (root / "jobs" / "stray.txt").write_text("not a job")
    _, archive = _export(root)
    assert not any(n.endswith(("notes.txt", "token", "stray.txt")) for n in archive.namelist())


def test_credentials_and_sign_in_files_inside_a_job_folder_are_never_archived(tmp_path):
    root = _project(tmp_path)
    bundle = root / "jobs" / "job-1" / "bundle"
    for name in ("token", "id_ed25519", "server.pem", ".env", "signin-abc.html",
                 "service.json", "settings.json", "Credentials.json"):
        (bundle / name).write_text("secret")
    _, archive = _export(root)
    assert not any(n.rsplit("/", 1)[-1] in {"token", "id_ed25519", "server.pem", ".env",
                                            "signin-abc.html", "service.json", "settings.json",
                                            "Credentials.json"} for n in archive.namelist())
    assert b"secret" not in b"".join(archive.read(n) for n in archive.namelist())


def test_a_project_folder_that_holds_the_services_data_folder_is_refused(tmp_path):
    root = _project(tmp_path)
    home = root / "service-data"
    home.mkdir()
    with pytest.raises(ArchiveRefused, match="service's own data"):
        _export(root, protected=[home])
    with pytest.raises(ArchiveRefused, match="service's own data"):
        _export(home, protected=[home])


def test_a_link_to_a_file_outside_the_project_is_not_followed(tmp_path):
    root = _project(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("outside secret")
    link = root / "jobs" / "job-2" / "link.txt"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("this system does not allow symbolic links here")
    _, archive = _export(root)
    assert not any(n.endswith("link.txt") for n in archive.namelist())
    assert b"outside secret" not in b"".join(archive.read(n) for n in archive.namelist())


def test_a_linked_job_folder_is_not_followed(tmp_path):
    root = _project(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    (elsewhere / "bundle").mkdir(parents=True)
    (elsewhere / "job.json").write_text("{}")
    try:
        (root / "jobs" / "job-9").symlink_to(elsewhere, target_is_directory=True)
    except OSError:
        pytest.skip("this system does not allow symbolic links here")
    _, archive = _export(root)
    assert not any("job-9" in n for n in archive.namelist())


def test_a_job_folder_whose_name_is_not_a_plain_id_is_left_out(tmp_path):
    root = _project(tmp_path)
    (root / "jobs" / "bad name").mkdir()
    (root / "jobs" / "bad name" / "job.json").write_text("{}")
    _, archive = _export(root)
    assert not any("bad name" in n for n in archive.namelist())


def test_every_member_name_is_a_relative_path_inside_the_project_folder(tmp_path):
    _, archive = _export(_project(tmp_path))
    assert all(is_safe_member(n, "thesis-chapter-3") for n in archive.namelist())


@pytest.mark.parametrize("name", ["../x", "/etc/passwd", "C:/x", "thesis-chapter-3/../x",
                                  "thesis-chapter-3\\x", "other/x", "thesis-chapter-3/a/../../x",
                                  "thesis-chapter-3/"])
def test_a_member_name_that_escapes_the_project_folder_is_not_safe(name):
    assert not is_safe_member(name, "thesis-chapter-3")


def test_a_project_larger_than_the_size_limit_is_refused_with_its_size(tmp_path):
    root = _project(tmp_path)
    (root / "jobs" / "job-2" / "bundle" / "output" / "big.dat").write_bytes(b"x" * 5000)
    with pytest.raises(ArchiveTooLarge, match="limit of 1000 bytes"):
        _export(root, max_bytes=1000)


def test_a_result_that_cannot_be_read_is_named_in_the_methods_document_and_does_not_stop_the_export(
        tmp_path):
    root = _project(tmp_path)
    (root / "jobs" / "job-2" / "bundle" / "output" / "result.json").write_text("{not json")
    _, archive = _export(root)
    methods = archive.read("thesis-chapter-3/METHODS.md").decode()
    assert "## water again (job job-2)\n\nThe result file could not be read" in methods


def test_a_junction_to_a_folder_outside_the_project_is_not_followed(tmp_path):
    import subprocess
    import sys

    if sys.platform != "win32":
        pytest.skip("junctions exist only on Windows")
    root = _project(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "job.json").write_text("outside secret")
    made = subprocess.run(["cmd", "/c", "mklink", "/J", str(root / "jobs" / "job-8"),
                           str(elsewhere)], capture_output=True)
    if made.returncode != 0:
        pytest.skip("the junction could not be created")
    _, archive = _export(root)
    assert not any("job-8" in n for n in archive.namelist())
    assert b"outside secret" not in b"".join(archive.read(n) for n in archive.namelist())


# Review fixes: links in any path component, hard links, swapped files, odd names and dates ---

import shutil  # noqa: E402


def _junction(link, target):
    """A directory junction on Windows (no privilege needed), a symbolic link elsewhere."""
    import subprocess
    import sys

    if sys.platform == "win32":
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                              capture_output=True)
        if made.returncode != 0:
            pytest.skip("the junction could not be created")
    else:
        link.symlink_to(target, target_is_directory=True)


def _outside_job(tmp_path):
    """A folder outside the project that holds a finished result, as a job's bundle would."""
    outside = tmp_path / "outside"
    (outside / "output").mkdir(parents=True)
    write_result(outside / "output" / "result.json", _result("job-2"))
    (outside / "output" / "notes.txt").write_text("outside secret")
    return outside


def test_a_linked_bundle_folder_is_neither_archived_nor_read_for_the_methods_document(tmp_path):
    root = _project(tmp_path)
    outside = _outside_job(tmp_path)
    bundle = root / "jobs" / "job-2" / "bundle"
    shutil.rmtree(bundle)
    _junction(bundle, outside)
    _, archive = _export(root)
    names = archive.namelist()
    assert not any("job-2/bundle" in n for n in names)
    methods = archive.read("thesis-chapter-3/METHODS.md").decode()
    assert ("## water again (job job-2)\n\nThe result file could not be read: it is not a plain "
            "file.") in methods
    assert "gas-phase calculations performed" not in methods.split("## water again")[1]
    assert b"outside secret" not in b"".join(archive.read(n) for n in names)


def test_a_linked_output_folder_inside_a_real_bundle_is_not_read_for_the_methods_document(
        tmp_path):
    root = _project(tmp_path)
    outside = _outside_job(tmp_path)
    bundle = root / "jobs" / "job-2" / "bundle"
    (bundle / "output").rmdir()
    _junction(bundle / "output", outside / "output")
    _, archive = _export(root)
    methods = archive.read("thesis-chapter-3/METHODS.md").decode()
    assert "The result file could not be read: it is not a plain file." in methods
    assert not any(n.endswith("notes.txt") or "job-2/bundle/output" in n
                   for n in archive.namelist())


def test_a_hard_linked_job_file_is_not_archived_and_not_read_for_the_job_name(tmp_path):
    import os

    root = _project(tmp_path)
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps({"name": "from outside"}))
    job_json = root / "jobs" / "job-2" / "job.json"
    job_json.unlink()
    os.link(outside, job_json)
    (root / "jobs" / "job-2" / "bundle" / "output" / "result.json").write_text("{not json")
    _, archive = _export(root)
    assert "thesis-chapter-3/jobs/job-2/job.json" not in archive.namelist()
    methods = archive.read("thesis-chapter-3/METHODS.md").decode()
    assert "## job-2 (job job-2)" in methods and "from outside" not in methods


def test_a_hard_link_to_a_file_outside_the_project_is_skipped(tmp_path):
    import os

    root = _project(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("outside secret")
    os.link(outside, root / "jobs" / "job-2" / "linked.txt")
    report, archive = _export(root)
    assert not any(n.endswith("linked.txt") for n in archive.namelist())
    assert b"outside secret" not in b"".join(archive.read(n) for n in archive.namelist())
    assert report.files == 6


def test_a_file_that_is_not_the_one_that_was_listed_is_skipped_and_counted(tmp_path, monkeypatch):
    from dataclasses import replace

    from qchem_workbench.storage import archive as module

    root = _project(tmp_path)
    real = module.project_files

    def swapped(project_path):
        listed = real(project_path)
        # the listing found another file (another device and inode) under the name events.jsonl
        return [replace(f, identity=(f.identity[0], f.identity[1] + 1))
                if f.inside.endswith("job-1/events.jsonl") else f for f in listed]

    monkeypatch.setattr(module, "project_files", swapped)
    report, archive = _export(root)
    assert "thesis-chapter-3/jobs/job-1/events.jsonl" not in archive.namelist()
    assert (report.files, report.skipped) == (5, 1)


def test_a_file_dated_before_1980_is_archived_with_the_date_1980_01_01(tmp_path):
    import os

    root = _project(tmp_path)
    old = root / "jobs" / "job-1" / "events.jsonl"
    os.utime(old, (0, 0))
    _, archive = _export(root)
    info = archive.getinfo("thesis-chapter-3/jobs/job-1/events.jsonl")
    assert info.date_time == (1980, 1, 1, 0, 0, 0)
    assert archive.read(info.filename).strip() == b'{"seq": 0}'


def test_file_names_a_zip_cannot_hold_safely_are_stored_under_cleaned_names_and_listed(
        tmp_path, monkeypatch):
    from dataclasses import replace

    from qchem_workbench.storage import archive as module

    root = _project(tmp_path)
    bundle = root / "jobs" / "job-1" / "bundle"
    (bundle / "plain.txt").write_text("one")
    (bundle / "second.txt").write_text("two")
    (bundle / "third.txt").write_text("three")
    real = module.project_files
    odd = {"plain.txt": "jobs/job-1/bundle/a:b.txt",
           "second.txt": "jobs/job-1/bundle/a" + chr(0xdcff) + "b.txt",
           "third.txt": "jobs/job-1/bundle/a_b.txt"}

    def renamed(project_path):
        return [replace(f, inside=odd[f.path.name]) if f.path.name in odd else f
                for f in real(project_path)]

    monkeypatch.setattr(module, "project_files", renamed)
    report, archive = _export(root)
    names = archive.namelist()
    assert "thesis-chapter-3/jobs/job-1/bundle/a_b.txt" in names
    assert "thesis-chapter-3/jobs/job-1/bundle/a_b_2.txt" in names
    assert "thesis-chapter-3/jobs/job-1/bundle/a_b_3.txt" in names
    assert all(is_safe_member(n, "thesis-chapter-3") for n in names)
    methods = archive.read("thesis-chapter-3/METHODS.md").decode()
    assert "## Files stored under another name" in methods
    assert "- 'jobs/job-1/bundle/a:b.txt' is stored as jobs/job-1/bundle/a_b.txt" in methods
    assert "is stored as jobs/job-1/bundle/a_b_2.txt" in methods
    assert report.skipped == 0


def test_cleaning_a_name_part_replaces_each_unsafe_character_with_an_underscore():
    from qchem_workbench.storage.archive import clean_part

    assert clean_part("a:b") == "a_b" and clean_part("a\\b") == "a_b"
    assert clean_part("a\x00b\x1fc") == "a_b_c" and clean_part("a" + chr(0xdcff) + "b") == "a_b"
    assert clean_part("fine-name_1.txt") == "fine-name_1.txt" and clean_part("") == "_"


def test_an_unsafe_name_is_never_the_reason_the_whole_export_is_refused(tmp_path, monkeypatch):
    from dataclasses import replace

    from qchem_workbench.storage import archive as module

    root = _project(tmp_path)
    real = module.project_files
    monkeypatch.setattr(module, "project_files", lambda p: [
        replace(f, inside=f.inside.replace("job.json", "jo:b.json")) for f in real(p)])
    _, archive = _export(root)
    assert "thesis-chapter-3/jobs/job-1/jo_b.json" in archive.namelist()


# Streaming, plans, download tokens ---------------------------------------------------------

def read_all(stream):
    return b"".join(stream)


def test_an_archive_is_streamed_as_chunks_that_make_a_valid_zip(tmp_path):
    root = _project(tmp_path)
    plan = plan_export(root)
    data = read_all(stream_export(plan))
    archive = zipfile.ZipFile(io.BytesIO(data))
    assert archive.testzip() is None
    assert sorted(archive.namelist())[0] == "thesis-chapter-3/METHODS.md"
    assert plan.files == 6 and plan.skipped == ()


def test_the_first_chunk_is_ready_before_the_whole_archive_is_written(tmp_path):
    root = _project(tmp_path)
    big = root / "jobs" / "job-2" / "bundle" / "output" / "big.dat"
    big.write_bytes(os.urandom(3 * 1024 * 1024))  # incompressible: the stream must carry 3 MiB
    pipe = module._ChunkPipe(chunk=64 * 1024, depth=2)
    stream = iter(stream_export(plan_export(root), pipe=pipe))
    first = next(stream)
    assert len(first) == 64 * 1024
    assert pipe._queue.maxsize == 2  # bounded: the writer waits for the reader
    rest = first + read_all(stream)
    assert zipfile.ZipFile(io.BytesIO(rest)).testzip() is None


def test_closing_the_stream_stops_the_writer_and_runs_the_done_callback(tmp_path):
    root = _project(tmp_path)
    big = root / "jobs" / "job-2" / "bundle" / "output" / "big.dat"
    big.write_bytes(os.urandom(4 * 1024 * 1024))
    done = threading.Event()
    pipe = module._ChunkPipe(chunk=64 * 1024, depth=1)
    stream = iter(stream_export(plan_export(root), on_done=done.set, pipe=pipe))
    next(stream)
    stream.close()  # the browser went away
    assert done.wait(timeout=10) and pipe.cancelled is True


def test_a_writer_nobody_reads_gives_up_after_the_idle_time(tmp_path):
    root = _project(tmp_path)
    big = root / "jobs" / "job-2" / "bundle" / "output" / "big.dat"
    big.write_bytes(os.urandom(4 * 1024 * 1024))
    done = threading.Event()
    pipe = module._ChunkPipe(chunk=64 * 1024, depth=1, idle_seconds=0.3)
    stream = iter(stream_export(plan_export(root), on_done=done.set, pipe=pipe))
    next(stream)  # one chunk is read, then the reader stops
    assert done.wait(timeout=10) and pipe.cancelled is True


def test_a_file_changed_after_the_plan_ends_the_stream_with_an_error_not_a_short_archive(
        tmp_path):
    root = _project(tmp_path)
    plan = plan_export(root)
    victim = root / "jobs" / "job-1" / "events.jsonl"
    other = root / "other.txt"
    other.write_text("replaced")
    os.replace(other, victim)  # another file under the same name, so another inode
    stream = stream_export(plan)
    with pytest.raises(ArchiveChanged,
                       match="events.jsonl changed while the archive was being written"):
        read_all(stream)


def test_a_plan_reports_the_files_left_out_before_anything_is_written(tmp_path):
    root = _project(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("outside")
    os.link(outside, root / "jobs" / "job-2" / "linked.txt")
    plan = plan_export(root)
    assert plan.skipped == ("jobs/job-2/linked.txt",) and plan.files == 6
    out = io.BytesIO()
    report = write_export(plan, out)
    assert (report.files, report.skipped) == (6, 1)
    methods = zipfile.ZipFile(out).read("thesis-chapter-3/METHODS.md").decode()
    assert ("## Files left out\n\nThese files are not in the archive because they are not plain "
            "files, can be reached under a second name (hard links), or were swapped for another "
            "file while the archive was planned, or are in a script job's output/files folder "
            "without being a file its result lists with a matching size and SHA-256:\n\n"
            "- jobs/job-2/linked.txt\n") in methods


def test_a_result_with_its_temporary_file_as_a_second_name_is_archived_after_a_crash(tmp_path):
    root = _project(tmp_path)
    output = root / "jobs" / "job-1" / "bundle" / "output"
    os.link(output / "result.json", output / "tmpab12cd.tmp")  # write_result crashed before unlink
    plan = plan_export(root)
    names = [name for _, name in plan.entries]
    assert "thesis-chapter-3/jobs/job-1/bundle/output/result.json" in names
    assert not any(name.endswith(".tmp") for name in names)
    assert plan.skipped == ("jobs/job-1/bundle/output/tmpab12cd.tmp",)
    methods = zipfile.ZipFile(io.BytesIO(read_all(stream_export(plan)))).read(
        "thesis-chapter-3/METHODS.md").decode()
    assert "## water (job job-1)" in methods and "gas-phase calculations" in methods


def test_only_result_json_may_have_a_temporary_twin(tmp_path):
    root = _project(tmp_path)
    output = root / "jobs" / "job-1" / "bundle" / "output"
    other = output / "notes.json"
    other.write_text("{}")
    os.link(other, output / "tmpzz.tmp")
    skipped = plan_export(root).skipped
    assert "jobs/job-1/bundle/output/notes.json" in skipped
    third = output / "result.json"
    os.link(third, tmp_path / "elsewhere.json")  # a second name outside the folder is not a twin
    assert "jobs/job-1/bundle/output/result.json" in plan_export(root).skipped


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_a_download_token_works_once_and_for_sixty_seconds():
    clock = Clock()
    tokens = DownloadTokens(clock=clock)
    first = tokens.issue("prj-1")
    assert len(first) >= 43 and TTL_SECONDS == 60.0 and tokens.ttl == 60
    assert tokens.redeem(first) == "prj-1"
    assert tokens.redeem(first) is None  # used
    late = tokens.issue("prj-2")
    clock.now += 60.0
    assert tokens.redeem(late) is None  # expired
    assert [tokens.redeem(t) for t in ("", None, "guess")] == [None, None, None]


def test_at_most_sixteen_download_tokens_are_outstanding_and_the_oldest_go_first():
    tokens = DownloadTokens()
    issued = [tokens.issue(f"prj-{i}") for i in range(MAX_OUTSTANDING + 2)]
    assert MAX_OUTSTANDING == 16
    assert tokens.redeem(issued[0]) is None and tokens.redeem(issued[1]) is None
    assert tokens.redeem(issued[2]) == "prj-2" and tokens.redeem(issued[-1]) == "prj-17"


def test_the_timer_of_a_streamed_archive_is_the_one_in_the_module():
    assert (module.STREAM_CHUNK, module.STREAM_DEPTH, module.STREAM_IDLE_SECONDS) == (
        1024 * 1024, 4, 120.0)
    assert json.dumps({"ok": time.monotonic() > 0}) == '{"ok": true}'


def _fill(pipe, megabytes, errors):
    try:
        for _ in range(megabytes):
            pipe.write(os.urandom(64 * 1024))
        pipe.finish()
    except BaseException as error:  # the writer's thread reports like stream_export does
        pipe.finish(error)
        errors.append(error)


def test_a_reader_that_pauses_past_the_idle_time_then_resumes_gets_an_error_not_a_hang():
    pipe = module._ChunkPipe(chunk=64 * 1024, depth=1, idle_seconds=0.3)
    errors: list = []
    writer = threading.Thread(target=_fill, args=(pipe, 40, errors), daemon=True)
    writer.start()
    assert len(pipe.next_chunk()) == 64 * 1024
    time.sleep(1.0)  # the reader holds a chunk for more than the idle time
    outcome: list = []

    def resume():
        try:
            while pipe.next_chunk() is not None:
                pass
            outcome.append("complete")
        except ArchiveAborted as stopped:
            outcome.append(str(stopped))

    reader = threading.Thread(target=resume, daemon=True)
    reader.start()
    reader.join(timeout=10)
    writer.join(timeout=10)
    assert not reader.is_alive() and not writer.is_alive()
    assert outcome == ["the archive was stopped: the download did not read it for 0.3 seconds"]


def test_a_slow_writer_does_not_make_a_waiting_reader_look_idle():
    pipe = module._ChunkPipe(chunk=4, depth=1, idle_seconds=0.3)

    def slow_writer():
        pipe.write(b"abcd")
        time.sleep(1.0)  # longer than the idle time, and the reader is waiting the whole while
        pipe.write(b"efgh")
        pipe.finish()

    writer = threading.Thread(target=slow_writer, daemon=True)
    writer.start()
    assert pipe.next_chunk() == b"abcd"
    assert pipe.next_chunk() == b"efgh"  # waited about a second for it
    assert pipe.next_chunk() is None
    writer.join(timeout=5)
    assert pipe.cancelled is False


def test_a_writer_that_fails_ends_a_waiting_reader_with_its_error():
    pipe = module._ChunkPipe(chunk=4, depth=1)
    threading.Timer(0.3, pipe.finish, args=(ArchiveChanged("a.txt changed"),)).start()
    with pytest.raises(ArchiveChanged, match="a.txt changed"):
        pipe.next_chunk()


def test_a_stream_nobody_iterates_starts_no_writer_and_gives_its_slot_back_when_closed(tmp_path):
    root = _project(tmp_path)
    done = threading.Event()
    stream = stream_export(plan_export(root), on_done=done.set)
    assert stream.writer is None and not done.is_set()
    stream.close()
    stream.close()
    assert done.is_set() and stream.writer is None


def test_the_methods_document_of_a_failed_uv_vis_step_says_so_and_keeps_its_methods(tmp_path):
    from qchem_workbench.core.result import Failure

    root = _project(tmp_path)
    kept = _result("job-2").model_copy(update={
        "status": "failed", "failure": Failure(reason="excited_states_not_converged",
                                               message="3 of 5 excited states converged")})
    write_result(root / "jobs" / "job-2" / "bundle" / "output" / "result.json", kept)
    report, archive = _export(root)
    methods = archive.read("thesis-chapter-3/METHODS.md").decode()
    assert report.results == 2
    assert ("## water again (job job-2)\n\nThe UV-Vis step of this job failed; the ground-state "
            "results are complete and are included.\n\nAll calculations are gas-phase") in methods


# A script job in the project archive ---------------------------------------------------------

CUSTOM_NOTE = "Your own scripts are unvalidated. Please check your work."


def _script_project(tmp_path, files=None):
    """The project of _project with a finished script job job-3 ("scan"), which ran run.py with
    the input a.csv and whose result lists out.txt ("abc"); `files` replaces what its
    output/files folder holds."""
    from helpers import script_result

    root = _project(tmp_path)
    job = root / "jobs" / "job-3"
    (job / "bundle" / "output" / "files").mkdir(parents=True)
    (job / "job.json").write_text(json.dumps({"name": "scan"}))
    (job / "events.jsonl").write_text('{"seq": 0}\n')
    (job / "script-inputs").mkdir()
    (job / "script-inputs" / "a.csv").write_bytes(b"1,2\n")
    (job / "bundle" / "output" / "script.log").write_bytes(b"finished\n")
    for path, data in (files if files is not None else {"out.txt": b"abc"}).items():
        (job / "bundle" / "output" / "files" / path).write_bytes(data)
    write_result(job / "bundle" / "output" / "result.json", script_result(job_id="job-3"))
    return root


def _job_3(archive):
    return sorted(n.removeprefix("thesis-chapter-3/jobs/job-3/") for n in archive.namelist()
                  if "/job-3/" in n)


def test_the_archive_holds_a_script_jobs_inputs_log_and_the_output_files_its_result_lists(
        tmp_path):
    report, archive = _export(_script_project(tmp_path, {"out.txt": b"abc", "stray.txt": b"x"}))
    assert _job_3(archive) == [
        "bundle/output/files/out.txt", "bundle/output/result.json", "bundle/output/script.log",
        "events.jsonl", "job.json", "script-inputs/a.csv"]
    assert (report.results, report.skipped) == (2, 1)
    assert "- jobs/job-3/bundle/output/files/stray.txt" in archive.read(
        "thesis-chapter-3/METHODS.md").decode()


def test_a_listed_output_file_that_no_longer_matches_its_record_is_left_out_of_the_archive(
        tmp_path):
    _, archive = _export(_script_project(tmp_path, {"out.txt": b"abd"}))
    assert "bundle/output/files/out.txt" not in _job_3(archive)


def test_a_symlink_in_place_of_a_listed_output_file_is_not_followed_by_the_archive(tmp_path):
    root = _script_project(tmp_path, {})
    secret = tmp_path / "secret.txt"
    secret.write_bytes(b"abc")  # the size and SHA-256 the result records for out.txt
    try:
        (root / "jobs" / "job-3" / "bundle" / "output" / "files" / "out.txt").symlink_to(secret)
    except OSError:
        pytest.skip("this system does not allow symbolic links here")
    _, archive = _export(root)
    assert "bundle/output/files/out.txt" not in _job_3(archive)


def test_a_listed_output_file_rewritten_after_the_plan_stops_the_archive(tmp_path):
    root = _script_project(tmp_path)
    plan = plan_export(root)
    (root / "jobs" / "job-3" / "bundle" / "output" / "files" / "out.txt").write_bytes(b"abd")
    with pytest.raises(ArchiveChanged, match="out.txt"):
        write_export(plan, io.BytesIO())


def test_the_methods_document_labels_a_script_result_with_its_notes_and_methods_sentence(
        tmp_path):
    _, archive = _export(_script_project(tmp_path))
    methods = archive.read("thesis-chapter-3/METHODS.md").decode()
    assert methods.startswith(
        "# Methods\n\nAll results of preset calculations are gas-phase values. Script results "
        "are labelled \"Computed by your script\": the workbench checks no method, basis set "
        "or number in a script.\n")
    assert ("## scan (job job-3)\n\nComputed by your script.\nWarning: " + CUSTOM_NOTE + "\n\n"
            "The calculation was run with a researcher-supplied Python script (run.py, SHA-256 "
            "cc42155088fc)") in methods
