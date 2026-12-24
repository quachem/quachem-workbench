"""The pieces every saved script is built from: literal values, comments and the script's
sections."""

import math
import re
import textwrap
import unicodedata
from dataclasses import dataclass, field

from ..core.setting import ResolvedSetting

WIDTH = 99
LICENCE = ("Licence: this script is under the Apache License, Version 2.0 "
           "(https://www.apache.org/licenses/LICENSE-2.0). Copyright 2026 the qchem-workbench "
           "authors. You may use and change it; keep this notice.")
# Where a setting's value came from, as the script's comments say it.
ORIGIN = {"user": "set in the job", "default": "the workbench's default",
          "method": "part of the method"}


class ScriptRefused(ValueError):
    """The workbench cannot write a script that gives this job's numbers; the message says
    why."""


def one_line(text: str) -> str:
    """`text` on one line without control, format or line-separator characters, so text a
    researcher typed can never leave its comment."""
    kept = "".join(" " if unicodedata.category(c)[0] in "CZ" else c for c in text)
    return " ".join(kept.split())


def literal(value) -> str:
    """The Python literal of a number, text, None or a dict of them."""
    if isinstance(value, float) and not math.isfinite(value):
        raise ScriptRefused(f"a setting of this job is {value}, which a script cannot write as "
                            "a number")
    if value is None or isinstance(value, bool | int | float):
        return repr(value)
    if isinstance(value, str):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(value, dict):
        return "{" + ", ".join(f"{literal(k)}: {literal(v)}" for k, v in value.items()) + "}"
    raise TypeError(f"no literal for {type(value).__name__}")


def comment(text: str, indent: int = 0, bullet: str = "") -> list[str]:
    """`text` as comment lines within WIDTH, after `bullet` on the first line."""
    prefix = " " * indent + "# "
    return textwrap.wrap(one_line(text), WIDTH, initial_indent=prefix + bullet,
                         subsequent_indent=prefix + " " * len(bullet), break_long_words=False,
                         break_on_hyphens=False)


def explained(code: str, meaning: str, indent: int = 4) -> list[str]:
    """A line of code with its comment, which goes above the line when both do not fit."""
    line = " " * indent + code
    if len(line) + 4 + len(meaning) <= WIDTH:
        return [f"{line}  # {meaning}"]
    return [*comment(meaning, indent), line]


def setting(code: str, resolved: ResolvedSetting, meaning: str, indent: int = 4) -> list[str]:
    """A line of code that applies a resolved setting, with its meaning and origin."""
    origin = ORIGIN[resolved.origin]
    if resolved.origin == "default" and resolved.provisional:
        origin += ", provisional"
    if resolved.origin == "method" and resolved.provisional:  # not in the method's definition
        origin = "the workbench's default for this method, provisional"
    return explained(code, f"{meaning}; {origin}", indent)


def file_stem(name: str) -> str:
    """The job's name as the start of a script file name (core/script.py, FILE_NAME)."""
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-_")
    return stem[:60].rstrip("-_") or "job"


def _import_lines(imports: set[str]) -> list[str]:
    """The import lines, plain ones first, with one line for each module names come from."""
    names: dict[str, list[str]] = {}
    for line in imports:
        if line.startswith("from "):
            module, _, name = line.removeprefix("from ").partition(" import ")
            names.setdefault(module, []).append(name)
    return [*sorted(i for i in imports if i.startswith("import ")),
            *(f"from {module} import {', '.join(sorted(names[module]))}"
              for module in sorted(names))]


# Prints a value beside the job's own (the JOB table that Script.text writes above it).
REPORT = '''
def report(name, value, digits, unit, index=None, label=None):
    """Print a value beside the one the job recorded, and whether they agree."""
    recorded, tolerance = JOB.get(name, (None, None))
    if index is not None:
        label = label or f"{name} {index + 1}"
        recorded = recorded[index] if recorded and index < len(recorded) else None
    line = f"{label or name}: {value:.{digits}f} {unit}".rstrip()
    if recorded is not None:
        difference = value - recorded
        agreed.append(bool(abs(difference) <= tolerance))
        line += f" (job: {recorded:.{digits}f}, difference {difference:+.1e}"
        line += ")" if agreed[-1] else f", more than {tolerance:g})"
    print(line)
'''


def _recorded_lines(name: str, value: float | list[float], tolerance: float) -> list[str]:
    """One entry of the JOB table."""
    if not isinstance(value, list):
        return [f"    {literal(name)}: ({literal(float(value))}, {literal(tolerance)}),"]
    numbers = textwrap.wrap(", ".join(literal(float(v)) for v in value), WIDTH - 9)
    return [f"    {literal(name)}: ([", *(f"        {row}" for row in numbers),
            f"    ], {literal(tolerance)}),"]


@dataclass
class Script:
    """A script being written. `stdlib` and `imports` hold import lines, `packages` what the
    script needs installed, `notes` what it does otherwise than the job, `helpers` functions,
    `body` the calculation, `results` the lines that print its results, `recorded` the job's own
    values with their tolerances, and `ported` the functions taken from other projects."""

    stdlib: set[str] = field(default_factory=set)
    imports: set[str] = field(default_factory=set)
    packages: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    helpers: dict[str, str] = field(default_factory=dict)
    body: list[str] = field(default_factory=list)
    results: list[str] = field(default_factory=list)
    recorded: dict[str, tuple[float | list[float], float]] = field(default_factory=dict)
    ported: list[str] = field(default_factory=list)
    synchronous: bool = False

    def record(self, name: str, value: float | list[float] | None, tolerance: float) -> None:
        """The job's own value for report(name, ...); None when the job recorded none."""
        if value is not None:
            self.recorded[name] = (value, tolerance)

    def port(self, text: str) -> None:
        if text not in self.ported:
            self.ported.append(text)

    def need(self, *packages: str) -> None:
        self.packages += [p for p in packages if p not in self.packages]

    def note(self, text: str) -> None:
        if text not in self.notes:
            self.notes.append(text)

    def helper(self, name: str, code: str) -> None:
        self.helpers.setdefault(name, code.strip("\n"))

    def section(self, title: str, code: str) -> None:
        self.body += ["", f"# --- {title} ---", code.strip("\n")]

    def text(self, header: list[str]) -> str:
        lines = list(header)
        if self.notes:
            lines += ["#", "# What to know before you compare its numbers with the job's:"]
            for note in self.notes:
                lines += comment(note, bullet="- ")
        lines += ["#", *comment(LICENCE)]
        for port in self.ported:
            lines += comment(port, bullet="- ")
        lines.append("")
        stdlib = self.stdlib | ({"import os"} if self.synchronous else set())
        if stdlib:
            lines += [*sorted(stdlib), ""]
        if self.synchronous:
            lines += [*comment("The job's GPU needed synchronous launches. CUDA reads this when "
                               "CuPy starts."), 'os.environ["CUDA_LAUNCH_BLOCKING"] = "1"', ""]
        lines += _import_lines(self.imports)
        for code in self.helpers.values():
            lines += ["", "", code]
        lines += ["", *self.body]
        lines += ["", "# --- The job's own numbers ---",
                  "# name: (the value the workbench recorded, how far a rerun may differ)",
                  "JOB = {"]
        for name, (value, tolerance) in self.recorded.items():
            lines += _recorded_lines(name, value, tolerance)
        lines += ["}", "agreed = []", "", REPORT, "",
                  "# --- Results ---", 'print("\\n=== Results ===")', *self.results,
                  'print(f"{sum(agreed)} of {len(agreed)} values agree with the job\'s.")']
        return "\n".join(lines) + "\n"
