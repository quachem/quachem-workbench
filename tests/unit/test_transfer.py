import io
import shutil
import subprocess
import tarfile

import pytest

from qchem_workbench.remote.transfer import (
    StageOutRefused,
    pack_stage_in,
    read_state,
    unpack_stage_out,
)


def _tar(members):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as archive:
        for name, data, kind in members:
            info = tarfile.TarInfo(name)
            if kind == "dir":
                info.type = tarfile.DIRTYPE
                archive.addfile(info)
            elif kind == "symlink":
                info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
                archive.addfile(info)
            else:
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def test_the_stage_in_archive_holds_the_files_and_the_empty_output_and_state_folders():
    data = pack_stage_in({"bundle.json": (b"{}", 0o644), "job.sh": (b"#!/bin/sh\n", 0o755)})
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        listed = [(m.name, m.type, m.mode) for m in archive.getmembers()]
    assert listed == [("output", tarfile.DIRTYPE, 0o755), ("qcw-state", tarfile.DIRTYPE, 0o755),
                      ("bundle.json", tarfile.REGTYPE, 0o644),
                      ("job.sh", tarfile.REGTYPE, 0o755)]


def test_a_script_jobs_nested_files_extract_into_their_folders_with_tar(tmp_path):
    files = {"bundle.json": (b"{}", 0o644), "script/run.py": (b"print(1)\n", 0o644),
             "inputs/a.csv": (b"x\n", 0o644),
             "structure/structure.xyz": (b"1\n\nH 0 0 0\n", 0o644)}
    data = pack_stage_in(files)
    tar = shutil.which("tar")
    if tar is None:
        pytest.skip("needs a tar command, as the remote host runs it")
    subprocess.run([tar, "-xf", "-", "-C", "."], input=data, check=True, cwd=tmp_path)
    assert ({p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()},
            (tmp_path / "script" / "run.py").read_bytes(), (tmp_path / "output").is_dir()) == (
        set(files), b"print(1)\n", True)


def test_stage_out_extracts_only_the_output_and_state_folders(tmp_path):
    data = _tar([("output", b"", "dir"), ("output/result.json", b"{}", "file"),
                 ("qcw-state/exit_code", b"0\n", "file"), ("bundle.json", b"x", "file")])
    assert unpack_stage_out(data, tmp_path) == ["output/result.json", "qcw-state/exit_code"]
    assert (tmp_path / "output" / "result.json").read_bytes() == b"{}"
    assert not (tmp_path / "bundle.json").exists()


@pytest.mark.parametrize("member", [("output/../../evil", b"x", "file"),
                                    ("/output/abs", b"x", "file"),
                                    ("output/link", b"", "symlink")])
def test_stage_out_refuses_a_member_that_could_write_outside_the_job_folder(tmp_path, member):
    with pytest.raises(StageOutRefused):
        unpack_stage_out(_tar([member]), tmp_path)


def test_stage_out_refuses_an_archive_larger_than_the_limit(tmp_path):
    data = _tar([("output/big", b"x" * 2048, "file")])
    with pytest.raises(StageOutRefused, match="limit of 1024 bytes"):
        unpack_stage_out(data, tmp_path, max_bytes=1024)


def test_the_state_files_read_as_text_without_their_newlines(tmp_path):
    (tmp_path / "qcw-state").mkdir()
    (tmp_path / "qcw-state" / "exit_code").write_text("2\n", encoding="utf-8")
    (tmp_path / "qcw-state" / "started_at").write_text("2026-11-25T03:00:00Z\n", encoding="utf-8")
    assert read_state(tmp_path) == {"exit_code": "2", "started_at": "2026-11-25T03:00:00Z"}


# Archive extraction: literal malicious archives ------------------------------------------------

def _special(name, kind, **fields):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as archive:
        info = tarfile.TarInfo(name)
        info.type = kind
        for key, value in fields.items():
            setattr(info, key, value)
        archive.addfile(info)
    return buf.getvalue()


@pytest.mark.parametrize("name", ["/etc/cron.d/evil", "output/../../evil", "../evil",
                                  r"output\..\evil", "C:/Windows/evil"])
def test_stage_out_refuses_absolute_parent_and_drive_paths_even_outside_output(tmp_path, name):
    with pytest.raises(StageOutRefused, match="plain relative path"):
        unpack_stage_out(_tar([(name, b"x", "file")]), tmp_path)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("kind, fields", [
    (tarfile.SYMTYPE, {"linkname": "../../etc/passwd"}),
    (tarfile.SYMTYPE, {"linkname": "/etc/passwd"}),
    (tarfile.LNKTYPE, {"linkname": "/etc/passwd"}),
    (tarfile.LNKTYPE, {"linkname": "output/result.json"}),
    (tarfile.CHRTYPE, {"devmajor": 1, "devminor": 3}),
    (tarfile.BLKTYPE, {"devmajor": 8, "devminor": 0}),
    (tarfile.FIFOTYPE, {}),
])
def test_stage_out_refuses_links_device_files_and_pipes(tmp_path, kind, fields):
    with pytest.raises(StageOutRefused, match="not a file or a folder"):
        unpack_stage_out(_special("output/x", kind, **fields), tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_stage_out_refuses_a_link_in_a_folder_that_would_not_be_extracted(tmp_path):
    with pytest.raises(StageOutRefused, match="not a file or a folder"):
        unpack_stage_out(_special("elsewhere/link", tarfile.SYMTYPE, linkname="/etc"), tmp_path)


@pytest.mark.parametrize("mode", [0o4755, 0o2755, 0o1777])
def test_stage_out_refuses_setuid_setgid_and_sticky_modes(tmp_path, mode):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as archive:
        info = tarfile.TarInfo("output/tool")
        info.size, info.mode = 1, mode
        archive.addfile(info, io.BytesIO(b"x"))
    with pytest.raises(StageOutRefused, match="mode"):
        unpack_stage_out(buf.getvalue(), tmp_path)


def test_stage_out_refuses_an_archive_with_too_many_members(tmp_path):
    data = _tar([(f"output/f{i}", b"", "file") for i in range(6)])
    with pytest.raises(StageOutRefused, match="more than the limit of 5 members"):
        unpack_stage_out(data, tmp_path, max_members=5)


def test_stage_out_refuses_an_archive_that_is_not_a_tar(tmp_path):
    with pytest.raises(StageOutRefused, match="not a readable tar archive"):
        unpack_stage_out(b"not a tar archive at all" * 100, tmp_path)


def test_stage_out_does_not_write_through_a_symlink_already_in_the_job_folder(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    job = tmp_path / "job"
    job.mkdir()
    try:
        (job / "output").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("this account cannot create symbolic links")
    with pytest.raises((StageOutRefused, OSError, tarfile.TarError)):
        unpack_stage_out(_tar([("output/result.json", b"{}", "file")]), job)
    assert list(outside.iterdir()) == []


@pytest.mark.parametrize("name", ["output/a?b", "output/a*b", "output/a<b", "output/a>b",
                                  'output/a"b', "output/a|b", "output/name.", "output/name ",
                                  "output/dir./x"])
def test_stage_out_refuses_names_that_windows_cannot_store_before_extracting_anything(
        tmp_path, name):
    with pytest.raises(StageOutRefused, match="plain relative path"):
        unpack_stage_out(_tar([("output/fine.txt", b"x", "file"), (name, b"x", "file")]),
                         tmp_path)
    assert list(tmp_path.iterdir()) == []
