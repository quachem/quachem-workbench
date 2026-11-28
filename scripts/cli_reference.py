"""Writes docs/cli-reference.json, the list of every `qcw` command and its options.

The website's docs-drift check (quachem/quachem-website, `npm run check-docs`) downloads the file
at the release it describes and compares the `qcw ...` invocations in its pages against it, so the
file is committed. The test tests/unit/test_cli_reference.py fails when the committed file differs
from the CLI; regenerate it from the repository root with

    python -m uv run --extra app python scripts/cli_reference.py docs/cli-reference.json

The file is written with sorted keys, a two-space indent and a trailing newline.
"""

import json
import sys
from pathlib import Path

import typer.main

REGENERATE = "python -m uv run --extra app python scripts/cli_reference.py docs/cli-reference.json"


# Typer bundles its own copy of click, so the objects are recognised by what they have.
def _options(command) -> list[str]:
    names: set[str] = set()
    for param in command.params:
        if getattr(param, "param_type_name", "") == "option":
            names.update(param.opts)
            names.update(param.secondary_opts)
    return sorted(names)


def _walk(command, path: list[str], out: dict) -> None:
    if hasattr(command, "commands"):
        for name, sub in sorted(command.commands.items()):
            _walk(sub, path + [name], out)
    out[" ".join(path)] = {"options": _options(command)}


def build() -> dict:
    from qchem_workbench.cli.main import app

    root = typer.main.get_command(app)
    commands: dict = {}
    _walk(root, ["qcw"], commands)
    return {"schema_version": 1, "commands": commands}


def render() -> str:
    return json.dumps(build(), indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(render(), encoding="utf-8", newline="\n")
