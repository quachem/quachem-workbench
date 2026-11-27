# Plan 1: Engine core implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A researcher writes a declarative TOML input, runs `qcw run input.toml`, and gets one result per molecule from PySCF or GPU4PySCF running in the pinned engine container. Each result includes energies, the optimised geometry, frequencies with IR intensities, thermochemistry, the dipole moment, frontier orbitals, full provenance and a generated methods paragraph.

**Architecture:** The `core` package holds the data models, the input format and the defaults resolver. It has no engine dependencies and runs in both the app and the container. The `runner` package runs only inside the engine container. It reads one job bundle folder, chooses CPU or GPU, runs PySCF or GPU4PySCF, and writes `output/result.json`. The `executors` package starts the container. The `cli` package ties these together. `chem` converts SMILES to 3D with RDKit on the app side, so the container never needs RDKit.

**Tech Stack:** Python 3.12+, pydantic 2, typer, RDKit, uv (dependency management), pytest, ruff, Docker, PySCF 2.15.1, GPU4PySCF 1.9.2, geomeTRIC 1.1.1, pyscf-properties (pinned commit).

**Roadmap position:** plan 1 of 8; see [2026-11-23-roadmap.md](2026-11-23-roadmap.md).

## Global Constraints

- Python `>=3.12` on the host and Python 3.12 in the container.
- The engine container is based on `nvidia/cuda:12.6.3-devel-ubuntu24.04@sha256:392c0df7b577ecae17a17f6ba7f2009c217bb4422f8431c053ae9af61a8c148a`.
- Engine pins (spec section 9): `pyscf==2.15.1`, `gpu4pyscf-cuda12x==1.9.2`, `gpu4pyscf-libxc-cuda12x==0.9.0`, `cupy-cuda12x==13.4.1`, `cutensor-cu12==2.2.0`, `pyscf-dispersion==1.7.0`, `basis-set-exchange==0.12`, `geometric==1.1.1`, and `pyscf-properties @ git+https://github.com/pyscf/properties@4eee5a430fb47eca5962f36fdcaf75c2b87e7ede`.
- Distribution name `qchem-workbench`, package `qchem_workbench`, command `qcw`. None of these is published to PyPI.
- Licence Apache-2.0. Any new dependency's licence is checked and recorded in `docs/decisions.md` before it is added.
- The runner makes no network calls, and the local executor always starts the container with `--network none`.
- Version 1 accepts closed-shell molecules only (multiplicity 1, even electron count) and no transition metals or lanthanides.
- Every chemistry default records its source and a provisional flag. Every offered method records its source and its citations.
- Results are immutable once written. They are published atomically (written to a temporary file, then hard-linked or moved into place) and are never overwritten.
- Every result records the digest of the engine image that produced it (`sha256:…`), and the models reject a missing digest.
- Every result is labelled as a gas-phase value.
- r2SCAN-3c runs on the CPU only until a GPU4PySCF release passes the GPU-against-CPU engine tests (spec chemistry defaults table).
- Tests are named for one behaviour and its outcome, and use visible fixtures with literal expected values.
- Commits carry the project lead's identity only, with no co-author trailer and no generated-by footer, and they happen only when the project lead has said to go ahead (CLAUDE.md).
- READMEs keep each paragraph and list item on one line.
- The host has no C compiler. Engine code and engine tests run inside the container. Host tests must pass without PySCF installed.

## File structure

```
pyproject.toml                         build, dependencies, tools
README.md  LICENSE  NOTICE  .gitignore  .dockerignore
container/engine/Dockerfile            engine image (targets: engine, engine-test)
container/engine/requirements.txt      direct engine pins
container/engine/requirements.lock     full frozen engine environment
scripts/engine-tests.sh                builds the test image and runs tests/engine in it
examples/water-opt-freq.toml           a runnable example input
src/qchem_workbench/
  __init__.py                          __version__
  core/
    __init__.py
    ids.py                             new_id()
    elements.py                        element symbols, atomic numbers, v1 exclusions
    molecule.py                        Molecule, XYZ parsing, content hash
    citations.py                       Citation registry
    methods.py                         MethodSpec registry (r2scan-3c, wb97x-3c, wb97x-v, b3lyp-d3bj, pbe0-d3bj, hf)
    defaults.py                        Default registry with sources
    calculation.py                     Task, CalculationRequest, ResolvedSetting, ResolvedCalculation, resolve()
    errors.py                          InputError, SettingError, UnknownMethodError
    inputfile.py                       TOML job input: MoleculeSpec, JobInput, load_job_input()
    bundle.py                          EngineImage, JobBundle, file layout constants
    result.py                          Result and its parts, write_result(), read_result()
    methods_text.py                    methods paragraph and citation list
  chem/
    __init__.py
    smiles.py                          molecule_from_smiles() (RDKit)
    materialise.py                     build_molecules(JobInput)
  runner/
    __init__.py
    __main__.py                        `python -m qchem_workbench.runner /bundle`
    gpuprobe.py                        prints GPU properties as JSON (run in a child process)
    device.py                          GpuInfo use, choose_device(), apply_gpu_mode()
    errors.py                          CalculationFailed, DeviceUnavailable
    engine.py                          build_scf(), run_scf(), scf_properties(), to_numpy()
    optimise.py                        optimise()
    frequencies.py                     harmonic_analysis_with_ir()
    run.py                             run_bundle()
  executors/
    __init__.py
    base.py                            ExecutionState, Submission, Executor protocol, EngineUnavailable
    local.py                           LocalDockerExecutor
  cli/
    __init__.py
    main.py                            `qcw run`, `qcw methods`, `qcw engine build|info`
tests/
  conftest.py                          shared fixtures (water molecule, canned result)
  unit/ ...                            host tests, no PySCF
  invariants/test_invariants.py        one test per guarantee, plain-English names
  engine/ ...                          run inside the engine-test image
  docker/test_local_executor_docker.py needs Docker and the built image (opt-in)
docs/evidence/2026-11-23-engine-probe/ probe scripts and results (already present)
```

---

### Task 1: Repository scaffold and tooling

**Files:**
- Create: `pyproject.toml`, `README.md`, `LICENSE`, `NOTICE`, `.gitignore`, `.dockerignore`, `src/qchem_workbench/__init__.py`, `tests/unit/test_package.py`

**Interfaces:**
- Produces: `qchem_workbench.__version__: str` (`"0.1.0.dev0"`), the `qcw` script entry point `qchem_workbench.cli.main:app` (created in Task 15), and the extras `app` (typer, RDKit) and dev group (pytest, ruff).

- [ ] **Step 1: Install uv**

Run: `python -m pip install --user uv==0.13.9` and then `python -m uv --version`
Expected: `uv 0.13.9`. Later steps write `uv`; if `uv` is not on PATH, use `python -m uv` instead.

- [ ] **Step 2: Write `pyproject.toml`**

```toml
[build-system]
requires = ["hatchling>=1.33"]
build-backend = "hatchling.build"

[project]
name = "qchem-workbench"
dynamic = ["version"]
description = "An open quantum-chemistry workbench for GPUs, built on PySCF and GPU4PySCF."
readme = "README.md"
license = "Apache-2.0"
license-files = ["LICENSE", "NOTICE"]
requires-python = ">=3.12"
dependencies = ["pydantic>=2.14,<3"]

[project.optional-dependencies]
app = ["typer>=0.29,<1", "rdkit>=2026.9"]

[project.scripts]
qcw = "qchem_workbench.cli.main:app"

[dependency-groups]
dev = ["pytest>=9.2", "ruff>=0.17"]

[tool.hatch.version]
path = "src/qchem_workbench/__init__.py"

[tool.hatch.build.targets.wheel]
packages = ["src/qchem_workbench"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-ra --strict-markers"
markers = [
  "engine: needs PySCF; runs inside the engine-test container",
  "gpu: needs a usable NVIDIA GPU inside the engine-test container",
  "docker: needs Docker and the built engine image on the host (set QCW_DOCKER_TESTS=1)",
]

[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP"]
```

- [ ] **Step 3: Write the failing test** `tests/unit/test_package.py`

```python
import qchem_workbench


def test_package_reports_its_development_version():
    assert qchem_workbench.__version__ == "0.1.0.dev0"
```

- [ ] **Step 4: Write `src/qchem_workbench/__init__.py`**

```python
"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.1.0.dev0"
```

- [ ] **Step 5: Write `LICENSE`, `NOTICE`, `.gitignore`, `.dockerignore` and `README.md`**

Run: `curl -fsSL -o LICENSE https://www.apache.org/licenses/LICENSE-2.0.txt` and then `head -3 LICENSE`
Expected: the first lines read `Apache License` / `Version 2.0, January 2004`.

`NOTICE`:

```
qchem-workbench (working name)
Copyright 2026 the qchem-workbench authors

This product is licensed under the Apache License, Version 2.0 (see LICENSE).

The engine container image built from container/engine/Dockerfile contains third-party
software under its own licences, including PySCF and GPU4PySCF (Apache-2.0), Libxc and XCFun
(MPL-2.0), dftd4, simple-dftd3 and gCP (LGPL-3.0), geomeTRIC (BSD 3-clause Non-AI License),
basis-set-exchange (BSD-3-Clause), and NVIDIA CUDA components under NVIDIA's licence terms.
See docs/decisions.md for the licence record.
```

`.gitignore`:

```
__pycache__/
*.py[cod]
.venv/
.pytest_cache/
.ruff_cache/
dist/
build/
*.egg-info/
results/
```

`.dockerignore`:

```
.git
.venv
**/__pycache__
.pytest_cache
.ruff_cache
results
docs
```

`README.md` (one line per paragraph or list item):

```markdown
# qchem-workbench

qchem-workbench (working name) is an open quantum-chemistry workbench for GPUs, built on PySCF and GPU4PySCF. The project is in development; see docs/spec.md for the approved specification.

## Development setup

The setup below is verified on Windows 11 with Git Bash, Docker Desktop (WSL2 backend) and an NVIDIA GPU. The host needs no C compiler, because all engine work runs in the engine container.

- Install the app and its development tools with `uv sync --extra app`.
- Run the host tests with `uv run pytest tests/unit tests/invariants`.
- Build the engine image with `uv run qcw engine build`.
- Run the engine tests inside the container with `bash scripts/engine-tests.sh`.
- Run the example with `uv run qcw run examples/water-opt-freq.toml`.
```

- [ ] **Step 6: Sync and run the test**

Run: `uv sync --extra app` and then `uv run pytest tests/unit/test_package.py -v`
Expected: `1 passed`.

