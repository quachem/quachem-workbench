"""Every path the command line sends is a route the service has. The test reads the calls from the
source, so a command nobody ran against a service still cannot name a route that does not exist."""

import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).parents[2]
CLI = ROOT / "src" / "qchem_workbench" / "cli"
METHODS = {"get", "post", "put", "patch", "delete"}
PART = "\0"  # one value filled in when the command runs


def _paths(node, names) -> list[str]:
    """The paths an expression can give, with PART for each value filled in at run time."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.JoinedStr):
        found = [""]
        for value in node.values:
            texts = _paths(value.value if isinstance(value, ast.FormattedValue) else value, names)
            found = [f + t for f in found for t in texts]
        return found
    if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "_url":
        return ["/" + "/".join(a.value if isinstance(a, ast.Constant) else PART
                               for a in node.args)]
    if isinstance(node, ast.BinOp):
        return [a + b for a in _paths(node.left, names) for b in _paths(node.right, names)]
    if isinstance(node, ast.IfExp):
        return _paths(node.body, names) + _paths(node.orelse, names)
    if isinstance(node, ast.Name) and node.id in names:
        return [p for value in names[node.id] for p in _paths(value, {})]
    return [PART]


def _calls():
    """(file:line, method, path) of every request the command line's source makes."""
    for file in sorted(CLI.glob("*.py")):
        tree = ast.parse(file.read_text(encoding="utf-8"))
        for function in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
            names: dict[str, list] = {}
            for n in ast.walk(function):
                if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name):
                    names.setdefault(n.targets[0].id, []).append(n.value)
            for n in ast.walk(function):
                if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                        and getattr(n.func.value, "id", getattr(n.func.value, "attr", ""))
                        == "client" and n.args):
                    continue
                method, path = n.func.attr, n.args[0]
                if method == "request":
                    method, path = n.args[0].value.lower(), n.args[1]
                if method in METHODS:
                    for text in _paths(path, names):
                        yield f"{file.name}:{n.lineno}", method, text.partition("?")[0]


def test_every_path_the_command_line_sends_is_a_route_of_the_service():
    document = json.loads((ROOT / "docs/api/openapi.json").read_text(encoding="utf-8"))
    routes = {(method, re.sub(r"\{[^}]+\}", PART, path.removeprefix("/api/v1")))
              for path, item in document["paths"].items() for method in item if method in METHODS}
    calls = list(_calls())
    unknown = [f"{where}: {method} {path.replace(PART, '<value>')}" for where, method, path in calls
               if path != PART and (method, path) not in routes]
    assert unknown == []
    # Paths the source passes on from another function, which that function's callers name.
    assert len([c for c in calls if c[2] == PART]) <= 3
    assert len(calls) > 100
