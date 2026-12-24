"""The starter templates of a script job: four PySCF scripts made from the presets.

Each template is a Python file in this package that the workbench reads as text and never
imports, because it runs a calculation. Its docstring starts with four lines that name its
title, a one-sentence description, the device it runs on and whether it needs a structure:

    Title: Single point
    Description: Computes one B3LYP-D3(BJ)/def2-SVP energy of the job's structure.
    Device: cpu
    Needs a structure: yes

A plain explanation follows. list_templates() gives them in the order of the presets.
"""

import ast
from dataclasses import dataclass
from importlib import resources
from typing import Literal

# The templates by ID and file, in the order of the presets.
TEMPLATES = (("single-point", "single_point.py"), ("optimisation", "optimisation.py"),
             ("opt-freq", "opt_freq.py"), ("uv-vis", "uv_vis.py"))
_KEYS = {"Title": "title", "Description": "description", "Device": "device",
         "Needs a structure": "needs_structure"}


@dataclass(frozen=True)
class ScriptTemplate:
    id: str
    title: str
    description: str
    file_name: str
    text: str
    needs_structure: bool
    device: Literal["cpu", "gpu"]


def _template(template_id: str, file_name: str) -> ScriptTemplate:
    text = resources.files(__package__).joinpath(file_name).read_text(encoding="utf-8")
    docstring = ast.get_docstring(ast.parse(text, file_name)) or ""
    fields: dict[str, str] = {}
    for line in docstring.splitlines():
        if not line.strip():
            break
        key, _, value = line.partition(":")
        if key in _KEYS:
            fields[_KEYS[key]] = value.strip()
    missing = sorted(set(_KEYS.values()) - set(fields))
    if missing:
        raise ValueError(f"the template {file_name} does not declare {', '.join(missing)}")
    if fields["device"] not in ("cpu", "gpu") or fields["needs_structure"] not in ("yes", "no"):
        raise ValueError(f"the template {file_name} declares a device other than cpu or gpu, "
                         "or a structure need other than yes or no")
    return ScriptTemplate(id=template_id, title=fields["title"],
                          description=fields["description"], file_name=file_name, text=text,
                          needs_structure=fields["needs_structure"] == "yes",
                          device=fields["device"])  # type: ignore[arg-type]


def list_templates() -> list[ScriptTemplate]:
    """Every starter template, in the order of the presets."""
    return [_template(template_id, file_name) for template_id, file_name in TEMPLATES]


def find_template(template_id: str) -> ScriptTemplate:
    """The template with this ID; KeyError naming the IDs when there is none."""
    for template in list_templates():
        if template.id == template_id:
            return template
    raise KeyError(f"there is no template {template_id!r}; the templates are "
                   f"{', '.join(t for t, _ in TEMPLATES)}")
