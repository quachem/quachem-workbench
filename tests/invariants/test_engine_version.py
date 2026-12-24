"""The engine image's version (ENGINE_VERSION in src/qchem_workbench/__init__.py) changes whenever
the files that decide what the image computes change.

Those files are everything under container/engine/ (the Dockerfile, its package lists and locks,
and the patches it applies), the Python modules that the job runner imports, found by
following the runner's imports within the package, together with the data files beside them,
and the qcw_script package, which a script job imports inside the image.
The image also installs the rest of the package and copies pyproject.toml, README.md, LICENSE,
NOTICE and hatch_build.py to build it, but the runner never imports or reads those, so a change
to them leaves an existing image valid. src/qchem_workbench/__init__.py is left out because it
holds the versions and this hash; a test below keeps it to those constants.

The hash is the SHA-256 of one line "<sha256 of file>  <path>" per file, in sorted path order,
with CRLF line endings read as LF, so a Windows checkout gives the same hash as Linux or macOS.
"""

import ast
import hashlib
import re
from pathlib import Path

import qchem_workbench

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
PACKAGE = "qchem_workbench"
VERSION_MODULE = SRC / PACKAGE / "__init__.py"


def _module_file(name: str) -> Path | None:
    path = SRC.joinpath(*name.split("."))
    if (path / "__init__.py").is_file():
        return path / "__init__.py"
    if path.with_suffix(".py").is_file():
        return path.with_suffix(".py")
    return None  # a name imported from a module, not a module of its own


def _imported_names(module: str, file: Path) -> list[str]:
    tree = ast.parse(file.read_text(encoding="utf-8"))
    package = module.split(".") if file.name == "__init__.py" else module.split(".")[:-1]
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            base = package[:len(package) - node.level + 1] if node.level else []
            target = ".".join(base + ([node.module] if node.module else []))
            names.append(target)
            names.extend(f"{target}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
    return [name for name in names if name == PACKAGE or name.startswith(PACKAGE + ".")]


def runner_modules() -> dict[str, Path]:
    """Every module of the package that the job runner imports, directly or through another."""
    runner = SRC / PACKAGE / "runner"
    pending = [f"{PACKAGE}.runner" + ("" if p.stem == "__init__" else f".{p.stem}")
               for p in runner.glob("*.py")]
    found: dict[str, Path] = {}
    while pending:
        name = pending.pop()
        file = _module_file(name)
        if name in found or file is None:
            continue
        found[name] = file
        parts = name.split(".")
        pending.extend(".".join(parts[:i]) for i in range(1, len(parts)))  # parent packages
        pending.extend(_imported_names(name, file))
    return found


def engine_input_files() -> list[Path]:
    engine = [p for p in (ROOT / "container" / "engine").rglob("*")
              if p.is_file() and "__pycache__" not in p.parts]
    modules = [p for p in runner_modules().values() if p != VERSION_MODULE]
    modules += [p for p in (SRC / "qcw_script").rglob("*.py") if "__pycache__" not in p.parts]
    folders = {p.parent for p in modules}
    data = [p for folder in folders for p in folder.iterdir()
            if p.is_file() and p.suffix not in (".py", ".pyc")]
    return sorted(set(engine + modules + data), key=lambda p: p.relative_to(ROOT).as_posix())


def engine_inputs_sha256() -> str:
    lines = []
    for path in engine_input_files():
        content = path.read_bytes().replace(b"\r\n", b"\n")
        name = path.relative_to(ROOT).as_posix()
        lines.append(f"{hashlib.sha256(content).hexdigest()}  {name}\n")
    return hashlib.sha256("".join(lines).encode("utf-8")).hexdigest()


def test_the_engine_version_changes_whenever_the_engine_build_inputs_change():
    actual = engine_inputs_sha256()
    assert actual == qchem_workbench.ENGINE_INPUTS_SHA256, (
        "The engine's build inputs changed, so the engine image changes. In "
        "src/qchem_workbench/__init__.py, bump ENGINE_VERSION if the current one has shipped in "
        "a release; if no release has shipped it yet, keep it and update only "
        f'ENGINE_INPUTS_SHA256 to "{actual}". Files hashed: '
        + ", ".join(p.relative_to(ROOT).as_posix() for p in engine_input_files()))


def test_the_default_engine_image_is_named_by_the_engine_version():
    assert re.fullmatch(r"\d+\.\d+\.\d+", qchem_workbench.ENGINE_VERSION)
    assert qchem_workbench.DEFAULT_IMAGE == f"qcw-engine:{qchem_workbench.ENGINE_VERSION}"


def test_the_package_init_left_out_of_the_engine_hash_holds_only_version_constants():
    tree = ast.parse(VERSION_MODULE.read_text(encoding="utf-8"))
    body = tree.body[1:] if isinstance(tree.body[0], ast.Expr) else tree.body  # the docstring
    assigned = [target.id for node in body if isinstance(node, ast.Assign)
                for target in node.targets if isinstance(target, ast.Name)]
    assert all(isinstance(node, ast.Assign) for node in body), "only assignments are allowed"
    assert assigned == ["__version__", "ENGINE_VERSION", "ENGINE_INPUTS_SHA256", "DEFAULT_IMAGE"]


def test_the_runner_imports_no_module_by_name_at_run_time():
    """The import walk above reads import statements only, so it would miss a module that the
    runner loads by name."""
    for name, path in runner_modules().items():
        text = path.read_text(encoding="utf-8")
        assert "import_module(" not in text and "__import__(" not in text, name


def test_the_validation_registry_can_change_without_a_new_engine_image():
    assert "qchem_workbench.core.validation_status" not in runner_modules()
