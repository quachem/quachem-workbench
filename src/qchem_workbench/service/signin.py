"""The sign-in file that `qcw open` hands to the browser.

A one-time code must not appear on a command line, where other users can read it from the process
list. The service writes the code into a small redirect page that only the researcher can read,
and `qcw open` opens that file. The service deletes the file when the code is redeemed or has
expired. The folder has a visible name in the user's home folder because browsers installed as
snap or Flatpak packages cannot open files in hidden folders such as ~/.local/share. Each data
folder (QCW_HOME) has its own subfolder, so a second service never deletes the first one's files.
"""

import hashlib
import os
import re
import secrets
import stat
import sys
import threading
import time
from collections.abc import Callable
from html import escape
from pathlib import Path
from urllib.parse import quote

from .auth import CODE_SECONDS, UnsafeTokenFile, write_private_file

FOLDER_NAME = "qchem-workbench-signin"
DEFAULT_NEXT = "/"
MAX_NEXT_CHARS = 2048
_ENCODED_SLASH = re.compile(r"%(2f|5c)", re.IGNORECASE)


def default_signin_folder(data_folder: Path) -> Path:
    """`~/qchem-workbench-signin/<short hash of the data folder's resolved path>`."""
    digest = hashlib.sha256(str(Path(data_folder).resolve()).encode("utf-8")).hexdigest()[:12]
    return Path.home() / FOLDER_NAME / digest


def safe_next(next_path: str) -> str:
    """The path the browser opens after signing in: a path on this service, or the interface
    at "/". A scheme, a host (`//host`), a backslash or a control character is not accepted."""
    ok = (next_path.startswith("/") and not next_path.startswith("//")
          and len(next_path) <= MAX_NEXT_CHARS and "\\" not in next_path
          and not _ENCODED_SLASH.search(next_path)
          and all(ord(c) >= 32 and ord(c) != 127 for c in next_path))
    return next_path if ok else DEFAULT_NEXT


def _ensure_private_folder(folder: Path) -> None:
    """Create the folder with mode 0700, or check an existing one. On Windows an existing folder
    is not checked: it is a subfolder of the user's profile, whose access list admits only the
    user, and every file in it has its own single-user access list."""
    try:
        folder.mkdir(parents=True, mode=0o700)
        if sys.platform != "win32":
            os.chmod(folder, 0o700)
        return
    except FileExistsError:
        pass  # made by an earlier run, or by another process a moment ago: check it
    if sys.platform != "win32":
        info = os.stat(folder, follow_symlinks=False)
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise UnsafeTokenFile(f"{folder} must be a folder that only you can open; delete it "
                                  "and run qcw open again")


class SignInFiles:
    def __init__(self, folder: Path, port: int, *,
                 clock: Callable[[], float] = time.monotonic):
        self.folder = Path(folder)
        self.port = port
        self._clock = clock
        self._files: dict[str, tuple[Path, float]] = {}
        self._lock = threading.Lock()

    def write(self, code: str, next_path: str) -> Path:
        """Write the redirect page for `code` and return its path. Files of expired codes are
        deleted first."""
        with self._lock:
            self._sweep_expired()
            _ensure_private_folder(self.folder)
            url = (f"http://127.0.0.1:{self.port}/auth/browser?code={quote(code, safe='')}"
                   f"&next={quote(safe_next(next_path), safe='/')}")
            target = escape(url, quote=True)
            page = ('<!doctype html><meta charset="utf-8">'
                    f'<meta http-equiv="refresh" content="0;url={target}">'
                    "<title>Signing in to the workbench</title>"
                    f'<p><a href="{target}">Continue to the workbench</a></p>\n')
            path = self.folder / f"signin-{secrets.token_hex(8)}.html"
            write_private_file(path, page)
            self._files[code] = (path, self._clock() + CODE_SECONDS)
            return path

    def forget(self, code: str) -> None:
        """Delete the file of a code that was redeemed."""
        with self._lock:
            entry = self._files.pop(code, None)
            if entry is not None:
                entry[0].unlink(missing_ok=True)

    def _sweep_expired(self) -> None:
        now = self._clock()
        for code, (path, expiry) in list(self._files.items()):
            if now > expiry:
                path.unlink(missing_ok=True)
                del self._files[code]

    def remove_all(self) -> None:
        """Delete every sign-in file in the folder, including those a stopped service left."""
        with self._lock:
            self._files.clear()
            if self.folder.is_dir():
                for path in self.folder.glob("signin-*.html"):
                    path.unlink(missing_ok=True)
