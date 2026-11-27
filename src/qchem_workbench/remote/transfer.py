"""The tar archives that carry a job to and from its remote folder (docs/decisions.md, "Remote
commands"). Stage-in sends the bundle and the scripts. Stage-out brings back only output/ and
qcw-state/, as regular files and folders inside the job folder, up to a size limit."""

import io
import re
import tarfile
from collections.abc import Mapping
from pathlib import Path, PurePosixPath

from .commands import OUTPUT_DIR, STATE_DIR

# Provisional: results and engine logs are a few megabytes; a larger archive is refused rather
# than extracted.
MAX_STAGE_OUT_BYTES = 512 * 2**20
# Provisional: a job writes tens of files; a larger count is refused.
MAX_STAGE_OUT_MEMBERS = 10_000
_KEPT = ((OUTPUT_DIR,), (STATE_DIR,))
# A name is a POSIX relative path of plain characters that every system can store: no backslash
# (a separator on Windows), no colon (a drive letter), no control character, none of the other
# characters Windows refuses in a file name (<>"|?*), and no part that ends in a dot or a space.
_PLAIN_NAME = re.compile(r'^[^\x00-\x1f\\:<>"|?*]+$')


class StageOutRefused(ValueError):
    """The archive from the remote host holds something the workbench does not extract."""


def pack_stage_in(files: Mapping[str, tuple[bytes, int]], *, folders: bool = True) -> bytes:
    """A tar archive of files (name -> (content, mode)). With folders, it also holds the empty
    output/ and qcw-state/ folders a job folder needs."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as archive:
        for folder in (OUTPUT_DIR, STATE_DIR) if folders else ():
            info = tarfile.TarInfo(folder)
            info.type, info.mode = tarfile.DIRTYPE, 0o755
            archive.addfile(info)
        for name, (data, mode) in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), mode
            archive.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def unpack_stage_out(data: bytes | Path, bundle_dir: Path, *,
                     max_bytes: int = MAX_STAGE_OUT_BYTES,
                     max_members: int = MAX_STAGE_OUT_MEMBERS) -> list[str]:
    """Extract output/ and qcw-state/ from the archive a remote host sent. Every member is
    checked before anything is written, and the archive is refused as a whole when any member
    is a link, a device file or a pipe, has an absolute, parent-relative or drive-lettered name,
    carries a setuid, setgid or sticky mode, or when the archive is larger than max_bytes or
    holds more than max_members members. data is the archive itself, or the path of a file
    that holds it (a copy streamed to disk), which is read member by member."""
    size = data.stat().st_size if isinstance(data, Path) else len(data)
    if size > max_bytes:
        raise StageOutRefused(f"the output archive has {size} bytes, more than the limit "
                              f"of {max_bytes} bytes")
    try:
        with (tarfile.open(name=data) if isinstance(data, Path)
              else tarfile.open(fileobj=io.BytesIO(data))) as archive:
            members = []
            total = 0
            for member in archive:  # streamed, so a huge member count stops at the limit
                members.append(member)
                if len(members) > max_members:
                    raise StageOutRefused(f"the output archive holds more than the limit of "
                                          f"{max_members} members")
                total += member.size
                if total > max_bytes:
                    raise StageOutRefused(f"the output archive's files add up to more than "
                                          f"the limit of {max_bytes} bytes")
            kept = []
            for member in members:
                path = PurePosixPath(member.name)
                if (path.is_absolute() or ".." in path.parts or not path.parts
                        or not _PLAIN_NAME.fullmatch(member.name)
                        or any(part.endswith((".", " ")) for part in path.parts)):
                    raise StageOutRefused(f"archive member {member.name!r} is not a plain "
                                          "relative path")
                if not (member.isfile() or member.isdir()):
                    raise StageOutRefused(f"archive member {member.name!r} is not a file or a "
                                          "folder")
                if member.mode & 0o7000:
                    raise StageOutRefused(f"archive member {member.name!r} has the unsafe mode "
                                          f"{oct(member.mode)}")
                if path.parts[:1] in _KEPT:
                    kept.append(member)
            archive.extractall(bundle_dir, members=kept, filter="data")
    except tarfile.TarError as exc:
        raise StageOutRefused(f"the output archive is not a readable tar archive or holds a "
                              f"member that is not extracted ({exc})") from exc
    return sorted(m.name for m in kept if m.isfile())


def read_state(bundle_dir: Path) -> dict[str, str]:
    """The small state files the job script writes (exit_code, started_at, finished_at,
    slurm_job_id, pid), without the Slurm output log."""
    folder = Path(bundle_dir) / STATE_DIR
    if not folder.is_dir():
        return {}
    return {p.name: p.read_text(encoding="utf-8", errors="replace").strip()
            for p in sorted(folder.iterdir()) if p.is_file() and not p.name.endswith(".out")
            and p.name != "job.log"}
