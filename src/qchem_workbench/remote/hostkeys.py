"""Trusted SSH host keys.

The workbench keeps its own known_hosts file in its data folder, in OpenSSH format, and also
reads the researcher's ~/.ssh/known_hosts, which it never writes. A key is trusted only after
the researcher accepts its fingerprint in the browser; a key that differs from a trusted one is
refused until the researcher removes the old one (docs/decisions.md, "Host keys, prompts and
keepalive").

The workbench's own file is written only by write_private_file, so only the researcher can read
or change it from its first byte, and every read checks that this is still so: a file that
another user could change is refused, because a key planted in it would be trusted.
"""

import logging
import threading
from pathlib import Path
from typing import Literal

import asyncssh

from ..storage.private import UnsafePrivateFile, read_private_file, write_private_file

log = logging.getLogger(__name__)

DEFAULT_USER_KNOWN_HOSTS = Path.home() / ".ssh" / "known_hosts"


class UnsafeKnownHosts(Exception):
    """The workbench's known_hosts file can be changed by someone other than the researcher."""


def _pattern(host: str, port: int) -> str:
    return host if port == 22 else f"[{host}]:{port}"


def _key_text(key: asyncssh.SSHKey) -> str:
    return " ".join(key.export_public_key().decode().split()[:2])


def _valid_lines(text: str, path: Path | None, *, own: bool) -> str:
    """The lines of a known_hosts file that asyncssh can read. A bad line in the researcher's
    ~/.ssh/known_hosts is skipped with a warning that names its line number, as OpenSSH skips
    it, so one hand-edited line does not stop every login. A bad line in the workbench's own
    file, which only the workbench writes, refuses the login with UnsafeKnownHosts."""
    kept = []
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            try:
                asyncssh.import_known_hosts(stripped)
            except ValueError:
                if own:
                    raise UnsafeKnownHosts(
                        f"Line {number} of {path} is not a known_hosts entry. The workbench "
                        "trusts no host key from it. Check the file, then delete it; the "
                        "workbench asks you to check each host key again on the next "
                        "login.") from None
                log.warning("skipping line %d of %s, which is not a known_hosts entry",
                            number, path)
                continue
        kept.append(line)
    return "\n".join(kept)


class HostKeys:
    def __init__(self, path: Path, user_known_hosts: Path | None = None):
        self.path = Path(path)
        self.user_known_hosts = Path(user_known_hosts) if user_known_hosts else None
        self._lock = threading.Lock()

    def _own_text(self) -> str:
        if not self.path.exists() and not self.path.is_symlink():
            return ""
        advice = (". The workbench trusts no host key from it. Check the file, then delete it; "
                  "the workbench asks you to check each host key again on the next login.")
        try:
            return read_private_file(self.path, advice)
        except UnsafePrivateFile as exc:
            raise UnsafeKnownHosts(str(exc)) from None

    def _user_text(self) -> str:
        if self.user_known_hosts is None or not self.user_known_hosts.is_file():
            return ""
        return self.user_known_hosts.read_text(encoding="utf-8", errors="replace")

    def _match(self, host: str, port: int) -> tuple[list[asyncssh.SSHKey],
                                                     list[asyncssh.SSHKey]]:
        """The trusted and the revoked keys for host and port, from both files."""
        text = (_valid_lines(self._own_text(), self.path, own=True) + "\n"
                + _valid_lines(self._user_text(), self.user_known_hosts, own=False))
        if not text.strip():
            return [], []
        known = asyncssh.import_known_hosts(text)
        trusted, _ca_keys, revoked, *_ = known.match(host, "", None if port == 22 else port)
        return list(trusted), list(revoked)

    def check(self, host: str, port: int,
              key: asyncssh.SSHKey) -> Literal["trusted", "unknown", "changed"]:
        """"changed" also covers a key that a known_hosts file marks @revoked: either way the
        workbench refuses to connect."""
        with self._lock:
            trusted, revoked = self._match(host, port)
        if key in revoked:
            return "changed"
        if key in trusted:
            return "trusted"
        return "changed" if trusted else "unknown"

    def fingerprints(self, host: str, port: int) -> list[str]:
        with self._lock:
            return [k.get_fingerprint("sha256") for k in self._match(host, port)[0]]

    def host_key_algorithms(self, host: str, port: int) -> list[str]:
        """The host key algorithms of the keys trusted for host and port, so a login asks the
        server for a key of a type the workbench already trusts, as OpenSSH does. Empty when no
        key is trusted yet."""
        with self._lock:
            trusted, _ = self._match(host, port)
        algorithms: list[str] = []
        for key in trusted:
            for alg in key.sig_algorithms:
                name = alg.decode("ascii")
                if name not in algorithms:
                    algorithms.append(name)
        return algorithms

    def trust(self, host: str, port: int, key: asyncssh.SSHKey) -> None:
        line = f"{_pattern(host, port)} {_key_text(key)}\n"
        with self._lock:
            text = self._own_text()
            if text and not text.endswith("\n"):
                text += "\n"
            self.path.parent.mkdir(parents=True, exist_ok=True)
            write_private_file(self.path, text + line)

    def forget(self, host: str, port: int) -> bool:
        """Remove the host's lines from the workbench's own file. The researcher's
        ~/.ssh/known_hosts is never changed."""
        prefix = _pattern(host, port) + " "
        with self._lock:
            text = self._own_text()
            lines = text.splitlines(keepends=True)
            kept = [line for line in lines if not line.startswith(prefix)]
            if len(kept) == len(lines):
                return False
            write_private_file(self.path, "".join(kept))
            return True
