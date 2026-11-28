"""The command line's and the service's messages contain none of the project's internal phrases
(U31). The test reads the string arguments of the calls that print or return a message: typer.echo,
fail, typer.Option and typer.Argument help, and the detail of the errors the service answers with.
Text inside `backquotes` names a key the researcher types, so it is left out before matching."""

import ast
import re
from pathlib import Path

JARGON = ["documented limit", "tier C", "tier A", "Workbench display choice", "Workbench choice,",
          "provisional default:", "grid_level", "scf_conv_tol", "opt_convergence", "opt_max_steps",
          "pressure_pa", "temperature_k", "SetThreadExecutionState", "submitted input:"]
ROOT = Path(__file__).parents[2] / "src" / "qchem_workbench"
READ = {"echo", "fail", "Option", "Argument", "HTTPException", "InputError", "ServiceUnavailable",
        "InvalidOperation", "NotFound", "SettingError", "Busy", "ArchiveTooLarge", "PaperTooLarge"}


def _text(node: ast.AST):
    """The string constants a message is built from; the keys of dictionary lookups inside an
    f-string, such as thermo['temperature_k'], are code and are left out."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        yield node.value
    elif isinstance(node, ast.Subscript):
        yield from _text(node.value)
    else:
        for child in ast.iter_child_nodes(node):
            yield from _text(child)


def _messages(path: Path):
    tree = ast.parse(path.read_text("utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "attr",
                                                  getattr(node.func, "id", None)) in READ:
            for arg in [*node.args, *(k.value for k in node.keywords)]:
                for text in _text(arg):
                    yield node.lineno, re.sub(r"`[^`]*`", "", text)


def test_command_line_and_service_messages_contain_none_of_the_projects_internal_phrases():
    found = [f"{p.relative_to(ROOT)}:{line}: {j}"
             for folder in ("cli", "api", "chem")
             for p in sorted((ROOT / folder).rglob("*.py"))
             for line, text in _messages(p)
             for j in JARGON if j in text]
    assert found == []
