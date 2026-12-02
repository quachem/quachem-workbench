"""Keep a source checkout's interface bundle current.

An installed package carries its own bundle, but a source checkout serves web/app/dist, which
`npm run build` writes and git never updates. After a pull or a branch change, that bundle can be
older than the interface source, and the service would serve the old interface without a word.
qcw start therefore compares the bundle with its source and rebuilds it when the source is newer.

The comparison uses modification times. git writes each file it changes with the current time, so
a pull, a checkout or an edit makes the source newer than the last build. A source file that is
touched without a change only costs one rebuild.
"""

import os
import shutil
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path

from ..core.processes import hidden_window_options

CHECKOUT_WEB = Path(__file__).resolve().parents[3] / "web"

# The inputs of `npm run build` in web/: the interface, the 3D editor package it bundles, their
# pages, build settings and locked dependencies.
SOURCES = ("package.json", "package-lock.json", "bundled-components.json", "licences", "scripts",
           "app/src", "app/public", "app/scripts", "app/index.html", "app/sketcher.html",
           "app/editor.html", "app/package.json", "app/tsconfig.json", "app/vite.config.ts",
           "app/vite.appearance.ts", "editor/src", "editor/package.json")
# Written by the build itself, so never counted as source.
_GENERATED = ("app/public/third-party-licences.json",)


def _files(web: Path) -> Iterator[Path]:
    generated = {web / g for g in _GENERATED}
    for part in SOURCES:
        path = web / part
        if path.is_file():
            yield path
        elif path.is_dir():
            yield from (p for p in path.rglob("*") if p.is_file() and p not in generated)


def newest_source(web: Path) -> float:
    """The latest modification time among the interface's source files, or 0 when there are none."""
    return max((p.stat().st_mtime for p in _files(web)), default=0.0)


def bundle_problem(web: Path) -> str | None:
    """Why the checkout's bundle cannot be served as it is, or None when it is current."""
    index = web / "app" / "dist" / "index.html"
    if not index.is_file():
        return "the interface has not been built in this source checkout"
    if newest_source(web) > index.stat().st_mtime:
        return "the interface source has changed since the interface was last built"
    return None


def serves_checkout_bundle(web: Path = CHECKOUT_WEB) -> bool:
    """Whether the service would serve this checkout's web/app/dist: there is a checkout's web
    folder, QCW_WEB_DIR is not set, and no bundle was packaged into the install."""
    if os.environ.get("QCW_WEB_DIR") or not (web / "package.json").is_file():
        return False
    from ..api.webapp import _packaged_folder
    return not (_packaged_folder() / "index.html").is_file()


def _needs_install(web: Path) -> bool:
    marker = web / "node_modules" / ".package-lock.json"
    lock = web / "package-lock.json"
    return not marker.is_file() or lock.stat().st_mtime > marker.stat().st_mtime


def ensure_current(echo: Callable[[str], None], web: Path = CHECKOUT_WEB,
                   run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
                   npm: str | None = None) -> str | None:
    """Rebuild a stale checkout bundle. Returns None when the bundle is current or was rebuilt,
    and otherwise the reason the service cannot show the current interface."""
    problem = bundle_problem(web)
    if problem is None:
        return None
    npm = npm or shutil.which("npm")
    if npm is None:
        return (f"{problem}, and npm (Node.js) is not on the PATH to rebuild it. Install Node.js, "
                f"then run `npm ci` and `npm run build` in {web}")
    steps = ([["ci"]] if _needs_install(web) else []) + [["run", "build"]]
    echo(f"{problem}; rebuilding it with npm in {web} (about a minute)")
    for step in steps:
        done = run([npm, *step], cwd=web, capture_output=True, text=True, **hidden_window_options())
        if done.returncode != 0:
            tail = "\n".join((done.stdout + done.stderr).strip().splitlines()[-15:])
            return f"`npm {' '.join(step)}` in {web} failed (exit {done.returncode}):\n{tail}"
    echo("the interface is rebuilt")
    return None
