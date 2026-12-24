"""The committed CLI reference that the website's docs-drift check downloads."""

import importlib.util
import json
from pathlib import Path

import typer
from rich.text import Text

from qchem_workbench.cli.main import app

ROOT = Path(__file__).parents[2]
REFERENCE = ROOT / "docs" / "cli-reference.json"


def _script():
    path = ROOT / "scripts" / "cli_reference.py"
    spec = importlib.util.spec_from_file_location("cli_reference", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_committed_cli_reference_equals_the_one_the_cli_gives():
    script = _script()
    committed = REFERENCE.read_text(encoding="utf-8")
    assert committed == script.render(), f"the CLI changed; regenerate with: {script.REGENERATE}"


def test_the_cli_reference_lists_commands_and_options_by_literal_name():
    commands = json.loads(REFERENCE.read_text(encoding="utf-8"))["commands"]
    assert "qcw run" in commands
    assert "qcw engine build" in commands
    assert "--json" in commands["qcw run"]["options"]


def _help_texts(command, path):
    yield path, command.help or ""
    for parameter in command.params:
        yield f"{path} {parameter.name}", getattr(parameter, "help", None) or ""
    for name, child in getattr(command, "commands", {}).items():
        yield from _help_texts(child, f"{path} {name}")


def test_no_help_text_loses_a_word_in_square_brackets_when_it_is_printed():
    texts = dict(_help_texts(typer.main.get_command(app), "qcw"))
    assert "[[molecule]]" in Text.from_markup(texts["qcw sets nmr-submit"]).plain
    lost = [path for path, text in texts.items()
            if Text.from_markup(text).plain != text.replace("\\[", "[")]
    assert lost == []
