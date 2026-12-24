"""The commit of each engine package installed from a repository, which its version alone does not
identify: pyscf-properties reports 0.1.0 for every commit (docs/decisions.md, "NMR references and
their programs"). pip and uv record where a distribution came from in its direct_url.json
(PEP 610). The workbench keeps only the commit from it, never the URL or a local path."""

import json
import re
from urllib.parse import urlsplit

# Packages the engine installs from a repository. Each gets a commit or UNKNOWN_COMMIT in a
# result, so a missing record never passes for a match.
REPOSITORY_PACKAGES = ("pyscf-properties",)
UNKNOWN_COMMIT = "unknown"

_COMMIT = re.compile(r"^[0-9a-f]{7,64}$")
# A commit in an archive URL's path, as GitHub's /archive/<commit>.tar.gz and .zip give it.
_PATH_COMMIT = re.compile(r"/([0-9a-f]{40})(?:\.tar\.gz|\.tgz|\.zip)?(?:/|$)")


def commit_from_direct_url(text: str | None) -> str | None:
    """The commit a direct_url.json names, or None when it names none: from vcs_info.commit_id,
    or from a commit in the path of an http(s) archive URL. A local file or directory install
    (file:// URLs) names none."""
    if not text:
        return None
    try:
        record = json.loads(text)
    except ValueError:
        return None
    if not isinstance(record, dict):
        return None
    vcs = record.get("vcs_info")
    if isinstance(vcs, dict):
        commit = str(vcs.get("commit_id", "")).lower()
        return commit if _COMMIT.fullmatch(commit) else None
    url = record.get("url")
    if not isinstance(url, str):
        return None
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        return None
    found = _PATH_COMMIT.search(parts.path.lower())
    return found.group(1) if found else None


def from_repository(text: str | None) -> bool:
    """Whether a direct_url.json says the distribution came from a repository or a remote
    archive (and not from a package index, which writes no direct_url.json, or a local path)."""
    if not text:
        return False
    try:
        record = json.loads(text)
    except ValueError:
        return False
    if not isinstance(record, dict):
        return False
    if isinstance(record.get("vcs_info"), dict):
        return True
    url = record.get("url")
    return isinstance(url, str) and urlsplit(url).scheme in ("http", "https")


def engine_commits(direct_urls: dict[str, str | None]) -> dict[str, str]:
    """Package -> commit for the installed engine packages, given each one's direct_url.json
    text (None when it has none). A repository package always gets an entry, UNKNOWN_COMMIT when
    no commit can be read; another package gets one only when it came from a repository."""
    out = {}
    for name, text in sorted(direct_urls.items()):
        if name in REPOSITORY_PACKAGES or from_repository(text):
            out[name] = commit_from_direct_url(text) or UNKNOWN_COMMIT
    return out


def known(commit: str | None) -> bool:
    return commit is not None and commit != UNKNOWN_COMMIT
