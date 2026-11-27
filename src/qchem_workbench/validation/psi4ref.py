"""Reference values from Psi4's test suite (LGPL-3.0, https://github.com/psi4/psi4/tree/master/tests).

A test input assigns its reference values to Python variables, for example
``refenergy = -25.10354689562797 #TEST``, and a test's ``output.ref`` holds the output of the
run that produced them.

Each reader takes a ``source`` name, which its error messages put before the line numbers so
that a bad assignment can be found in the file it came from.
"""

import re

_NUMBER = r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?"
_TOTAL_ENERGY = re.compile(rf"^\s*Total Energy =\s+({_NUMBER})\s*$", re.M)
_NUCLEAR_REPULSION = re.compile(rf"^\s*Nuclear repulsion =\s+({_NUMBER})\s*$", re.M)
_LIST_ITEM = re.compile(r"[^,\s]+")


def assigned_value(
    text: str, name: str, source: str = "the Psi4 test input"
) -> float | list[float]:
    """Return the number, or list of numbers, assigned to ``name`` at the start of a line."""
    pattern = re.compile(rf"^\s*{re.escape(name)}\s*=\s*(\[[^\]]*(?:\]|\Z)|{_NUMBER})", re.M)
    matches = list(pattern.finditer(text))
    if len(matches) != 1:
        message = f"{source}: expected one assignment to {name!r}, found {len(matches)}"
        if matches:
            lines = ", ".join(str(_line_of(text, m.start(1))) for m in matches)
            message += f" (lines {lines})"
        raise ValueError(message)
    value = matches[0].group(1)
    if not value.startswith("["):
        return float(value)
    start = matches[0].start(1)
    if not value.endswith("]"):
        line = _line_of(text, start)
        raise ValueError(f"{source}, line {line}: list {name!r} is not closed with ']'")
    # Comments are blanked rather than removed, so each item keeps its offset in the text.
    body = re.sub(r"#[^\n]*", lambda m: " " * len(m.group()), value[1:-1])
    values = []
    for item in _LIST_ITEM.finditer(body):
        if not re.fullmatch(_NUMBER, item.group()):
            line = _line_of(text, start + 1 + item.start())
            raise ValueError(
                f"{source}, line {line}: expected a number in {name!r}, found {item.group()!r}"
            )
        values.append(float(item.group()))
    return values


def output_total_energies(text: str) -> list[float]:
    """Return every ``Total Energy =`` value of an output.ref file, in order."""
    return [float(v) for v in _TOTAL_ENERGY.findall(text)]


def output_nuclear_repulsions(text: str) -> list[float]:
    """Return every ``Nuclear repulsion =`` value of an output.ref file, in order."""
    return [float(v) for v in _NUCLEAR_REPULSION.findall(text)]


def _line_of(text: str, position: int) -> int:
    """Return the 1-based line number of a character position in ``text``."""
    return text.count("\n", 0, position) + 1
