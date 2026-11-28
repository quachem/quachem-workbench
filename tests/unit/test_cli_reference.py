"""The committed CLI reference that the website's docs-drift check downloads."""

import importlib.util
import json
from pathlib import Path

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
