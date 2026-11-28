"""The command line's and the service's messages contain none of the project's internal phrases
(U31). The test reads the string arguments of the calls that print or return a message: typer.echo,
fail and _fail, the help of typer.Option, typer.Argument, @app.command and typer.Typer, and the
errors the service answers with or raises (HTTPException, InputError, ValueError and the others in
READ). A message built in a variable first and then passed to one of those calls is read where the
variable is assigned. Text inside `backquotes` names a key the researcher types, so it is left out
before matching."""

import ast
import re
from pathlib import Path

JARGON = ["documented limit", "tier C", "tier A", "Workbench display choice", "Workbench choice,",
          "provisional default:", "grid_level", "scf_conv_tol", "opt_convergence", "opt_max_steps",
          "pressure_pa", "temperature_k", "SetThreadExecutionState", "submitted input:"]
ROOT = Path(__file__).parents[2] / "src" / "qchem_workbench"
# The folders whose text reaches a researcher: the command line, the service's answers, and the
# modules that build those answers.
FOLDERS = ("cli", "api", "chem", "core", "jobs", "storage")
READ = {"echo", "fail", "_fail", "Option", "Argument", "command", "Typer", "HTTPException",
        "InputError", "ServiceUnavailable", "InvalidOperation", "NotFound", "SettingError", "Busy",
        "ArchiveTooLarge", "PaperTooLarge", "NothingToDownload", "ValueError", "RuntimeError",
        "CorruptRecord", "StaleRecord", "RecordTooLarge"}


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


def _names(node: ast.AST) -> set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def _called(node: ast.Call) -> str | None:
    return getattr(node.func, "attr", getattr(node.func, "id", None))


def messages(source: str):
    """(line, text) for every piece of text in `source` that a message is built from."""
    tree = ast.parse(source)
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and _called(n) in READ]
    passed: set[str] = set()
    for call in calls:
        for arg in [*call.args, *(k.value for k in call.keywords)]:
            for text in _text(arg):
                yield call.lineno, re.sub(r"`[^`]*`", "", text)
            passed |= _names(arg)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign | ast.AnnAssign | ast.AugAssign) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(_names(t) & passed for t in targets):
                for text in _text(node.value):
                    yield node.lineno, re.sub(r"`[^`]*`", "", text)


def _found(source: str) -> list[str]:
    return [j for _, text in messages(source) for j in JARGON if j in text]


def test_command_line_and_service_messages_contain_none_of_the_projects_internal_phrases():
    found = [f"{p.relative_to(ROOT)}:{line}: {j}"
             for folder in FOLDERS
             for p in sorted((ROOT / folder).rglob("*.py"))
             for line, text in messages(p.read_text("utf-8"))
             for j in JARGON if j in text]
    assert found == []


# Probes: each form of message text that the scan must read ---------------------------------------

def test_the_scan_reads_the_help_of_a_command():
    assert _found('@app.command(help="Runs the tier C checks")\ndef run(): ...\n') == ["tier C"]


def test_the_scan_reads_the_help_of_a_command_group():
    assert _found('jobs = typer.Typer(help="Lists each grid_level")\n') == ["grid_level"]


def test_the_scan_reads_a_fail_call():
    assert _found('_fail(f"bad {x}: tier A", 2, as_json)\n') == ["tier A"]


def test_the_scan_reads_a_message_built_in_a_variable_before_it_is_printed():
    source = 'message = f"the submitted input: {x}"\ntyper.echo(message)\n'
    assert _found(source) == ["submitted input:"]


def test_the_scan_reads_a_message_built_in_a_tuple_and_passed_by_index():
    source = 'error = ("a documented limit", 6)\n_fail(error[0], error[1], as_json)\n'
    assert _found(source) == ["documented limit"]


def test_the_scan_reads_a_value_error():
    assert _found('raise ValueError("the grid_level setting is missing")\n') == ["grid_level"]


def test_the_scan_leaves_out_a_dictionary_key_and_backquoted_text():
    source = ('typer.echo(f"at {thermo[\'temperature_k\']} K")\n'
              'typer.echo("set `grid_level` in the input")\n')
    assert _found(source) == []


def test_the_scan_reads_the_folders_that_build_the_services_answers():
    assert set(FOLDERS) >= {"cli", "api", "chem", "core", "jobs", "storage"}
    assert all((ROOT / folder).is_dir() for folder in FOLDERS)