- [ ] **Step 7: Commit (with the project lead's go-ahead)**

```bash
git add pyproject.toml uv.lock README.md LICENSE NOTICE .gitignore .dockerignore src tests
git commit -m "Scaffold the qchem-workbench package"
```

---

### Task 2: Molecule model

**Files:**
- Create: `src/qchem_workbench/core/__init__.py` (empty), `src/qchem_workbench/core/ids.py`, `src/qchem_workbench/core/elements.py`, `src/qchem_workbench/core/molecule.py`, `tests/conftest.py`, `tests/unit/test_molecule.py`

**Interfaces:**
- Produces:
  - `new_id() -> str` (a UUID4 string).
  - `ATOMIC_NUMBER: dict[str, int]`, `normalise_symbol(text: str) -> str`.
  - `Molecule`: a frozen pydantic model with the fields `schema_version: Literal[1]`, `name: str | None`, `elements: tuple[str, ...]`, `coordinates_angstrom: tuple[tuple[float, float, float], ...]`, `charge: int`, `multiplicity: int`, `bonds: tuple[tuple[int, int, float], ...] | None` and `parent_hash: str | None`.
  - Members of `Molecule`: the properties `content_hash -> str` (`"sha256:<64 hex>"`) and `n_electrons -> int`; the methods `to_xyz() -> str` and `with_coordinates(coords) -> Molecule`; and the classmethod `from_xyz(text, *, charge=0, multiplicity=1, name=None) -> Molecule`.
  - The fixture `water` in `tests/conftest.py`.

- [ ] **Step 1: Write the shared fixture** `tests/conftest.py`

```python
import pytest

from qchem_workbench.core.molecule import Molecule

# Geometry used by the 2026-11-23 engine probe (docs/evidence/2026-11-23-engine-probe).
WATER_XYZ = """3
water
O 0.0000 0.0000 0.1173
H 0.0000 0.7572 -0.4692
H 0.0000 -0.7572 -0.4692
"""


@pytest.fixture
def water() -> Molecule:
    return Molecule.from_xyz(WATER_XYZ, name="water")
```

- [ ] **Step 2: Write the failing tests** `tests/unit/test_molecule.py`

```python
import pytest
from pydantic import ValidationError

from qchem_workbench.core.molecule import Molecule


def test_xyz_with_header_parses_elements_and_coordinates(water):
    assert water.elements == ("O", "H", "H")
    assert water.coordinates_angstrom[1] == (0.0, 0.7572, -0.4692)
    assert water.charge == 0 and water.multiplicity == 1


def test_xyz_without_header_and_lowercase_symbols_parses():
    mol = Molecule.from_xyz("o 0 0 0.1173\nh 0 0.7572 -0.4692\nh 0 -0.7572 -0.4692")
    assert mol.elements == ("O", "H", "H")


def test_xyz_round_trip_preserves_structure(water):
    again = Molecule.from_xyz(water.to_xyz(), name="water")
    assert again.content_hash == water.content_hash


def test_content_hash_ignores_differences_below_1e_minus_9_angstrom(water):
    shifted = water.with_coordinates(
        [(x, y, z + 1e-10) for (x, y, z) in water.coordinates_angstrom]
    )
    assert shifted.content_hash == water.content_hash


def test_content_hash_changes_when_an_atom_moves(water):
    moved = water.with_coordinates(
        [(x, y, z + 0.01) for (x, y, z) in water.coordinates_angstrom]
    )
    assert moved.content_hash != water.content_hash


def test_content_hash_has_sha256_form(water):
    assert water.content_hash.startswith("sha256:")
    assert len(water.content_hash) == len("sha256:") + 64


def test_with_coordinates_records_the_parent_hash(water):
    child = water.with_coordinates(water.coordinates_angstrom)
    assert child.parent_hash == water.content_hash


def test_water_has_ten_electrons(water):
    assert water.n_electrons == 10


def test_odd_electron_count_is_rejected():
    with pytest.raises(ValidationError, match="odd number of electrons"):
        Molecule(elements=("O", "H"), coordinates_angstrom=((0, 0, 0), (0, 0, 0.97)))


def test_open_shell_multiplicity_is_rejected():
    with pytest.raises(ValidationError, match="open-shell"):
        Molecule(
            elements=("O", "O"),
            coordinates_angstrom=((0, 0, 0), (0, 0, 1.21)),
            multiplicity=3,
        )


def test_transition_metal_is_rejected():
    with pytest.raises(ValidationError, match="transition metals"):
        Molecule(elements=("Fe", "C", "O"),
                 coordinates_angstrom=((0, 0, 0), (0, 0, 1.8), (0, 0, 2.95)))


def test_unknown_element_is_rejected():
    with pytest.raises(ValidationError, match="unknown element 'Xx'"):
        Molecule(elements=("Xx", "H"), coordinates_angstrom=((0, 0, 0), (0, 0, 1)))


def test_mismatched_element_and_coordinate_counts_are_rejected():
    with pytest.raises(ValidationError, match="2 elements but 1 coordinate rows"):
        Molecule(elements=("H", "H"), coordinates_angstrom=((0, 0, 0),))


def test_xyz_header_count_mismatch_is_rejected():
    with pytest.raises(ValueError, match="header says 3 atoms but 2 were found"):
        Molecule.from_xyz("3\ncomment\nH 0 0 0\nH 0 0 0.74\n")
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `uv run pytest tests/unit/test_molecule.py -v`
Expected: collection error `ModuleNotFoundError: No module named 'qchem_workbench.core'`.

- [ ] **Step 4: Write `src/qchem_workbench/core/ids.py`**

```python
import uuid


def new_id() -> str:
    """Return a globally unique identifier (UUID4) for jobs, results and bundles."""
    return str(uuid.uuid4())
```

- [ ] **Step 5: Write `src/qchem_workbench/core/elements.py`**

```python
ELEMENTS: tuple[str, ...] = (
    "H", "He", "Li", "Be", "B", "C", "N", "O", "F", "Ne", "Na", "Mg", "Al", "Si", "P", "S",
    "Cl", "Ar", "K", "Ca", "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn", "Ga",
    "Ge", "As", "Se", "Br", "Kr", "Rb", "Sr", "Y", "Zr", "Nb", "Mo", "Tc", "Ru", "Rh", "Pd",
    "Ag", "Cd", "In", "Sn", "Sb", "Te", "I", "Xe", "Cs", "Ba", "La", "Ce", "Pr", "Nd", "Pm",
    "Sm", "Eu", "Gd", "Tb", "Dy", "Ho", "Er", "Tm", "Yb", "Lu", "Hf", "Ta", "W", "Re", "Os",
    "Ir", "Pt", "Au", "Hg", "Tl", "Pb", "Bi", "Po", "At", "Rn",
)
ATOMIC_NUMBER: dict[str, int] = {symbol: z for z, symbol in enumerate(ELEMENTS, start=1)}

# Spec section 5: version 1 leaves out transition metals (and, with them, the lanthanides).
EXCLUDED_IN_V1: frozenset[str] = frozenset(
    ELEMENTS[20:30] + ELEMENTS[38:48] + ELEMENTS[56:80]
)


def normalise_symbol(text: str) -> str:
    """Return the conventional capitalisation of an element symbol, for example 'cl' -> 'Cl'."""
    text = text.strip()
    return text[:1].upper() + text[1:].lower()
```

- [ ] **Step 6: Write `src/qchem_workbench/core/molecule.py`**

```python
import hashlib
import json
from collections.abc import Iterable, Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from .elements import ATOMIC_NUMBER, EXCLUDED_IN_V1, normalise_symbol

Coordinate = tuple[float, float, float]


class Molecule(BaseModel):
    """An immutable molecular structure. Editing produces a new Molecule with parent_hash set."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    name: str | None = None
    elements: tuple[str, ...]
    coordinates_angstrom: tuple[Coordinate, ...]
    charge: int = 0
    multiplicity: int = 1
    # (atom index, atom index, bond order); informational only, excluded from the content hash.
    bonds: tuple[tuple[int, int, float], ...] | None = None
    parent_hash: str | None = None

    @model_validator(mode="after")
    def _check(self) -> "Molecule":
        if not self.elements:
            raise ValueError("a molecule needs at least one atom")
        if len(self.elements) != len(self.coordinates_angstrom):
            raise ValueError(
                f"{len(self.elements)} elements but "
                f"{len(self.coordinates_angstrom)} coordinate rows"
            )
        for symbol in self.elements:
            if symbol not in ATOMIC_NUMBER:
                raise ValueError(f"unknown element {symbol!r}")
            if symbol in EXCLUDED_IN_V1:
                raise ValueError(
                    f"{symbol}: transition metals and lanthanides are outside version 1"
                )
        if self.multiplicity != 1:
            raise ValueError(
                "open-shell molecules (multiplicity other than 1) are outside version 1"
            )
        if self.n_electrons % 2 != 0:
            raise ValueError(
                f"an odd number of electrons ({self.n_electrons}) cannot be closed-shell; "
                "check the charge"
            )
        return self

    @property
    def n_electrons(self) -> int:
        return sum(ATOMIC_NUMBER[s] for s in self.elements) - self.charge

    @property
    def content_hash(self) -> str:
        payload = {
            "elements": list(self.elements),
            "coordinates": [[round(c, 9) + 0.0 for c in row] for row in self.coordinates_angstrom],
            "charge": self.charge,
            "multiplicity": self.multiplicity,
        }
        text = json.dumps(payload, separators=(",", ":"), sort_keys=True)
        return "sha256:" + hashlib.sha256(text.encode()).hexdigest()

    def with_coordinates(self, coordinates: Iterable[Sequence[float]]) -> "Molecule":
        rows = tuple(tuple(float(c) for c in row) for row in coordinates)
        return self.model_copy(
            update={"coordinates_angstrom": rows, "parent_hash": self.content_hash}
        )

    def to_xyz(self) -> str:
        lines = [str(len(self.elements)), self.name or ""]
        for symbol, (x, y, z) in zip(self.elements, self.coordinates_angstrom, strict=True):
            lines.append(f"{symbol} {x:.10f} {y:.10f} {z:.10f}")
        return "\n".join(lines) + "\n"

    @classmethod
    def from_xyz(
        cls, text: str, *, charge: int = 0, multiplicity: int = 1, name: str | None = None
    ) -> "Molecule":
        lines = [line.strip() for line in text.strip().splitlines()]
        expected: int | None = None
        if lines and lines[0].isdigit():
            expected = int(lines[0])
            lines = lines[2:]
        elements, coords = [], []
        for line in lines:
            if not line:
                continue
            parts = line.split()
            if len(parts) < 4:
                raise ValueError(f"XYZ line needs an element and three coordinates: {line!r}")
            elements.append(normalise_symbol(parts[0]))
            coords.append(tuple(float(v) for v in parts[1:4]))
        if expected is not None and expected != len(elements):
            raise ValueError(f"XYZ header says {expected} atoms but {len(elements)} were found")
        return cls(
            name=name,
            elements=tuple(elements),
            coordinates_angstrom=tuple(coords),
            charge=charge,
            multiplicity=multiplicity,
        )
```

- [ ] **Step 7: Run the tests**

Run: `uv run pytest tests/unit/test_molecule.py -v`
Expected: `14 passed`.

- [ ] **Step 8: Commit (with the project lead's go-ahead)**

```bash
git add src/qchem_workbench/core tests/conftest.py tests/unit/test_molecule.py
git commit -m "Add the immutable Molecule model with XYZ parsing and content hashes"
```

---

### Task 3: Methods, citations, defaults and the resolver

**Files:**
- Create: `src/qchem_workbench/core/errors.py`, `src/qchem_workbench/core/citations.py`, `src/qchem_workbench/core/methods.py`, `src/qchem_workbench/core/defaults.py`, `src/qchem_workbench/core/calculation.py`, `tests/unit/test_calculation.py`, `tests/invariants/test_invariants.py`

**Interfaces:**
- Consumes: nothing from earlier tasks.
- Produces:
  - `InputError`, `SettingError` and `UnknownMethodError`, all subclasses of `ValueError`.
  - `Citation(key, short, full)` and `CITATIONS: dict[str, Citation]`.
  - `MethodSpec` (fields: `name`, `display`, `kind: Literal["composite-3c","dft","hf"]`, `pyscf_xc: str | None`, `default_basis: str`, `basis_fixed: bool`, `density_fitting: bool`, `density_fitting_source: str`, `gpu_enabled: bool`, `gpu_source: str`, `methods_template: str`, `citations: tuple[str, ...]`, `source: str`) and `METHODS: dict[str, MethodSpec]`.
  - `Default(value, source, provisional=True)` and `DEFAULTS: dict[str, Default]`.
  - `Task` (StrEnum: `single-point`, `opt`, `freq`, `opt-freq`); `CalculationRequest`; `ResolvedSetting(value, origin, source, provisional)`; `ResolvedCalculation(task, settings)` with `.value(key)` and `.provisional_defaults() -> list[str]`; and `resolve(request) -> ResolvedCalculation`.
  - The setting keys are `method`, `basis`, `density_fitting`, `device`, `scf_conv_tol`, `scf_max_cycle`, `grid_level`, `optimizer`, `opt_max_steps`, `opt_convergence`, `temperature_k` and `pressure_pa`.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_calculation.py`

```python
import pytest

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.errors import SettingError, UnknownMethodError


def test_unspecified_method_resolves_to_r2scan3c_from_the_defaults_table():
    calc = resolve(CalculationRequest(task=Task.OPT_FREQ))
    method = calc.settings["method"]
    assert method.value == "r2scan-3c"
    assert method.origin == "default"
    assert "Grimme" in method.source
    assert method.provisional is True


def test_r2scan3c_basis_is_fixed_by_the_method_definition():
    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT))
    assert calc.value("basis") == "def2-mtzvpp"
    assert calc.settings["basis"].origin == "method"
    assert calc.value("density_fitting") is True


def test_r2scan3c_with_a_different_basis_is_rejected():
    with pytest.raises(SettingError, match="r2SCAN-3c is defined with def2-mTZVPP"):
        resolve(CalculationRequest(task=Task.SINGLE_POINT, basis="def2-svp"))


def test_user_supplied_value_is_marked_as_set_by_the_user():
    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, scf_conv_tol=1e-10))
    assert calc.value("scf_conv_tol") == 1e-10
    assert calc.settings["scf_conv_tol"].origin == "user"
    assert calc.settings["scf_conv_tol"].provisional is False


def test_dft_method_takes_the_default_basis_def2_tzvp():
    calc = resolve(CalculationRequest(task=Task.FREQ, method="B3LYP-D3BJ"))
    assert calc.value("method") == "b3lyp-d3bj"
    assert calc.value("basis") == "def2-tzvp"
    assert calc.value("density_fitting") is False


def test_unknown_method_error_lists_the_available_methods():
    with pytest.raises(UnknownMethodError, match="b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c, wb97x-3c, wb97x-v"):
        resolve(CalculationRequest(task=Task.SINGLE_POINT, method="m06-2x"))


def test_resolved_calculation_survives_a_json_round_trip():
    calc = resolve(CalculationRequest(task=Task.OPT_FREQ))
    again = type(calc).model_validate_json(calc.model_dump_json())
    assert again == calc


def test_provisional_defaults_lists_only_unchanged_provisional_settings():
    calc = resolve(CalculationRequest(task=Task.OPT, scf_conv_tol=1e-10))
    names = calc.provisional_defaults()
    assert "method" in names and "scf_conv_tol" not in names and "basis" not in names
```

`tests/invariants/test_invariants.py` (later tasks add more tests to this file):

```python
"""One test per guarantee in spec section 7, named in plain English."""

from qchem_workbench.core.citations import CITATIONS
from qchem_workbench.core.defaults import DEFAULTS
from qchem_workbench.core.methods import METHODS


def test_every_chemistry_default_records_its_source():
    for key, default in DEFAULTS.items():
        assert default.source.strip(), f"default {key!r} has no source"


def test_every_offered_method_records_its_source_and_known_citations():
    for name, spec in METHODS.items():
        assert spec.source.strip(), f"method {name!r} has no source"
        assert spec.gpu_source.strip(), f"method {name!r} has no GPU-enablement source"
        assert spec.citations, f"method {name!r} has no citations"
        for key in spec.citations:
            assert key in CITATIONS, f"method {name!r} cites unknown key {key!r}"


def test_every_offered_method_states_its_caveats_for_the_researcher():
    for name, spec in METHODS.items():
        assert spec.notes.strip(), f"method {name!r} has no caveat notes"
        if not spec.cpu_gradients:
            assert spec.cpu_gradients_source.strip(), (
                f"method {name!r} has no source for its CPU-gradient limit"
            )
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest tests/unit/test_calculation.py tests/invariants -v`
Expected: collection errors for `qchem_workbench.core.calculation` and `qchem_workbench.core.citations`.

- [ ] **Step 3: Write `src/qchem_workbench/core/errors.py`**

```python
class InputError(ValueError):
    """The job input file or a molecule in it is invalid."""


class SettingError(ValueError):
    """A calculation setting is invalid or contradicts the chosen method."""


class UnknownMethodError(SettingError):
    """The requested method is not offered."""
```

- [ ] **Step 4: Write `src/qchem_workbench/core/citations.py`**

Each entry is checked against the publisher's page (DOI or arXiv) in Step 5 of Task 13, before any methods paragraph is shown to a researcher.

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class Citation:
    key: str
    short: str
    full: str


_ALL = [
    Citation("pyscf", "Sun et al., 2020",
             "Q. Sun et al., Recent developments in the PySCF program package, "
             "J. Chem. Phys. 153, 024109 (2020)."),
    Citation("gpu4pyscf-2024a", "Wu et al., 2024",
             "X. Wu et al., Enhancing GPU-acceleration in the Python-based Simulations of "
             "Chemistry Framework, arXiv:2404.09452 (2024)."),
    Citation("gpu4pyscf-2024b", "Li et al., 2024",
             "R. Li, Q. Sun, X. Zhang, G. K.-L. Chan, Introducing GPU-acceleration into the "
             "Python-based Simulations of Chemistry Framework, arXiv:2407.09700 (2024)."),
    Citation("libxc", "Lehtola et al., 2018",
             "S. Lehtola, C. Steigemann, M. J. T. Oliveira, M. A. L. Marques, Recent "
             "developments in Libxc, SoftwareX 7, 1 (2018)."),
    Citation("geometric", "Wang and Song, 2016",
             "L.-P. Wang, C. Song, Geometry optimization made simple with translation and "
             "rotation coordinates, J. Chem. Phys. 144, 214108 (2016)."),
    Citation("r2scan3c", "Grimme et al., 2021",
             "S. Grimme, A. Hansen, S. Ehlert, J.-M. Mewes, r2SCAN-3c: A \"Swiss army knife\" "
             "composite electronic-structure method, J. Chem. Phys. 154, 064103 (2021)."),
    Citation("r2scan", "Furness et al., 2020",
             "J. W. Furness, A. D. Kaplan, J. Ning, J. P. Perdew, J. Sun, Accurate and "
             "numerically efficient r2SCAN meta-generalized gradient approximation, "
             "J. Phys. Chem. Lett. 11, 8208 (2020)."),
    Citation("d4", "Caldeweyher et al., 2019",
             "E. Caldeweyher et al., A generally applicable atomic-charge dependent London "
             "dispersion correction, J. Chem. Phys. 150, 154122 (2019)."),
    Citation("gcp", "Kruse and Grimme, 2012",
             "H. Kruse, S. Grimme, A geometrical correction for the inter- and intra-molecular "
             "basis set superposition error in Hartree-Fock and density functional theory "
             "calculations for large systems, J. Chem. Phys. 136, 154101 (2012)."),
    Citation("d3", "Grimme et al., 2010",
             "S. Grimme, J. Antony, S. Ehrlich, H. Krieg, A consistent and accurate ab initio "
             "parametrization of density functional dispersion correction (DFT-D) for the 94 "
             "elements H-Pu, J. Chem. Phys. 132, 154104 (2010)."),
    Citation("bj", "Grimme et al., 2011",
             "S. Grimme, S. Ehrlich, L. Goerigk, Effect of the damping function in dispersion "
             "corrected density functional theory, J. Comput. Chem. 32, 1456 (2011)."),
    Citation("b3lyp", "Becke, 1993",
             "A. D. Becke, Density-functional thermochemistry. III. The role of exact exchange, "
             "J. Chem. Phys. 98, 5648 (1993)."),
    Citation("lyp", "Lee et al., 1988",
             "C. Lee, W. Yang, R. G. Parr, Development of the Colle-Salvetti correlation-energy "
             "formula into a functional of the electron density, Phys. Rev. B 37, 785 (1988)."),
    Citation("pbe0", "Adamo and Barone, 1999",
             "C. Adamo, V. Barone, Toward reliable density functional methods without "
             "adjustable parameters: The PBE0 model, J. Chem. Phys. 110, 6158 (1999)."),
    Citation("wb97x3c", "Müller et al., 2023",
             "M. Müller, A. Hansen, S. Grimme, ωB97X-3c: A composite range-separated hybrid "
             "DFT method with a molecule-optimized polarized valence double-ζ basis set, "
             "J. Chem. Phys. 158, 014103 (2023)."),
    Citation("wb97xv", "Mardirossian and Head-Gordon, 2014",
             "N. Mardirossian, M. Head-Gordon, ωB97X-V: A 10-parameter, range-separated hybrid, "
             "generalized gradient approximation density functional with nonlocal correlation, "
             "designed by a survival-of-the-fittest strategy, Phys. Chem. Chem. Phys. 16, 9904 "
             "(2014)."),
    Citation("vv10", "Vydrov and Van Voorhis, 2010",
             "O. A. Vydrov, T. Van Voorhis, Nonlocal van der Waals density functional: The "
             "simpler the better, J. Chem. Phys. 133, 244103 (2010)."),
    Citation("def2", "Weigend and Ahlrichs, 2005",
             "F. Weigend, R. Ahlrichs, Balanced basis sets of split valence, triple zeta "
             "valence and quadruple zeta valence quality for H to Rn, Phys. Chem. Chem. Phys. "
             "7, 3297 (2005)."),
]

CITATIONS: dict[str, Citation] = {c.key: c for c in _ALL}
```

- [ ] **Step 5: Write `src/qchem_workbench/core/methods.py`**

```python
from dataclasses import dataclass
from typing import Literal

PROBE = "Engine probe of 2026-11-23 (docs/evidence/2026-11-23-engine-probe)"


@dataclass(frozen=True)
class MethodSpec:
    name: str
    display: str
    kind: Literal["composite-3c", "dft", "hf"]
    pyscf_xc: str | None
    default_basis: str
    basis_fixed: bool
    density_fitting: bool
    density_fitting_source: str
    gpu_enabled: bool
    gpu_source: str
    methods_template: str
    citations: tuple[str, ...]
    source: str
    # Plain-language caveats shown wherever a researcher chooses a method.
    notes: str
    # False when the CPU engine has no analytic gradients, so optimisations and
    # frequencies need the GPU.
    cpu_gradients: bool = True
    cpu_gradients_source: str = ""


_DEFS_TABLE = "Spec section 4, chemistry defaults table"
_D3BJ = "with the D3 dispersion correction {cite:d3} and Becke-Johnson damping {cite:bj}"

METHODS: dict[str, MethodSpec] = {
    "r2scan-3c": MethodSpec(
        name="r2scan-3c", display="r2SCAN-3c", kind="composite-3c", pyscf_xc="r2scan-3c",
        default_basis="def2-mtzvpp", basis_fixed=True, density_fitting=True,
        density_fitting_source="r2SCAN-3c is defined with RI-J density fitting "
        "(Grimme et al., J. Chem. Phys. 2021, 154, 064103; PySCF dft3c)",
        gpu_enabled=False,
        gpu_source=f"{PROBE}: GPU4PySCF 1.9.2 raises 'Only wb97x-3c is supported'; "
        "support is merged upstream (pyscf/gpu4pyscf#1032) but unreleased",
        methods_template="The electronic structure method was r2SCAN-3c {cite:r2scan3c}, "
        "which combines the r2SCAN functional {cite:r2scan} with the D4 dispersion correction "
        "{cite:d4} and the geometrical counterpoise correction gCP {cite:gcp} in the "
        "def2-mTZVPP basis set, with density fitting of the Coulomb term",
        citations=("r2scan3c", "r2scan", "d4", "gcp"),
        source=f"Grimme et al., J. Chem. Phys. 2021, 154, 064103; {_DEFS_TABLE}",
        notes="The default: a fast all-round method for geometries, frequencies and energies. "
        "It runs on the CPU only for now, because the released GPU engine does not support it "
        "yet.",
    ),
    "b3lyp-d3bj": MethodSpec(
        name="b3lyp-d3bj", display="B3LYP-D3(BJ)", kind="dft", pyscf_xc="b3lyp-d3bj",
        default_basis="def2-tzvp", basis_fixed=False, density_fitting=False,
        density_fitting_source="Workbench choice: exact Coulomb and exchange for non-composite "
        "methods; provisional",
        gpu_enabled=True, gpu_source=f"{PROBE}: CPU and GPU energies agree to 7e-12 hartree",
        methods_template="The electronic structure method was B3LYP {cite:b3lyp} {cite:lyp}, "
        "in the Libxc definition with VWN-RPA correlation {cite:libxc}, " + _D3BJ
        + ", in the {basis} basis set {cite:def2}",
        citations=("b3lyp", "lyp", "libxc", "d3", "bj", "def2"),
        source=f"{_DEFS_TABLE}; variant from {PROBE} (Libxc functional 402)",
        notes="The most widely used hybrid, useful for comparison with published work. This "
        "is the Libxc definition with VWN-RPA correlation; some programs use VWN5, which "
        "gives slightly different energies.",
    ),
    "pbe0-d3bj": MethodSpec(
        name="pbe0-d3bj", display="PBE0-D3(BJ)", kind="dft", pyscf_xc="pbe0-d3bj",
        default_basis="def2-tzvp", basis_fixed=False, density_fitting=False,
        density_fitting_source="Workbench choice: exact Coulomb and exchange for non-composite "
        "methods; provisional",
        gpu_enabled=True, gpu_source=f"{PROBE}: CPU and GPU energies agree to 7e-12 hartree",
        methods_template="The electronic structure method was PBE0 {cite:pbe0} {cite:libxc}, "
        + _D3BJ + ", in the {basis} basis set {cite:def2}",
        citations=("pbe0", "libxc", "d3", "bj", "def2"),
        source=_DEFS_TABLE,
        notes="A widely used hybrid with no empirical fitting in the functional itself, "
        "useful as a second opinion beside B3LYP-D3(BJ).",
    ),
    "wb97x-3c": MethodSpec(
        name="wb97x-3c", display="ωB97X-3c", kind="composite-3c", pyscf_xc="wb97x-3c",
        default_basis="grimme vdzp", basis_fixed=True, density_fitting=False,
        density_fitting_source="Workbench choice: exact Coulomb and exchange; PySCF has no "
        "dedicated auxiliary basis for vDZP (pyscf/dft/dft3c.py); provisional",
        gpu_enabled=True,
        gpu_source=f"{PROBE} (probes 4 and 4b): CPU and GPU agree to 9e-13 hartree in energy, "
        "4e-7 hartree/bohr in gradient and 0.2 cm-1 in frequencies",
        methods_template="The electronic structure method was ωB97X-3c {cite:wb97x3c}, which "
        "combines the ωB97X-V functional {cite:wb97xv} without its VV10 term with the D4 "
        "dispersion correction {cite:d4} in the vDZP basis set and its effective core "
        "potentials",
        citations=("wb97x3c", "wb97xv", "d4"),
        source="Müller, Hansen and Grimme, J. Chem. Phys. 2023, 158, 014103; approved by "
        f"the project lead on 2026-11-23 ({_DEFS_TABLE}; docs/decisions.md)",
        notes="A range-separated hybrid that runs on both the CPU and the GPU. It uses a "
        "compact basis set designed for it, which keeps it cheap; it is newer than the other "
        "options, so fewer published benchmarks use it.",
    ),
    "wb97x-v": MethodSpec(
        name="wb97x-v", display="ωB97X-V", kind="dft", pyscf_xc="wb97x-v",
        default_basis="def2-tzvp", basis_fixed=False, density_fitting=False,
        density_fitting_source="Workbench choice: exact Coulomb and exchange for non-composite "
        "methods; provisional",
        gpu_enabled=True,
        gpu_source=f"{PROBE} (probe 3): GPU energy, gradient and Hessian run; the GPU energy "
        "matches the CPU to 6e-9 hartree",
        methods_template="The electronic structure method was ωB97X-V {cite:wb97xv} "
        "{cite:libxc}, including its VV10 nonlocal correlation {cite:vv10}, in the {basis} "
        "basis set {cite:def2}",
        citations=("wb97xv", "libxc", "vv10", "def2"),
        source="Mardirossian and Head-Gordon, Phys. Chem. Chem. Phys. 2014, 16, 9904; added "
        "at the project lead's request on 2026-11-23 for researchers with a GPU",
        notes="One of the most accurate hybrids in large benchmarks. Optimisations and "
        "frequencies need an NVIDIA GPU, because the CPU engine has no gradients for it; "
        "single-point energies also run on the CPU. Without a GPU, choose ωB97X-3c.",
        cpu_gradients=False,
        cpu_gradients_source=f"{PROBE} (probe 3): PySCF 2.15.1 raises NotImplementedError "
        "for the ωB97X-V CPU gradient",
    ),
    "hf": MethodSpec(
        name="hf", display="Hartree-Fock", kind="hf", pyscf_xc=None,
        default_basis="def2-tzvp", basis_fixed=False, density_fitting=False,
        density_fitting_source="Workbench choice: exact Coulomb and exchange; provisional",
        gpu_enabled=True,
        gpu_source="Spec section 9: GPU Hartree-Fock matched the CPU on 2026-11-23",
        methods_template="The electronic structure method was restricted Hartree-Fock in "
        "the {basis} basis set {cite:def2}",
        citations=("def2",),
        source=_DEFS_TABLE,
        notes="No electron correlation, so energies and frequencies are less accurate than the "
        "other options; mainly useful for teaching and for checking results.",
    ),
}

BASIS_DISPLAY: dict[str, str] = {
    "def2-svp": "def2-SVP", "def2-tzvp": "def2-TZVP", "def2-tzvpp": "def2-TZVPP",
    "def2-qzvp": "def2-QZVP", "def2-mtzvpp": "def2-mTZVPP", "grimme vdzp": "vDZP",
}
```

- [ ] **Step 6: Write `src/qchem_workbench/core/defaults.py`**

```python
from dataclasses import dataclass
from typing import Any

_PYSCF = "PySCF 2.15.1 default"


@dataclass(frozen=True)
class Default:
    value: Any
    source: str
    provisional: bool = True


DEFAULTS: dict[str, Default] = {
    "method": Default("r2scan-3c", "Grimme et al., J. Chem. Phys. 2021, 154, 064103; spec "
                      "section 4, chemistry defaults table"),
    "basis": Default("def2-tzvp", "Spec section 4, chemistry defaults table (higher-level "
                     "options use def2-TZVP)"),
    "device": Default("auto", "Spec section 3: the GPU when it is usable and enabled for the "
                      "method, otherwise the CPU"),
    "scf_conv_tol": Default(1e-9, f"{_PYSCF} (scf.hf.SCF.conv_tol)"),
    "scf_max_cycle": Default(100, "PySCF 2.15.1 allows 50 cycles; the workbench allows 100 "
                             "before reporting non-convergence"),
    "grid_level": Default(3, f"{_PYSCF} (dft.gen_grid.Grids.level)"),
    "optimizer": Default("geometric", "geomeTRIC 1.1.1, a required dependency of GPU4PySCF "
                         "1.9.2; geomeTRIC against pyberny is an open question for the "
                         "chemist collaborator"),
    "opt_max_steps": Default(100, f"{_PYSCF} (geomopt.geometric_solver.kernel maxsteps)"),
    "opt_convergence": Default(
        {"convergence_energy": 1e-6, "convergence_grms": 3e-4, "convergence_gmax": 4.5e-4,
         "convergence_drms": 1.2e-3, "convergence_dmax": 1.8e-3},
        f"{_PYSCF} (geomopt.geometric_solver.kernel docstring; geomeTRIC defaults)"),
    "temperature_k": Default(298.15, "IUPAC standard ambient temperature"),
    "pressure_pa": Default(101325.0, f"{_PYSCF} (hessian.thermo.thermo pressure, 1 atm)"),
}
```

- [ ] **Step 7: Write `src/qchem_workbench/core/calculation.py`**

```python
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from .defaults import DEFAULTS
from .errors import SettingError, UnknownMethodError
from .methods import BASIS_DISPLAY, METHODS


class Task(StrEnum):
    SINGLE_POINT = "single-point"
    OPT = "opt"
    FREQ = "freq"
    OPT_FREQ = "opt-freq"


class CalculationRequest(BaseModel):
    """What the researcher asked for. Unset fields are filled by resolve()."""

    model_config = ConfigDict(extra="forbid")

    task: Task
    method: str | None = None
    basis: str | None = None
    device: Literal["auto", "cpu", "gpu"] | None = None
    scf_conv_tol: float | None = None
    scf_max_cycle: int | None = None
    grid_level: int | None = None
    opt_max_steps: int | None = None
    temperature_k: float | None = None
    pressure_pa: float | None = None


class ResolvedSetting(BaseModel):
    model_config = ConfigDict(frozen=True)

    value: Any
    origin: Literal["user", "default", "method"]
    source: str
    provisional: bool


class ResolvedCalculation(BaseModel):
    """Every setting made explicit, with where its value came from."""

    model_config = ConfigDict(frozen=True)

    task: Task
    settings: dict[str, ResolvedSetting]

    def value(self, key: str) -> Any:
        return self.settings[key].value

    def provisional_defaults(self) -> list[str]:
        return sorted(
            k for k, s in self.settings.items() if s.provisional and s.origin == "default"
        )


_USER = "Set in the job input"
_PLAIN_KEYS = ("device", "scf_conv_tol", "scf_max_cycle", "grid_level", "opt_max_steps",
               "temperature_k", "pressure_pa")


def resolve(request: CalculationRequest) -> ResolvedCalculation:
    settings: dict[str, ResolvedSetting] = {}

    def take(key: str, user_value: Any) -> None:
        if user_value is not None:
            settings[key] = ResolvedSetting(
                value=user_value, origin="user", source=_USER, provisional=False
            )
        else:
            d = DEFAULTS[key]
            settings[key] = ResolvedSetting(
                value=d.value, origin="default", source=d.source, provisional=d.provisional
            )

    take("method", request.method.lower() if request.method else None)
    name = settings["method"].value
    if name not in METHODS:
        raise UnknownMethodError(
            f"unknown method {name!r}; available methods: {', '.join(sorted(METHODS))}"
        )
    spec = METHODS[name]

    if spec.basis_fixed:
        if request.basis is not None and request.basis.lower() != spec.default_basis:
            raise SettingError(
                f"{spec.display} is defined with {BASIS_DISPLAY[spec.default_basis]}; "
                f"a calculation in {request.basis} would not be {spec.display}"
            )
        settings["basis"] = ResolvedSetting(
            value=spec.default_basis, origin="method", source=spec.source, provisional=False
        )
    else:
        take("basis", request.basis.lower() if request.basis else None)

    settings["density_fitting"] = ResolvedSetting(
        value=spec.density_fitting, origin="method", source=spec.density_fitting_source,
        provisional=not spec.basis_fixed,
    )
    for key in _PLAIN_KEYS:
        take(key, getattr(request, key))
    take("optimizer", None)
    take("opt_convergence", None)
    return ResolvedCalculation(task=request.task, settings=settings)
```

- [ ] **Step 8: Run the tests**

Run: `uv run pytest tests/unit/test_calculation.py tests/invariants -v`
Expected: `11 passed`.

- [ ] **Step 9: Commit (with the project lead's go-ahead)**

```bash
git add src/qchem_workbench/core tests/unit/test_calculation.py tests/invariants
git commit -m "Add the method registry, sourced defaults and the settings resolver"
```

---

### Task 4: Result and bundle models

**Files:**
- Create: `src/qchem_workbench/core/result.py`, `src/qchem_workbench/core/bundle.py`, `tests/unit/test_result_and_bundle.py`
- Modify: `tests/conftest.py` (add the `completed_result` fixture), `tests/invariants/test_invariants.py` (append four tests)

**Interfaces:**
- Consumes: `Molecule`, `ResolvedCalculation`, `resolve`, `CalculationRequest`, `Task`, `new_id`.
- Produces:
  - `GpuInfo(name, compute_capability, total_memory_bytes, concurrent_managed_access, driver_version, runtime_version)`.
  - `EngineImage(reference: str, digest: str)`; the digest must start with `sha256:`.
  - `Failure(reason, message, suggestions, last_energy_hartree)`, where `reason` is one of `scf_not_converged`, `optimisation_not_converged`, `gpu_out_of_memory`, `device_unavailable`, `engine_error` or `engine_crashed`.
  - `Orbitals(homo_hartree, lumo_hartree)`.
  - `Vibrations(frequencies_cm1, ir_intensities_km_mol)`, with the computed fields `imaginary_count` and `is_minimum`.
  - `Thermochemistry(temperature_k, pressure_pa, zpe_hartree, enthalpy_hartree, gibbs_hartree, entropy_hartree_per_k)`.
  - `Provenance(workbench_version, engine_versions, image, task, settings, device, gpu, gpu_mode, molecule_hash, target, route, actor, started_at, finished_at)`.
  - `Result(...)`, with `phase: Literal["gas"]`.
  - `write_result(path, result)`, which creates the file exclusively and raises `FileExistsError` if it already exists, and `read_result(path) -> Result`.
  - `JobBundle(job_id, created_at, molecule, calculation, image, route, actor)` with `.write(directory) -> Path` and `JobBundle.read(directory)`.
  - The constants `BUNDLE_FILE = "bundle.json"`, `OUTPUT_DIR = "output"`, `RESULT_FILE = "result.json"` and `LOG_FILE = "engine.log"`.

- [ ] **Step 1: Add the `completed_result` and `make_prov` fixtures** to `tests/conftest.py`

Add these imports at the top of the file:

```python
from datetime import UTC, datetime

from qchem_workbench.core.bundle import EngineImage
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.result import (
    Orbitals,
    Provenance,
    Result,
    Thermochemistry,
    Vibrations,
)
```

Append the rest to the end of the file:

```python
FIXED_TIME = datetime(2026, 11, 23, 12, 0, 0, tzinfo=UTC)
ENGINE_VERSIONS = {"pyscf": "2.15.1", "geometric": "1.1.1", "gpu4pyscf-cuda12x": "1.9.2"}


def make_provenance(molecule, task=Task.OPT_FREQ, device="cpu", gpu=None, gpu_mode=None,
                    **request):
    calc = resolve(CalculationRequest(task=task, **request))
    return Provenance(
        workbench_version="0.1.0.dev0", engine_versions=ENGINE_VERSIONS,
        image=EngineImage(reference="qcw-engine:0.1.0.dev0", digest="sha256:" + "a" * 64),
        task=task, settings=calc.settings, device=device, gpu=gpu, gpu_mode=gpu_mode,
        molecule_hash=molecule.content_hash, target="local", route="cli", actor=None,
        started_at=FIXED_TIME, finished_at=FIXED_TIME,
    )


@pytest.fixture
def make_prov():
    return make_provenance


@pytest.fixture
def completed_result(water) -> Result:
    return Result(
        result_id="11111111-1111-4111-8111-111111111111",
        job_id="22222222-2222-4222-8222-222222222222",
        status="completed",
        energy_hartree=-76.41888582246563,
        final_molecule=water,
        dipole_debye=(0.0, 0.0, -1.8533805707326236),
        orbitals=Orbitals(homo_hartree=-0.29, lumo_hartree=0.05),
        vibrations=Vibrations(frequencies_cm1=[1636.55, 3869.16, 3990.46],
                              ir_intensities_km_mol=[79.2, 4.8, 42.5]),
        thermochemistry=Thermochemistry(temperature_k=298.15, pressure_pa=101325.0,
                                        zpe_hartree=0.0216, enthalpy_hartree=-76.3934,
                                        gibbs_hartree=-76.4148,
                                        entropy_hartree_per_k=7.19e-5),
        scf_converged=True,
        optimisation_converged=True,
        failure=None,
        provenance=make_provenance(water),
    )
```

- [ ] **Step 2: Write the failing tests** `tests/unit/test_result_and_bundle.py`

```python
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from qchem_workbench.core.bundle import BUNDLE_FILE, EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.result import Failure, Result, Vibrations, read_result, write_result


def test_vibrations_with_no_imaginary_mode_is_a_minimum():
    vib = Vibrations(frequencies_cm1=[1600.0, 3800.0, 3900.0],
                     ir_intensities_km_mol=[1.0, 2.0, 3.0])
    assert vib.imaginary_count == 0 and vib.is_minimum is True


def test_vibrations_with_one_imaginary_mode_is_not_a_minimum():
    vib = Vibrations(frequencies_cm1=[-850.0, 1600.0, 3400.0],
                     ir_intensities_km_mol=[300.0, 20.0, 5.0])
    assert vib.imaginary_count == 1 and vib.is_minimum is False


def test_vibrations_require_one_intensity_per_frequency():
    with pytest.raises(ValidationError, match="3 frequencies but 2 intensities"):
        Vibrations(frequencies_cm1=[1.0, 2.0, 3.0], ir_intensities_km_mol=[1.0, 2.0])


def test_result_round_trips_through_its_file(tmp_path, completed_result):
    path = tmp_path / "result.json"
    write_result(path, completed_result)
    assert read_result(path) == completed_result


def test_failed_result_requires_a_failure(completed_result):
    data = completed_result.model_dump()
    data["status"] = "failed"
    with pytest.raises(ValidationError, match="a failed result needs a failure"):
        Result.model_validate(data)


def test_failed_result_with_failure_validates(completed_result):
    data = completed_result.model_dump()
    data.update(status="failed", failure=Failure(
        reason="scf_not_converged", message="SCF did not converge in 1 cycles",
        suggestions=["Increase scf_max_cycle"], last_energy_hartree=-76.3).model_dump())
    assert Result.model_validate(data).failure.reason == "scf_not_converged"


def test_bundle_round_trips_through_its_folder(tmp_path, water):
    bundle = JobBundle(
        job_id="33333333-3333-4333-8333-333333333333",
        created_at=datetime(2026, 11, 23, tzinfo=UTC),
        molecule=water,
        calculation=resolve(CalculationRequest(task=Task.SINGLE_POINT)),
        image=EngineImage(reference="qcw-engine:0.1.0.dev0", digest="sha256:" + "b" * 64),
    )
    path = bundle.write(tmp_path / "job")
    assert path.name == BUNDLE_FILE
    assert JobBundle.read(tmp_path / "job") == bundle
```

Append to `tests/invariants/test_invariants.py`:

```python
import pytest
from pydantic import ValidationError

from qchem_workbench.core.result import Result, Vibrations, write_result


def test_a_result_is_never_modified_after_it_is_written(tmp_path, completed_result):
    path = tmp_path / "result.json"
    write_result(path, completed_result)
    with pytest.raises(FileExistsError):
        write_result(path, completed_result)
    assert path.read_text(encoding="utf-8") == completed_result.model_dump_json(indent=2)


def test_every_result_is_labelled_as_a_gas_phase_value(completed_result):
    assert completed_result.phase == "gas"
    assert '"phase": "gas"' in completed_result.model_dump_json(indent=2)


def test_every_result_records_the_image_engine_versions_and_every_resolved_setting(
    completed_result,
):
    prov = completed_result.provenance
    assert prov.image.reference and prov.image.digest
    assert prov.engine_versions["pyscf"] == "2.15.1"
    assert set(prov.settings) == {
        "method", "basis", "density_fitting", "device", "scf_conv_tol", "scf_max_cycle",
        "grid_level", "optimizer", "opt_max_steps", "opt_convergence", "temperature_k",
        "pressure_pa",
    }


def test_an_optimisation_ending_with_imaginary_frequencies_is_never_presented_as_a_minimum(
    completed_result,
):
    data = completed_result.model_dump()
    data["vibrations"] = Vibrations(frequencies_cm1=[-120.0, 1600.0, 3800.0],
                                    ir_intensities_km_mol=[1.0, 2.0, 3.0]).model_dump()
    with pytest.raises(ValidationError, match="not a minimum"):
        Result.model_validate(data)  # thermochemistry present on a non-minimum
    data["thermochemistry"] = None
    result = Result.model_validate(data)
    assert result.vibrations.is_minimum is False
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `uv run pytest tests/unit/test_result_and_bundle.py tests/invariants -v`
Expected: collection error `No module named 'qchem_workbench.core.bundle'`.

- [ ] **Step 4: Write `src/qchem_workbench/core/bundle.py`**

```python
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .calculation import ResolvedCalculation
from .molecule import Molecule

BUNDLE_FILE = "bundle.json"
OUTPUT_DIR = "output"
RESULT_FILE = "result.json"
LOG_FILE = "engine.log"


class EngineImage(BaseModel):
    model_config = ConfigDict(frozen=True)

    reference: str
    digest: str | None


class JobBundle(BaseModel):
    """Everything the runner needs for one job: one calculation on one molecule."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    job_id: str
    created_at: datetime
    molecule: Molecule
    calculation: ResolvedCalculation
    image: EngineImage
    target: str = "local"
    route: Literal["cli", "interface"] = "cli"
    actor: str | None = None

    def write(self, directory: Path) -> Path:
        directory.mkdir(parents=True, exist_ok=False)
        path = directory / BUNDLE_FILE
        with open(path, "x", encoding="utf-8") as fh:
            fh.write(self.model_dump_json(indent=2))
        return path

    @classmethod
    def read(cls, directory: Path) -> "JobBundle":
        return cls.model_validate_json((directory / BUNDLE_FILE).read_text(encoding="utf-8"))
```

- [ ] **Step 5: Write `src/qchem_workbench/core/result.py`**

```python
import os
import stat
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, computed_field, model_validator

from .bundle import EngineImage
from .calculation import ResolvedSetting, Task
from .molecule import Molecule

FailureReason = Literal[
    "scf_not_converged", "optimisation_not_converged", "gpu_out_of_memory",
    "device_unavailable", "engine_error", "engine_crashed",
]


class GpuInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    compute_capability: str
    total_memory_bytes: int
    concurrent_managed_access: bool
    driver_version: int
    runtime_version: int


class Failure(BaseModel):
    model_config = ConfigDict(frozen=True)

    reason: FailureReason
    message: str
    suggestions: list[str] = []
    last_energy_hartree: float | None = None


class Orbitals(BaseModel):
    model_config = ConfigDict(frozen=True)

    homo_hartree: float
    lumo_hartree: float | None


class Vibrations(BaseModel):
    """Harmonic frequencies in cm^-1; an imaginary frequency is stored as a negative number."""

    model_config = ConfigDict(frozen=True)

    frequencies_cm1: list[float]
    ir_intensities_km_mol: list[float]

    @model_validator(mode="after")
    def _lengths(self) -> "Vibrations":
        if len(self.frequencies_cm1) != len(self.ir_intensities_km_mol):
            raise ValueError(
                f"{len(self.frequencies_cm1)} frequencies but "
                f"{len(self.ir_intensities_km_mol)} intensities"
            )
        return self

    @computed_field
    @property
    def imaginary_count(self) -> int:
        return sum(1 for f in self.frequencies_cm1 if f < 0)

    @computed_field
    @property
    def is_minimum(self) -> bool:
        return self.imaginary_count == 0


class Thermochemistry(BaseModel):
    model_config = ConfigDict(frozen=True)

    temperature_k: float
    pressure_pa: float
    zpe_hartree: float
    enthalpy_hartree: float
    gibbs_hartree: float
    entropy_hartree_per_k: float


class Provenance(BaseModel):
    model_config = ConfigDict(frozen=True)

    workbench_version: str
    engine_versions: dict[str, str]
    image: EngineImage
    task: Task
    settings: dict[str, ResolvedSetting]
    device: Literal["cpu", "gpu"]
    gpu: GpuInfo | None
    gpu_mode: Literal["normal", "synchronous"] | None
    molecule_hash: str
    target: str
    route: Literal["cli", "interface"]
    actor: str | None
    started_at: datetime
    finished_at: datetime


class Result(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    result_id: str
    job_id: str
    status: Literal["completed", "failed"]
    phase: Literal["gas"] = "gas"
    energy_hartree: float | None = None
    final_molecule: Molecule | None = None
    dipole_debye: tuple[float, float, float] | None = None
    orbitals: Orbitals | None = None
    vibrations: Vibrations | None = None
    thermochemistry: Thermochemistry | None = None
    scf_converged: bool | None = None
    optimisation_converged: bool | None = None
    failure: Failure | None = None
    provenance: Provenance

    @model_validator(mode="after")
    def _consistent(self) -> "Result":
        if self.status == "failed" and self.failure is None:
            raise ValueError("a failed result needs a failure")
        if self.status == "completed" and self.failure is not None:
            raise ValueError("a completed result cannot carry a failure")
        if (self.vibrations is not None and not self.vibrations.is_minimum
                and self.thermochemistry is not None):
            raise ValueError(
                "thermochemistry is not reported for a structure that is not a minimum"
            )
        return self


def write_result(path: Path, result: Result) -> None:
    """Create the result file. Results are immutable: an existing file is never overwritten."""
    with open(path, "x", encoding="utf-8") as fh:
        fh.write(result.model_dump_json(indent=2))
    os.chmod(path, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)


def read_result(path: Path) -> Result:
    return Result.model_validate_json(Path(path).read_text(encoding="utf-8"))
```

`Vibrations.model_dump()` includes the computed fields `imaginary_count` and `is_minimum`. `Vibrations` does not forbid extra input, so validating such a dump ignores those two keys, and the model always recomputes them from the frequencies. A stored file therefore cannot mark a structure as a minimum.

- [ ] **Step 6: Run the tests**

Run: `uv run pytest tests/unit tests/invariants -v`
Expected: all pass.

- [ ] **Step 7: Commit (with the project lead's go-ahead)**

```bash
git add src/qchem_workbench/core tests
git commit -m "Add immutable results, provenance and job bundles"
```

---

### Task 5: SMILES to 3D and the job input file

**Files:**
- Create: `src/qchem_workbench/core/inputfile.py`, `src/qchem_workbench/chem/__init__.py` (empty), `src/qchem_workbench/chem/smiles.py`, `src/qchem_workbench/chem/materialise.py`, `examples/water-opt-freq.toml`, `tests/unit/test_inputfile.py`, `tests/unit/test_smiles.py`

**Interfaces:**
- Consumes: `Molecule`, `CalculationRequest`, `InputError`.
- Produces:
  - `MoleculeSpec(name, xyz, xyz_file, smiles, charge, multiplicity)`, which requires exactly one of the three sources.
  - `JobInput(calculation: CalculationRequest, molecules: list[MoleculeSpec], base_dir: Path)`.
  - `load_job_input(path: Path) -> JobInput`, which raises `InputError`.
  - `molecule_from_smiles(smiles, name=None) -> Molecule`, which raises `InputError`.
  - `build_molecules(job: JobInput) -> list[Molecule]`, which raises `InputError`.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_inputfile.py`

```python
from pathlib import Path

import pytest

from qchem_workbench.chem.materialise import build_molecules
from qchem_workbench.core.calculation import Task
from qchem_workbench.core.errors import InputError
from qchem_workbench.core.inputfile import load_job_input

EXAMPLE = Path(__file__).parents[2] / "examples" / "water-opt-freq.toml"


def write(tmp_path, text):
    path = tmp_path / "job.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_example_input_loads_one_water_molecule_for_opt_freq():
    job = load_job_input(EXAMPLE)
    assert job.calculation.task == Task.OPT_FREQ
    [mol] = build_molecules(job)
    assert mol.name == "water" and mol.elements == ("O", "H", "H")


def test_xyz_file_is_read_relative_to_the_input_file(tmp_path):
    (tmp_path / "h2.xyz").write_text("2\nH2\nH 0 0 0\nH 0 0 0.74\n", encoding="utf-8")
    job = load_job_input(write(tmp_path, '[calculation]\ntask = "single-point"\n'
                               '[[molecule]]\nname = "h2"\nxyz_file = "h2.xyz"\n'))
    [mol] = build_molecules(job)
    assert mol.coordinates_angstrom[1] == (0.0, 0.0, 0.74)


def test_molecule_with_two_sources_is_rejected(tmp_path):
    path = write(tmp_path, '[calculation]\ntask = "opt"\n'
                 '[[molecule]]\nname = "x"\nsmiles = "O"\nxyz = "H 0 0 0"\n')
    with pytest.raises(InputError, match="exactly one of xyz, xyz_file or smiles"):
        load_job_input(path)


def test_unknown_task_is_rejected_with_the_file_name(tmp_path):
    path = write(tmp_path, '[calculation]\ntask = "md"\n[[molecule]]\nname = "x"\nsmiles = "O"\n')
    with pytest.raises(InputError, match=r"job\.toml"):
        load_job_input(path)


def test_input_without_molecules_is_rejected(tmp_path):
    with pytest.raises(InputError, match="at least one"):
        load_job_input(write(tmp_path, '[calculation]\ntask = "opt"\n'))


def test_invalid_molecule_error_names_the_molecule(tmp_path):
    path = write(tmp_path, '[calculation]\ntask = "opt"\n'
                 '[[molecule]]\nname = "oh"\nxyz = "O 0 0 0\\nH 0 0 0.97"\n')
    with pytest.raises(InputError, match="molecule 'oh'.*odd number of electrons"):
        build_molecules(load_job_input(path))


def test_missing_input_file_is_reported(tmp_path):
    with pytest.raises(InputError, match="not found"):
        load_job_input(tmp_path / "missing.toml")
```

`tests/unit/test_smiles.py`:

```python
import pytest

from qchem_workbench.chem.smiles import molecule_from_smiles
from qchem_workbench.core.errors import InputError


def test_ethanol_smiles_gives_nine_atoms_with_hydrogens():
    mol = molecule_from_smiles("CCO", name="ethanol")
    assert sorted(mol.elements) == ["C", "C", "H", "H", "H", "H", "H", "H", "O"]
    assert mol.charge == 0 and mol.multiplicity == 1


def test_smiles_embedding_is_reproducible():
    assert molecule_from_smiles("CCO").content_hash == molecule_from_smiles("CCO").content_hash


def test_ammonium_smiles_carries_a_plus_one_charge():
    assert molecule_from_smiles("[NH4+]").charge == 1


def test_smiles_bonds_are_recorded():
    mol = molecule_from_smiles("C=O")
    assert (0, 1, 2.0) in mol.bonds


def test_radical_smiles_is_rejected_as_open_shell():
    with pytest.raises(InputError, match="open-shell"):
        molecule_from_smiles("[CH3]")


def test_unparseable_smiles_is_rejected():
    with pytest.raises(InputError, match="could not parse"):
        molecule_from_smiles("C1CC")
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest tests/unit/test_inputfile.py tests/unit/test_smiles.py -v`
Expected: collection errors for `qchem_workbench.chem.materialise` and `qchem_workbench.chem.smiles`.

- [ ] **Step 3: Write `examples/water-opt-freq.toml`**

```toml
# Optimise water and compute its harmonic frequencies with the default method (r2SCAN-3c).
[calculation]
task = "opt-freq"

[[molecule]]
name = "water"
xyz = """
3
water
O 0.0000 0.0000 0.1173
H 0.0000 0.7572 -0.4692
H 0.0000 -0.7572 -0.4692
"""
```

- [ ] **Step 4: Write `src/qchem_workbench/core/inputfile.py`**

```python
import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .calculation import CalculationRequest
from .errors import InputError


class MoleculeSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    xyz: str | None = None
    xyz_file: str | None = None
    smiles: str | None = None
    charge: int | None = None
    multiplicity: int | None = None

    @model_validator(mode="after")
    def _one_source(self) -> "MoleculeSpec":
        given = [s for s in (self.xyz, self.xyz_file, self.smiles) if s is not None]
        if len(given) != 1:
            raise ValueError(
                f"molecule {self.name!r} needs exactly one of xyz, xyz_file or smiles"
            )
        return self


class JobInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calculation: CalculationRequest
    molecules: list[MoleculeSpec] = Field(min_length=1)
    base_dir: Path


def load_job_input(path: Path) -> JobInput:
    path = Path(path)
    if not path.is_file():
        raise InputError(f"{path}: input file not found")
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise InputError(f"{path}: not valid TOML: {exc}") from exc
    if not data.get("molecule"):
        raise InputError(f"{path}: the input needs at least one [[molecule]] entry")
    try:
        return JobInput(
            calculation=data.get("calculation", {}),
            molecules=data["molecule"],
            base_dir=path.resolve().parent,
        )
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
        )
        raise InputError(f"{path}: {details}") from exc
```

- [ ] **Step 5: Write `src/qchem_workbench/chem/smiles.py`**

```python
from pydantic import ValidationError

from ..core.errors import InputError
from ..core.molecule import Molecule

# Fixed seed so the same SMILES always embeds to the same starting geometry.
EMBED_SEED = 20261123


def molecule_from_smiles(smiles: str, name: str | None = None) -> Molecule:
    from rdkit import Chem
    from rdkit.Chem import AllChem

    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise InputError(f"RDKit could not parse the SMILES string {smiles!r}")
    mol = Chem.AddHs(mol)
    params = AllChem.ETKDGv3()
    params.randomSeed = EMBED_SEED
    if AllChem.EmbedMolecule(mol, params) != 0:
        raise InputError(f"RDKit could not generate 3D coordinates for {smiles!r}")
    if AllChem.MMFFHasAllMoleculeParams(mol):
        AllChem.MMFFOptimizeMolecule(mol, maxIters=2000)
    else:
        AllChem.UFFOptimizeMolecule(mol, maxIters=2000)
    conf = mol.GetConformer()
    elements = tuple(atom.GetSymbol() for atom in mol.GetAtoms())
    coords = tuple(
        (float(p.x), float(p.y), float(p.z))
        for p in (conf.GetAtomPosition(i) for i in range(mol.GetNumAtoms()))
    )
    bonds = tuple(
        (b.GetBeginAtomIdx(), b.GetEndAtomIdx(), float(b.GetBondTypeAsDouble()))
        for b in mol.GetBonds()
    )
    radicals = sum(atom.GetNumRadicalElectrons() for atom in mol.GetAtoms())
    try:
        return Molecule(
            name=name, elements=elements, coordinates_angstrom=coords,
            charge=Chem.GetFormalCharge(mol), multiplicity=radicals + 1, bonds=bonds,
        )
    except ValidationError as exc:
        raise InputError(f"SMILES {smiles!r}: {exc.errors()[0]['msg']}") from exc
```

- [ ] **Step 6: Write `src/qchem_workbench/chem/materialise.py`**

```python
from pydantic import ValidationError

from ..core.errors import InputError
from ..core.inputfile import JobInput, MoleculeSpec
from ..core.molecule import Molecule


def _build(spec: MoleculeSpec, job: JobInput) -> Molecule:
    charge = spec.charge if spec.charge is not None else 0
    multiplicity = spec.multiplicity if spec.multiplicity is not None else 1
    if spec.smiles is not None:
        from .smiles import molecule_from_smiles

        mol = molecule_from_smiles(spec.smiles, name=spec.name)
        if spec.charge is not None and spec.charge != mol.charge:
            raise InputError(
                f"molecule {spec.name!r}: charge {spec.charge} contradicts the SMILES "
                f"formal charge {mol.charge}"
            )
        return mol
    if spec.xyz_file is not None:
        path = job.base_dir / spec.xyz_file
        if not path.is_file():
            raise InputError(f"molecule {spec.name!r}: XYZ file {path} not found")
        text = path.read_text(encoding="utf-8")
    else:
        text = spec.xyz
    return Molecule.from_xyz(text, charge=charge, multiplicity=multiplicity, name=spec.name)


def build_molecules(job: JobInput) -> list[Molecule]:
    molecules = []
    for spec in job.molecules:
        try:
            molecules.append(_build(spec, job))
        except ValidationError as exc:
            raise InputError(f"molecule {spec.name!r}: {exc.errors()[0]['msg']}") from exc
        except ValueError as exc:
            if isinstance(exc, InputError):
                raise
            raise InputError(f"molecule {spec.name!r}: {exc}") from exc
    return molecules
```

- [ ] **Step 7: Run the tests**

Run: `uv run pytest tests/unit/test_inputfile.py tests/unit/test_smiles.py -v`
Expected: `13 passed`.

- [ ] **Step 8: Commit (with the project lead's go-ahead)**

```bash
git add src/qchem_workbench/core/inputfile.py src/qchem_workbench/chem examples tests/unit
git commit -m "Add the TOML job input and SMILES-to-3D conversion"
```

---

### Task 6: Engine container image

**Files:**
- Create: `container/engine/Dockerfile`, `container/engine/requirements.txt`, `container/engine/requirements.lock`, `scripts/engine-tests.sh`, `tests/engine/__init__.py` (empty), `tests/engine/conftest.py`, `tests/engine/test_engine_image.py`

**Interfaces:**
- Consumes: the package from Tasks 1 to 5.
- Produces:
  - The image targets `engine`, whose entry point is `python -m qchem_workbench.runner` with the default argument `/bundle`, and `engine-test`, which adds pytest and has no entry point.
  - The image tag convention `qcw-engine:<__version__>`.
  - `scripts/engine-tests.sh [pytest args]`.
  - The engine-test fixture `make_bundle(molecule, **request) -> Path`, which returns a bundle folder.

- [ ] **Step 1: Write `container/engine/requirements.txt`**

```
pyscf==2.15.1
gpu4pyscf-cuda12x==1.9.2
gpu4pyscf-libxc-cuda12x==0.9.0
cupy-cuda12x==13.4.1
cutensor-cu12==2.2.0
pyscf-dispersion==1.7.0
basis-set-exchange==0.12
geometric==1.1.1
pyscf-properties @ git+https://github.com/pyscf/properties@4eee5a430fb47eca5962f36fdcaf75c2b87e7ede
pydantic==2.14.4
```

- [ ] **Step 2: Write `container/engine/Dockerfile`**

```dockerfile
# syntax=docker/dockerfile:1
# Base image pinned by digest (spec section 9). The devel variant is required because
# CuPy 13 compiles kernels at run time and needs the CUDA headers.
FROM nvidia/cuda:12.6.3-devel-ubuntu24.04@sha256:392c0df7b577ecae17a17f6ba7f2009c217bb4422f8431c053ae9af61a8c148a AS engine

RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-venv git ca-certificates \
 && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

ARG REQUIREMENTS=container/engine/requirements.lock
COPY ${REQUIREMENTS} /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY pyproject.toml README.md LICENSE NOTICE /src/
COPY src /src/src
RUN pip install --no-cache-dir --no-deps /src

WORKDIR /bundle
ENTRYPOINT ["python", "-m", "qchem_workbench.runner"]
CMD ["/bundle"]

FROM engine AS engine-test
RUN pip install --no-cache-dir pytest==9.2.0
ENTRYPOINT []
CMD ["python", "-m", "pytest", "--version"]
```

- [ ] **Step 3: Freeze the full engine environment into `requirements.lock`**

Run (Git Bash, from the repository root):

```bash
docker build -f container/engine/Dockerfile --target engine \
  --build-arg REQUIREMENTS=container/engine/requirements.txt -t qcw-engine:unlocked .
docker run --rm --entrypoint pip qcw-engine:unlocked freeze --exclude qchem-workbench \
  > container/engine/requirements.lock
grep -E "^(pyscf|gpu4pyscf|cupy|cutensor|geometric|pyscf-properties|numpy|scipy)" container/engine/requirements.lock
```

Expected: the direct pins appear at the versions in Step 1, and `pyscf-properties` appears as a `git+https` reference at commit `4eee5a43…`. The image's default build argument now installs from the lock, so every rebuild gets the same transitive versions.

- [ ] **Step 4: Write `scripts/engine-tests.sh`**

```bash
#!/usr/bin/env bash
# Build the engine-test image and run the engine tests inside it.
# GPU tests run when Docker can see an NVIDIA GPU; they are skipped otherwise.
set -euo pipefail
cd "$(dirname "$0")/.."
docker build -f container/engine/Dockerfile --target engine-test -t qcw-engine-test:dev .
gpu_args=()
if command -v nvidia-smi >/dev/null 2>&1; then gpu_args=(--gpus all); fi
repo="$PWD"
if command -v cygpath >/dev/null 2>&1; then repo="$(cygpath -w "$PWD")"; fi
digest="$(docker image inspect --format '{{.Id}}' qcw-engine-test:dev)"
MSYS_NO_PATHCONV=1 docker run --rm "${gpu_args[@]}" --network none \
  -v "$repo":/repo -w /repo -e OMP_NUM_THREADS="$(nproc)" \
  -e QCW_IMAGE_REFERENCE=qcw-engine-test:dev -e QCW_IMAGE_DIGEST="$digest" \
  qcw-engine-test:dev python -m pytest -p no:cacheprovider tests/engine "$@"
```

- [ ] **Step 5: Write `tests/engine/conftest.py`**

```python
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

pytest.importorskip("pyscf")

from qchem_workbench.core.bundle import EngineImage, JobBundle  # noqa: E402
from qchem_workbench.core.calculation import CalculationRequest, resolve  # noqa: E402
from qchem_workbench.core.ids import new_id  # noqa: E402

# Select the GPU launch mode once, before any test imports CuPy (spec section 9).
from qchem_workbench.runner.device import probe_gpu  # noqa: E402

GPU = probe_gpu()
if GPU is not None and not GPU.concurrent_managed_access:
    os.environ["CUDA_LAUNCH_BLOCKING"] = "1"


def pytest_collection_modifyitems(config, items):
    usable = GPU is not None and GPU.compute_capability >= "7.0"
    skip = pytest.mark.skip(reason="no usable NVIDIA GPU in the container")
    for item in items:
        item.add_marker(pytest.mark.engine)
        if "gpu" in item.keywords and not usable:
            item.add_marker(skip)


@pytest.fixture
def make_bundle(tmp_path):
    def _make(molecule, **request) -> Path:
        bundle = JobBundle(
            job_id=new_id(), created_at=datetime.now(UTC), molecule=molecule,
            calculation=resolve(CalculationRequest(**request)),
            image=EngineImage(reference=os.environ["QCW_IMAGE_REFERENCE"],
                              digest=os.environ["QCW_IMAGE_DIGEST"]),
        )
        directory = tmp_path / bundle.job_id
        bundle.write(directory)
        return directory

    return _make
```

`scripts/engine-tests.sh` passes the real image reference and digest (`docker image inspect`) into the container as `QCW_IMAGE_REFERENCE` and `QCW_IMAGE_DIGEST`, because every result must record the digest of the image that produced it. The string comparison `compute_capability >= "7.0"` is correct for the single-digit major versions in use (6.1, 7.0, 8.6, 9.0). Task 7 replaces it with `device.gpu_is_usable()`.

- [ ] **Step 6: Write the failing test** `tests/engine/test_engine_image.py`

```python
from importlib.metadata import version
from pathlib import Path

PINS = Path(__file__).parents[2] / "container" / "engine" / "requirements.txt"


def test_installed_engine_packages_match_the_pinned_versions():
    for line in PINS.read_text().splitlines():
        if "==" in line:
            name, pinned = line.split("==")
            assert version(name) == pinned, name
```

- [ ] **Step 7: Run the engine tests**

Run: `bash scripts/engine-tests.sh tests/engine/test_engine_image.py -v`
Expected: the run fails at collection with `No module named 'qchem_workbench.runner'`, because `conftest.py` imports the runner, which Task 7 creates. That confirms the harness runs inside the container. Task 7 makes it pass.

- [ ] **Step 8: Commit (with the project lead's go-ahead)**

```bash
git add container scripts tests/engine
git commit -m "Add the pinned engine container and the engine test harness"
```

---

### Task 7: GPU probe and device choice

**Files:**
- Create: `src/qchem_workbench/runner/__init__.py` (empty), `src/qchem_workbench/runner/errors.py`, `src/qchem_workbench/runner/gpuprobe.py`, `src/qchem_workbench/runner/device.py`, `tests/unit/test_device.py`
- Modify: `tests/engine/conftest.py` (use `gpu_is_usable`)

**Interfaces:**
- Consumes: `GpuInfo`, `MethodSpec`, `METHODS`.
- Produces:
  - `CalculationFailed(reason, message, suggestions=(), last_energy_hartree=None)` and `DeviceUnavailable(message)`.
  - `probe_gpu() -> GpuInfo | None`, which runs `python -m qchem_workbench.runner.gpuprobe` in a child process.
  - `MIN_COMPUTE_CAPABILITY = (7, 0)` and `gpu_is_usable(gpu) -> bool`.
  - `DeviceChoice(device, gpu, gpu_mode, reason)`, created by `choose_device(requested: str, method: MethodSpec, gpu: GpuInfo | None, task: Task) -> DeviceChoice`. Tasks other than single points need gradients, so a method with `cpu_gradients=False` can run them only on a usable GPU.
  - `apply_gpu_mode(choice) -> None`.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_device.py`

```python
import pytest

from qchem_workbench.core.calculation import Task
from qchem_workbench.core.methods import METHODS
from qchem_workbench.core.result import GpuInfo
from qchem_workbench.runner.device import choose_device, gpu_is_usable
from qchem_workbench.runner.errors import DeviceUnavailable

SP, OPT = Task.SINGLE_POINT, Task.OPT_FREQ

RTX3070_WSL2 = GpuInfo(name="NVIDIA GeForce RTX 3070", compute_capability="8.6",
                       total_memory_bytes=8589410304, concurrent_managed_access=False,
                       driver_version=12080, runtime_version=12060)
A100_LINUX = RTX3070_WSL2.model_copy(update={"name": "NVIDIA A100", "compute_capability": "8.0",
                                             "concurrent_managed_access": True})
GTX1080 = RTX3070_WSL2.model_copy(update={"name": "NVIDIA GeForce GTX 1080",
                                          "compute_capability": "6.1"})


def test_auto_uses_the_gpu_for_a_gpu_enabled_method():
    choice = choose_device("auto", METHODS["b3lyp-d3bj"], A100_LINUX, OPT)
    assert choice.device == "gpu" and choice.gpu_mode == "normal"


def test_auto_uses_synchronous_launches_without_concurrent_managed_access():
    choice = choose_device("auto", METHODS["b3lyp-d3bj"], RTX3070_WSL2, OPT)
    assert choice.device == "gpu" and choice.gpu_mode == "synchronous"


def test_auto_uses_the_cpu_for_r2scan3c_and_says_why():
    choice = choose_device("auto", METHODS["r2scan-3c"], A100_LINUX, OPT)
    assert choice.device == "cpu" and choice.gpu_mode is None
    assert "not enabled on the GPU" in choice.reason


def test_auto_uses_the_cpu_when_no_gpu_is_present():
    choice = choose_device("auto", METHODS["b3lyp-d3bj"], None, OPT)
    assert choice.device == "cpu" and "no NVIDIA GPU" in choice.reason


def test_gpu_below_compute_capability_7_is_not_usable():
    assert gpu_is_usable(GTX1080) is False
    assert choose_device("auto", METHODS["hf"], GTX1080, OPT).device == "cpu"


def test_explicit_gpu_request_for_r2scan3c_is_refused():
    with pytest.raises(DeviceUnavailable, match="r2SCAN-3c is not enabled on the GPU"):
        choose_device("gpu", METHODS["r2scan-3c"], A100_LINUX, SP)


def test_explicit_gpu_request_without_a_gpu_is_refused():
    with pytest.raises(DeviceUnavailable, match="no usable NVIDIA GPU"):
        choose_device("gpu", METHODS["hf"], None, SP)


def test_explicit_cpu_request_is_honoured_even_with_a_gpu():
    assert choose_device("cpu", METHODS["hf"], A100_LINUX, OPT).device == "cpu"


def test_wb97x_v_optimisation_uses_the_gpu_when_one_is_usable():
    assert choose_device("auto", METHODS["wb97x-v"], A100_LINUX, OPT).device == "gpu"


def test_wb97x_v_optimisation_without_a_gpu_is_refused_and_suggests_wb97x_3c():
    with pytest.raises(DeviceUnavailable, match="needs an NVIDIA GPU.*ωB97X-3c"):
        choose_device("auto", METHODS["wb97x-v"], None, OPT)


def test_wb97x_v_optimisation_on_the_cpu_by_request_is_refused():
    with pytest.raises(DeviceUnavailable, match="needs an NVIDIA GPU"):
        choose_device("cpu", METHODS["wb97x-v"], A100_LINUX, OPT)


def test_wb97x_v_single_point_runs_on_the_cpu_without_a_gpu():
    assert choose_device("auto", METHODS["wb97x-v"], None, SP).device == "cpu"
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest tests/unit/test_device.py -v`
Expected: collection error `No module named 'qchem_workbench.runner.device'`.

- [ ] **Step 3: Write `src/qchem_workbench/runner/errors.py`**

```python
class CalculationFailed(Exception):
    """A calculation ended without a usable result; the runner records it as a failed result."""

    def __init__(self, reason: str, message: str, suggestions=(), last_energy_hartree=None):
        super().__init__(message)
        self.reason = reason
        self.message = message
        self.suggestions = list(suggestions)
        self.last_energy_hartree = last_energy_hartree


class DeviceUnavailable(Exception):
    """The requested device cannot run this calculation."""
```

- [ ] **Step 4: Write `src/qchem_workbench/runner/gpuprobe.py`**

```python
"""Print the first GPU's properties as one JSON line.

The runner calls this in a child process, because CUDA reads CUDA_LAUNCH_BLOCKING when it
creates a context: the parent must decide the launch mode before it imports CuPy itself.
"""

import json


def main() -> None:
    try:
        import cupy as cp

        if cp.cuda.runtime.getDeviceCount() == 0:
            print(json.dumps({"available": False, "reason": "no CUDA devices"}))
            return
        p = cp.cuda.runtime.getDeviceProperties(0)
        name = p["name"].decode() if isinstance(p["name"], bytes) else str(p["name"])
        print(json.dumps({
            "available": True,
            "name": name,
            "compute_capability": f"{p['major']}.{p['minor']}",
            "total_memory_bytes": int(p["totalGlobalMem"]),
            "concurrent_managed_access": bool(p["concurrentManagedAccess"]),
            "driver_version": int(cp.cuda.runtime.driverGetVersion()),
            "runtime_version": int(cp.cuda.runtime.runtimeGetVersion()),
        }))
    except Exception as exc:  # no driver, no device, or CuPy missing
        print(json.dumps({"available": False, "reason": f"{type(exc).__name__}: {exc}"}))


if __name__ == "__main__":
    main()
```

- [ ] **Step 5: Write `src/qchem_workbench/runner/device.py`**

```python
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from typing import Literal

from ..core.calculation import Task
from ..core.methods import MethodSpec
from ..core.result import GpuInfo
from .errors import DeviceUnavailable

# Published GPU4PySCF wheels are built for compute capability 7.0 and later
# (pyscf/gpu4pyscf .github/workflows/pypi_wheel.yml, read 2026-11-23).
MIN_COMPUTE_CAPABILITY = (7, 0)


@dataclass(frozen=True)
class DeviceChoice:
    device: Literal["cpu", "gpu"]
    gpu: GpuInfo | None
    gpu_mode: Literal["normal", "synchronous"] | None
    reason: str


def probe_gpu() -> GpuInfo | None:
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "qchem_workbench.runner.gpuprobe"],
            capture_output=True, text=True, timeout=180, check=False,
        )
        data = json.loads(proc.stdout.strip().splitlines()[-1])
    except (subprocess.TimeoutExpired, json.JSONDecodeError, IndexError):
        return None
    if not data.pop("available", False):
        return None
    return GpuInfo(**data)


def gpu_is_usable(gpu: GpuInfo | None) -> bool:
    if gpu is None:
        return False
    major, minor = (int(part) for part in gpu.compute_capability.split("."))
    return (major, minor) >= MIN_COMPUTE_CAPABILITY


def _gpu(gpu: GpuInfo, reason: str) -> DeviceChoice:
    mode = "normal" if gpu.concurrent_managed_access else "synchronous"
    return DeviceChoice("gpu", gpu, mode, reason)


def _cpu_cannot_run(method: MethodSpec, task: Task) -> bool:
    return task != Task.SINGLE_POINT and not method.cpu_gradients


def _needs_gpu_error(method: MethodSpec) -> DeviceUnavailable:
    return DeviceUnavailable(
        f"{method.display} optimisations and frequencies need an NVIDIA GPU (compute "
        f"capability 7.0 or later): {method.cpu_gradients_source}. Run a single point instead, "
        "or choose ωB97X-3c, which runs on the CPU."
    )


def choose_device(requested: str, method: MethodSpec, gpu: GpuInfo | None,
                  task: Task) -> DeviceChoice:
    usable = gpu_is_usable(gpu)
    if requested == "cpu":
        if _cpu_cannot_run(method, task):
            raise _needs_gpu_error(method)
        return DeviceChoice("cpu", None, None, "the CPU was requested")
    if requested == "gpu":
        if not usable:
            raise DeviceUnavailable(
                "no usable NVIDIA GPU (compute capability 7.0 or later) is available"
            )
        if not method.gpu_enabled:
            raise DeviceUnavailable(
                f"{method.display} is not enabled on the GPU for the pinned engine: "
                f"{method.gpu_source}"
            )
        return _gpu(gpu, "the GPU was requested")
    if not usable:
        if _cpu_cannot_run(method, task):
            raise _needs_gpu_error(method)
        why = "no NVIDIA GPU was found" if gpu is None else (
            f"{gpu.name} has compute capability {gpu.compute_capability}; GPU4PySCF needs 7.0"
        )
        return DeviceChoice("cpu", None, None, why)
    if not method.gpu_enabled:
        return DeviceChoice(
            "cpu", None, None, f"{method.display} is not enabled on the GPU: {method.gpu_source}"
        )
    return _gpu(gpu, "a usable GPU is present and the method is enabled on it")


def apply_gpu_mode(choice: DeviceChoice) -> None:
    """Set the CUDA launch mode. It must run before CuPy creates a CUDA context."""
    if choice.gpu_mode != "synchronous":
        return
    if os.environ.get("CUDA_LAUNCH_BLOCKING") == "1":
        return
    if "cupy" in sys.modules:
        raise RuntimeError("CuPy was imported before the GPU launch mode was chosen")
    os.environ["CUDA_LAUNCH_BLOCKING"] = "1"
```

- [ ] **Step 6: Use `gpu_is_usable` in `tests/engine/conftest.py`**

Replace these two lines:

```python
    usable = GPU is not None and GPU.compute_capability >= "7.0"
```

with:

```python
    usable = gpu_is_usable(GPU)
```

and change the import line to `from qchem_workbench.runner.device import gpu_is_usable, probe_gpu  # noqa: E402`.

- [ ] **Step 7: Run the tests**

Run: `uv run pytest tests/unit/test_device.py -v` and then `bash scripts/engine-tests.sh tests/engine/test_engine_image.py -v`
Expected: `12 passed` on the host and `1 passed` in the container.

- [ ] **Step 8: Commit (with the project lead's go-ahead)**

```bash
git add src/qchem_workbench/runner tests/unit/test_device.py tests/engine/conftest.py
git commit -m "Choose CPU or GPU per method and select the safe GPU launch mode"
```

---

### Task 8: SCF construction and single points

**Files:**
- Create: `src/qchem_workbench/runner/engine.py`, `tests/engine/test_engine_scf.py`

**Interfaces:**
- Consumes: `Molecule`, `ResolvedCalculation`, `METHODS`, `CalculationFailed`.
- Produces:
  - `to_numpy(x) -> numpy.ndarray`.
  - `build_scf(molecule: Molecule, calc: ResolvedCalculation, device: str)`, which returns a PySCF or GPU4PySCF mean-field object. Use `mf.mol`, because `dft3c` rebuilds the molecule with its own basis.
  - `run_scf(mf) -> float`, which raises `CalculationFailed("scf_not_converged", ...)`.
  - `scf_properties(mf) -> tuple[tuple[float, float, float], Orbitals]`, which returns the dipole in debye and the frontier orbitals.

- [ ] **Step 1: Write the failing tests** `tests/engine/test_engine_scf.py`

```python
import pytest
from pyscf import dft, gto

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.runner.engine import build_scf, run_scf, scf_properties
from qchem_workbench.runner.errors import CalculationFailed

WATER_ATOM = "O 0 0 0.1173; H 0 0.7572 -0.4692; H 0 -0.7572 -0.4692"


def calc(**request):
    return resolve(CalculationRequest(task=Task.SINGLE_POINT, **request))


def test_r2scan3c_single_point_equals_a_direct_pyscf_call(water):
    mf = build_scf(water, calc(), "cpu")
    energy = run_scf(mf)

    direct = dft.RKS(gto.M(atom=WATER_ATOM, verbose=0)).dft3c("r2scan-3c").density_fit()
    direct.conv_tol, direct.max_cycle, direct.grids.level = 1e-9, 100, 3
    assert abs(energy - direct.kernel()) < 1e-10


def test_r2scan3c_water_energy_matches_the_engine_probe(water):
    # Probe value, docs/evidence/2026-11-23-engine-probe/probe-result-2.json
    assert run_scf(build_scf(water, calc(), "cpu")) == pytest.approx(-76.41888582246563,
                                                                      abs=1e-7)


def test_r2scan3c_uses_the_def2_mtzvpp_basis(water):
    mf = build_scf(water, calc(), "cpu")
    assert "mtzvpp" in str(mf.mol.basis).lower().replace("-", "")


def test_b3lyp_d3bj_def2_svp_energy_matches_the_engine_probe(water):
    # Probe value, docs/evidence/2026-11-23-engine-probe/probe2-result.json
    mf = build_scf(water, calc(method="b3lyp-d3bj", basis="def2-svp"), "cpu")
    assert run_scf(mf) == pytest.approx(-76.35871570664847, abs=1e-7)


def test_water_dipole_points_along_z_with_1_85_debye(water):
    mf = build_scf(water, calc(), "cpu")
    run_scf(mf)
    dipole, orbitals = scf_properties(mf)
    assert dipole[2] == pytest.approx(-1.8533805707326236, abs=1e-4)
    assert orbitals.homo_hartree < 0 < orbitals.lumo_hartree


def test_scf_that_cannot_converge_reports_scf_not_converged_with_last_energy(water):
    mf = build_scf(water, calc(scf_max_cycle=1), "cpu")
    with pytest.raises(CalculationFailed) as info:
        run_scf(mf)
    assert info.value.reason == "scf_not_converged"
    assert info.value.last_energy_hartree is not None
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `bash scripts/engine-tests.sh tests/engine/test_engine_scf.py -v`
Expected: collection error `No module named 'qchem_workbench.runner.engine'`.

- [ ] **Step 3: Write `src/qchem_workbench/runner/engine.py`**

```python
import numpy as np

from ..core.calculation import ResolvedCalculation
from ..core.methods import METHODS
from ..core.molecule import Molecule
from ..core.result import Orbitals
from .errors import CalculationFailed


def to_numpy(x) -> np.ndarray:
    """Return a NumPy array for NumPy or CuPy input."""
    return np.asarray(x.get() if hasattr(x, "get") else x)


def _mole(molecule: Molecule, basis: str | None):
    from pyscf import gto

    kwargs = dict(
        atom=[(s, xyz) for s, xyz in zip(molecule.elements, molecule.coordinates_angstrom,
                                          strict=True)],
        unit="Angstrom", charge=molecule.charge, spin=molecule.multiplicity - 1, verbose=4,
    )
    if basis is not None:
        kwargs["basis"] = basis
    return gto.M(**kwargs)


def build_scf(molecule: Molecule, calc: ResolvedCalculation, device: str):
    spec = METHODS[calc.value("method")]
    if spec.kind == "composite-3c":
        if device == "cpu":
            from pyscf import dft

            mf = dft.RKS(_mole(molecule, None)).dft3c(spec.pyscf_xc)
        else:
            # GPU4PySCF selects the 3c corrections from the xc name but not the basis, so the
            # molecule (basis and, for ωB97X-3c, effective core potentials) comes from PySCF's
            # dft3c setup.
            from gpu4pyscf.dft import rks
            from pyscf import dft

            mol = dft.RKS(_mole(molecule, None)).dft3c(spec.pyscf_xc).mol
            mf = rks.RKS(mol, xc=spec.pyscf_xc)
    elif spec.kind == "dft":
        mol = _mole(molecule, calc.value("basis"))
        if device == "cpu":
            from pyscf import dft

            mf = dft.RKS(mol, xc=spec.pyscf_xc)
        else:
            from gpu4pyscf.dft import rks

            mf = rks.RKS(mol, xc=spec.pyscf_xc)
    else:
        mol = _mole(molecule, calc.value("basis"))
        if device == "cpu":
            from pyscf import scf

            mf = scf.RHF(mol)
        else:
            from gpu4pyscf import scf as gscf

            mf = gscf.RHF(mol)
    if calc.value("density_fitting"):
        mf = mf.density_fit()
    mf.conv_tol = calc.value("scf_conv_tol")
    mf.max_cycle = calc.value("scf_max_cycle")
    if hasattr(mf, "grids"):
        mf.grids.level = calc.value("grid_level")
    return mf


def run_scf(mf) -> float:
    energy = float(mf.kernel())
    if not mf.converged:
        raise CalculationFailed(
            "scf_not_converged",
            f"The SCF did not converge in {mf.max_cycle} cycles.",
            suggestions=[
                "Increase scf_max_cycle in the [calculation] section.",
                "Check the structure for overlapping atoms or a wrong charge.",
            ],
            last_energy_hartree=energy,
        )
    return energy


def scf_properties(mf) -> tuple[tuple[float, float, float], Orbitals]:
    dipole = tuple(float(v) for v in to_numpy(mf.dip_moment(unit="Debye", verbose=0)))
    energies = to_numpy(mf.mo_energy)
    occupations = to_numpy(mf.mo_occ)
    virtual = energies[occupations == 0]
    orbitals = Orbitals(
        homo_hartree=float(energies[occupations > 0].max()),
        lumo_hartree=float(virtual.min()) if virtual.size else None,
    )
    return dipole, orbitals
```

- [ ] **Step 4: Run the tests**

Run: `bash scripts/engine-tests.sh tests/engine/test_engine_scf.py -v`
Expected: `6 passed`.

- [ ] **Step 5: Commit (with the project lead's go-ahead)**

```bash
git add src/qchem_workbench/runner/engine.py tests/engine/test_engine_scf.py
git commit -m "Build PySCF and GPU4PySCF mean-field objects and run single points"
```

---

### Task 9: Geometry optimisation

**Files:**
- Create: `src/qchem_workbench/runner/optimise.py`, `tests/engine/test_engine_optimise.py`

**Interfaces:**
- Consumes: `build_scf`, `CalculationFailed`, `Molecule.with_coordinates`.
- Produces: `optimise(molecule, calc, device) -> Molecule`. The returned molecule's `parent_hash` is the input's `content_hash`. The function raises `CalculationFailed("optimisation_not_converged", ...)` or `CalculationFailed("scf_not_converged", ...)`.

- [ ] **Step 1: Write the failing tests** `tests/engine/test_engine_optimise.py`

```python
import math

import pytest

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.runner.errors import CalculationFailed
from qchem_workbench.runner.optimise import optimise


def oh_distance(mol):
    (ox, oy, oz), (hx, hy, hz) = mol.coordinates_angstrom[0], mol.coordinates_angstrom[1]
    return math.dist((ox, oy, oz), (hx, hy, hz))


def test_r2scan3c_water_optimises_to_the_probe_bond_length(water):
    calc = resolve(CalculationRequest(task=Task.OPT))
    result = optimise(water, calc, "cpu")
    # Probe geometry gives an O-H distance of 0.96173 angstrom.
    assert oh_distance(result) == pytest.approx(0.96173, abs=1e-3)
    assert result.parent_hash == water.content_hash


def test_optimisation_that_runs_out_of_steps_is_reported_as_not_converged(water):
    stretched = water.with_coordinates([(0, 0, 0.1173), (0, 1.2, -0.6), (0, -1.2, -0.6)])
    calc = resolve(CalculationRequest(task=Task.OPT, opt_max_steps=1))
    with pytest.raises(CalculationFailed) as info:
        optimise(stretched, calc, "cpu")
    assert info.value.reason == "optimisation_not_converged"
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `bash scripts/engine-tests.sh tests/engine/test_engine_optimise.py -v`
Expected: collection error `No module named 'qchem_workbench.runner.optimise'`.

- [ ] **Step 3: Write `src/qchem_workbench/runner/optimise.py`**

```python
from ..core.calculation import ResolvedCalculation
from ..core.molecule import Molecule
from .engine import build_scf
from .errors import CalculationFailed


def optimise(molecule: Molecule, calc: ResolvedCalculation, device: str) -> Molecule:
    from pyscf.geomopt.geometric_solver import kernel as geometric_kernel

    mf = build_scf(molecule, calc, device)
    try:
        # assert_convergence=True makes every SCF along the path converge or raise.
        converged, mol_eq = geometric_kernel(
            mf, assert_convergence=True, maxsteps=calc.value("opt_max_steps"),
            **calc.value("opt_convergence"),
        )
    except RuntimeError as exc:
        if "converge" in str(exc).lower():
            raise CalculationFailed(
                "scf_not_converged",
                f"An SCF during the optimisation did not converge: {exc}",
                suggestions=["Increase scf_max_cycle.", "Start from a more reasonable "
                             "structure, for example after a force-field clean-up."],
            ) from exc
        raise
    result = molecule.with_coordinates(mol_eq.atom_coords(unit="Angstrom"))
    if not converged:
        raise CalculationFailed(
            "optimisation_not_converged",
            f"The geometry optimisation did not converge in {calc.value('opt_max_steps')} "
            "steps.",
            suggestions=["Increase opt_max_steps.", "Restart from the last structure."],
        )
    return result
```

- [ ] **Step 4: Run the tests**

Run: `bash scripts/engine-tests.sh tests/engine/test_engine_optimise.py -v`
Expected: `2 passed`.

- [ ] **Step 5: Commit (with the project lead's go-ahead)**

```bash
git add src/qchem_workbench/runner/optimise.py tests/engine/test_engine_optimise.py
git commit -m "Optimise geometries with geomeTRIC and report non-convergence"
```

---

### Task 10: Frequencies, IR intensities and thermochemistry

**Files:**
- Create: `src/qchem_workbench/runner/frequencies.py`, `tests/engine/test_engine_frequencies.py`

**Interfaces:**
- Consumes: `to_numpy`, `Vibrations`, `Thermochemistry`, `CalculationFailed`.
- Produces: `harmonic_analysis_with_ir(mf, calc, device) -> tuple[Vibrations, Thermochemistry | None]`. The SCF in `mf` must already have converged. Thermochemistry is `None` when the structure is not a minimum.

Design notes from the probe and the source code:

- **Hessian.** The Hessian always comes from `mf.Hessian().kernel()`, which includes the dispersion and gCP terms.
- **CPU intensities.** On the CPU, the dipole derivatives come from `pyscf.prop.infrared` (`Infrared(mf).kernel_dipderiv()`). The code projects them onto the normal modes of that Hessian using the unit formula from `pyscf.prop.infrared.rhf.kernel_ir`. The code does not use the Infrared class's own Hessian, because that Hessian omits dispersion.
- **GPU intensities.** On the GPU, `gpu4pyscf.properties.ir.eval_ir_freq_intensity(mf, hobj)` computes the Hessian through `hobj` and returns the frequencies and intensities. The code then runs PySCF's `harmonic_analysis` on `hobj.de` for the normal modes and thermochemistry. It checks that the two sets of frequencies agree to 0.1 cm⁻¹.

- [ ] **Step 1: Write the failing tests** `tests/engine/test_engine_frequencies.py`

```python
import numpy as np
import pytest

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.runner.engine import build_scf, run_scf
from qchem_workbench.runner.frequencies import harmonic_analysis_with_ir

PLANAR_NH3 = Molecule.from_xyz(
    "N 0 0 0\nH 1.0 0 0\nH -0.5 0.8660254 0\nH -0.5 -0.8660254 0", name="planar ammonia"
)


def analyse(molecule, device="cpu", **request):
    calc = resolve(CalculationRequest(task=Task.FREQ, **request))
    mf = build_scf(molecule, calc, device)
    run_scf(mf)
    return mf, harmonic_analysis_with_ir(mf, calc, device)


def test_r2scan3c_water_frequencies_match_the_engine_probe(water):
    _, (vib, thermo) = analyse(water)
    # Probe values at the unoptimised probe geometry (probe-result-2.json).
    assert vib.frequencies_cm1 == pytest.approx([1636.5465, 3869.1567, 3990.4555], abs=0.05)
    assert vib.is_minimum and thermo is not None
    # The water bend is the strongest band; B3LYP-D3(BJ) gave 79 km/mol in the probe.
    assert vib.ir_intensities_km_mol[0] > 30
    assert all(i >= 0 for i in vib.ir_intensities_km_mol)


def test_cpu_ir_intensities_equal_pyscf_properties_for_hartree_fock(water):
    from pyscf.prop.infrared import rhf as ir_rhf

    mf, (vib, _) = analyse(water, method="hf", basis="def2-svp")
    reference = ir_rhf.Infrared(mf).run().ir_inten
    assert vib.ir_intensities_km_mol == pytest.approx(list(reference), abs=1e-6)


def test_planar_ammonia_has_one_imaginary_mode_and_no_thermochemistry():
    _, (vib, thermo) = analyse(PLANAR_NH3, method="hf", basis="def2-svp")
    assert vib.imaginary_count == 1
    assert vib.is_minimum is False
    assert thermo is None


def test_water_gibbs_energy_is_below_its_enthalpy(water):
    _, (_, thermo) = analyse(water)
    assert thermo.gibbs_hartree < thermo.enthalpy_hartree
    assert thermo.zpe_hartree == pytest.approx(0.0216, abs=0.002)


def test_wb97x_3c_water_frequencies_and_intensities_on_the_cpu(water):
    _, (vib, thermo) = analyse(water, method="wb97x-3c")
    # Probe values at the unoptimised probe geometry (probe4-result.json).
    assert vib.frequencies_cm1 == pytest.approx([1652.9166, 3947.2160, 4049.0572], abs=0.05)
    # IR intensities with effective core potentials on oxygen: the bend is the strongest band.
    assert vib.ir_intensities_km_mol[0] > 30
    assert all(i >= 0 for i in vib.ir_intensities_km_mol)


@pytest.mark.gpu
def test_gpu_and_cpu_wb97x_3c_frequencies_and_intensities_agree(water):
    _, (cpu, _) = analyse(water, method="wb97x-3c")
    _, (gpu, _) = analyse(water, device="gpu", method="wb97x-3c")
    assert np.allclose(gpu.frequencies_cm1, cpu.frequencies_cm1, atol=0.5)
    assert np.allclose(gpu.ir_intensities_km_mol, cpu.ir_intensities_km_mol, atol=0.5)


BOHR_IN_ANGSTROM = 0.52917721092


@pytest.mark.gpu
def test_gpu_wb97x_v_gradient_matches_finite_differences_of_its_energy(water):
    # The CPU engine has no ωB97X-V gradient to compare against, so the GPU gradient is
    # checked against central differences of GPU energies (step 1e-3 bohr).
    from qchem_workbench.runner.engine import to_numpy

    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="wb97x-v",
                                      basis="def2-svp", scf_conv_tol=1e-11))
    mf = build_scf(water, calc, "gpu")
    run_scf(mf)
    analytic = to_numpy(mf.Gradients().kernel())
    coords = mf.mol.atom_coords()  # bohr
    step = 1e-3
    for atom, axis in [(0, 2), (1, 1), (1, 2)]:
        energies = []
        for sign in (1, -1):
            shifted = coords.copy()
            shifted[atom, axis] += sign * step
            moved = water.with_coordinates(shifted * BOHR_IN_ANGSTROM)
            energies.append(run_scf(build_scf(moved, calc, "gpu")))
        numeric = (energies[0] - energies[1]) / (2 * step)
        assert analytic[atom, axis] == pytest.approx(numeric, abs=2e-5)


@pytest.mark.gpu
def test_gpu_wb97x_v_frequencies_match_finite_differences_of_its_gradient(water):
    from pyscf.hessian import thermo

    from qchem_workbench.runner.engine import to_numpy

    calc = resolve(CalculationRequest(task=Task.FREQ, method="wb97x-v", basis="def2-svp",
                                      scf_conv_tol=1e-11))
    mf = build_scf(water, calc, "gpu")
    run_scf(mf)
    vib, _ = harmonic_analysis_with_ir(mf, calc, "gpu")
    coords, natm, step = mf.mol.atom_coords(), mf.mol.natm, 1e-3
    hessian = np.zeros((natm, natm, 3, 3))
    for atom in range(natm):
        for axis in range(3):
            grads = []
            for sign in (1, -1):
                shifted = coords.copy()
                shifted[atom, axis] += sign * step
                moved = water.with_coordinates(shifted * BOHR_IN_ANGSTROM)
                mf_moved = build_scf(moved, calc, "gpu")
                run_scf(mf_moved)
                grads.append(to_numpy(mf_moved.Gradients().kernel()))
            hessian[atom, :, axis, :] = (grads[0] - grads[1]) / (2 * step)
    hessian = 0.5 * (hessian + hessian.transpose(1, 0, 3, 2))
    numeric = thermo.harmonic_analysis(mf.mol, hessian, imaginary_freq=False)["freq_wavenumber"]
    assert vib.frequencies_cm1 == pytest.approx(list(numeric), abs=2.0)


@pytest.mark.gpu
def test_gpu_and_cpu_b3lyp_d3bj_frequencies_and_intensities_agree(water):
    _, (cpu, _) = analyse(water, method="b3lyp-d3bj", basis="def2-svp")
    _, (gpu, _) = analyse(water, device="gpu", method="b3lyp-d3bj", basis="def2-svp")
    assert np.allclose(gpu.frequencies_cm1, cpu.frequencies_cm1, atol=0.5)
    assert np.allclose(gpu.ir_intensities_km_mol, cpu.ir_intensities_km_mol, atol=0.5)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `bash scripts/engine-tests.sh tests/engine/test_engine_frequencies.py -v`
Expected: collection error `No module named 'qchem_workbench.runner.frequencies'`.

- [ ] **Step 3: Write `src/qchem_workbench/runner/frequencies.py`**

```python
import numpy as np
from scipy.constants import physical_constants

from ..core.calculation import ResolvedCalculation
from ..core.result import Thermochemistry, Vibrations
from .engine import to_numpy
from .errors import CalculationFailed


def _ir_unit_km_mol() -> float:
    # Same expression as pyscf.prop.infrared.rhf.kernel_ir (pinned commit 4eee5a43).
    alpha = physical_constants["fine-structure constant"][0]
    amu = physical_constants["atomic mass constant"][0]
    m_e = physical_constants["electron mass"][0]
    n_a = physical_constants["Avogadro constant"][0]
    a_0 = physical_constants["Bohr radius"][0]
    return alpha**2 * (1e-3 / amu) * m_e * n_a * np.pi * a_0 / 3


def _cpu_intensities(mf, normal_modes: np.ndarray) -> np.ndarray:
    from pyscf.prop.infrared import rhf as ir_rhf
    from pyscf.prop.infrared import rks as ir_rks

    ir_cls = ir_rks.Infrared if hasattr(mf, "xc") else ir_rhf.Infrared
    dipole_derivatives = np.asarray(ir_cls(mf).kernel_dipderiv())  # (natm, 3, 3)
    natm = mf.mol.natm
    q = normal_modes.reshape(-1, natm * 3)
    de_q = q @ dipole_derivatives.reshape(-1, 3)
    return _ir_unit_km_mol() * np.einsum("qt,qt->q", de_q, de_q)


def harmonic_analysis_with_ir(mf, calc: ResolvedCalculation, device: str):
    from pyscf.hessian import thermo

    mol = mf.mol
    hessian_obj = mf.Hessian()
    if device == "gpu":
        from gpu4pyscf.properties import ir as gpu_ir

        gpu_freq, gpu_intensity = gpu_ir.eval_ir_freq_intensity(mf, hessian_obj)
        if getattr(hessian_obj, "de", None) is None:
            raise CalculationFailed(
                "engine_error", "GPU4PySCF did not store the Hessian on its Hessian object."
            )
        hessian = to_numpy(hessian_obj.de)
    else:
        hessian = to_numpy(hessian_obj.kernel())

    modes = thermo.harmonic_analysis(mol, hessian, imaginary_freq=False)
    frequencies = np.asarray(modes["freq_wavenumber"], dtype=float)

    if device == "gpu":
        gpu_freq = to_numpy(gpu_freq).ravel()
        if gpu_freq.shape != frequencies.shape or not np.allclose(gpu_freq, frequencies,
                                                                  atol=0.1):
            raise CalculationFailed(
                "engine_error",
                "GPU4PySCF's IR frequencies disagree with PySCF's harmonic analysis of the "
                "same Hessian.",
            )
        intensities = to_numpy(gpu_intensity).ravel()
    else:
        intensities = _cpu_intensities(mf, np.asarray(modes["norm_mode"]))

    vibrations = Vibrations(
        frequencies_cm1=[float(f) for f in frequencies],
        ir_intensities_km_mol=[float(i) for i in intensities],
    )
    if not vibrations.is_minimum:
        return vibrations, None

    t, p = calc.value("temperature_k"), calc.value("pressure_pa")
    data = thermo.thermo(mf, modes["freq_au"], t, p)
    for key in ("ZPE", "H_tot", "G_tot"):
        assert data[key][1] == "Eh", f"unexpected unit for {key}: {data[key][1]}"
    assert data["S_tot"][1] == "Eh/K", f"unexpected unit for S_tot: {data['S_tot'][1]}"
    return vibrations, Thermochemistry(
        temperature_k=t, pressure_pa=p,
        zpe_hartree=float(data["ZPE"][0]), enthalpy_hartree=float(data["H_tot"][0]),
        gibbs_hartree=float(data["G_tot"][0]), entropy_hartree_per_k=float(data["S_tot"][0]),
    )
```

- [ ] **Step 4: Run the tests**

Run: `bash scripts/engine-tests.sh tests/engine/test_engine_frequencies.py -v`
Expected: `9 passed` on a machine with a usable GPU, or `5 passed, 4 skipped` without one. The two finite-difference tests take several minutes on the RTX 3070.

- [ ] **Step 5: Commit (with the project lead's go-ahead)**

```bash
git add src/qchem_workbench/runner/frequencies.py tests/engine/test_engine_frequencies.py
git commit -m "Compute frequencies, IR intensities and thermochemistry on CPU and GPU"
```

---

### Task 11: Runner entry point

**Files:**
- Create: `src/qchem_workbench/runner/run.py`, `src/qchem_workbench/runner/__main__.py`, `tests/engine/test_engine_run_bundle.py`

**Interfaces:**
- Consumes: everything in `runner/` and `core/`.
- Produces:
  - `run_bundle(bundle_dir: Path) -> int`. It returns `0` for a completed result, `2` for a failed result and `1` when it cannot read the bundle. It writes `output/result.json` and `output/engine.log`.
  - `ENGINE_PACKAGES: tuple[str, ...]`.
  - The command `python -m qchem_workbench.runner <bundle_dir>`.

- [ ] **Step 1: Write the failing tests** `tests/engine/test_engine_run_bundle.py`

```python
import shutil

import pytest

from qchem_workbench.core.bundle import LOG_FILE, OUTPUT_DIR, RESULT_FILE
from qchem_workbench.core.result import read_result
from qchem_workbench.runner.run import run_bundle


def result_of(directory):
    return read_result(directory / OUTPUT_DIR / RESULT_FILE)


def test_opt_freq_bundle_writes_a_completed_minimum_with_provenance(make_bundle, water):
    directory = make_bundle(water, task="opt-freq")
    assert run_bundle(directory) == 0
    result = result_of(directory)
    assert result.status == "completed" and result.phase == "gas"
    assert result.vibrations.is_minimum and result.thermochemistry is not None
    assert result.final_molecule.parent_hash == water.content_hash
    assert result.provenance.device == "cpu"  # r2SCAN-3c is CPU-only for now
    assert result.provenance.engine_versions["pyscf"] == "2.15.1"
    assert result.provenance.molecule_hash == water.content_hash
    assert (directory / OUTPUT_DIR / LOG_FILE).stat().st_size > 0


def test_failed_scf_writes_a_failed_result_and_returns_2(make_bundle, water):
    directory = make_bundle(water, task="single-point", scf_max_cycle=1)
    assert run_bundle(directory) == 2
    result = result_of(directory)
    assert result.status == "failed" and result.failure.reason == "scf_not_converged"
    assert result.failure.last_energy_hartree is not None


def test_gpu_request_for_r2scan3c_writes_device_unavailable(make_bundle, water):
    directory = make_bundle(water, task="single-point", device="gpu")
    assert run_bundle(directory) == 2
    assert result_of(directory).failure.reason == "device_unavailable"


def test_the_same_bundle_run_twice_gives_the_same_energy_to_1e_8(make_bundle, water, tmp_path):
    first = make_bundle(water, task="single-point")
    second = tmp_path / "copy"
    shutil.copytree(first, second)
    run_bundle(first)
    run_bundle(second)
    assert result_of(first).energy_hartree == pytest.approx(
        result_of(second).energy_hartree, abs=1e-8
    )


@pytest.mark.gpu
def test_gpu_bundle_records_the_gpu_and_its_launch_mode(make_bundle, water):
    directory = make_bundle(water, task="single-point", method="b3lyp-d3bj", basis="def2-svp")
    assert run_bundle(directory) == 0
    prov = result_of(directory).provenance
    assert prov.device == "gpu" and prov.gpu is not None
    expected = "normal" if prov.gpu.concurrent_managed_access else "synchronous"
    assert prov.gpu_mode == expected
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `bash scripts/engine-tests.sh tests/engine/test_engine_run_bundle.py -v`
Expected: collection error `No module named 'qchem_workbench.runner.run'`.

- [ ] **Step 3: Write `src/qchem_workbench/runner/run.py`**

```python
import os
import sys
import traceback
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from .. import __version__
from ..core.bundle import LOG_FILE, OUTPUT_DIR, RESULT_FILE, JobBundle
from ..core.calculation import Task
from ..core.ids import new_id
from ..core.methods import METHODS
from ..core.result import Failure, Provenance, Result, write_result
from .device import DeviceChoice, apply_gpu_mode, choose_device, probe_gpu
from .errors import CalculationFailed, DeviceUnavailable

ENGINE_PACKAGES = (
    "pyscf", "gpu4pyscf-cuda12x", "gpu4pyscf-libxc-cuda12x", "cupy-cuda12x", "cutensor-cu12",
    "pyscf-dispersion", "basis-set-exchange", "geometric", "pyscf-properties", "numpy",
    "scipy",
)


def _engine_versions() -> dict[str, str]:
    versions = {}
    for name in ENGINE_PACKAGES:
        try:
            versions[name] = version(name)
        except PackageNotFoundError:
            continue
    return versions


@contextmanager
def _output_to(log_path: Path):
    """Send stdout and stderr to the engine log, at both the Python and the file-descriptor
    level, so PySCF, geomeTRIC and native libraries all write there. Restores both on exit."""
    sys.stdout.flush()
    sys.stderr.flush()
    saved = (os.dup(1), os.dup(2))
    with open(log_path, "a", encoding="utf-8", buffering=1) as log:
        os.dup2(log.fileno(), 1)
        os.dup2(log.fileno(), 2)
        try:
            with redirect_stdout(log), redirect_stderr(log):
                yield
        finally:
            log.flush()
            os.dup2(saved[0], 1)
            os.dup2(saved[1], 2)
            os.close(saved[0])
            os.close(saved[1])


def _execute(bundle: JobBundle, device: str) -> dict:
    from .engine import build_scf, run_scf, scf_properties
    from .frequencies import harmonic_analysis_with_ir
    from .optimise import optimise

    calc, molecule = bundle.calculation, bundle.molecule
    fields: dict = {"optimisation_converged": None}
    if calc.task in (Task.OPT, Task.OPT_FREQ):
        molecule = optimise(molecule, calc, device)
        fields["optimisation_converged"] = True
    mf = build_scf(molecule, calc, device)
    fields["energy_hartree"] = run_scf(mf)
    fields["scf_converged"] = True
    fields["dipole_debye"], fields["orbitals"] = scf_properties(mf)
    fields["final_molecule"] = molecule
    if calc.task in (Task.FREQ, Task.OPT_FREQ):
        fields["vibrations"], fields["thermochemistry"] = harmonic_analysis_with_ir(
            mf, calc, device
        )
    return fields


def run_bundle(bundle_dir: Path) -> int:
    bundle_dir = Path(bundle_dir)
    try:
        bundle = JobBundle.read(bundle_dir)
    except Exception as exc:  # unreadable bundle: no result can be written
        print(f"cannot read the job bundle in {bundle_dir}: {exc}", file=sys.stderr)
        return 1
    out = bundle_dir / OUTPUT_DIR
    out.mkdir(exist_ok=True)
    with _output_to(out / LOG_FILE):
        return _run(bundle, out)


def _run(bundle: JobBundle, out: Path) -> int:
    started = datetime.now(UTC)
    spec = METHODS[bundle.calculation.value("method")]
    requested = bundle.calculation.value("device")
    choice = DeviceChoice("cpu", None, None, "not yet chosen")
    fields: dict = {}
    failure: Failure | None = None
    try:
        gpu = None if requested == "cpu" else probe_gpu()
        choice = choose_device(requested, spec, gpu, bundle.calculation.task)
        print(f"[qcw] device: {choice.device} ({choice.reason}); mode: {choice.gpu_mode}")
        apply_gpu_mode(choice)
        fields = _execute(bundle, choice.device)
    except DeviceUnavailable as exc:
        failure = Failure(reason="device_unavailable", message=str(exc),
                          suggestions=["Set device = \"auto\" or \"cpu\"."])
    except CalculationFailed as exc:
        failure = Failure(reason=exc.reason, message=exc.message, suggestions=exc.suggestions,
                          last_energy_hartree=exc.last_energy_hartree)
    except Exception as exc:
        traceback.print_exc()
        if type(exc).__name__ == "OutOfMemoryError":
            failure = Failure(reason="gpu_out_of_memory",
                              message="The GPU ran out of memory.",
                              suggestions=["Re-run with device = \"cpu\".",
                                           "Run on a target with a larger GPU."])
        else:
            failure = Failure(reason="engine_error", message=f"{type(exc).__name__}: {exc}",
                              suggestions=["See output/engine.log for the traceback."])

    provenance = Provenance(
        workbench_version=__version__, engine_versions=_engine_versions(), image=bundle.image,
        task=bundle.calculation.task, settings=bundle.calculation.settings,
        device=choice.device, gpu=choice.gpu, gpu_mode=choice.gpu_mode,
        molecule_hash=bundle.molecule.content_hash, target=bundle.target, route=bundle.route,
        actor=bundle.actor, started_at=started, finished_at=datetime.now(UTC),
    )
    if failure is not None:
        fields = {k: v for k, v in fields.items() if k in ("energy_hartree",)}
    result = Result(
        result_id=new_id(), job_id=bundle.job_id,
        status="failed" if failure else "completed", failure=failure,
        provenance=provenance, **fields,
    )
    write_result(out / RESULT_FILE, result)
    return 2 if failure else 0
```

- [ ] **Step 4: Write `src/qchem_workbench/runner/__main__.py`**

```python
import sys
from pathlib import Path

from .run import run_bundle

if __name__ == "__main__":
    sys.exit(run_bundle(Path(sys.argv[1] if len(sys.argv) > 1 else "/bundle")))
```

- [ ] **Step 5: Run the tests**

Run: `bash scripts/engine-tests.sh -v`
Expected: all engine tests pass, with GPU tests skipped only when no usable GPU is present. `run_bundle` restores stdout and stderr when it returns, so pytest's report prints normally.

- [ ] **Step 6: Commit (with the project lead's go-ahead)**

```bash
git add src/qchem_workbench/runner tests/engine/test_engine_run_bundle.py
git commit -m "Run a job bundle end to end and write an immutable result"
```

---

### Task 12: Local Docker executor

**Files:**
- Create: `src/qchem_workbench/executors/__init__.py` (empty), `src/qchem_workbench/executors/base.py`, `src/qchem_workbench/executors/local.py`, `tests/unit/test_local_executor.py`, `tests/docker/__init__.py` (empty), `tests/docker/test_local_executor_docker.py`
- Modify: `tests/invariants/test_invariants.py` (append one test)

**Interfaces:**
- Consumes: `EngineImage`, `OUTPUT_DIR`.
- Produces:
  - `ExecutionState` (StrEnum: `queued`, `running`, `completed`, `failed`, `cancelled`), `Submission(job_id, handle)` and `EngineUnavailable(Exception)`.
  - The `Executor` protocol, with `name`, `image_reference()`, `stage_in(dir)`, `submit(dir)`, `status(sub)`, `cancel(sub)`, `stage_out(sub, dir)` and `run_to_completion(dir, poll_seconds=2.0) -> ExecutionState`.
  - `LocalDockerExecutor(image, docker="docker", gpus=None, cpus=None, command_runner=None)` and its `build_run_command(bundle_dir, name) -> list[str]`.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_local_executor.py`

```python
import subprocess
from datetime import UTC, datetime

import pytest

from qchem_workbench.core.bundle import EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.executors.base import EngineUnavailable, ExecutionState, Submission
from qchem_workbench.executors.local import LocalDockerExecutor


class FakeDocker:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __call__(self, args):
        self.calls.append(args)
        out, code = self.responses.get(args[1], ("", 0))
        if callable(out):
            out = out()
        return subprocess.CompletedProcess(args, code, stdout=out, stderr="")


def test_run_command_mounts_the_bundle_and_passes_gpus_when_present(tmp_path):
    ex = LocalDockerExecutor("qcw-engine:0.1.0.dev0", gpus=True, cpus=8,
                             command_runner=FakeDocker({}))
    cmd = ex.build_run_command(tmp_path, "qcw-job")
    assert cmd[:3] == ["docker", "run", "-d"]
    assert ["-v", f"{tmp_path.resolve()}:/bundle"] == cmd[cmd.index("-v"):cmd.index("-v") + 2]
    assert "--gpus" in cmd and "OMP_NUM_THREADS=8" in cmd
    assert cmd[-2:] == ["qcw-engine:0.1.0.dev0", "/bundle"]


def test_run_command_omits_gpus_without_an_nvidia_gpu(tmp_path):
    ex = LocalDockerExecutor("img", gpus=False, cpus=4, command_runner=FakeDocker({}))
    assert "--gpus" not in ex.build_run_command(tmp_path, "n")


@pytest.mark.parametrize("inspect_output, expected", [
    ("created 0", ExecutionState.QUEUED),
    ("running 0", ExecutionState.RUNNING),
    ("exited 0", ExecutionState.COMPLETED),
    ("exited 2", ExecutionState.COMPLETED),
    ("exited 139", ExecutionState.FAILED),
])
def test_container_state_maps_to_execution_state(inspect_output, expected):
    ex = LocalDockerExecutor("img", gpus=False, cpus=1,
                             command_runner=FakeDocker({"inspect": (inspect_output, 0)}))
    assert ex.status(Submission(job_id="j", handle="qcw-j")) == expected


def test_missing_image_raises_engine_unavailable_with_the_build_command():
    ex = LocalDockerExecutor("qcw-engine:0.1.0.dev0", gpus=False, cpus=1,
                             command_runner=FakeDocker({"image": ("", 1)}))
    with pytest.raises(EngineUnavailable, match="qcw engine build"):
        ex.image_reference()


def test_image_reference_records_the_image_id_as_digest():
    ex = LocalDockerExecutor("img", gpus=False, cpus=1,
                             command_runner=FakeDocker({"image": ("sha256:abc\n", 0)}))
    ref = ex.image_reference()
    assert ref.reference == "img" and ref.digest == "sha256:abc"


def test_run_to_completion_saves_the_container_log_and_removes_the_container(tmp_path):
    job = tmp_path / "job"
    JobBundle(job_id="j1", created_at=datetime.now(UTC),
              molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74"),
              calculation=resolve(CalculationRequest(task=Task.SINGLE_POINT)),
              image=EngineImage(reference="img", digest="sha256:" + "c" * 64)).write(job)
    states = iter(["running 0", "exited 0"])
    fake = FakeDocker({"run": ("cid\n", 0), "inspect": (lambda: next(states), 0),
                       "logs": ("engine output\n", 0), "rm": ("", 0)})
    ex = LocalDockerExecutor("img", gpus=False, cpus=1, command_runner=fake)
    assert ex.run_to_completion(job, poll_seconds=0) == ExecutionState.COMPLETED
    assert (job / "output" / "container.log").read_text() == "engine output\n"
    assert fake.calls[0][4] == "qcw-j1"  # docker run -d --name qcw-<job id>
    assert fake.calls[-1][1] == "rm"
```

Append to `tests/invariants/test_invariants.py`:

```python
from qchem_workbench.executors.local import LocalDockerExecutor


def test_the_runner_container_never_has_network_access(tmp_path):
    for gpus in (True, False):
        cmd = LocalDockerExecutor("img", gpus=gpus, cpus=1).build_run_command(tmp_path, "n")
        assert cmd[cmd.index("--network") + 1] == "none"
```

`tests/docker/test_local_executor_docker.py`:

```python
import os
import subprocess
from datetime import UTC, datetime

import pytest

from qchem_workbench import __version__
from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.ids import new_id
from qchem_workbench.core.result import read_result
from qchem_workbench.executors.base import ExecutionState
from qchem_workbench.executors.local import LocalDockerExecutor

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(os.environ.get("QCW_DOCKER_TESTS") != "1",
                       reason="set QCW_DOCKER_TESTS=1 to run Docker tests"),
]


def test_engine_container_completes_a_job_with_no_network(tmp_path, water):
    ex = LocalDockerExecutor(f"qcw-engine:{__version__}")
    image = ex.image_reference()
    bundle = JobBundle(job_id=new_id(), created_at=datetime.now(UTC), molecule=water,
                       calculation=resolve(CalculationRequest(task=Task.SINGLE_POINT)),
                       image=image)
    bundle.write(tmp_path / "job")
    assert ex.run_to_completion(tmp_path / "job") == ExecutionState.COMPLETED
    result = read_result(tmp_path / "job" / OUTPUT_DIR / RESULT_FILE)
    assert result.status == "completed"
    image_id = subprocess.run(["docker", "image", "inspect", "--format", "{{.Id}}", image.reference],
                              capture_output=True, text=True, check=True).stdout.strip()
    assert result.provenance.image.digest == image_id
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest tests/unit/test_local_executor.py tests/invariants -v`
Expected: collection error `No module named 'qchem_workbench.executors'`.

- [ ] **Step 3: Write `src/qchem_workbench/executors/base.py`**

```python
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from ..core.bundle import EngineImage


class ExecutionState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class Submission:
    job_id: str
    handle: str


class EngineUnavailable(Exception):
    """The engine cannot be started on this target (no Docker, or no engine image)."""


class Executor(Protocol):
    name: str

    def image_reference(self) -> EngineImage: ...
    def stage_in(self, bundle_dir: Path) -> None: ...
    def submit(self, bundle_dir: Path) -> Submission: ...
    def status(self, submission: Submission) -> ExecutionState: ...
    def cancel(self, submission: Submission) -> None: ...
    def stage_out(self, submission: Submission, bundle_dir: Path) -> None: ...
    def run_to_completion(self, bundle_dir: Path, poll_seconds: float = 2.0
                          ) -> ExecutionState: ...
```

- [ ] **Step 4: Write `src/qchem_workbench/executors/local.py`**

```python
import os
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

from ..core.bundle import OUTPUT_DIR, EngineImage, JobBundle
from .base import EngineUnavailable, ExecutionState, Submission

CommandRunner = Callable[[list[str]], subprocess.CompletedProcess]
# Runner exit codes: 0 completed result, 2 failed result (both mean the runner finished).
_RUNNER_FINISHED = {0, 2}


def _default_runner(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, check=False)


class LocalDockerExecutor:
    name = "local"

    def __init__(self, image: str, docker: str = "docker", gpus: bool | None = None,
                 cpus: int | None = None, command_runner: CommandRunner | None = None):
        self.image = image
        self.docker = docker
        self.gpus = shutil.which("nvidia-smi") is not None if gpus is None else gpus
        self.cpus = cpus or os.cpu_count() or 1
        self._run = command_runner or _default_runner

    def _docker(self, *args: str) -> subprocess.CompletedProcess:
        try:
            return self._run([self.docker, *args])
        except FileNotFoundError as exc:
            raise EngineUnavailable(
                f"Docker was not found ({self.docker}). Install Docker Desktop and retry."
            ) from exc

    def image_reference(self) -> EngineImage:
        proc = self._docker("image", "inspect", "--format", "{{.Id}}", self.image)
        if proc.returncode != 0:
            raise EngineUnavailable(
                f"The engine image {self.image} was not found. Build it with: qcw engine build"
            )
        return EngineImage(reference=self.image, digest=proc.stdout.strip())

    def build_run_command(self, bundle_dir: Path, name: str) -> list[str]:
        cmd = [self.docker, "run", "-d", "--name", name, "--network", "none",
               "-v", f"{Path(bundle_dir).resolve()}:/bundle",
               "-e", f"OMP_NUM_THREADS={self.cpus}"]
        if self.gpus:
            cmd += ["--gpus", "all"]
        return cmd + [self.image, "/bundle"]

    def stage_in(self, bundle_dir: Path) -> None:
        return None  # the bundle folder is already on this machine

    def submit(self, bundle_dir: Path) -> Submission:
        job_id = JobBundle.read(Path(bundle_dir)).job_id
        name = f"qcw-{job_id}"
        proc = self._run(self.build_run_command(bundle_dir, name))
        if proc.returncode != 0:
            raise EngineUnavailable(f"docker run failed: {proc.stderr.strip()}")
        return Submission(job_id=job_id, handle=name)

    def status(self, submission: Submission) -> ExecutionState:
        proc = self._docker("inspect", "-f", "{{.State.Status}} {{.State.ExitCode}}",
                            submission.handle)
        if proc.returncode != 0:
            return ExecutionState.FAILED
        state, code = proc.stdout.split()
        if state == "created":
            return ExecutionState.QUEUED
        if state in ("running", "restarting", "paused"):
            return ExecutionState.RUNNING
        return ExecutionState.COMPLETED if int(code) in _RUNNER_FINISHED else ExecutionState.FAILED

    def cancel(self, submission: Submission) -> None:
        self._docker("stop", submission.handle)
        self._docker("rm", submission.handle)

    def stage_out(self, submission: Submission, bundle_dir: Path) -> None:
        logs = self._docker("logs", submission.handle)
        out = Path(bundle_dir) / OUTPUT_DIR
        out.mkdir(exist_ok=True)
        (out / "container.log").write_text(logs.stdout + logs.stderr, encoding="utf-8")
        self._docker("rm", submission.handle)

    def run_to_completion(self, bundle_dir: Path, poll_seconds: float = 2.0) -> ExecutionState:
        submission = self.submit(bundle_dir)
        state = self.status(submission)
        while state in (ExecutionState.QUEUED, ExecutionState.RUNNING):
            time.sleep(poll_seconds)
            state = self.status(submission)
        self.stage_out(submission, bundle_dir)
        return state
```

The unit test's `FakeDocker` keys its responses by `args[1]`, the Docker subcommand: `run`, `inspect`, `logs`, `rm` or `image`.

- [ ] **Step 5: Run the tests**

Run: `uv run pytest tests/unit/test_local_executor.py tests/invariants -v`
Expected: all pass.

Run (with the image built in Task 14, so run it again after Task 14): `QCW_DOCKER_TESTS=1 uv run pytest tests/docker -v`
Expected: `1 passed`.

- [ ] **Step 6: Commit (with the project lead's go-ahead)**

```bash
git add src/qchem_workbench/executors tests/unit/test_local_executor.py tests/invariants tests/docker
git commit -m "Run the engine container locally with no network access"
```

---

### Task 13: Methods paragraph and citations

**Files:**
- Create: `src/qchem_workbench/core/methods_text.py`, `tests/unit/test_methods_text.py`

**Interfaces:**
- Consumes: `Provenance`, `METHODS`, `BASIS_DISPLAY`, `CITATIONS`, and `make_provenance` from `tests/conftest.py`.
- Produces: `methods_paragraph(prov: Provenance) -> str` and `citations_for(prov: Provenance) -> list[Citation]`. Citations come in order of first appearance. Both are built from provenance fields alone (spec section 4, Provenance).

- [ ] **Step 1: Write the failing tests** `tests/unit/test_methods_text.py`

```python
from qchem_workbench.core.calculation import Task
from qchem_workbench.core.methods_text import citations_for, methods_paragraph
from qchem_workbench.core.result import GpuInfo

R2SCAN_OPT_FREQ_CPU = (
    "All calculations are gas-phase calculations performed with PySCF 2.15.1 "
    "(Sun et al., 2020), run through qchem-workbench 0.1.0.dev0. The electronic structure "
    "method was r2SCAN-3c (Grimme et al., 2021), which combines the r2SCAN functional "
    "(Furness et al., 2020) with the D4 dispersion correction (Caldeweyher et al., 2019) and "
    "the geometrical counterpoise correction gCP (Kruse and Grimme, 2012) in the def2-mTZVPP "
    "basis set, with density fitting of the Coulomb term. Self-consistent field energies were "
    "converged to 1e-09 hartree on integration grid level 3. Geometries were optimised with "
    "geomeTRIC 1.1.1 (Wang and Song, 2016) until the energy change fell below 1e-06 hartree "
    "and the RMS gradient below 3e-04 hartree/bohr. Harmonic vibrational frequencies and IR "
    "intensities were computed from analytic Hessians, and thermochemical corrections at "
    "298.15 K and 101325 Pa use the rigid-rotor harmonic-oscillator approximation. "
    "Frequencies are unscaled. Calculations ran on the CPU."
)


def test_methods_paragraph_for_r2scan3c_opt_freq_on_cpu(water, make_prov):
    assert methods_paragraph(make_prov(water)) == R2SCAN_OPT_FREQ_CPU


def test_citations_follow_the_order_of_first_appearance(water, make_prov):
    keys = [c.key for c in citations_for(make_prov(water))]
    assert keys == ["pyscf", "r2scan3c", "r2scan", "d4", "gcp", "geometric"]


def test_gpu_single_point_names_gpu4pyscf_the_gpu_and_synchronous_launches(water, make_prov):
    gpu = GpuInfo(name="NVIDIA GeForce RTX 3070", compute_capability="8.6",
                  total_memory_bytes=8589410304, concurrent_managed_access=False,
                  driver_version=12080, runtime_version=12060)
    prov = make_prov(water, task=Task.SINGLE_POINT, device="gpu", gpu=gpu,
                     gpu_mode="synchronous", method="b3lyp-d3bj")
    text = methods_paragraph(prov)
    assert "PySCF 2.15.1 (Sun et al., 2020) and GPU4PySCF 1.9.2 (Wu et al., 2024; " \
           "Li et al., 2024)" in text
    assert "B3LYP (Becke, 1993) (Lee et al., 1988)" in text
    assert "in the def2-TZVP basis set (Weigend and Ahlrichs, 2005)" in text
    assert text.endswith("Calculations ran on an NVIDIA GeForce RTX 3070 GPU with "
                         "synchronous kernel launches.")
    assert "Geometries were optimised" not in text
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest tests/unit/test_methods_text.py -v`
Expected: collection error `No module named 'qchem_workbench.core.methods_text'`.

- [ ] **Step 3: Write `src/qchem_workbench/core/methods_text.py`**

```python
import re

from .calculation import Task
from .citations import CITATIONS, Citation
from .methods import BASIS_DISPLAY, METHODS
from .result import Provenance

_TOKEN = re.compile(r"\{cite:([a-z0-9-]+)\}")


def _template(prov: Provenance) -> str:
    s = {k: v.value for k, v in prov.settings.items()}
    v = prov.engine_versions
    spec = METHODS[s["method"]]
    engine = f"PySCF {v['pyscf']} {{cite:pyscf}}"
    if prov.device == "gpu":
        engine += (f" and GPU4PySCF {v['gpu4pyscf-cuda12x']} "
                   "({cite:gpu4pyscf-2024a}; {cite:gpu4pyscf-2024b})")
    parts = [
        f"All calculations are gas-phase calculations performed with {engine}, run through "
        f"qchem-workbench {prov.workbench_version}.",
    ]
    method = spec.methods_template.replace(
        "{basis}", BASIS_DISPLAY.get(s["basis"], s["basis"])
    )
    if s["density_fitting"] and spec.kind != "composite-3c":
        method += ", with density fitting"
    parts.append(method + ".")
    scf = f"Self-consistent field energies were converged to {s['scf_conv_tol']:.0e} hartree"
    parts.append(scf + (f" on integration grid level {s['grid_level']}." if spec.kind != "hf"
                        else "."))
    if prov.task in (Task.OPT, Task.OPT_FREQ):
        conv = s["opt_convergence"]
        parts.append(
            f"Geometries were optimised with geomeTRIC {v['geometric']} {{cite:geometric}} "
            f"until the energy change fell below {conv['convergence_energy']:.0e} hartree and "
            f"the RMS gradient below {conv['convergence_grms']:.0e} hartree/bohr."
        )
    if prov.task in (Task.FREQ, Task.OPT_FREQ):
        parts.append(
            "Harmonic vibrational frequencies and IR intensities were computed from analytic "
            f"Hessians, and thermochemical corrections at {s['temperature_k']:g} K and "
            f"{s['pressure_pa']:g} Pa use the rigid-rotor harmonic-oscillator approximation. "
            "Frequencies are unscaled."
        )
    if prov.device == "gpu" and prov.gpu is not None:
        mode = " with synchronous kernel launches" if prov.gpu_mode == "synchronous" else ""
        parts.append(f"Calculations ran on an {prov.gpu.name} GPU{mode}.")
    else:
        parts.append("Calculations ran on the CPU.")
    return " ".join(parts)


def _short(match: re.Match) -> str:
    short = CITATIONS[match.group(1)].short
    before = match.string[max(0, match.start() - 2):match.start()]
    inside_group = before.endswith("(") or before == "; "
    return short if inside_group else f"({short})"


def methods_paragraph(prov: Provenance) -> str:
    text = _template(prov)
    return _TOKEN.sub(_short, text)


def citations_for(prov: Provenance) -> list[Citation]:
    seen: list[str] = []
    for key in _TOKEN.findall(_template(prov)):
        if key not in seen:
            seen.append(key)
    return [CITATIONS[k] for k in seen]
```

A token directly after "(" or "; " sits inside a grouped citation (the GPU4PySCF pair), so it is replaced with the bare short form. Every other token gets its own parentheses.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/unit/test_methods_text.py -v`
Expected: `3 passed`.

- [ ] **Step 5: Verify every citation against its source**

For each entry in `core/citations.py`, open the DOI or arXiv page and check the authors, title, journal, volume, page and year. Correct any entry that differs, and record the check in `docs/decisions.md` under a new heading "Citation check" with the date and one line per corrected entry. The GPU4PySCF entries follow the References section of GPU4PySCF's README at tag v1.9.2.

- [ ] **Step 6: Commit (with the project lead's go-ahead)**

```bash
git add src/qchem_workbench/core/methods_text.py src/qchem_workbench/core/citations.py tests docs/decisions.md
git commit -m "Generate the methods paragraph and citation list from provenance"
```

---

### Task 14: Command line

**Files:**
- Create: `src/qchem_workbench/cli/__init__.py` (empty), `src/qchem_workbench/cli/main.py`, `tests/unit/test_cli.py`

**Interfaces:**
- Consumes: `load_job_input`, `build_molecules`, `resolve`, `JobBundle`, `LocalDockerExecutor`, `read_result`, `methods_paragraph`, `METHODS`, `DEFAULTS`.
- Produces:
  - The commands `qcw run INPUT [--out DIR] [--device auto|cpu|gpu] [--image TAG] [--actor TEXT] [--json]`, `qcw methods [--json]`, `qcw engine build [--tag TAG]` and `qcw engine info [--json]`.
  - The exit codes: `0` when every job completed, `2` for an input or usage error, `3` when any job failed, and `4` when the engine is unavailable.
  - The JSON schemas `qcw.run.v1`, `qcw.methods.v1`, `qcw.engine-info.v1` and `qcw.error.v1`.
  - The module-level factory `make_executor(image: str) -> Executor`, which tests replace.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_cli.py`

```python
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from qchem_workbench.cli import main as cli
from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
from qchem_workbench.core.result import Failure, Result, write_result
from qchem_workbench.executors.base import EngineUnavailable, ExecutionState

EXAMPLE = Path(__file__).parents[2] / "examples" / "water-opt-freq.toml"
runner = CliRunner()


class FakeExecutor:
    """Writes a canned result into each bundle instead of starting a container."""

    def __init__(self, template: Result, fail_names=()):
        self.template, self.fail_names, self.bundles = template, set(fail_names), []

    def image_reference(self):
        return EngineImage(reference="qcw-engine:test", digest="sha256:test")

    def run_to_completion(self, bundle_dir, poll_seconds=2.0):
        bundle = JobBundle.read(bundle_dir)
        self.bundles.append(bundle)
        data = self.template.model_dump()
        data["job_id"] = bundle.job_id
        if bundle.molecule.name in self.fail_names:
            data.update(status="failed", vibrations=None, thermochemistry=None,
                        failure=Failure(reason="scf_not_converged", message="SCF did not "
                                        "converge in 100 cycles.").model_dump())
        (bundle_dir / OUTPUT_DIR).mkdir()
        write_result(bundle_dir / OUTPUT_DIR / RESULT_FILE, Result.model_validate(data))
        return ExecutionState.COMPLETED


@pytest.fixture
def fake(monkeypatch, completed_result):
    executor = FakeExecutor(completed_result)
    monkeypatch.setattr(cli, "make_executor", lambda image: executor)
    return executor


def test_run_writes_one_bundle_per_molecule_and_exits_0(tmp_path, fake):
    result = runner.invoke(cli.app, ["run", str(EXAMPLE), "--out", str(tmp_path)])
    assert result.exit_code == 0, result.output
    [bundle] = fake.bundles
    assert bundle.molecule.name == "water" and bundle.route == "cli"
    assert "gas-phase" in result.output


def test_run_json_lists_each_job_with_status_energy_and_provisional_defaults(tmp_path, fake):
    result = runner.invoke(cli.app, ["run", str(EXAMPLE), "--out", str(tmp_path), "--json"])
    data = json.loads(result.stdout)
    assert data["schema"] == "qcw.run.v1"
    [job] = data["jobs"]
    assert job["molecule"] == "water" and job["status"] == "completed"
    assert job["energy_hartree"] == pytest.approx(-76.41888582246563)
    assert job["is_minimum"] is True and job["phase"] == "gas"
    assert "method" in job["provisional_defaults"]


def test_actor_label_is_recorded_in_the_bundle(tmp_path, fake):
    runner.invoke(cli.app, ["run", str(EXAMPLE), "--out", str(tmp_path), "--actor", "claude-code"])
    assert fake.bundles[0].actor == "claude-code"


def test_failed_calculation_exits_3_and_reports_the_reason(tmp_path, monkeypatch,
                                                           completed_result):
    monkeypatch.setattr(cli, "make_executor",
                        lambda image: FakeExecutor(completed_result, fail_names={"water"}))
    result = runner.invoke(cli.app, ["run", str(EXAMPLE), "--out", str(tmp_path), "--json"])
    assert result.exit_code == 3
    assert json.loads(result.stdout)["jobs"][0]["failure"]["reason"] == "scf_not_converged"


def test_missing_input_exits_2_with_a_json_error(tmp_path, fake):
    result = runner.invoke(cli.app, ["run", str(tmp_path / "nope.toml"), "--json"])
    assert result.exit_code == 2
    error = json.loads(result.stdout)
    assert error["schema"] == "qcw.error.v1" and "not found" in error["error"]


def test_engine_unavailable_exits_4(tmp_path, monkeypatch):
    class NoEngine:
        def image_reference(self):
            raise EngineUnavailable("The engine image x was not found. Build it with: qcw engine build")

    monkeypatch.setattr(cli, "make_executor", lambda image: NoEngine())
    result = runner.invoke(cli.app, ["run", str(EXAMPLE), "--out", str(tmp_path)])
    assert result.exit_code == 4 and "qcw engine build" in result.output


def test_methods_json_lists_every_method_with_its_source():
    data = json.loads(runner.invoke(cli.app, ["methods", "--json"]).stdout)
    assert data["schema"] == "qcw.methods.v1"
    names = {m["name"] for m in data["methods"]}
    assert names == {"r2scan-3c", "wb97x-3c", "wb97x-v", "b3lyp-d3bj", "pbe0-d3bj", "hf"}
    assert all(m["source"] and m["notes"] for m in data["methods"])
    assert data["defaults"]["method"]["value"] == "r2scan-3c"
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest tests/unit/test_cli.py -v`
Expected: collection error `No module named 'qchem_workbench.cli.main'`.

- [ ] **Step 3: Write `src/qchem_workbench/cli/main.py`**

```python
import json
import re
import subprocess
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer

from .. import __version__
from ..chem.materialise import build_molecules
from ..core.bundle import OUTPUT_DIR, RESULT_FILE, JobBundle
from ..core.calculation import resolve
from ..core.defaults import DEFAULTS
from ..core.errors import InputError, SettingError
from ..core.ids import new_id
from ..core.inputfile import load_job_input
from ..core.methods import METHODS
from ..core.methods_text import methods_paragraph
from ..core.result import read_result
from ..executors.base import EngineUnavailable, ExecutionState
from ..executors.local import LocalDockerExecutor

app = typer.Typer(no_args_is_help=True, add_completion=False,
                  help="qchem-workbench: run quantum-chemistry jobs (working name).")
engine_app = typer.Typer(no_args_is_help=True, help="Build and inspect the engine image.")
app.add_typer(engine_app, name="engine")

DEFAULT_IMAGE = f"qcw-engine:{__version__}"
EXIT_OK, EXIT_INPUT, EXIT_FAILED, EXIT_ENGINE = 0, 2, 3, 4
REPO_ROOT = Path(__file__).resolve().parents[3]


def make_executor(image: str):
    return LocalDockerExecutor(image)


def _fail(message: str, code: int, as_json: bool) -> None:
    if as_json:
        typer.echo(json.dumps({"schema": "qcw.error.v1", "error": message, "code": code}))
    else:
        typer.echo(f"error: {message}", err=True)
    raise typer.Exit(code)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "molecule"


@app.command()
def run(
    input_file: Annotated[Path, typer.Argument(help="TOML job input, for example "
                                               "examples/water-opt-freq.toml")],
    out: Annotated[Path, typer.Option(help="Folder for job folders and results")] = Path("results"),
    device: Annotated[str | None, typer.Option(help="auto, cpu or gpu")] = None,
    image: Annotated[str, typer.Option(help="Engine image tag")] = DEFAULT_IMAGE,
    actor: Annotated[str | None, typer.Option(help="Label for who submitted the job, "
                                              "for example an agent's name")] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON (schema qcw.run.v1)")] = False,
) -> None:
    """Run every molecule in INPUT_FILE and write one job folder per molecule.

    Example: qcw run examples/water-opt-freq.toml --out results --json
    """
    try:
        job = load_job_input(input_file)
        request = job.calculation
        if device is not None:
            request = request.model_copy(update={"device": device})
        calc = resolve(request)
        molecules = build_molecules(job)
    except (InputError, SettingError) as exc:
        _fail(str(exc), EXIT_INPUT, as_json)
    executor = make_executor(image)
    try:
        image_ref = executor.image_reference()
    except EngineUnavailable as exc:
        _fail(str(exc), EXIT_ENGINE, as_json)

    jobs, any_failed = [], False
    for molecule in molecules:
        bundle = JobBundle(job_id=new_id(), created_at=datetime.now(UTC), molecule=molecule,
                           calculation=calc, image=image_ref, route="cli", actor=actor)
        directory = out / f"{_slug(molecule.name or 'molecule')}-{bundle.job_id[:8]}"
        bundle.write(directory)
        if not as_json:
            typer.echo(f"running {molecule.name} ({calc.task}) in {directory}")
        state = executor.run_to_completion(directory)
        result_path = directory / OUTPUT_DIR / RESULT_FILE
        entry = {"job_id": bundle.job_id, "molecule": molecule.name,
                 "directory": str(directory), "phase": "gas",
                 "provisional_defaults": calc.provisional_defaults()}
        if state == ExecutionState.COMPLETED and result_path.is_file():
            result = read_result(result_path)
            entry.update(
                status=result.status, energy_hartree=result.energy_hartree,
                is_minimum=result.vibrations.is_minimum if result.vibrations else None,
                failure=result.failure.model_dump() if result.failure else None,
                methods_paragraph=methods_paragraph(result.provenance)
                if result.status == "completed" else None,
            )
        else:
            entry.update(status="failed", energy_hartree=None, is_minimum=None,
                         methods_paragraph=None,
                         failure={"reason": "engine_crashed",
                                  "message": "The engine stopped without writing a result; "
                                  f"see {directory / OUTPUT_DIR / 'container.log'}",
                                  "suggestions": [], "last_energy_hartree": None})
        any_failed |= entry["status"] != "completed"
        jobs.append(entry)
        if not as_json:
            _print_job(entry)

    if as_json:
        typer.echo(json.dumps({"schema": "qcw.run.v1", "jobs": jobs}, indent=2))
    else:
        typer.echo("All results are gas-phase values. Provisional defaults (pending expert "
                   f"review): {', '.join(calc.provisional_defaults())}.")
    raise typer.Exit(EXIT_FAILED if any_failed else EXIT_OK)


def _print_job(entry: dict) -> None:
    if entry["status"] == "completed":
        line = f"  completed: E = {entry['energy_hartree']:.10f} hartree"
        if entry["is_minimum"] is False:
            line += "  NOT A MINIMUM: imaginary frequencies present"
        typer.echo(line)
    else:
        failure = entry["failure"]
        typer.echo(f"  failed ({failure['reason']}): {failure['message']}")
        for suggestion in failure.get("suggestions", []):
            typer.echo(f"    - {suggestion}")


@app.command()
def methods(as_json: Annotated[bool, typer.Option("--json")] = False) -> None:
    """List the offered methods and the chemistry defaults with their sources."""
    data = {
        "schema": "qcw.methods.v1",
        "methods": [{"name": m.name, "display": m.display, "default_basis": m.default_basis,
                     "gpu_enabled": m.gpu_enabled, "cpu_gradients": m.cpu_gradients,
                     "notes": m.notes, "source": m.source}
                    for m in METHODS.values()],
        "defaults": {k: asdict(d) for k, d in DEFAULTS.items()},
    }
    if as_json:
        typer.echo(json.dumps(data, indent=2))
        return
    for m in data["methods"]:
        if not m["gpu_enabled"]:
            devices = "CPU only"
        elif not m["cpu_gradients"]:
            devices = "GPU (CPU single points only)"
        else:
            devices = "GPU and CPU"
        typer.echo(f"{m['name']:<12} {m['display']:<14} {devices}")
        typer.echo(f"    {m['notes']}")


@engine_app.command("build")
def engine_build(tag: Annotated[str, typer.Option()] = DEFAULT_IMAGE) -> None:
    """Build the engine image from this source checkout."""
    dockerfile = REPO_ROOT / "container" / "engine" / "Dockerfile"
    if not dockerfile.is_file():
        _fail("engine build needs a source checkout of qchem-workbench", EXIT_ENGINE, False)
    code = subprocess.call(["docker", "build", "-f", str(dockerfile), "--target", "engine",
                            "-t", tag, str(REPO_ROOT)])
    raise typer.Exit(EXIT_OK if code == 0 else EXIT_ENGINE)


@engine_app.command("info")
def engine_info(image: Annotated[str, typer.Option()] = DEFAULT_IMAGE,
                as_json: Annotated[bool, typer.Option("--json")] = False) -> None:
    """Show the engine image this version uses and whether it is built."""
    try:
        ref = make_executor(image).image_reference()
    except EngineUnavailable as exc:
        _fail(str(exc), EXIT_ENGINE, as_json)
    if as_json:
        typer.echo(json.dumps({"schema": "qcw.engine-info.v1", "image": ref.reference,
                               "digest": ref.digest}))
    else:
        typer.echo(f"{ref.reference} {ref.digest}")


if __name__ == "__main__":
    sys.exit(app())
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/unit tests/invariants -v`
Expected: all pass.

- [ ] **Step 5: Build the engine and run the example end to end**

Run: `uv run qcw engine build`, then `uv run qcw run examples/water-opt-freq.toml --out results`, then `QCW_DOCKER_TESTS=1 uv run pytest tests/docker -v`
Expected: the build succeeds and the run prints `completed: E = -76.4…` with no "NOT A MINIMUM" warning, followed by the gas-phase line. The run exits with code 0, and `results/water-*/output/result.json` exists, and running the same bundle folder again fails with `FileExistsError` rather than overwriting it. The Docker test reports `1 passed`.

- [ ] **Step 6: Commit (with the project lead's go-ahead)**

```bash
git add src/qchem_workbench/cli tests/unit/test_cli.py
git commit -m "Add qcw run, qcw methods and qcw engine commands"
```

---

### Task 15: Close-out: spec, README and evidence

**Files:**
- Modify: `README.md`, `docs/spec.md` (section 9), `docs/decisions.md`

- [ ] **Step 1: Run the full suite and record the evidence**

Run: `uv run pytest tests/unit tests/invariants -v`, then `bash scripts/engine-tests.sh -v`, then `QCW_DOCKER_TESTS=1 uv run pytest tests/docker -v`
Expected: all pass (GPU tests run on the RTX 3070). Copy the three pass/fail summaries, with the date and the image ID from `uv run qcw engine info`, into `docs/evidence/plan-1-test-run.md`.

- [ ] **Step 2: Update the spec's verified environment**

In `docs/spec.md` section 9, add a paragraph stating that the engine image is defined by `container/engine/Dockerfile` with `requirements.lock`, give the image ID from Step 1, and link `docs/evidence/plan-1-test-run.md`. State only what Step 1's runs showed.

- [ ] **Step 3: Update the README**

Add the verified commands from Step 1 to the "Development setup" section, one line each, and note that `qcw run --json` prints the `qcw.run.v1` schema.

- [ ] **Step 4: Commit (with the project lead's go-ahead)**

```bash
git add README.md docs
git commit -m "Record plan 1 test evidence and the verified engine image"
```

---

## Self-review notes

**Spec coverage for plan 1.** Plan 1 covers the following parts of the spec:

| Spec area | Tasks |
|---|---|
| Declarative input | 5 |
| Defaults resolver with sources | 3 |
| Data model (molecule, calculation, job bundle, result) | 2, 3, 4 |
| Provenance | 4, 11 |
| Methods paragraph and citations | 13 |
| Runner without network access | 11, 12 |
| GPU capability check and safe mode | 7 |
| Error handling: SCF and optimisation non-convergence | 8, 9 |
| Error handling: "not a minimum" | 10 |
| Error handling: GPU out of memory | 11 |
| Error handling: device unavailable | 7, 11 |
| Gas-phase labelling | 4, 14 |
| Job 4 (scripted batch runs) on the local machine | 14 |
| Engine-level tests | 6 to 11 |
| Invariants | 3, 4, 11, 12 |

The engine-level tests cover tier A0 on the CPU, plus the GPU-against-CPU check for B3LYP-D3(BJ).

The invariants covered are:
- results are immutable;
- provenance is complete;
- the same bundle gives the same energy;
- defaults have sources;
- non-minima are never presented as minima;
- the gas-phase label;
- no network for the runner.

**Deferred to later plans by the roadmap, not gaps:**
- project storage and the index (plan 2);
- the job state machine and scheduling (plan 2);
- the full command line with approvals and published schemas (plan 2);
- the remote executors (plan 3);
- the interface (plans 4 and 5);
- the validation tiers beyond engine tests (plan 6).
