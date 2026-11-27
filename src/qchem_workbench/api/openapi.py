"""Write the API's OpenAPI document in its published form:

    python -m uv run --extra app python -m qchem_workbench.api.openapi [docs/api/openapi.json]

The document is written with sorted keys, a two-space indent and a trailing newline, so the same
models always give the same file. tests/unit/test_api_contract.py fails when the published copy
differs from the document the models give.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .app import create_app

DEFAULT_PATH = Path("docs") / "api" / "openapi.json"
REGENERATE = ("python -m uv run --extra app python -m qchem_workbench.api.openapi "
              "docs/api/openapi.json")


def openapi_document() -> dict[str, Any]:
    return create_app(None).openapi()


def render() -> str:
    return json.dumps(openapi_document(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write(path: str | Path = DEFAULT_PATH) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(), encoding="utf-8", newline="\n")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m qchem_workbench.api.openapi",
        description="Write the workbench API's OpenAPI document in its published form.")
    parser.add_argument("path", nargs="?", default=str(DEFAULT_PATH),
                        help=f"the file to write (default: {DEFAULT_PATH.as_posix()})")
    args = parser.parse_args(argv)
    if args.path.startswith("-"):
        # Reached only after "--": a path that looks like an option is almost always a typo.
        parser.error(f"refusing to write to {args.path!r}, which looks like an option; give "
                     "a path such as docs/api/openapi.json, or ./-name for such a file")
    write(args.path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
