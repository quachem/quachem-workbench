"""The pieces every saved script is built from: literal values, comments and the script's
sections."""

import math
import re
import textwrap
import unicodedata
from dataclasses import dataclass, field

from ..core.setting import ResolvedSetting

WIDTH = 99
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
    if resolved.origin == "method" and resolved.provisional:  # not in the method's definition
        origin = "the workbench's default for this method"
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


@dataclass
class Script:
    """A script being written. `stdlib` and `imports` hold import lines, `packages` what the
    script needs installed, `notes` what it does otherwise than the job, `helpers` functions,
    `body` the calculation and `results` the lines that print its results."""

    stdlib: set[str] = field(default_factory=set)
    imports: set[str] = field(default_factory=set)
    packages: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    helpers: dict[str, str] = field(default_factory=dict)
    body: list[str] = field(default_factory=list)
    results: list[str] = field(default_factory=list)
    synchronous: bool = False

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
        lines += ["#", *comment("Packages: " + ", ".join(self.packages) + ".")]
        if self.notes:
            lines += ["#", "# What to know before you compare its numbers with the job's:"]
            for note in self.notes:
                lines += comment(note, bullet="- ")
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
        lines += ["", "# --- Results ---", 'print("\\n=== Results ===")', *self.results]
        return "\n".join(lines) + "\n"
