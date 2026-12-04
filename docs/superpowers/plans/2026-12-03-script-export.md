# Save a Job as a PySCF Script Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** From any job with a result, a researcher saves one standalone Python script that repeats the job's calculation with PySCF (and GPU4PySCF where the job ran on the GPU), cites the source of every default, names the engine versions and image, lists what the workbench adds that the script leaves out, and compares its own results with the workbench's within stated, tested tolerances. It is offered in the interface, by `qcw jobs script`, by `GET /api/v1/jobs/{job_id}/script`, and in the download for a paper.

**Architecture:** A new package `src/qchem_workbench/core/script/` generates the script on the host from the result's provenance (the resolved settings the runner ran), the method tables and the engine's basis and ECP coverage file. The functions whose arithmetic the workbench wrote itself are copied verbatim from the runner's source files by `ast` (`portable.py`), and a host test keeps them free of workbench imports. A host test fails when the resolver produces a setting the generator neither writes nor lists as left out (`settings.py`). An engine test runs a matrix of jobs through the runner, saves each as a script, runs the script in the engine image and compares every value within the tolerances the script states (`agreement.py`).

**Tech Stack:** Python 3.12, pydantic, Typer, FastAPI, pytest; PySCF 2.15.1 and GPU4PySCF 1.9.2 in the engine image (engine tests only); React 19 and Vitest (interface).

## Requirements this plan follows

- Design: `docs/superpowers/specs/2026-12-03-script-export-design.md`. Its section "Decisions for the developer" has three recommendations (Apache-2.0 for saved scripts, numbers without the checks, scripts only for jobs with a result). This plan follows them. If the developer decides otherwise before Task 4, stop and adjust the affected tasks.
- `CLAUDE.md` (hard constraints and working agreements), `docs/spec.md`, `docs/decisions.md`, `docs/principles.md`, `RELEASING.md`.
- The UV-Vis plan is merged (`runner/excited.py`, `core/uvvis.py` exist on `main`). Check before Task 1: `test -f src/qchem_workbench/runner/excited.py && echo merged`.

## Global Constraints

- **No new dependencies.** The script needs only what the engine image has. A task that finds it needs a new Python or npm runtime dependency stops and asks the developer: "I'd like to add X because it gives us Y", and waits for a yes.
- **Single source.** The generator never restates a number or a rule the runner holds. It reads settings from `Provenance.settings` and `settings_uv_vis`, methods from `METHODS` and `UV_VIS_METHODS`, ECP needs from `core/basis_coverage.json`, `METHOD_ECP` and `TDA_THRESHOLD` from the runner's source by `ast`, and copies runner functions by name. The service never imports PySCF or the runner's PySCF code.
- **Engine versions:** PySCF 2.15.1, GPU4PySCF 1.9.2. No engine version changes.
- **Privacy:** a script never holds the job's target, its actor label, the job folder or any other path on the researcher's computer (CLAUDE.md, "No names in public content"; the invariant in Task 16).
- **Evidence:** the tolerances the script states are the ones the engine test checks (Tasks 10 and 11), and the script names the test. Claims about other versions or the other device are written as untested expectations.
- **Provisional defaults:** every default written into a script says whether it is provisional and gives its recorded source.
- **Engine tests run in the engine image on the local GPU** with `bash scripts/engine-tests.sh <paths> -v`, which takes the machine-wide GPU lock. Set `QCW_ENGINE_TEST_TAG=qcw-engine-test:script-export` so this worktree has its own image. Never on a rented GPU without the developer's approval for that run.
- **Voice rules** for every interface text, command-line message, script comment, doc and commit message: keep the true actor (the researcher, the workbench or the script); literal verbs for software ("is saved in", never "lives in"); no staged antitheses; complete sentences; no performative candor.
- **Tests** cover numbers, data handling, job state and security; the button's layout and wording are checked by eye. Each test is named for one behaviour and its outcome, with visible fixtures and literal expected values.
- **API changes:** regenerate `docs/api/openapi.json` (`python -m uv run --extra app python -m qchem_workbench.api.openapi docs/api/openapi.json`), run `npm run gen:api` in `web/app`, update `web/app/src/api/port.ts`, `http.ts` and `mock/mockApi.ts`, add the route to `ROUTES` in `tests/unit/test_api_contract.py`, regenerate `docs/schemas` (`python -m uv run --extra app qcw schemas --write docs/schemas`) and the command reference (`python -m uv run --extra app python scripts/cli_reference.py docs/cli-reference.json`).
- **Git:** main is protected. Work on the branch `script-export` (worktree `../quachem-workbench-wt-script`), commit after each task, and open a pull request after Tasks 11 and 17; merge each when CI is green. Commits use `git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit` with no co-author trailer and no "Generated with" footer. Stage files by name; never `git stash`.

## Commands used in every task

- Host tests: `python -m uv run --extra app pytest tests/unit tests/invariants -q` (one test: add the file path and `-k <name>`).
- Engine tests: `QCW_ENGINE_TEST_TAG=qcw-engine-test:script-export bash scripts/engine-tests.sh tests/engine/<file>.py -v`.
- Interface tests: `npm test` in `web/app` (one file: `npx vitest run src/path/file.test.tsx`); build and bundle check: `npm run build` in `web`.
- Lint: `python -m uv run --extra app ruff check src tests scripts` and `npm run typecheck` in `web/app`.

## File structure

| File | Responsibility |
|---|---|
| `src/qchem_workbench/core/script/__init__.py` (create) | Exports `ScriptJob`, `pyscf_script`, `script_file_name`. |
| `src/qchem_workbench/core/script/portable.py` (create) | The registry of copied functions, `function_source`, `module_constant`, `free_globals_in`. |
| `src/qchem_workbench/core/script/settings.py` (create) | Which resolved settings the script writes as constants or comments and which it leaves out, and `render_setting`. |
| `src/qchem_workbench/core/script/job.py` (create) | `ScriptJob`, the devices, the ECP elements, the engine spelling of a basis. |
| `src/qchem_workbench/core/script/agreement.py` (create) | `TOLERANCES`, `recorded_values`, `largest_difference`. |
| `src/qchem_workbench/core/script/notes.py` (create) | The sentences of "What the workbench adds" for one job. |
| `src/qchem_workbench/core/script/render.py` (create) | `pyscf_script`: header, imports, settings, molecule, helpers, steps, `main()`. |
| `src/qchem_workbench/core/basis.py` (modify) | `basis_ecp_elements`, `method_ecp_elements`. |
| `src/qchem_workbench/runner/frequencies.py` (modify) | `symmetry_number_correction`, used by `rrho_thermochemistry` and copied into scripts. |
| `src/qchem_workbench/api/results.py`, `api/downloads.py` (modify) | `GET /jobs/{job_id}/script`; `disposition` takes an extension. |
| `src/qchem_workbench/storage/paper.py` (modify) | `PaperEntry.molecule`, `<stem>-pyscf.py` in the ZIP and its README line. |
| `src/qchem_workbench/cli/job_cmds.py`, `cli/documents.py`, `cli/guide.md` (modify) | `qcw jobs script`, the `qcw.script.v1` document, the agent guide line. |
| `web/app/src/api/port.ts`, `http.ts`, `mock/mockApi.ts` (modify) | `jobScript`. |
| `web/app/src/results/ScriptDownload.tsx` (create), `ResultPanels.tsx` (modify) | The "Save as a PySCF script" button on the Export and Provenance tabs. |
| `tests/unit/test_script_*.py` (create) | Host tests per module. |
| `tests/engine/test_engine_script_export.py` (create) | The reproduction matrix. |
| `docs/evidence/2026-12-script-export/README.md` (create) | The measured differences of the matrix and the engine image ID. |

---

## Task 1: Copied functions and the check that keeps them self-contained

**Files:**
- Create: `src/qchem_workbench/core/script/__init__.py` (empty for now), `src/qchem_workbench/core/script/portable.py`
- Create: `src/qchem_workbench/core/script/agreement.py` (only `largest_difference` in this task)
- Modify: `src/qchem_workbench/runner/frequencies.py`
- Test: `tests/unit/test_script_portable.py`

**Interfaces:**
- Produces: `PORTABLE: dict[str, Portable]`, `function_source(name: str) -> str`, `free_globals_in(source: str) -> set[str]`, `module_constant(module: str, name: str) -> Any`, `SCRIPT_GLOBALS`; `largest_difference(a, b) -> float`; `symmetry_number_correction(pyscf_symmetry_number, symmetry_number, temperature_k) -> tuple[float, float]` in `runner/frequencies.py`.

- [ ] **Step 1: Write the failing tests**

```python
"""The functions a PySCF script copies from the workbench's source (core/script/portable.py)."""

from qchem_workbench.core.script.agreement import largest_difference
from qchem_workbench.core.script.portable import (
    PORTABLE,
    SCRIPT_GLOBALS,
    free_globals_in,
    function_source,
    module_constant,
)


def test_free_globals_reports_a_name_the_function_neither_defines_nor_imports():
    source = ("def f(x):\n    import numpy\n    y = numpy.zeros(3)\n"
              "    return [METHODS[x] + v for v in y]\n")
    assert free_globals_in(source) == {"METHODS"}


def test_every_copied_function_uses_only_numpy_scipy_constants_and_other_copied_functions():
    allowed = SCRIPT_GLOBALS | set(PORTABLE)
    extra = {name: free_globals_in(function_source(name)) - allowed for name in PORTABLE}
    assert {name: names for name, names in extra.items() if names} == {}


def test_a_copied_function_is_the_text_of_its_definition_in_the_workbench_source():
    assert function_source("to_numpy").splitlines()[:2] == [
        "def to_numpy(x) -> np.ndarray:",
        '    """Return a NumPy array for NumPy or CuPy input."""']


def test_module_constant_reads_a_literal_from_a_runner_file_without_importing_it():
    assert module_constant("runner/ecp", "METHOD_ECP") == {"r2scan-3c": "def2-tzvpp"}
    assert module_constant("runner/excited", "TDA_THRESHOLD") == 1e-3


def test_largest_difference_of_two_lists_is_the_largest_element_difference():
    assert largest_difference([1.0, 2.0, [3.0, 4.0]], [1.0, 2.5, [3.0, 3.9]]) == 0.5


def test_largest_difference_of_lists_of_different_lengths_is_infinite():
    assert largest_difference([1.0, 2.0], [1.0]) == float("inf")
```

- [ ] **Step 2: Run to verify they fail**

Run: `python -m uv run --extra app pytest tests/unit/test_script_portable.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.core.script'`.

- [ ] **Step 3: Add `symmetry_number_correction` to the runner and use it**

In `runner/frequencies.py`, add above `rrho_thermochemistry`:

```python
def symmetry_number_correction(pyscf_symmetry_number: float, symmetry_number: int,
                               temperature_k: float) -> tuple[float, float]:
    """The change to the Gibbs energy (hartree) and the entropy (hartree/K) when RRHO
    thermochemistry uses `symmetry_number` in place of the one PySCF's thermo found.

    The rotational partition function is proportional to 1/sigma for linear and nonlinear
    rotors, so the entropy gains R ln(sigma_pyscf / sigma) and the Gibbs energy loses T times
    that, exactly. The enthalpy does not depend on it."""
    from pyscf.data import nist

    r_hartree = nist.BOLTZMANN / nist.HARTREE2J  # the gas constant per molecule, as in thermo
    shift = r_hartree * (np.log(float(pyscf_symmetry_number)) - np.log(symmetry_number))
    return -temperature_k * shift, shift
```

and in `rrho_thermochemistry` replace the `r_hartree` and `shift` lines and the two corrected fields with:

```python
    d_gibbs, d_entropy = symmetry_number_correction(data["sym_number"][0],
                                                    symmetry.symmetry_number, t)
    return Thermochemistry(
        temperature_k=t, pressure_pa=p,
        zpe_hartree=float(data["ZPE"][0]), enthalpy_hartree=float(data["H_tot"][0]),
        gibbs_hartree=float(data["G_tot"][0]) + d_gibbs,
        entropy_hartree_per_k=float(data["S_tot"][0]) + d_entropy,
        point_group=symmetry.point_group, symmetry_number=symmetry.symmetry_number,
    )
```

Remove the now unused `from pyscf.data import nist` in `rrho_thermochemistry`.

- [ ] **Step 4: Write `portable.py`**

```python
"""The functions a PySCF script copies from the workbench's source, and the check that keeps them
self-contained (docs/superpowers/specs/2026-12-03-script-export-design.md, "One source of truth").

The service reads the source files from the installed package and parses them with ast; it never
imports the runner's PySCF code."""

import ast
import builtins
from dataclasses import dataclass
from functools import cache
from importlib import resources
from typing import Any

_PROPERTIES = ("Ported there from pyscf-properties infrared/rhf.py at commit 4eee5a43 "
               "(Apache-2.0).")
_GPU4PYSCF = "Ported there from GPU4PySCF gpu4pyscf/properties/ir.py at v1.9.2 (Apache-2.0)."


@dataclass(frozen=True)
class Portable:
    module: str  # the file under src/qchem_workbench, without .py, for example "runner/ecp"
    name: str
    port: str = ""  # where the workbench's own copy came from, for a port

    @property
    def origin(self) -> str:
        text = f"Copied from Quachem Workbench, src/qchem_workbench/{self.module}.py (Apache-2.0)."
        return f"{text} {self.port}" if self.port else text


PORTABLE: dict[str, Portable] = {p.name: p for p in (
    Portable("runner/engine", "to_numpy"),
    Portable("runner/engine", "centre_of_mass_bohr"),
    Portable("runner/ecp", "pyscf_ecp"),
    Portable("runner/ecp", "ecp_value"),
    Portable("runner/ecp", "check_ecp_applied"),
    Portable("runner/ecp", "r2scan_3c_auxbasis"),
    Portable("runner/frequencies", "_ir_unit_km_mol", _PROPERTIES),
    Portable("runner/frequencies", "_intensities_from_dipole_derivatives"),
    Portable("runner/frequencies", "_hessian_and_orbital_response"),
    Portable("runner/frequencies", "_h2ao_dipderiv", _PROPERTIES),
    Portable("runner/frequencies", "_cpu_dipole_derivatives", _PROPERTIES),
    Portable("runner/frequencies", "_gpu_dipole_derivatives", _GPU4PYSCF),
    Portable("runner/frequencies", "symmetry_number_correction"),
    Portable("core/script/agreement", "largest_difference"),
)}

# Names a copied function may use besides builtins, its own names and imports, and the other
# copied functions: every script imports NumPy as np and SciPy's physical_constants, and
# defines CalculationFailed.
SCRIPT_GLOBALS = frozenset({"np", "physical_constants", "CalculationFailed"})


@cache
def _text(module: str) -> str:
    package, _, file = f"qchem_workbench/{module}".rpartition("/")
    return resources.files(package.replace("/", ".")).joinpath(f"{file}.py").read_text("utf-8")


def _top_level(module: str, name: str) -> ast.AST:
    for node in ast.parse(_text(module)).body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and t.id == name for t in targets):
                return node
    raise LookupError(f"src/qchem_workbench/{module}.py has no top-level {name}")


def function_source(name: str) -> str:
    """The text of the copied function `name` as its source file defines it."""
    p = PORTABLE[name]
    return ast.get_source_segment(_text(p.module), _top_level(p.module, name))


def module_constant(module: str, name: str) -> Any:
    """The literal value of a top-level constant in a workbench source file."""
    return ast.literal_eval(_top_level(module, name).value)


def free_globals_in(source: str) -> set[str]:
    """The names `source` reads that it neither defines, imports nor gets from builtins."""
    tree = ast.parse(source)
    bound: set[str] = set()
    loaded: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.arg):
            bound.add(node.arg)
        elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            bound.add(node.name)
        elif isinstance(node, ast.alias):
            bound.add((node.asname or node.name).split(".")[0])
        elif isinstance(node, ast.Name):
            (bound if isinstance(node.ctx, (ast.Store, ast.Del)) else loaded).add(node.id)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bound.add(node.name)
    return loaded - bound - set(dir(builtins))
```

- [ ] **Step 5: Write `largest_difference` in `agreement.py`**

```python
"""How close a rerun of a saved PySCF script should come to the job's result."""


def largest_difference(a, b) -> float:
    """The largest absolute difference between two numbers, or between two equally shaped
    (nested) lists of numbers; infinite when their shapes differ or only one is None."""
    if isinstance(a, (list, tuple)) or isinstance(b, (list, tuple)):
        if not (isinstance(a, (list, tuple)) and isinstance(b, (list, tuple))) or len(a) != len(b):
            return float("inf")
        return max((largest_difference(x, y) for x, y in zip(a, b, strict=True)), default=0.0)
    if a is None or b is None:
        return 0.0 if a is None and b is None else float("inf")
    return abs(float(a) - float(b))
```

- [ ] **Step 6: Run the host tests and the thermochemistry engine tests**

Run: `python -m uv run --extra app pytest tests/unit/test_script_portable.py -q`
Expected: PASS (6 tests).
Run: `QCW_ENGINE_TEST_TAG=qcw-engine-test:script-export bash scripts/engine-tests.sh tests/engine/test_engine_frequencies.py -v`
Expected: PASS, unchanged (the refactor keeps the arithmetic).

- [ ] **Step 7: Commit**

```bash
git add src/qchem_workbench/core/script/__init__.py src/qchem_workbench/core/script/portable.py src/qchem_workbench/core/script/agreement.py src/qchem_workbench/runner/frequencies.py tests/unit/test_script_portable.py
git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit -m "Read the runner functions a PySCF script copies from the package source, and check they need only NumPy, SciPy constants and each other"
```

---

## Task 2: Which settings the script writes, and how

**Files:**
- Create: `src/qchem_workbench/core/script/settings.py`
- Test: `tests/unit/test_script_settings.py`

**Interfaces:**
- Consumes: `ResolvedSetting`, `resolve`, `CalculationRequest`, `UvVisRequest`, `METHODS`, `Task`.
- Produces: `ScriptSetting(label, constant, tasks)`, `SCRIPT_SETTINGS`, `UV_SCRIPT_SETTINGS`, `LEFT_OUT`, `UV_LEFT_OUT`, `render_setting(label, setting, constant=None, value=SAME) -> str`, `literal(value) -> str`.

- [ ] **Step 1: Write the failing tests**

```python
"""The settings a PySCF script writes (core/script/settings.py)."""

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.methods import METHODS
from qchem_workbench.core.script.settings import (
    LEFT_OUT,
    SCRIPT_SETTINGS,
    UV_LEFT_OUT,
    UV_SCRIPT_SETTINGS,
    literal,
    render_setting,
)
from qchem_workbench.core.setting import ResolvedSetting
from qchem_workbench.core.uvvis import UvVisRequest

UV_REQUESTS = (UvVisRequest(), UvVisRequest(solvent="ethanol"),
               UvVisRequest(method="b3lyp-d3bj"), UvVisRequest(method="wb97x-3c"))


def _resolved_keys() -> tuple[set[str], set[str]]:
    ground: set[str] = set()
    for method in METHODS:
        for task in Task:
            ground |= set(resolve(CalculationRequest(task=task, method=method)).settings)
    step: set[str] = set()
    for request in UV_REQUESTS:
        calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="b3lyp-d3bj",
                                          uv_vis=request))
        step |= set(calc.uv_vis)
    return ground, step


def test_every_resolved_setting_is_written_into_the_script_or_left_out_with_a_reason():
    ground, step = _resolved_keys()
    assert ground - set(SCRIPT_SETTINGS) - set(LEFT_OUT) == set()
    assert step - set(UV_SCRIPT_SETTINGS) - set(UV_LEFT_OUT) == set()
    assert all(LEFT_OUT.values()) and all(UV_LEFT_OUT.values())


def test_no_setting_is_both_written_and_left_out():
    assert set(SCRIPT_SETTINGS) & set(LEFT_OUT) == set()
    assert set(UV_SCRIPT_SETTINGS) & set(UV_LEFT_OUT) == set()


def test_a_provisional_default_is_written_with_its_label_origin_source_and_value():
    setting = ResolvedSetting(value=100, origin="default", provisional=True,
                              source="PySCF 2.15.1 allows 50 cycles; the workbench allows 100")
    assert render_setting("Most SCF iterations", setting, "SCF_MAX_CYCLE") == (
        "# Most SCF iterations. Workbench default, provisional until a chemist reviews it.\n"
        "# Source: PySCF 2.15.1 allows 50 cycles; the workbench allows 100\n"
        "SCF_MAX_CYCLE = 100")


def test_a_setting_from_the_job_input_is_written_without_a_source_line():
    setting = ResolvedSetting(value="def2-svp", origin="user", source="Set in the job input",
                              provisional=False)
    assert render_setting("Basis set", setting, "BASIS", "def2-SVP") == (
        '# Basis set. Set in the job input.\nBASIS = "def2-SVP"')


def test_a_setting_without_a_constant_is_written_as_a_comment_only():
    setting = ResolvedSetting(value=True, origin="method", provisional=False,
                              source="r2SCAN-3c is defined with RI-J density fitting")
    assert render_setting("Density fitting", setting) == (
        "# Density fitting. Set by the method.\n"
        "# Source: r2SCAN-3c is defined with RI-J density fitting")


def test_literal_writes_strings_with_double_quotes_and_tuples_with_a_trailing_comma():
    assert literal(("singlet",)) == '("singlet",)'
    assert literal({"convergence_energy": 1e-06, "convergence_grms": 0.0003}) == (
        '{"convergence_energy": 1e-06, "convergence_grms": 0.0003}')
```

- [ ] **Step 2: Run to verify they fail**

Run: `python -m uv run --extra app pytest tests/unit/test_script_settings.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.core.script.settings'`.

- [ ] **Step 3: Write `settings.py`**

```python
"""Which resolved settings a PySCF script writes, and how.

Every key the resolver produces is either here (as a constant the script's code uses, or as a
comment when the script's code states the setting itself) or in LEFT_OUT with the reason. The
test test_every_resolved_setting_is_written_into_the_script_or_left_out_with_a_reason fails for
a new key, so a plan that adds a setting also extends the script."""

import json
import textwrap
from dataclasses import dataclass
from typing import Any

from ..calculation import Task
from ..setting import ResolvedSetting

_OPT = (Task.OPT, Task.OPT_FREQ)
_THERMO = (Task.FREQ, Task.OPT_FREQ)


@dataclass(frozen=True)
class ScriptSetting:
    label: str
    constant: str | None  # None: a comment only, because the script's code states the setting
    tasks: tuple[Task, ...] = tuple(Task)


SCRIPT_SETTINGS: dict[str, ScriptSetting] = {
    "method": ScriptSetting("Method, as PySCF's xc name", "XC"),
    "basis": ScriptSetting("Basis set, in basis-set-exchange's spelling", "BASIS"),
    "ecp": ScriptSetting("Elements with an effective core potential", "ECP_ELEMENTS"),
    "density_fitting": ScriptSetting("Density fitting", None),
    "device": ScriptSetting("Device", None),
    "scf_conv_tol": ScriptSetting("SCF convergence threshold, in hartree", "SCF_CONV_TOL"),
    "scf_max_cycle": ScriptSetting("Most SCF iterations", "SCF_MAX_CYCLE"),
    "grid_level": ScriptSetting("Integration grid level", "GRID_LEVEL"),
    "optimizer": ScriptSetting("Optimiser", None, _OPT),
    "opt_max_steps": ScriptSetting("Most optimisation steps", "OPT_MAX_STEPS", _OPT),
    "opt_convergence": ScriptSetting(
        "Optimisation thresholds for geomeTRIC: energy in hartree, gradients in hartree/bohr, "
        "displacements in ångström", "OPT_CONVERGENCE", _OPT),
    "temperature_k": ScriptSetting("Temperature, in kelvin", "TEMPERATURE_K", _THERMO),
    "pressure_pa": ScriptSetting("Pressure, in pascal", "PRESSURE_PA", _THERMO),
}
LEFT_OUT: dict[str, str] = {
    "symmetry_tolerance_bohr": "The script uses the symmetry number the workbench found at this "
                               "tolerance (SYMMETRY_NUMBER) and does not search for symmetry.",
}

UV_SCRIPT_SETTINGS: dict[str, ScriptSetting] = {
    "method": ScriptSetting("UV-Vis method, as PySCF's xc name", "UV_XC"),
    "method_resolution": ScriptSetting("UV-Vis method chosen for the job's method", None),
    "basis": ScriptSetting("UV-Vis basis set, in basis-set-exchange's spelling", "UV_BASIS"),
    "ecp": ScriptSetting("UV-Vis elements with an effective core potential", "UV_ECP_ELEMENTS"),
    "density_fitting": ScriptSetting("UV-Vis density fitting", None),
    "approximation": ScriptSetting("Excited-state approximation", None),
    "states": ScriptSetting("States reported per spin", "UV_REPORTED"),
    "extra_states": ScriptSetting("States computed per spin, including the extra states the "
                                  "workbench computes and does not report", "UV_NSTATES"),
    "spin": ScriptSetting("Spins", "UV_SPINS"),
    "conv_tol": ScriptSetting("Excited-state convergence threshold (residual norm)",
                              "UV_CONV_TOL"),
    "max_cycle": ScriptSetting("Most excited-state iterations", "UV_MAX_CYCLE"),
    "grid_level": ScriptSetting("UV-Vis integration grid level", "UV_GRID_LEVEL"),
    "scf_conv_tol": ScriptSetting("UV-Vis SCF convergence threshold, in hartree",
                                  "UV_SCF_CONV_TOL"),
    "scf_max_cycle": ScriptSetting("Most UV-Vis SCF iterations", "UV_SCF_MAX_CYCLE"),
    "solvent": ScriptSetting("Solvent", "SOLVENT"),
    "solvent_model": ScriptSetting("Solvent model", "PCM_METHOD"),
    "solvation": ScriptSetting("Solvation of the excitations; the engines' TDDFT() and TDA() on "
                               "a PCM object use it by default", None),
    "pcm_radii": ScriptSetting("PCM cavity radii, the engines' default", None),
    "pcm_lebedev_order": ScriptSetting("PCM Lebedev order, the engines' default", None),
    "pcm_discretisation": ScriptSetting("PCM surface discretisation, the engines' default", None),
    "epsilon": ScriptSetting("Static dielectric constant, from the engines' solvent table",
                             None),
    "epsilon_optical": ScriptSetting("Optical dielectric constant n², from the engines' solvent "
                                     "table", None),
}
UV_LEFT_OUT: dict[str, str] = {
    "min_wavelength_nm": "The workbench raises the number of states until the last reported "
                         "state reaches this wavelength; the script computes the number the "
                         "job reached (UV_NSTATES).",
    "max_states": "The limit for raising the number of states; the script computes the number "
                  "the job reached (UV_NSTATES).",
}

SAME = object()  # render_setting writes the setting's own value


def literal(value: Any) -> str:
    """Python source for a setting's value, with strings in double quotes."""
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, tuple):
        items = ", ".join(literal(v) for v in value)
        return f"({items},)" if len(value) == 1 else f"({items})"
    if isinstance(value, list):
        return "[" + ", ".join(literal(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{literal(k)}: {literal(v)}" for k, v in value.items()) + "}"
    return repr(value)


def comment(text: str) -> list[str]:
    return textwrap.wrap(text, width=88, initial_indent="# ", subsequent_indent="# ",
                         break_long_words=False, break_on_hyphens=False)


def _origin(setting: ResolvedSetting) -> str:
    if setting.origin == "user":
        return "Set in the job input."
    who = "Workbench default" if setting.origin == "default" else "Set by the method"
    return f"{who}, provisional until a chemist reviews it." if setting.provisional \
        else f"{who}."


def render_setting(label: str, setting: ResolvedSetting, constant: str | None = None,
                   value: Any = SAME) -> str:
    lines = comment(f"{label}. {_origin(setting)}")
    if setting.origin != "user":
        lines += comment(f"Source: {setting.source}")
    if constant is not None:
        lines.append(f"{constant} = {literal(setting.value if value is SAME else value)}")
    return "\n".join(lines)
```

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_script_settings.py -q`
Expected: PASS (6 tests). If the coverage test names a key, add it to the right table with a label or a reason.

- [ ] **Step 5: Commit**

```bash
git add src/qchem_workbench/core/script/settings.py tests/unit/test_script_settings.py
git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit -m "List how a PySCF script writes each resolved setting, with a test that fails for a setting it does not cover"
```

---

## Task 3: The job, its devices and its ECP elements

**Files:**
- Create: `src/qchem_workbench/core/script/job.py`
- Modify: `src/qchem_workbench/core/basis.py`
- Test: `tests/unit/test_script_job.py`

**Interfaces:**
- Consumes: `Result`, `Molecule`, `StartingFactor`, `UvVisDisplay`, `cpu_cannot_run` (`runner/device.py`, which imports no PySCF), `module_constant`.
- Produces: `ScriptJob`, `ground_device(job) -> str`, `step_device(job) -> str | None`, `basis_ecp_elements(name, elements, coverage=None) -> tuple[str, ...]`, `method_ecp_elements(method, elements, coverage=None) -> tuple[str, ...]`, `ScriptError`.

- [ ] **Step 1: Write the failing tests**

```python
"""The job a PySCF script is saved from (core/script/job.py)."""

import dataclasses
from datetime import UTC, datetime

import pytest

from qchem_workbench.core.basis import basis_ecp_elements, method_ecp_elements
from qchem_workbench.core.calculation import Task
from qchem_workbench.core.script.job import ScriptError, ScriptJob, ground_device, step_device

SAVED = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)


@pytest.fixture
def script_job(water, completed_result, make_prov):
    def make(task=Task.OPT_FREQ, device="cpu", **request) -> ScriptJob:
        prov = make_prov(water, task=task, device=device, **request)
        result = completed_result.model_copy(update={"provenance": prov})
        return ScriptJob(job_id="3f2a9c", name="water", molecule=water, result=result,
                         saved_at=SAVED, workbench_version="0.3.0")
    return make


def test_def2_svp_gives_iodine_an_ecp_and_leaves_carbon_all_electron():
    assert basis_ecp_elements("def2-svp", ["C", "H", "I"]) == ("I",)


def test_r2scan_3c_gives_iodine_the_def2_ecp_the_workbench_adds_after_dft3c():
    assert method_ecp_elements("r2scan-3c", ["C", "H", "I"]) == ("I",)


def test_wb97x_3c_gets_no_added_ecp_because_dft3c_assigns_its_own():
    assert method_ecp_elements("wb97x-3c", ["C", "H", "I"]) == ()


def test_the_script_uses_the_device_the_job_ran_on(script_job):
    assert ground_device(script_job(task=Task.FREQ, method="b3lyp-d3bj", device="gpu")) == "gpu"


def test_a_job_refused_before_any_device_ran_it_gets_the_cpu_when_the_cpu_can_run_it(
        script_job):
    assert ground_device(script_job(task=Task.FREQ, method="b3lyp-d3bj", device=None)) == "cpu"


def test_a_refused_wb97x_v_optimisation_gets_the_gpu_because_the_cpu_has_no_gradients(
        script_job):
    assert ground_device(script_job(task=Task.OPT, method="wb97x-v", device=None)) == "gpu"


def test_a_job_without_a_uv_vis_step_has_no_step_device(script_job):
    assert step_device(script_job()) is None


def test_an_ecp_the_provenance_records_differently_stops_the_script(script_job, water):
    job = script_job(task=Task.SINGLE_POINT, method="b3lyp-d3bj", basis="def2-svp")
    prov = job.result.provenance.model_copy(update={"ecp": {"O": "def2-svp"}})
    job = dataclasses.replace(job, result=job.result.model_copy(update={"provenance": prov}))
    with pytest.raises(ScriptError, match="the job ran with ECPs for O"):
        job.ecp_elements()
```

- [ ] **Step 2: Run to verify they fail**

Run: `python -m uv run --extra app pytest tests/unit/test_script_job.py -q`
Expected: FAIL with `ImportError: cannot import name 'basis_ecp_elements'`.

- [ ] **Step 3: Add the coverage lookups to `core/basis.py`**

```python
def basis_ecp_elements(name: str, elements: Iterable[str],
                       coverage: dict | None = None) -> tuple[str, ...]:
    """The elements among `elements` that the engine gives an effective core potential in basis
    `name` ("needed" in the coverage file, from PySCF's bse_predefined_ecp and its own files)."""
    data = coverage if coverage is not None else _shipped()
    entry = data.get("ecp", {}).get(pyscf_key(name))
    return () if entry is None else tuple(sorted(set(elements) & set(entry["needed"].split())))


def method_ecp_elements(method: str, elements: Iterable[str],
                        coverage: dict | None = None) -> tuple[str, ...]:
    """The elements among `elements` that get the ECP the workbench adds after a composite
    method's dft3c setup (runner/ecp.py, METHOD_ECP); () for a method without one."""
    from .script.portable import module_constant

    if method not in module_constant("runner/ecp", "METHOD_ECP"):
        return ()
    data = coverage if coverage is not None else _shipped()
    return tuple(sorted(set(elements) & set(data["methods"][method]["ecp"].split())))
```

- [ ] **Step 4: Write `job.py`**

```python
"""The job a PySCF script is saved from, and the choices the script makes from it."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from ..basis import basis_ecp_elements, method_ecp_elements
from ..calculation import ResolvedCalculation
from ..methods import METHODS, UV_VIS_METHODS
from ..molecule import Molecule
from ..result import Result, is_stub
from ..scale_factors import StartingFactor
from ..spectrum import UvVisDisplay

Device = Literal["cpu", "gpu"]


class ScriptError(ValueError):
    """The job cannot be written as a script that matches what ran."""


@dataclass(frozen=True)
class ScriptJob:
    job_id: str
    name: str
    molecule: Molecule  # the job's input structure; an optimisation starts from it
    result: Result  # completed or failed; its provenance says what ran
    saved_at: datetime
    workbench_version: str
    ir_factor: StartingFactor | None = None
    uv_vis_display: UvVisDisplay | None = None

    @property
    def calculation(self) -> ResolvedCalculation:
        p = self.result.provenance
        return ResolvedCalculation(task=p.task, settings=p.settings, uv_vis=p.settings_uv_vis)

    @property
    def stub(self) -> bool:
        return is_stub(self.result)

    def ecp_elements(self) -> tuple[str, ...]:
        """The elements that get the basis set's own ECP. Checked against the provenance, so a
        script never builds a molecule other than the one the engine built."""
        calc = self.calculation
        if METHODS[calc.value("method")].basis_fixed:
            return ()
        elements = basis_ecp_elements(calc.value("basis"), self.molecule.elements)
        ran = self.result.provenance.ecp
        if ran is not None and set(ran) != set(elements):
            raise ScriptError(f"the job ran with ECPs for {', '.join(sorted(ran)) or 'no element'}"
                              f", but the coverage file gives {', '.join(elements) or 'none'}")
        return elements

    def method_ecp_elements(self) -> tuple[str, ...]:
        return method_ecp_elements(self.calculation.value("method"), self.molecule.elements)

    def uv_ecp_elements(self) -> tuple[str, ...]:
        uv = self.calculation.uv_vis
        if uv is None or UV_VIS_METHODS[uv["method"].value].basis_fixed:
            return ()
        return basis_ecp_elements(uv["basis"].value, self.molecule.elements)


def ground_device(job: ScriptJob) -> Device:
    """The device of the ground-state task: the one it ran on, or for a job refused before any
    device ran it, the CPU when the CPU can run the task and the GPU otherwise."""
    from ...runner.device import cpu_cannot_run

    p = job.result.provenance
    if p.device is not None:
        return p.device
    return "gpu" if cpu_cannot_run(METHODS[p.settings["method"].value], p.task) else "cpu"


def step_device(job: ScriptJob) -> Device | None:
    """The device of the UV-Vis step: the one it ran on, else the ground-state device when the
    step's method (and PCM, with a solvent) is enabled on the GPU, else the CPU."""
    uv = job.calculation.uv_vis
    if uv is None:
        return None
    if job.result.excited_states is not None:
        return job.result.excited_states.device
    m = UV_VIS_METHODS[uv["method"].value]
    enabled = m.gpu_enabled and (uv["solvent"].value is None or m.pcm_gpu_enabled)
    return "gpu" if enabled and ground_device(job) == "gpu" else "cpu"
```

Check `runner/device.py` still imports no PySCF at module level (`grep -n "^import\|^from" src/qchem_workbench/runner/device.py`); if it does, move `cpu_cannot_run` to `core/gpu.py` and import it from there in both places.

- [ ] **Step 5: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_script_job.py -q`
Expected: PASS (8 tests). If `make_prov` does not accept `device=None`, pass it through `model_copy(update={"device": None})` in the fixture instead.

- [ ] **Step 6: Commit**

```bash
git add src/qchem_workbench/core/basis.py src/qchem_workbench/core/script/job.py tests/unit/test_script_job.py
git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit -m "Choose a PySCF script's devices and ECP elements from what the job ran, checked against its provenance"
```

---

## Task 4: The script for a single point

**Files:**
- Create: `src/qchem_workbench/core/script/render.py`
- Modify: `src/qchem_workbench/core/script/__init__.py`
- Test: `tests/unit/test_script_render.py`

**Interfaces:**
- Consumes: Tasks 1 to 3.
- Produces: `pyscf_script(job: ScriptJob) -> str`, `script_file_name(name: str) -> str` (`"<file stem>-pyscf.py"`), `Plan` (internal). Later tasks add steps to `render.py`.

The script of this task has: the licence comment, a short docstring (Task 9 completes it), imports, `CalculationFailed`, the settings block, the molecule, the copied helpers, `build_scf`, `single_point`, a `main()` that writes the results file, and the `if __name__ == "__main__":` line.

- [ ] **Step 1: Write the failing tests**

```python
"""The PySCF script of a job (core/script/render.py)."""

from datetime import UTC, datetime

import pytest

from qchem_workbench.core.calculation import Task
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.script import ScriptJob, pyscf_script, script_file_name

SAVED = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
IODOMETHANE = Molecule.from_xyz(
    "C 0 0 0\nI 0 0 2.14\nH 1.0274 0 -0.3633\nH -0.5137 0.8898 -0.3633\n"
    "H -0.5137 -0.8898 -0.3633", name="iodomethane")


@pytest.fixture
def script(water, completed_result, make_prov):
    def make(molecule=None, task=Task.SINGLE_POINT, device="cpu", gpu_mode=None,
             **request) -> str:
        molecule = molecule or water
        prov = make_prov(molecule, task=task, device=device, gpu_mode=gpu_mode, **request)
        result = completed_result.model_copy(update={"provenance": prov})
        text = pyscf_script(ScriptJob(job_id="3f2a9c", name="water", molecule=molecule,
                                      result=result, saved_at=SAVED,
                                      workbench_version="0.3.0"))
        compile(text, "water-pyscf.py", "exec")
        return text
    return make


def test_the_file_name_is_the_job_name_with_pyscf_and_the_python_extension():
    assert script_file_name("water dimer: try 2") == "water dimer_ try 2-pyscf.py"


def test_a_b3lyp_single_point_builds_a_cpu_rks_in_the_job_basis(script):
    text = script(method="b3lyp-d3bj", basis="def2-svp")
    assert 'XC = "b3lyp-d3bj"' in text and 'BASIS = "def2-SVP"' in text
    assert "    mf = dft.RKS(mol, xc=XC)\n" in text
    assert "density_fit" not in text and "gpu4pyscf" not in text


def test_a_hartree_fock_single_point_builds_rhf_and_sets_no_grid(script):
    text = script(method="hf", basis="def2-svp")
    assert "    mf = scf.RHF(mol)\n" in text and "grids.level" not in text


def test_r2scan_3c_uses_dft3c_with_density_fitting_and_its_fitting_basis(script):
    text = script()
    assert '    base = dft.RKS(mol).dft3c(XC)\n' in text
    assert "    mf = mf.density_fit()\n    auxbasis = r2scan_3c_auxbasis(mf.mol)\n" in text
    assert "def r2scan_3c_auxbasis(mol)" in text


def test_a_gpu_job_builds_the_gpu4pyscf_class(script):
    text = script(method="b3lyp-d3bj", basis="def2-svp", device="gpu", gpu_mode="normal")
    assert "from gpu4pyscf.dft import rks as gpu_rks" in text
    assert "    mf = gpu_rks.RKS(mol, xc=XC)\n" in text


def test_iodine_in_def2_svp_gets_its_ecp_through_the_copied_lookup(script):
    text = script(molecule=IODOMETHANE, method="pbe0-d3bj", basis="def2-svp")
    assert 'ECP_ELEMENTS = ("I",)' in text
    assert "ecp={symbol: ecp_value(BASIS, symbol, BASIS) for symbol in ECP_ELEMENTS}" in text
    assert "def ecp_value(basis: str, symbol: str, standard_name: str):" in text


def test_every_setting_the_single_point_uses_is_written_with_its_source(script):
    text = script(method="b3lyp-d3bj", basis="def2-svp")
    assert ("# SCF convergence threshold, in hartree. Workbench default, provisional until a "
            "chemist\n# reviews it.\n# Source: PySCF 2.15.1 default (scf.hf.SCF.conv_tol)\n"
            "SCF_CONV_TOL = 1e-09\n") in text
    assert "OPT_MAX_STEPS" not in text and "TEMPERATURE_K" not in text


def test_the_molecule_is_the_jobs_input_structure_in_angstrom(script):
    assert ('ATOMS = [\n    ("O", (0.0, 0.0, 0.1173)),\n    ("H", (0.0, 0.7572, -0.4692)),\n'
            '    ("H", (0.0, -0.7572, -0.4692)),\n]\nCHARGE = 0\nSPIN = 0') in script()


def test_the_script_writes_its_results_beside_itself(script):
    assert 'RESULTS_FILE = Path(__file__).with_name(Path(__file__).stem + "-results.json")' in \
        script()
```

- [ ] **Step 2: Run to verify they fail**

Run: `python -m uv run --extra app pytest tests/unit/test_script_render.py -q`
Expected: FAIL with `ImportError: cannot import name 'ScriptJob' from 'qchem_workbench.core.script'`.

- [ ] **Step 3: Write `render.py` with the single point**

```python
"""The PySCF script of a job (docs/superpowers/specs/2026-12-03-script-export-design.md)."""

import re
from dataclasses import dataclass

from ..basis import display_name
from ..calculation import Task
from ..methods import BASIS_DISPLAY, METHODS, UV_VIS_METHODS, MethodSpec
from .job import ScriptJob, ground_device, step_device
from .portable import PORTABLE, function_source
from .settings import SCRIPT_SETTINGS, comment, literal, render_setting

LICENCE = (
    "# Saved from Quachem Workbench (https://quachem.org) under the Apache License, Version 2.0\n"
    "# (https://www.apache.org/licenses/LICENSE-2.0). The functions marked \"Copied from\" keep\n"
    "# the notices given with them.")

CALCULATION_FAILED = '''class CalculationFailed(RuntimeError):
    """The error the copied workbench functions raise when a calculation cannot continue."""

    def __init__(self, reason, message, **details):
        super().__init__(f"{reason}: {message}")'''

_UNSAFE = re.compile(r'[\x00-\x1f\x7f<>:"/\\|?*]')


def script_file_name(name: str) -> str:
    """The script's file name: the job's name with characters Windows refuses replaced."""
    return f"{_UNSAFE.sub('_', name).strip() or 'job'}-pyscf.py"


@dataclass(frozen=True)
class Plan:
    job: ScriptJob
    method: MethodSpec
    device: str
    uv_device: str | None
    optimise: bool
    frequencies: bool

    @classmethod
    def of(cls, job: ScriptJob) -> "Plan":
        calc = job.calculation
        return cls(job=job, method=METHODS[calc.value("method")], device=ground_device(job),
                   uv_device=step_device(job), optimise=calc.task in (Task.OPT, Task.OPT_FREQ),
                   frequencies=calc.task in (Task.FREQ, Task.OPT_FREQ))

    @property
    def uv(self) -> bool:
        return self.uv_device is not None

    @property
    def devices(self) -> set[str]:
        return {self.device} | ({self.uv_device} if self.uv_device else set())

    def kinds(self, device: str) -> set[str]:
        """The method kinds the script builds on `device`."""
        kinds = {self.method.kind} if self.device == device else set()
        if self.uv_device == device:
            kinds.add(UV_VIS_METHODS[self.job.calculation.uv_vis["method"].value].kind)
        return kinds

    @property
    def helpers(self) -> list[str]:
        job = self.job
        names = ["to_numpy", "centre_of_mass_bohr"]
        if job.ecp_elements() or job.method_ecp_elements() or job.uv_ecp_elements():
            names += ["pyscf_ecp", "ecp_value", "check_ecp_applied"]
        if self.method.name == "r2scan-3c" and job.calculation.value("density_fitting"):
            names.append("r2scan_3c_auxbasis")
        names.append("largest_difference")
        return names


def _section(title: str) -> str:
    return f"# {'-' * 4} {title} {'-' * max(4, 90 - len(title))}"


def _imports(plan: Plan) -> str:
    standard = ["import json", "from pathlib import Path"]
    third = ["import numpy as np", "from pyscf import gto"]
    cpu, gpu = plan.kinds("cpu"), plan.kinds("gpu")
    if cpu & {"dft", "composite-3c"} or "composite-3c" in gpu:  # dft3c runs on the CPU objects
        third.append("from pyscf import dft")
    if "hf" in cpu:
        third.append("from pyscf import scf")
    if plan.frequencies:  # only the copied frequency functions use physical_constants
        third.append("from scipy.constants import physical_constants")
    if gpu & {"dft", "composite-3c"}:
        third.append("from gpu4pyscf.dft import rks as gpu_rks")
    if "hf" in gpu:
        third.append("from gpu4pyscf import scf as gpu_scf")
    return "\n".join(standard) + "\n\n" + "\n".join(third)


def _settings(plan: Plan) -> str:
    calc, job = plan.job.calculation, plan.job
    blocks = [_section("Settings")]
    for key, s in SCRIPT_SETTINGS.items():
        if calc.task not in s.tasks or key not in calc.settings:
            continue
        setting = calc.settings[key]
        if key == "method":
            if plan.method.pyscf_xc is None:
                blocks.append(render_setting(f"Method: {plan.method.display}", setting))
            else:
                blocks.append(render_setting(f"Method: {plan.method.display}, as PySCF's xc "
                                             "name", setting, "XC", plan.method.pyscf_xc))
        elif key == "basis":
            if plan.method.basis_fixed:
                blocks.append(render_setting(
                    f"Basis set: {BASIS_DISPLAY[plan.method.default_basis]}, which dft3c sets "
                    "for the method", setting))
            else:
                blocks.append(render_setting(s.label, setting, "BASIS",
                                             display_name(setting.value)))
        elif key == "ecp":
            if job.method_ecp_elements():
                blocks.append(render_setting(
                    "Elements that get the def2 ECP the workbench adds after dft3c", setting,
                    "METHOD_ECP_ELEMENTS", job.method_ecp_elements()))
            elif not plan.method.basis_fixed:
                blocks.append(render_setting(s.label, setting, "ECP_ELEMENTS",
                                             job.ecp_elements()))
        elif key == "device":
            ran = "the GPU" if plan.device == "gpu" else "the CPU"
            blocks.append(render_setting(f"Device: {ran}. The job input asked for "
                                         f"{setting.value}", setting))
        else:
            blocks.append(render_setting(s.label, setting, s.constant))
    return "\n\n".join(blocks)


def _molecule(job: ScriptJob) -> str:
    m = job.molecule
    rows = "\n".join(f"    ({literal(e)}, ({', '.join(repr(float(v)) for v in xyz)}))," for e, xyz
                     in zip(m.elements, m.coordinates_angstrom, strict=True))
    return (f"{_section('Molecule')}\n# The job's input structure, in ångström.\n"
            f"ATOMS = [\n{rows}\n]\nCHARGE = {m.charge}\n"
            f"SPIN = {m.multiplicity - 1}  # 2S: multiplicity {m.multiplicity}\n"
            'RESULTS_FILE = Path(__file__).with_name(Path(__file__).stem + "-results.json")')


def _helpers(plan: Plan) -> str:
    blocks = [_section("Functions copied from the workbench"), CALCULATION_FAILED]
    for name in plan.helpers:
        blocks.append("\n".join(comment(PORTABLE[name].origin)) + "\n" + function_source(name))
    return "\n\n\n".join(blocks)


def scf_function(fn: str, doc: str, *, kind: str, method: str, prefix: str, device: str,
                 ecp: bool, method_ecp: bool, density_fitting: bool, solvent: bool) -> str:
    """A function that builds the SCF object as the runner's build_scf (ground state) or
    build_uv_vis_scf (UV-Vis step, prefix "UV_") builds it."""
    p, gpu = prefix, device == "gpu"
    out = [f"def {fn}(atoms):", f'    """{doc}"""']
    if kind == "composite-3c":
        out += ['    mol = gto.M(atom=atoms, unit="Angstrom", charge=CHARGE, spin=SPIN, verbose=4)',
                f"    base = dft.RKS(mol).dft3c({p}XC)"]
        if method_ecp:
            out += ["    # dft3c leaves these elements without the ECP that their def2-mTZVPP basis "
                    "is built for.",
                    f'    base.mol.ecp = {{symbol: "def2-tzvpp" for symbol in '
                    f"{p}METHOD_ECP_ELEMENTS}}",
                    "    base.mol.build(False, False)",
                    f"    check_ecp_applied(base.mol, set({p}METHOD_ECP_ELEMENTS))"]
        out.append(f"    mf = gpu_rks.RKS(base.mol, xc={p}XC)" if gpu else "    mf = base")
    else:
        out.append(f'    mol = gto.M(atom=atoms, unit="Angstrom", charge=CHARGE, spin=SPIN, '
                   f"basis={p}BASIS,")
        if ecp:
            out.append(f"                ecp={{symbol: ecp_value({p}BASIS, symbol, {p}BASIS) "
                       f"for symbol in {p}ECP_ELEMENTS}},")
        out.append("                verbose=4)")
        if ecp:
            out.append(f"    check_ecp_applied(mol, set({p}ECP_ELEMENTS))")
        if kind == "hf":
            out.append("    mf = gpu_scf.RHF(mol)" if gpu else "    mf = scf.RHF(mol)")
        else:
            out.append(f"    mf = gpu_rks.RKS(mol, xc={p}XC)" if gpu
                       else f"    mf = dft.RKS(mol, xc={p}XC)")
    if density_fitting:
        out.append("    mf = mf.density_fit()")
        if method == "r2scan-3c":
            out += ["    auxbasis = r2scan_3c_auxbasis(mf.mol)", "    if auxbasis is not None:",
                    "        mf.with_df.auxbasis = auxbasis"]
    out += [f"    mf.conv_tol = {p}SCF_CONV_TOL", f"    mf.max_cycle = {p}SCF_MAX_CYCLE"]
    if kind != "hf":
        out.append(f"    mf.grids.level = {p}GRID_LEVEL")
    if solvent:
        out += ["    mf = mf.PCM()", "    mf.with_solvent.method = PCM_METHOD",
                "    mf.with_solvent.solvent = SOLVENT"]
    out.append("    return mf")
    return "\n".join(out)


SINGLE_POINT = '''def single_point(atoms):
    """The SCF at `atoms`, with the energy, the dipole moment about the centre of mass and the
    frontier orbital energies, as the workbench records them."""
    mf = build_scf(atoms)
    energy = float(mf.kernel())
    if not mf.converged:
        raise RuntimeError(f"The SCF did not converge in {SCF_MAX_CYCLE} cycles.")
    dipole = to_numpy(mf.dip_moment(unit="Debye", origin=centre_of_mass_bohr(mf.mol), verbose=0))
    energies, occupations = to_numpy(mf.mo_energy), to_numpy(mf.mo_occ)
    virtual = energies[occupations == 0]
    values = {
        "energy_hartree": energy,
        "dipole_debye": [float(v) for v in dipole],
        "homo_hartree": float(energies[occupations > 0].max()),
    }
    if virtual.size:
        values["lumo_hartree"] = float(virtual.min())
    return mf, values'''


def _steps(plan: Plan) -> str:
    calc = plan.job.calculation
    blocks = [_section("Steps"), scf_function(
        "build_scf", "The ground-state SCF object of the job's method at `atoms`.",
        kind=plan.method.kind, method=plan.method.name, prefix="", device=plan.device,
        ecp=bool(plan.job.ecp_elements()), method_ecp=bool(plan.job.method_ecp_elements()),
        density_fitting=bool(calc.value("density_fitting")), solvent=False), SINGLE_POINT]
    return "\n\n\n".join(blocks)


def _main(plan: Plan) -> str:
    body = ["def main():", "    results = {}", "    atoms = ATOMS",
            "    mf, values = single_point(atoms)", "    results.update(values)",
            '    RESULTS_FILE.write_text(json.dumps(results, indent=1), encoding="utf-8")',
            '    print(f"The results are saved in {RESULTS_FILE}.")']
    return "\n".join(body) + '\n\n\nif __name__ == "__main__":\n    main()'


def pyscf_script(job: ScriptJob) -> str:
    plan = Plan.of(job)
    doc = (f'"""Job "{job.name}" (ID {job.job_id}), saved as a PySCF script by Quachem '
           f'Workbench {job.workbench_version} on {job.saved_at:%Y-%m-%d}."""')
    parts = [LICENCE, doc, _imports(plan), _settings(plan), _molecule(job), _helpers(plan),
             _steps(plan), _main(plan)]
    return "\n\n\n".join(p.strip("\n") for p in parts) + "\n"
```

Task 9 adds `import os` and the launch-mode line for a job with a step on the GPU.

In `__init__.py`:

```python
from .job import ScriptError, ScriptJob
from .render import pyscf_script, script_file_name

__all__ = ["ScriptError", "ScriptJob", "pyscf_script", "script_file_name"]
```

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_script_render.py -q`
Expected: PASS (9 tests).

- [ ] **Step 5: Run a saved single point in the engine image by hand**

Write the B3LYP-D3(BJ)/def2-SVP water script to a scratch folder with a three-line Python call on the host, then run it in the engine-test image: `docker run --rm -v "<folder>:/work" -w /work --entrypoint python qcw-engine-test:script-export water-pyscf.py`. Expected: it prints the results line and writes `water-pyscf-results.json`. Task 10 turns this into the engine test.

- [ ] **Step 6: Commit**

```bash
git add src/qchem_workbench/core/script/__init__.py src/qchem_workbench/core/script/render.py tests/unit/test_script_render.py
git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit -m "Write a single-point job as a PySCF script: settings with sources, the input structure, copied helpers and the SCF of each method kind and device"
```

---

## Task 5: The optimisation step

**Files:**
- Modify: `src/qchem_workbench/core/script/render.py`
- Test: `tests/unit/test_script_render.py`

**Interfaces:**
- Produces: the script function `optimise(atoms) -> list[(symbol, (x, y, z))]`; `main()` records `final_coordinates_angstrom`.

- [ ] **Step 1: Write the failing tests**

```python
def test_an_optimisation_calls_geometric_with_the_jobs_steps_and_thresholds(script):
    text = script(task=Task.OPT, method="b3lyp-d3bj", basis="def2-svp")
    assert ("    converged, mol_eq = kernel(mf, assert_convergence=True, maxsteps=OPT_MAX_STEPS,\n"
            "                               **OPT_CONVERGENCE)\n") in text
    assert ('OPT_CONVERGENCE = {"convergence_energy": 1e-06, "convergence_grms": 0.0003, '
            '"convergence_gmax": 0.00045, "convergence_drms": 0.0012, "convergence_dmax": '
            '0.0018}') in text
    assert "    atoms = optimise(atoms)\n" in text


def test_a_single_point_has_no_optimisation_step(script):
    assert "def optimise(" not in script(method="b3lyp-d3bj", basis="def2-svp")
```

- [ ] **Step 2: Run to verify they fail**

Run: `python -m uv run --extra app pytest tests/unit/test_script_render.py -q -k optimis`
Expected: FAIL (`def optimise(` is missing).

- [ ] **Step 3: Add the step**

```python
OPTIMISE = '''def optimise(atoms):
    """Optimise the structure with geomeTRIC through PySCF, starting from `atoms`. Every SCF along
    the path must converge (assert_convergence=True), as in the job."""
    from pyscf.geomopt.geometric_solver import kernel

    mf = build_scf(atoms)
    converged, mol_eq = kernel(mf, assert_convergence=True, maxsteps=OPT_MAX_STEPS,
                               **OPT_CONVERGENCE)
    if not converged:
        raise RuntimeError(f"The geometry optimisation did not converge in {OPT_MAX_STEPS} steps.")
    coordinates = mol_eq.atom_coords(unit="Angstrom")
    return [(symbol, tuple(float(v) for v in xyz))
            for (symbol, _), xyz in zip(atoms, coordinates, strict=True)]'''
```

In `_steps`, append `OPTIMISE` when `plan.optimise`. In `_main`, when `plan.optimise`, insert before the single point:

```python
"    atoms = optimise(atoms)",
'    results["final_coordinates_angstrom"] = [list(xyz) for _, xyz in atoms]',
```

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_script_render.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/qchem_workbench/core/script/render.py tests/unit/test_script_render.py
git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit -m "Add the geomeTRIC optimisation to a saved PySCF script"
```

---

## Task 6: Frequencies, IR intensities and thermochemistry

**Files:**
- Modify: `src/qchem_workbench/core/script/render.py`
- Test: `tests/unit/test_script_render.py`

**Interfaces:**
- Consumes: `ScriptJob.ir_factor`, `Result.thermochemistry`, the copied frequency helpers.
- Produces: the script functions `frequencies(mf)` and `thermochemistry(mf, freq_au)`; the constants `SYMMETRY_NUMBER` (or none) and `SCALE_FACTOR` (or none).

- [ ] **Step 1: Write the failing tests**

```python
def test_a_cpu_frequency_job_copies_the_workbench_ir_intensity_functions(script):
    text = script(task=Task.FREQ, method="b3lyp-d3bj", basis="def2-svp")
    assert "def _hessian_and_orbital_response(hessian_obj):" in text
    assert "    dipole_derivatives = _cpu_dipole_derivatives(mf, mo1)\n" in text
    assert "_gpu_dipole_derivatives" not in text


def test_a_gpu_frequency_job_uses_the_gpu_dipole_derivatives(script):
    text = script(task=Task.FREQ, method="b3lyp-d3bj", basis="def2-svp", device="gpu",
                  gpu_mode="normal")
    assert "    dipole_derivatives = _gpu_dipole_derivatives(mf, mo1)\n" in text


def test_thermochemistry_uses_the_symmetry_number_the_workbench_found(script):
    text = script(task=Task.OPT_FREQ)
    assert ("# Symmetry number the workbench found (point group C2v, tolerance 0.01 bohr).\n"
            "SYMMETRY_NUMBER = 2\n") in text
    assert ("    d_gibbs, d_entropy = symmetry_number_correction(data[\"sym_number\"][0], "
            "SYMMETRY_NUMBER,\n") in text


def test_thermochemistry_reads_the_jobs_temperature_and_pressure(script):
    text = script(task=Task.FREQ, method="b3lyp-d3bj", basis="def2-svp", temperature_k=350.0)
    assert "# Temperature, in kelvin. Set in the job input.\nTEMPERATURE_K = 350.0\n" in text
    assert "    data = thermo.thermo(mf, freq_au, TEMPERATURE_K, PRESSURE_PA)\n" in text
```

Add one test for the scale factor: build the job with `ir_factor=StartingFactor(0.9688, "published", "Tikhonov et al. 2024, Table 1")` and assert that the text holds `"(published)"` and `"\nSCALE_FACTOR = 0.9688\n"`. Extend the `script` fixture with an `ir_factor=None` keyword for it.

- [ ] **Step 2: Run to verify they fail**

Run: `python -m uv run --extra app pytest tests/unit/test_script_render.py -q -k "frequency or thermochemistry or scale"`
Expected: FAIL.

- [ ] **Step 3: Add the steps**

Add the frequency helpers to `Plan.helpers` when `plan.frequencies`: `_ir_unit_km_mol`, `_intensities_from_dipole_derivatives`, `_hessian_and_orbital_response`, and either `_h2ao_dipderiv` and `_cpu_dipole_derivatives` (CPU) or `_gpu_dipole_derivatives` (GPU); add `symmetry_number_correction` when the result has thermochemistry.

```python
FREQUENCIES = '''def frequencies(mf):
    """Harmonic frequencies and IR intensities from the analytic Hessian of the converged SCF.
    The dipole derivatives reuse the Hessian's own orbital response, as in the workbench."""
    from pyscf.hessian import thermo

    hessian, mo1 = _hessian_and_orbital_response(mf.Hessian())
    dipole_derivatives = {derivatives}(mf, mo1)
    modes = thermo.harmonic_analysis(mf.mol, hessian, imaginary_freq=False)
    intensities = _intensities_from_dipole_derivatives(
        dipole_derivatives, np.asarray(modes["norm_mode"]), mf.mol.natm)
    values = {{
        "frequencies_cm1": [float(f) for f in modes["freq_wavenumber"]],
        "ir_intensities_km_mol": [float(i) for i in intensities],
    }}
    return values, modes["freq_au"]'''

THERMOCHEMISTRY = '''def thermochemistry(mf, freq_au):
    """Rigid-rotor harmonic-oscillator thermochemistry from PySCF's thermo{corrected}."""
    from pyscf.hessian import thermo

    data = thermo.thermo(mf, freq_au, TEMPERATURE_K, PRESSURE_PA)
    d_gibbs, d_entropy = {correction}
    return {{
        "zpe_hartree": float(data["ZPE"][0]),
        "enthalpy_hartree": float(data["H_tot"][0]),
        "gibbs_hartree": float(data["G_tot"][0]) + d_gibbs,
        "entropy_hartree_per_k": float(data["S_tot"][0]) + d_entropy,
    }}'''
```

Format `FREQUENCIES` with `derivatives="_cpu_dipole_derivatives"` or `"_gpu_dipole_derivatives"`. Format `THERMOCHEMISTRY` with `corrected=", with the symmetry number the workbench found"` and `correction='symmetry_number_correction(data["sym_number"][0], SYMMETRY_NUMBER,\n                                                    TEMPERATURE_K)'` when the result has thermochemistry, otherwise `corrected=""` and `correction="0.0, 0.0  # the workbench reported no thermochemistry for this job"`.

In `_settings`, after the pressure, write (only when `plan.frequencies`):

```python
thermo = job.result.thermochemistry
if thermo is not None:
    tol = calc.value("symmetry_tolerance_bohr")
    blocks.append("\n".join(comment(
        f"Symmetry number the workbench found (point group {thermo.point_group}, tolerance "
        f"{tol:g} bohr).")) + f"\nSYMMETRY_NUMBER = {thermo.symmetry_number}")
factor = job.ir_factor
if factor is not None and factor.kind != "unscaled":
    blocks.append("\n".join(comment(
        f"Frequency scale factor for the report only ({factor.kind}): {factor.source}.")) +
        f"\nSCALE_FACTOR = {factor.factor!r}")
```

In `_main`, after the single point, when `plan.frequencies`:

```python
"    values, freq_au = frequencies(mf)",
"    results.update(values)",
"    results.update(thermochemistry(mf, freq_au))",
```

and in the report (Task 8 writes the report function), print the scaled column when `SCALE_FACTOR` is defined.

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_script_render.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/qchem_workbench/core/script/render.py tests/unit/test_script_render.py
git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit -m "Add frequencies, IR intensities and thermochemistry with the workbench's symmetry number to a saved PySCF script"
```

---

## Task 7: The UV-Vis step

**Files:**
- Modify: `src/qchem_workbench/core/script/render.py`
- Test: `tests/unit/test_script_render.py`

**Interfaces:**
- Consumes: `UV_SCRIPT_SETTINGS`, `ExcitedStates.states_computed`, `ExcitedStates.states`, `scf_function`, `HARTREE_TO_EV` and `HC_EV_NM` from `core/units.py` and `core/spectrum.py`.
- Produces: the script functions `build_uv_vis_scf(atoms)` and `uv_vis(atoms)`; results keys `uv_vis_ground_state_energy_hartree`, `excitation_energies_ev`, `oscillator_strengths`, `excited_states`.

- [ ] **Step 1: Write the failing tests**

Extend the `script` fixture with `uv_vis=None` (a dict passed to the request) and with `excited_states=None` (a block set on the result). Then:

```python
def test_a_uv_vis_step_in_ethanol_builds_ief_pcm_and_full_tddft(script):
    text = script(method="b3lyp-d3bj", basis="def2-svp",
                  uv_vis={"method": "cam-b3lyp", "basis": "def2-svp", "solvent": "ethanol"})
    assert 'UV_XC = "camb3lyp"' in text and 'SOLVENT = "ethanol"' in text
    assert ("    mf = mf.PCM()\n    mf.with_solvent.method = PCM_METHOD\n"
            "    mf.with_solvent.solvent = SOLVENT\n") in text
    assert "        td = mf.TDDFT()\n" in text


def test_a_tda_step_keeps_every_root_as_the_workbench_does(script):
    text = script(method="b3lyp-d3bj", basis="def2-svp",
                  uv_vis={"method": "pbe0", "basis": "def2-svp", "approximation": "tda",
                          "spin": "both"})
    assert "        td = mf.TDA()\n" in text
    assert "        td.positive_eig_threshold = -np.inf\n" in text
    assert 'UV_SPINS = ("singlet", "triplet")' in text


def test_a_hartree_fock_tddft_step_uses_tdhf(script):
    text = script(method="hf", basis="def2-svp", uv_vis={"method": "hf", "basis": "def2-svp"})
    assert "        td = mf.TDHF()\n" in text


def test_the_step_computes_the_number_of_states_the_job_computed(script, excited_block):
    text = script(method="b3lyp-d3bj", basis="def2-svp", uv_vis={"states": 3},
                  excited_states=excited_block(states_computed=9, singlets=6))
    assert "UV_NSTATES = 9\n" in text and 'UV_REPORTED = {"singlet": 6}\n' in text


def test_a_gas_phase_step_writes_no_pcm_lines(script):
    text = script(method="b3lyp-d3bj", basis="def2-svp", uv_vis={})
    assert "PCM" not in text.split("# ---- Steps")[1]
```

`UV_XC` takes `UV_VIS_METHODS[name].pyscf_xc`; read the table for CAM-B3LYP's xc name (`grep -n '"cam-b3lyp"' -A3 src/qchem_workbench/core/methods.py`) and put that literal in the first test. Write the `excited_block` fixture in `tests/unit/test_script_render.py` from the `ExcitedStates` fields in `core/result.py`, with `states_computed`, a number of singlet `ExcitedState`s with literal energies, and `device="cpu"`.

- [ ] **Step 2: Run to verify they fail**

Run: `python -m uv run --extra app pytest tests/unit/test_script_render.py -q -k "uv_vis or tda or tdhf or states or gas"`
Expected: FAIL.

- [ ] **Step 3: Add the step**

Settings: when `calc.uv_vis` is set, write a `_section("UV-Vis step settings")` with each key of `UV_SCRIPT_SETTINGS` present in `calc.uv_vis`, by the same rules as Task 4 (the xc name from `UV_VIS_METHODS`, `display_name` for the basis, `job.uv_ecp_elements()`), with these values:

- `states` → `UV_REPORTED`: `{spin: count}` of the reported states per spin from `finished_excited_states(result)` when it holds states, otherwise `{spin: setting value}` for each spin of the step.
- `extra_states` → `UV_NSTATES`: `result.excited_states.states_computed` when the result has a block, otherwise `states + extra_states`.
- `spin` → `UV_SPINS`: `("singlet",)`, `("triplet",)` or `("singlet", "triplet")`.
- In the gas phase (`solvent` is None) write one comment, "Solvent: none, so the step runs in the gas phase.", and skip the other PCM keys.
- Then the two unit constants with their source:

```python
"# Hartree to electronvolt and hc in eV nm, the workbench's values (core/units.py, "
"core/spectrum.py).",
f"HARTREE_TO_EV = {HARTREE_TO_EV!r}",
f"HC_EV_NM = {HC_EV_NM!r}",
```

Steps: append `scf_function("build_uv_vis_scf", "The UV-Vis step's own SCF object at `atoms`.", kind=<UV kind>, method=<UV name>, prefix="UV_", device=plan.uv_device, ecp=bool(job.uv_ecp_elements()), method_ecp=False, density_fitting=False, solvent=<solvent named>)` and:

```python
UV_VIS = '''def uv_vis(atoms):
    """The UV-Vis step at `atoms`: its own SCF, then the excited states of each spin, sorted by
    energy, with the first UV_REPORTED[spin] of them reported."""
    mf = build_uv_vis_scf(atoms)
    ground = float(mf.kernel())
    if not mf.converged:
        raise RuntimeError(f"The UV-Vis step's SCF did not converge in {{UV_SCF_MAX_CYCLE}} cycles.")
    states = []
    for spin in UV_SPINS:
        td = mf.{td}()
        td.singlet = spin == "singlet"
        td.nstates = UV_NSTATES
        td.conv_tol = UV_CONV_TOL
        td.max_cycle = UV_MAX_CYCLE{tda}
        td.kernel()
        energies = to_numpy(td.e)
        order = np.argsort(energies, kind="stable")
        strengths = (to_numpy(td.oscillator_strength(gauge="length")) if spin == "singlet"
                     else np.zeros_like(energies))
        converged = np.atleast_1d(to_numpy(td.converged)).astype(bool)
        for k in order[:UV_REPORTED[spin]]:
            ev = float(energies[k]) * HARTREE_TO_EV
            states.append({{"spin": spin, "energy_ev": ev, "wavelength_nm": HC_EV_NM / ev,
                           "oscillator_strength": float(strengths[k]),
                           "converged": bool(converged[k])}})
    return {{
        "uv_vis_ground_state_energy_hartree": ground,
        "excitation_energies_ev": [s["energy_ev"] for s in states],
        "oscillator_strengths": [s["oscillator_strength"] for s in states],
        "excited_states": states,
    }}'''
```

with `td` = `"TDA"` for `approximation == "tda"`, `"TDHF"` for a Hartree-Fock step with `"tddft"`, else `"TDDFT"`; and `tda` = `TDA_LINES` for TDA and `""` for full response:

```python
TDA_LINES = ("\n        # Keep every root, as the workbench does (see the notes above)."
             "\n        td.positive_eig_threshold = -np.inf")
```

The TDA test then expects `"        td.positive_eig_threshold = -np.inf\n"`; correct its indentation to eight spaces. A solvated step gets a comment above `td = ...`: "On a PCM object, TDDFT() and TDA() use non-equilibrium solvation with the optical dielectric constant, as in the job."

In `_main`, when `plan.uv`: `"    results.update(uv_vis(atoms))"` after the ground-state steps (the step runs at the final structure).

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_script_render.py tests/unit/test_script_settings.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/qchem_workbench/core/script/render.py tests/unit/test_script_render.py
git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit -m "Add the UV-Vis step to a saved PySCF script: its own SCF with IEF-PCM when a solvent is named, then TDDFT, TDA or TDHF per spin"
```

---

## Task 8: The recorded values, the tolerances and the comparison

**Files:**
- Modify: `src/qchem_workbench/core/script/agreement.py`, `src/qchem_workbench/core/script/render.py`
- Test: `tests/unit/test_script_agreement.py`, `tests/unit/test_script_render.py`

**Interfaces:**
- Produces: `TOLERANCES: dict[str, float]`, `recorded_values(result: Result) -> dict[str, Any]`, `AGREEMENT_TEST` (the test's path, which the header names); the script's `WORKBENCH` and `TOLERANCES` constants and its `report(results)` and `compare(results)` functions.

- [ ] **Step 1: Write the failing tests**

```python
"""How close a rerun of a saved PySCF script should come (core/script/agreement.py)."""

from qchem_workbench.core.script.agreement import TOLERANCES, recorded_values


def test_the_recorded_values_of_a_completed_opt_freq_job(completed_result):
    values = recorded_values(completed_result)
    assert values["energy_hartree"] == -76.41888582246563
    assert values["frequencies_cm1"] == [1636.55, 3869.16, 3990.46]
    assert values["gibbs_hartree"] == -76.4148
    assert values["final_coordinates_angstrom"][1] == [0.0, 0.7572, -0.4692]


def test_every_recorded_value_has_a_tolerance(completed_result):
    assert set(recorded_values(completed_result)) <= set(TOLERANCES)


def test_a_failed_optimisation_records_no_final_coordinates(completed_result):
    failed = completed_result.model_copy(update={"optimisation_converged": False})
    assert "final_coordinates_angstrom" not in recorded_values(failed)
```

In `test_script_render.py`:

```python
def test_the_script_holds_the_workbench_values_it_compares_with(script):
    text = script(task=Task.OPT_FREQ)
    assert '    "energy_hartree": -76.41888582246563,\n' in text
    assert "def compare(results):" in text


def test_a_stub_result_gives_a_script_with_nothing_to_compare_with(script_from_result,
                                                                    stub_result):
    text = script_from_result(stub_result)
    assert "WORKBENCH = {}\n" in text
```

(`stub_result` as in `tests/unit/test_paper.py`; move that fixture to `tests/conftest.py` so both files use it. `script_from_result` is a fixture that wraps an existing result in a `ScriptJob`.)

- [ ] **Step 2: Run to verify they fail**

Run: `python -m uv run --extra app pytest tests/unit/test_script_agreement.py tests/unit/test_script_render.py -q`
Expected: FAIL with `ImportError: cannot import name 'TOLERANCES'`.

- [ ] **Step 3: Write the tolerances and the recorded values**

```python
from typing import Any

from ..methods_text import finished_excited_states
from ..result import Result

AGREEMENT_TEST = "tests/engine/test_engine_script_export.py"

# How close a rerun in the engine image the result came from, on the same device, comes to the
# workbench's values. The engine test AGREEMENT_TEST checks every value of its matrix against
# these; Task 10 confirms or replaces them with measured values (docs/evidence/). Provisional.
TOLERANCES: dict[str, float] = {
    "energy_hartree": 1e-8,
    "dipole_debye": 1e-5,
    "homo_hartree": 1e-7,
    "lumo_hartree": 1e-7,
    "final_coordinates_angstrom": 1e-5,
    "frequencies_cm1": 0.01,
    "ir_intensities_km_mol": 0.01,
    "zpe_hartree": 1e-8,
    "enthalpy_hartree": 1e-7,
    "gibbs_hartree": 1e-7,
    "entropy_hartree_per_k": 1e-10,
    "uv_vis_ground_state_energy_hartree": 1e-8,
    "excitation_energies_ev": 1e-5,
    "oscillator_strengths": 1e-5,
}


def recorded_values(result: Result) -> dict[str, Any]:
    """The values of `result` that a saved script computes too, under the script's keys."""
    v: dict[str, Any] = {}
    if result.energy_hartree is not None:
        v["energy_hartree"] = result.energy_hartree
    if result.dipole_debye is not None:
        v["dipole_debye"] = list(result.dipole_debye)
    if result.orbitals is not None:
        v["homo_hartree"] = result.orbitals.homo_hartree
        if result.orbitals.lumo_hartree is not None:
            v["lumo_hartree"] = result.orbitals.lumo_hartree
    if result.optimisation_converged and result.final_molecule is not None:
        v["final_coordinates_angstrom"] = [list(c) for c in
                                           result.final_molecule.coordinates_angstrom]
    if result.vibrations is not None:
        v["frequencies_cm1"] = list(result.vibrations.frequencies_cm1)
        v["ir_intensities_km_mol"] = list(result.vibrations.ir_intensities_km_mol)
    if (t := result.thermochemistry) is not None:
        v |= {"zpe_hartree": t.zpe_hartree, "enthalpy_hartree": t.enthalpy_hartree,
              "gibbs_hartree": t.gibbs_hartree, "entropy_hartree_per_k": t.entropy_hartree_per_k}
    if (es := finished_excited_states(result)) is not None:
        v["uv_vis_ground_state_energy_hartree"] = es.ground_state_energy_hartree
        v["excitation_energies_ev"] = [s.energy_ev for s in es.states]
        v["oscillator_strengths"] = [s.oscillator_strength for s in es.states]
    return v
```

`final_coordinates_angstrom` is recorded only for a task that optimises; `recorded_values` cannot see the task, so the renderer filters `WORKBENCH` to the keys the script's steps produce (`energy_hartree`, `dipole_debye`, `homo_hartree`, `lumo_hartree` always; the coordinates when optimising; the frequency and thermochemistry keys with frequencies; the UV-Vis keys with the step).

- [ ] **Step 4: Write the comparison into the script**

In the settings part, after the molecule, write:

```python
f"{_section('What the workbench recorded')}\n"
"# The job's values, which compare() checks this script's results against. TOLERANCES holds\n"
f"# the agreement the workbench's engine test {AGREEMENT_TEST} checks in the engine\n"
"# image the job ran in, on the same device.\n"
f"WORKBENCH = {_block(values)}\nTOLERANCES = {_block(tolerances)}"
```

where `_block` writes a dict one key per line (`"{\n    \"energy_hartree\": -76.41888582246563,\n...}"`, lists on one line), `values` is `{}` for a stub result, and `tolerances` is `TOLERANCES` filtered to the keys the script produces. Then the two script functions:

```python
REPORT = '''def report(results):
    """Print the results."""
    for key, value in results.items():
        if key == "excited_states":
            for s in value:
                print(f"{s['spin']} {s['energy_ev']:.4f} eV {s['wavelength_nm']:.1f} nm "
                      f"f = {s['oscillator_strength']:.4f}"
                      + ("" if s["converged"] else " (not converged)"))
        elif key == "frequencies_cm1" and "SCALE_FACTOR" in globals():
            print(f"{key}: {value}")
            print(f"scaled by {SCALE_FACTOR}: {[round(f * SCALE_FACTOR, 1) for f in value]}")
        else:
            print(f"{key}: {value}")


def compare(results):
    """Print the largest difference of each value from the workbench's, with its tolerance."""
    for key, recorded in WORKBENCH.items():
        if key not in results:
            print(f"{key}: not computed by this script")
            continue
        difference = largest_difference(results[key], recorded)
        verdict = "within" if difference <= TOLERANCES[key] else "OUTSIDE"
        print(f"{key}: largest difference {difference:.3g}, {verdict} the tolerance "
              f"{TOLERANCES[key]:g}")'''
```

and end `main()` with `report(results)`, the results file, and `compare(results)` when `WORKBENCH` is not empty.

- [ ] **Step 5: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_script_agreement.py tests/unit/test_script_render.py tests/unit/test_paper.py -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/qchem_workbench/core/script/agreement.py src/qchem_workbench/core/script/render.py tests/unit/test_script_agreement.py tests/unit/test_script_render.py tests/unit/test_paper.py tests/conftest.py
git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit -m "Write the workbench's recorded values and the tested tolerances into a saved PySCF script, which compares its own results with them"
```

---

## Task 9: The header: versions, how to run, how close, and what the workbench adds

**Files:**
- Create: `src/qchem_workbench/core/script/notes.py`
- Modify: `src/qchem_workbench/core/script/render.py`
- Test: `tests/unit/test_script_notes.py`, `tests/unit/test_script_render.py`

**Interfaces:**
- Consumes: `Provenance.engine_versions`, `image`, `engine_patches`, `memory`, `gpu_mode`; `PYSCF_KRYLOV_PER_RHS_LINDEP` and `LIBXC_HOST_MEMORY` (`core/patches.py`); `module_constant("runner/excited", "TDA_THRESHOLD")`; `UvVisDisplay`.
- Produces: `workbench_notes(job: ScriptJob, plan) -> list[str]`; the full header docstring; the launch-mode line.

- [ ] **Step 1: Write the failing tests**

```python
"""The notes of a saved PySCF script on what the workbench adds (core/script/notes.py)."""

from qchem_workbench.core.calculation import Task
from qchem_workbench.core.patches import PYSCF_KRYLOV_PER_RHS_LINDEP
from qchem_workbench.core.result import EnginePatch
from qchem_workbench.core.script.notes import workbench_notes
from qchem_workbench.core.script.render import Plan

KRYLOV = EnginePatch(name=PYSCF_KRYLOV_PER_RHS_LINDEP, sha256="b" * 64,
                     source_commit="0123abc", libxc_commit=None)


def test_a_cpu_frequency_job_names_the_krylov_patch_and_what_stock_pyscf_does(script_job):
    job = script_job(task=Task.FREQ, method="b3lyp-d3bj", basis="def2-svp", patches=(KRYLOV,))
    notes = workbench_notes(job, Plan.of(job))
    assert any("LinAlgError: Singular matrix" in n for n in notes)


def test_a_single_point_does_not_name_the_krylov_patch(script_job):
    job = script_job(task=Task.SINGLE_POINT, method="b3lyp-d3bj", basis="def2-svp",
                     patches=(KRYLOV,))
    assert not any("Krylov" in n for n in workbench_notes(job, Plan.of(job)))


def test_a_tddft_step_says_the_script_does_not_check_ground_state_stability(script_job):
    job = script_job(task=Task.SINGLE_POINT, method="b3lyp-d3bj", basis="def2-svp", uv_vis={})
    assert any("checks the TDDFT ground state for instabilities" in n
               for n in workbench_notes(job, Plan.of(job)))


def test_a_thermochemistry_job_states_the_point_group_and_symmetry_number(script_job):
    job = script_job(task=Task.OPT_FREQ)
    assert any("point group C2v" in n and "symmetry number 2" in n
               for n in workbench_notes(job, Plan.of(job)))
```

Move the `script_job` fixture of Task 3 to `tests/unit/conftest.py` and give it `patches=()` and `uv_vis=None` keywords (it sets `engine_patches` on the provenance and passes `uv_vis` to the request).

In `test_script_render.py`:

```python
def test_the_header_pins_the_engine_versions_the_job_ran_with(script):
    text = script(method="b3lyp-d3bj", basis="def2-svp")
    assert "    pip install pyscf==2.15.1" in text


def test_a_synchronous_gpu_job_sets_cuda_launch_blocking_before_gpu4pyscf(script):
    text = script(method="b3lyp-d3bj", basis="def2-svp", device="gpu", gpu_mode="synchronous")
    assert text.index('os.environ["CUDA_LAUNCH_BLOCKING"] = "1"') < text.index("gpu4pyscf")


def test_a_normal_gpu_job_has_the_launch_line_commented_out(script):
    text = script(method="b3lyp-d3bj", basis="def2-svp", device="gpu", gpu_mode="normal")
    assert '# os.environ["CUDA_LAUNCH_BLOCKING"] = "1"' in text


def test_the_header_says_how_close_and_names_the_engine_test(script):
    assert "tests/engine/test_engine_script_export.py" in script().split('"""')[1]
```

Use `ENGINE_VERSIONS` from `tests/conftest.py` for the pip line's expected version; read it before writing the literal.

- [ ] **Step 2: Run to verify they fail**

Run: `python -m uv run --extra app pytest tests/unit/test_script_notes.py tests/unit/test_script_render.py -q`
Expected: FAIL.

- [ ] **Step 3: Write `notes.py`**

```python
"""What the workbench did for a job that its saved PySCF script does not do, as sentences."""

from ..patches import LIBXC_HOST_MEMORY, PYSCF_KRYLOV_PER_RHS_LINDEP
from ..units import HARTREE_TO_EV
from .job import ScriptJob
from .portable import module_constant


def workbench_notes(job: ScriptJob, plan) -> list[str]:
    result, calc = job.result, job.calculation
    p = result.provenance
    patches = {patch.name for patch in p.engine_patches}
    notes: list[str] = []
    if job.stub:
        notes.append("This job's result came from the workbench's stub engine, so no "
                     "calculation was run and the script has no values to compare with.")
    if PYSCF_KRYLOV_PER_RHS_LINDEP in patches and plan.frequencies and plan.device == "cpu":
        notes.append("The engine image patches PySCF's per-root Krylov fallback "
                     "(pyscf-krylov-per-rhs-lindep). With stock PySCF 2.15.1, a frequency "
                     "calculation on the CPU can fail in the coupled-perturbed solve with "
                     "\"LinAlgError: Singular matrix\"; in the engine image the script uses the "
                     "patched PySCF.")
    if LIBXC_HOST_MEMORY in patches and "gpu" in plan.devices:
        notes.append("The engine image builds Libxc with its functional data in host memory "
                     "(libxc-host-memory), so the job needed no synchronous kernel launches. "
                     "With the stock gpu4pyscf-libxc package on a GPU without concurrent managed "
                     "access, such as one under WSL2, uncomment the CUDA_LAUNCH_BLOCKING line "
                     "at the top of the script.")
    if p.memory is not None:
        notes.append(f"The workbench set PySCF's max_memory to {p.memory.max_memory_mb} MB from "
                     "the job's memory; the script leaves PySCF's default of 4000 MB.")
    notes.append("The workbench sets the number of threads from the job's processor "
                 "allocation; the script uses the number OMP_NUM_THREADS gives it.")
    if plan.frequencies and (vib := result.vibrations) is not None:
        found = ("a minimum" if vib.is_minimum else
                 f"not a minimum ({vib.imaginary_count} imaginary frequencies, or a residual "
                 "gradient above the optimiser's thresholds)")
        notes.append("The workbench checks whether the structure is a minimum from its "
                     "imaginary frequencies and its residual gradient, and reports "
                     f"thermochemistry only for a minimum; it found this structure {found}. The "
                     "script computes the thermochemistry in either case.")
        if (t := result.thermochemistry) is not None:
            notes.append(f"The workbench found the point group {t.point_group} at a tolerance of "
                         f"{calc.value('symmetry_tolerance_bohr'):g} bohr, with symmetry number "
                         f"{t.symmetry_number}; the script uses that number in place of the one "
                         "PySCF's thermo finds at 1e-5 bohr.")
        elif result.thermochemistry_warning is not None:
            notes.append(result.thermochemistry_warning)
        if job.ir_factor is not None and job.ir_factor.kind != "unscaled":
            notes.append(f"The report prints the frequencies also scaled by "
                         f"{job.ir_factor.factor:g} ({job.ir_factor.source}); the results file "
                         "holds the unscaled values.")
    if plan.uv:
        notes += _uv_notes(job)
    notes.append("The ground-state results are gas-phase values"
                 + ("; only the UV-Vis step uses the solvent model." if plan.uv and
                    calc.uv_vis["solvent"].value is not None else "."))
    return notes


def _uv_notes(job: ScriptJob) -> list[str]:
    uv = job.calculation.uv_vis
    notes = [f"The workbench computes {uv['extra_states'].value} more states per spin than it "
             "reports, because a Davidson solver can miss a weak root; UV_NSTATES includes "
             "them."]
    if uv["min_wavelength_nm"].value is not None:
        notes.append("The workbench raised the number of states until the last reported state "
                     f"reached {uv['min_wavelength_nm'].value:g} nm; the script computes the "
                     "number the job reached.")
    if uv["approximation"].value == "tda":
        threshold = module_constant("runner/excited", "TDA_THRESHOLD") * HARTREE_TO_EV
        notes.append("The workbench fails a Tamm-Dancoff step whose lowest root is below "
                     f"{threshold:.4f} eV; the script prints the roots as computed.")
    else:
        notes.append("The workbench checks the TDDFT ground state for instabilities while the "
                     "excited states are solved, and fails the step when it finds one; the "
                     "script does not, so check that every printed state converged and has a "
                     "positive energy.")
    notes.append("The workbench also lists the orbital pairs of each state and, for global "
                 "hybrids, the Λ diagnostic; the script leaves them out.")
    if job.uv_vis_display is not None:
        d = job.uv_vis_display
        shift = f" and shifts them by {d.shift_ev:g} eV" if d.shift_ev else ""
        notes.append(f"The workbench broadens the states into a spectrum with Gaussians of "
                     f"{d.fwhm_ev:g} eV full width at half maximum on the energy axis{shift}; "
                     "the script prints the states only.")
    return notes
```

Check the `UvVisDisplay` field names in `core/spectrum.py` (`fwhm_ev`, `shift_ev`) before running.

- [ ] **Step 4: Write the header**

Replace the one-line docstring of Task 4 with `_header(job, plan)`:

```python
TASK_TEXT = {Task.SINGLE_POINT: "single point", Task.OPT: "geometry optimisation",
             Task.FREQ: "frequencies", Task.OPT_FREQ: "geometry optimisation and frequencies"}
CPU_PACKAGES = ("pyscf", "pyscf-dispersion", "basis-set-exchange", "geometric", "numpy", "scipy")
GPU_PACKAGES = ("gpu4pyscf-cuda12x", "gpu4pyscf-libxc-cuda12x", "cupy-cuda12x", "cutensor-cu12")
DEVICE_TEXT = {"cpu": "the CPU", "gpu": "the GPU"}
SPIN_TEXT = {"singlet": "singlet", "triplet": "triplet", "both": "singlet and triplet"}


def _paragraph(text: str) -> list[str]:
    return textwrap.wrap(text, width=92, break_long_words=False, break_on_hyphens=False) + [""]


def _header(job: ScriptJob, plan: Plan) -> str:
    p, calc = job.result.provenance, job.calculation
    versions = p.engine_versions
    file = script_file_name(job.name)
    lines = _paragraph(
        f'Job "{job.name}" (ID {job.job_id}), saved as a PySCF script by Quachem Workbench '
        f"{job.workbench_version} on {job.saved_at:%Y-%m-%d}.")
    level = method_display(calc.value("method"), calc.value("basis"))
    lines += _paragraph(f"Task: {TASK_TEXT[calc.task]}. Method: {level}. The job ran on "
                        f"{DEVICE_TEXT[plan.device]}.")
    if plan.uv:
        uv = calc.uv_vis
        solvent = (f"in {uv['solvent'].value} (IEF-PCM)" if uv["solvent"].value
                   else "in the gas phase")
        lines += _paragraph(
            f"UV-Vis step: {UV_VIS_METHODS[uv['method'].value].display}/"
            f"{display_name(uv['basis'].value)}, {uv['approximation'].value.upper()}, "
            f"{SPIN_TEXT[uv['spin'].value]} states, {solvent}, on "
            f"{DEVICE_TEXT[plan.uv_device]}.")
    lines += _paragraph(
        "The script repeats the job's calculation with PySCF, starting from the job's input "
        f"structure, and writes its results beside itself in {file.removesuffix('.py')}"
        "-results.json.")
    lines.append("Engine versions the job ran with:")
    lines += [f"    {name} {version}" for name, version in sorted(versions.items())] + [""]
    lines.append("To install them:")
    lines.append("    pip install " + " ".join(f"{n}=={versions[n]}" for n in CPU_PACKAGES
                                               if n in versions))
    if "gpu" in plan.devices:
        lines.append("    pip install " + " ".join(f"{n}=={versions[n]}" for n in GPU_PACKAGES
                                                   if n in versions))
    lines.append("")
    lines += _paragraph("To run it in the engine image the job ran in, which also holds the "
                        "patches named below:")
    gpus = "--gpus all " if "gpu" in plan.devices else ""
    lines += [f'    docker run --rm {gpus}--user "$(id -u):$(id -g)" -v "$PWD:/work" -w /work '
              f"--entrypoint python {p.image.reference} {file}", ""]
    lines += _paragraph(f"The image's ID is {p.image.digest}. On a computer with the workbench, "
                        "qcw engine build builds it.")
    lines += _paragraph(
        "To run it on the other device, build the SCF objects with gpu4pyscf.dft.rks.RKS and "
        "gpu4pyscf.scf.RHF for the GPU, or pyscf.dft.RKS and pyscf.scf.RHF for the CPU. "
        "GPU4PySCF needs an NVIDIA GPU of compute capability 7.0 or later.")
    lines += _paragraph(
        "How close a rerun should come: run in the engine image above on the same device, each "
        "value should agree with the workbench's within TOLERANCES below, which the workbench's "
        f"engine test {AGREEMENT_TEST} checks. With other versions of PySCF or GPU4PySCF, or on "
        "the other device, the workbench has not tested the script; differences up to the SCF "
        "and optimisation energy thresholds in the settings are expected when the versions are "
        "close.")
    lines.append("What the workbench adds:")
    lines.append("")
    for note in workbench_notes(job, plan):
        wrapped = textwrap.wrap(note, width=90, break_long_words=False, break_on_hyphens=False)
        lines += [f"- {wrapped[0]}", *(f"  {w}" for w in wrapped[1:])]
    return '"""' + "\n".join(lines).rstrip() + '\n"""'
```

Import `textwrap`, `method_display` (`core/methods.py`), `AGREEMENT_TEST` and `workbench_notes`.

The docstring must be the module's first statement, so write the launch-mode lines right after it and before the other imports, for a job with a step on the GPU:

```python
# CUDA reads this before GPU4PySCF starts. The job ran with synchronous kernel launches.
os.environ["CUDA_LAUNCH_BLOCKING"] = "1"
```

or, for `gpu_mode == "normal"`, the same line commented out under "A GPU without concurrent managed access needs this unless Libxc has the engine image's host-memory patch." Move `import os` above it.

- [ ] **Step 5: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_script_notes.py tests/unit/test_script_render.py -q`
Expected: PASS.

- [ ] **Step 6: Read one script by eye**

Print the r2SCAN-3c opt-freq water script with a UV-Vis step (`python -m uv run --extra app python -c "..."` using the fixtures' values) and read it top to bottom against the design's "What the script holds". Fix wording that breaks the voice rules.

- [ ] **Step 7: Commit**

```bash
git add src/qchem_workbench/core/script/notes.py src/qchem_workbench/core/script/render.py tests/unit/test_script_notes.py tests/unit/test_script_render.py tests/unit/conftest.py tests/unit/test_script_job.py
git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit -m "Write a saved PySCF script's header: engine versions, how to run it in the engine image, how close a rerun should come and what the workbench adds"
```

---

## Task 10: The reproduction matrix on the CPU

**Files:**
- Create: `tests/engine/test_engine_script_export.py`
- Create: `docs/evidence/2026-12-script-export/README.md`
- Modify: `src/qchem_workbench/core/script/agreement.py` (only if a measured difference needs a changed tolerance)

**Interfaces:**
- Consumes: `run_bundle`, `write_bundle` (`tests/engine/conftest.py`), `ScriptJob`, `pyscf_script`, `recorded_values`, `largest_difference`, `TOLERANCES`.

- [ ] **Step 1: Write the test**

```python
"""A saved PySCF script reproduces its job within the tolerances it states
(docs/superpowers/specs/2026-12-03-script-export-design.md, "How close a rerun should come")."""

import json
import subprocess
import sys
from datetime import UTC, datetime

import pytest

from qchem_workbench import __version__
from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import read_result
from qchem_workbench.core.script import ScriptJob, pyscf_script, script_file_name
from qchem_workbench.core.script.agreement import TOLERANCES, largest_difference, recorded_values
from qchem_workbench.runner.run import run_bundle

from .conftest import write_bundle

WATER = Molecule.from_xyz("O 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692", name="water")
FORMALDEHYDE = Molecule.from_xyz(
    "C 0 0 0\nO 0 0 1.205\nH 0 0.9429 -0.5876\nH 0 -0.9429 -0.5876", name="formaldehyde")
IODOMETHANE = Molecule.from_xyz(
    "C 0 0 0\nI 0 0 2.14\nH 1.0274 0 -0.3633\nH -0.5137 0.8898 -0.3633\n"
    "H -0.5137 -0.8898 -0.3633", name="iodomethane")
SVP = {"basis": "def2-svp", "device": "cpu"}

CPU_CASES = {
    "r2scan-3c-opt-freq": (WATER, {"task": "opt-freq"}),
    "b3lyp-freq": (WATER, {"task": "freq", "method": "b3lyp-d3bj", **SVP}),
    "hf-single-point": (WATER, {"task": "single-point", "method": "hf", **SVP}),
    "pbe0-iodomethane": (IODOMETHANE, {"task": "single-point", "method": "pbe0-d3bj", **SVP}),
    "wb97x-3c-single-point": (WATER, {"task": "single-point", "method": "wb97x-3c",
                                      "device": "cpu"}),
    "uv-tddft-ethanol": (FORMALDEHYDE, {"task": "single-point", "method": "b3lyp-d3bj", **SVP,
                                        "uv_vis": {"method": "cam-b3lyp", "basis": "def2-svp",
                                                   "states": 3, "solvent": "ethanol"}}),
    "uv-tda-both": (FORMALDEHYDE, {"task": "single-point", "method": "b3lyp-d3bj", **SVP,
                                   "uv_vis": {"method": "pbe0", "basis": "def2-svp",
                                              "approximation": "tda", "spin": "both",
                                              "states": 3}}),
}


def reproduce(tmp_path, name, molecule, request) -> dict[str, float]:
    """Run the job through the runner, save it as a script, run the script, and return the
    largest difference of each recorded value."""
    directory = write_bundle(tmp_path, molecule, **request)
    assert run_bundle(directory) == 0
    result = read_result(directory / OUTPUT_DIR / RESULT_FILE)
    job = ScriptJob(job_id=result.job_id, name=name, molecule=molecule, result=result,
                    saved_at=datetime.now(UTC), workbench_version=__version__)
    script = tmp_path / script_file_name(name)
    script.write_text(pyscf_script(job), encoding="utf-8")
    run = subprocess.run([sys.executable, script.name], cwd=tmp_path, capture_output=True,
                         text=True, timeout=3600, check=False)
    assert run.returncode == 0, run.stderr[-4000:]
    ours = json.loads(script.with_name(script.stem + "-results.json").read_text("utf-8"))
    recorded = recorded_values(result)
    assert set(recorded) <= set(ours), "the script did not compute every recorded value"
    differences = {k: largest_difference(ours[k], v) for k, v in recorded.items()}
    print(f"\n{name}: {json.dumps(differences)}")  # copied into the evidence README
    return differences


def outside(differences: dict[str, float]) -> dict[str, float]:
    return {k: d for k, d in differences.items() if d > TOLERANCES[k]}


@pytest.mark.parametrize("name", sorted(CPU_CASES))
def test_a_saved_script_reproduces_its_cpu_job_within_the_stated_tolerances(name, tmp_path):
    molecule, request = CPU_CASES[name]
    assert outside(reproduce(tmp_path, name, molecule, request)) == {}
```

`write_bundle` passes the request to `CalculationRequest`, which accepts `uv_vis` as a dict. The task value is a string; if `CalculationRequest` refuses it, pass `Task("opt-freq")`.

- [ ] **Step 2: Run it**

Run: `QCW_ENGINE_TEST_TAG=qcw-engine-test:script-export bash scripts/engine-tests.sh tests/engine/test_engine_script_export.py -v -s -k cpu`
Expected: PASS for all 7 cases. Each case prints its differences.

- [ ] **Step 3: When a case fails, find the cause**

A difference above its tolerance means the script and the runner do not do the same thing. Compare the script's `build_scf` with `runner/engine.py` for that method and device, and the engine log with the script's PySCF output (grid, basis, ECP, density fitting, `conv_tol`). Fix the generator. Change a tolerance in `TOLERANCES` only when two runs of the runner itself on the same bundle differ by as much (run the bundle twice and record both), and write the reason in the evidence README and in `docs/decisions.md` (Task 17).

- [ ] **Step 4: Record the evidence**

Write `docs/evidence/2026-12-script-export/README.md`: the date, the engine-test image ID (`docker image inspect --format '{{.Id}}' qcw-engine-test:script-export`), the command, and a table of the largest difference per value per case from the printed lines, beside the tolerance. Keep it to the table and three sentences.

- [ ] **Step 5: Commit**

```bash
git add tests/engine/test_engine_script_export.py docs/evidence/2026-12-script-export/README.md src/qchem_workbench/core/script/agreement.py
git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit -m "Test in the engine image that a saved PySCF script reproduces seven CPU jobs within the tolerances it states, and record the differences"
```

---

## Task 11: The reproduction matrix on the GPU

**Files:**
- Modify: `tests/engine/test_engine_script_export.py`, `docs/evidence/2026-12-script-export/README.md`

- [ ] **Step 1: Add the GPU cases**

```python
GPU = {"basis": "def2-svp", "device": "gpu"}
GPU_CASES = {
    "b3lyp-freq-gpu": (WATER, {"task": "freq", "method": "b3lyp-d3bj", **GPU}),
    "uv-tddft-gpu": (FORMALDEHYDE, {"task": "single-point", "method": "b3lyp-d3bj", **GPU,
                                    "uv_vis": {"method": "cam-b3lyp", "basis": "def2-svp",
                                               "states": 3}}),
}


@pytest.mark.gpu
@pytest.mark.parametrize("name", sorted(GPU_CASES))
def test_a_saved_script_reproduces_its_gpu_job_within_the_stated_tolerances(name, tmp_path):
    molecule, request = GPU_CASES[name]
    assert outside(reproduce(tmp_path, name, molecule, request)) == {}
```

Check in `core/methods.py` that CAM-B3LYP's UV-Vis step is enabled on the GPU (`gpu_enabled`); if it is not, use the UV-Vis method whose GPU test passed and say so in the case name.

- [ ] **Step 2: Run it on the local GPU**

Run: `QCW_ENGINE_TEST_TAG=qcw-engine-test:script-export bash scripts/engine-tests.sh tests/engine/test_engine_script_export.py -v -s -k gpu`
Expected: PASS for both cases on the local RTX GPU. The engine-test conftest sets the launch mode as the runner does; the script sets its own from the result.

- [ ] **Step 3: Add the GPU rows to the evidence README, and run the whole file once**

Run: `QCW_ENGINE_TEST_TAG=qcw-engine-test:script-export bash scripts/engine-tests.sh tests/engine/test_engine_script_export.py -v`
Expected: 9 passed.

- [ ] **Step 4: Commit and open the first pull request**

```bash
git add tests/engine/test_engine_script_export.py docs/evidence/2026-12-script-export/README.md
git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit -m "Test that saved PySCF scripts reproduce GPU frequency and UV-Vis jobs within their tolerances"
git push -u origin script-export
gh pr create --title "Save a job as a PySCF script: the generator and its engine test" --body "<what the generator writes, the tolerances and the evidence README; ends with the Claude Code line>"
```

Merge when CI is green.

---

## Task 12: The API route

**Files:**
- Modify: `src/qchem_workbench/api/results.py`, `src/qchem_workbench/api/downloads.py`
- Modify: `docs/api/openapi.json`, `tests/unit/test_api_contract.py`
- Test: `tests/unit/test_api_script.py`

**Interfaces:**
- Produces: `GET /api/v1/jobs/{job_id}/script` → `text/x-python; charset=utf-8`, `Content-Disposition: attachment; filename="<name>-pyscf.py"`; 404 unknown job, 409 no result. `job_ir_factor(ctx, job_id, result) -> StartingFactor | None` (extracted from `spectrum_text`). `disposition(stem, extension="zip")`.

- [ ] **Step 1: Write the failing tests**

Follow the client fixture the other result-route tests use (`grep -ln "jobs/.*/spectrum" tests/unit`), with a finished water job:

```python
def test_the_script_route_serves_the_jobs_script_as_a_python_file(finished_client):
    client, job_id = finished_client
    response = client.get(f"/api/v1/jobs/{job_id}/script")
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/x-python; charset=utf-8"
    assert response.headers["content-disposition"] == 'attachment; filename="water-1-pyscf.py"'
    compile(response.text, "water-1-pyscf.py", "exec")


def test_the_script_of_a_job_without_a_result_answers_409(queued_client):
    client, job_id = queued_client
    assert client.get(f"/api/v1/jobs/{job_id}/script").status_code == 409


def test_the_script_never_holds_the_jobs_target(finished_client):
    client, job_id = finished_client
    target = client.get(f"/api/v1/jobs/{job_id}").json()["target"]
    assert f'"{target}"' not in client.get(f"/api/v1/jobs/{job_id}/script").text
```

Use the job name the fixture gives (`water-1` in the CLI tests) as the literal.

- [ ] **Step 2: Run to verify they fail**

Run: `python -m uv run --extra app pytest tests/unit/test_api_script.py -q`
Expected: FAIL with 404 for the route.

- [ ] **Step 3: Add the route**

In `downloads.py`, give `disposition` an `extension: str = "zip"` parameter and use it in both filename forms. In `results.py`:

```python
SCRIPT_RESPONSE = {200: {"description": "The job as a standalone PySCF script.",
                         "content": {"text/x-python": {"schema": {"type": "string"}}}}}


def job_ir_factor(ctx, job_id: str, result: Result) -> StartingFactor | None:
    """The factor the IR tab starts with for the job, or None for a result without frequencies."""
    if result.vibrations is None:
        return None
    calc = ctx.storage.spec(job_id).calculation
    saved = _store(ctx, job_id).load()
    offers = scale_factors.factors_for_job(calc.value("method"), calc.value("basis"),
                                           result.provenance.image.digest)
    return scale_factors.starting_factor(saved.scale_factor if saved else None, offers)


@router.get("/jobs/{job_id}/script", response_class=Response,
            responses={**errors(404, 409, validates=False), **SCRIPT_RESPONSE})
def job_script(job_id: str, ctx: Ctx, who: Who) -> Response:
    """The job as one standalone Python script that repeats its calculation with PySCF (and
    GPU4PySCF where the job ran on the GPU), with the source of every default, the engine
    versions, what the workbench adds and how close a rerun should come. 409 for a job without
    a result."""
    job_id = _checked_id(job_id, "job")
    result = finished_result(ctx, job_id)
    spec = ctx.storage.spec(job_id)
    script = ScriptJob(job_id=job_id, name=spec.name, molecule=spec.molecule, result=result,
                       saved_at=datetime.now(UTC), workbench_version=__version__,
                       ir_factor=job_ir_factor(ctx, job_id, result),
                       uv_vis_display=uv_vis_display(ctx, job_id))
    try:
        text = pyscf_script(script)
    except ScriptError as exc:
        raise InvalidOperation(f"job {job_id} cannot be saved as a PySCF script: {exc}") from exc
    name = script_file_name(spec.name)
    return Response(content=text.encode("utf-8"), media_type="text/x-python; charset=utf-8",
                    headers={"Content-Disposition": disposition(name.removesuffix(".py"), "py")})
```

Use `job_ir_factor` in `spectrum_text` and `paper_entry` too, so the three share one rule. A `CorruptRecord` from the IR store leaves the factor at the starting rule without a saved factor, as `paper_entry` does: catch it in `job_ir_factor` and log as `paper_entry` logs.

- [ ] **Step 4: Regenerate the contract and run the tests**

Add `"GET /api/v1/jobs/{job_id}/script": BASE | {404, 409},` to `ROUTES`, then:

```bash
python -m uv run --extra app python -m qchem_workbench.api.openapi docs/api/openapi.json
python -m uv run --extra app pytest tests/unit/test_api_script.py tests/unit/test_api_contract.py tests/unit/test_paper_downloads.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/qchem_workbench/api/results.py src/qchem_workbench/api/downloads.py docs/api/openapi.json tests/unit/test_api_contract.py tests/unit/test_api_script.py
git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit -m "Serve a job as a PySCF script at GET /jobs/{job_id}/script"
```

---

## Task 13: `qcw jobs script`

**Files:**
- Modify: `src/qchem_workbench/cli/job_cmds.py`, `src/qchem_workbench/cli/documents.py`, `src/qchem_workbench/cli/guide.md`
- Modify: `docs/schemas/`, `docs/cli-reference.json`
- Test: `tests/unit/test_cli_jobs.py`

**Interfaces:**
- Produces: `qcw jobs script JOB [--out FILE] [--force] [--json]`; document `qcw.script.v1` with `job_id`, `path` (null without `--out`), `bytes`, `text` (null with `--out`).

- [ ] **Step 1: Write the failing tests**

```python
def test_jobs_script_prints_the_script_when_no_file_is_named(cli_env, tmp_path):
    job_id = _finished(tmp_path)
    out = runner.invoke(cli.app, ["jobs", "script", job_id])
    assert out.exit_code == 0, out.output
    assert out.stdout.startswith("# Saved from Quachem Workbench")


def test_jobs_script_writes_the_file_named_by_out(cli_env, tmp_path):
    job_id = _finished(tmp_path)
    target = tmp_path / "water.py"
    code, body = _invoke("jobs", "script", job_id, "--out", str(target))
    text = target.read_text(encoding="utf-8")
    assert (code, body["schema"], body["bytes"], body["text"]) == (
        0, "qcw.script.v1", len(text.encode("utf-8")), None)


def test_jobs_script_refuses_to_replace_a_file_without_force(cli_env, tmp_path):
    job_id = _finished(tmp_path)
    target = tmp_path / "water.py"
    target.write_text("keep", encoding="utf-8")
    code, _ = _invoke("jobs", "script", job_id, "--out", str(target))
    assert (code, target.read_text(encoding="utf-8")) == (2, "keep")
```

Check the exit code `write_download` gives for an existing file (`EXIT_INPUT` in `cli/common.py`) and use its value.

- [ ] **Step 2: Run to verify they fail**

Run: `python -m uv run --extra app pytest tests/unit/test_cli_jobs.py -q -k jobs_script`
Expected: FAIL (no such command).

- [ ] **Step 3: Add the command and the document**

In `documents.py`, beside `qcw.spectrum.v1`:

```python
    # A job saved as a PySCF script: written to path, or printed (path null, text set).
    _document("qcw.script.v1", job_id=(str, ...), path=(str | None, ...), bytes=(int, ...),
              text=(str | None, ...)),
```

In `job_cmds.py`, after the `spectrum` command:

```python
@jobs_app.command("script", help="Write a job as a standalone Python script that repeats its "
                  "calculation with PySCF outside the workbench, with the source of every "
                  "default, the engine versions, what the workbench adds and how close a rerun "
                  "should come. The job needs a result. Without --out the script is printed. "
                  "Example: qcw jobs script 3f2a --out water.py")
def script(job_id: Annotated[str, typer.Argument(help="Job ID")],
           out: Annotated[Path | None, typer.Option(
               "--out", help="The file to write; without it the script is printed")] = None,
           force: ForceOption = False, as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    route = _url("jobs", job_id, "script")
    if out is not None:
        out = out.resolve()
        size, _ = common.write_download(client, route, out, force, as_json)
        emit(document("qcw.script.v1", job_id=job_id, path=str(out), bytes=size, text=None),
             as_json, lambda: typer.echo(f"wrote {out} ({size} bytes)"))
        return
    response = api(as_json, lambda: client.request("GET", route, raw=True))
    text = response.text
    emit(document("qcw.script.v1", job_id=job_id, path=None, bytes=len(response.content),
                  text=text), as_json, lambda: typer.echo(text, nl=False))
```

In `cli/guide.md`, in the export workflow, add one line: "Save a job as a PySCF script with `qcw jobs script JOB --out job.py`; the script repeats the calculation outside the workbench and compares its results with the job's."

- [ ] **Step 4: Regenerate and run**

```bash
python -m uv run --extra app qcw schemas --write docs/schemas
python -m uv run --extra app python scripts/cli_reference.py docs/cli-reference.json
python -m uv run --extra app pytest tests/unit/test_cli_jobs.py tests/unit/test_documents.py -q
```

Expected: PASS (use the documents test file `grep -ln "qcw.spectrum.v1" tests/unit` names).

- [ ] **Step 5: Commit**

```bash
git add src/qchem_workbench/cli/job_cmds.py src/qchem_workbench/cli/documents.py src/qchem_workbench/cli/guide.md docs/schemas docs/cli-reference.json tests/unit/test_cli_jobs.py
git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit -m "Add qcw jobs script, which writes or prints a job as a PySCF script"
```

---

## Task 14: The script in the download for a paper

**Files:**
- Modify: `src/qchem_workbench/storage/paper.py`, `src/qchem_workbench/api/results.py` (`paper_entry`)
- Test: `tests/unit/test_paper.py`

**Interfaces:**
- Produces: `PaperEntry.molecule: Molecule | None = None`, `PaperEntry.ir_factor` (the factor `offers` already gives through `job_factor`), `paper_zip(..., saved_at: datetime | None = None)`; the file `<stem>-pyscf.py` for each completed job with a molecule; the README line.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_jobs_paper_bundle_holds_its_pyscf_script(finished_water, water):
    archive = paper_zip([entry(finished_water, molecule=water)], set_name=None,
                        saved_at=SAVED)
    z = _zip(archive)
    assert "water-pyscf.py" in z.namelist()
    compile(z.read("water-pyscf.py").decode(), "water-pyscf.py", "exec")


def test_the_readme_describes_the_pyscf_script(finished_water, water):
    z = _zip(paper_zip([entry(finished_water, molecule=water)], set_name=None, saved_at=SAVED))
    assert ("water-pyscf.py: a standalone Python script that repeats the calculation with PySCF "
            "and compares its results with these") in z.read("README.txt").decode()


def test_a_set_bundle_holds_one_script_per_molecule_folder(three_isomers, water):
    entries = [entry(r, name=n, molecule=water) for n, r in three_isomers]
    names = _zip(paper_zip(entries, set_name="isomers", saved_at=SAVED)).namelist()
    assert "oxirane/oxirane-pyscf.py" in names
```

Give `entry()` a `molecule=None` keyword, and update `test_a_jobs_paper_bundle_holds_these_files` with the new name in its literal list. `SAVED` is `datetime(2026, 12, 3, 12, 0, tzinfo=UTC)`.

- [ ] **Step 2: Run to verify they fail**

Run: `python -m uv run --extra app pytest tests/unit/test_paper.py -q`
Expected: FAIL.

- [ ] **Step 3: Add the file**

In `_job_files`, when `entry.molecule is not None`:

```python
        files[f"{stem}-pyscf.py"] = lambda: pyscf_script(ScriptJob(
            job_id=entry.job_id, name=entry.name, molecule=entry.molecule, result=r,
            saved_at=saved_at, workbench_version=__version__, ir_factor=job_factor(entry)
            if r.vibrations is not None else None, uv_vis_display=entry.uv_vis_display))
```

Pass `saved_at` (default `datetime.now(UTC)`, taken once per ZIP) from `paper_zip` to `_job_files`. A `ScriptError` leaves the script out of the ZIP and adds a README line "The PySCF script of <name> could not be written: <reason>.". Add the README suffix `("-pyscf.py", "a standalone Python script that repeats the calculation with PySCF and compares its results with these; its header says how to run it and how close it should come")` before the `.xyz` entry, because `.py` names must match first. In `api/results.py` `paper_entry`, pass `molecule=spec.molecule`.

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_paper.py tests/unit/test_paper_downloads.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/qchem_workbench/storage/paper.py src/qchem_workbench/api/results.py tests/unit/test_paper.py
git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit -m "Add each job's PySCF script to the download for a paper"
```

---

## Task 15: The button in the interface

**Files:**
- Modify: `web/app/src/api/port.ts`, `web/app/src/api/http.ts`, `web/app/src/api/mock/mockApi.ts`, `web/app/src/api/contract.test.ts`, `web/app/src/api/http.test.ts`
- Create: `web/app/src/results/ScriptDownload.tsx`
- Modify: `web/app/src/results/ResultPanels.tsx` (Export and Provenance panels)

**Interfaces:**
- Consumes: `GET /api/v1/jobs/{job_id}/script`.
- Produces: `ApiPort.jobScript(jobId: string): Promise<string>`; `<ScriptDownload job={job} />`.

- [ ] **Step 1: Regenerate the types and add the port method**

Run `npm run gen:api` in `web/app`. In `port.ts`, beside `jobPaper`:

```ts
  /** The job as a standalone PySCF script (Python source), which the browser saves as a file. */
  jobScript(jobId: string): Promise<string>;
```

and the route entry `jobScript: { method: "get", path: "/api/v1/jobs/{job_id}/script", status: 200 },`. In `http.ts`, implement it the way the other text responses are read (`grep -n "parseAs" web/app/src/api/http.ts`), with `parseAs: "text"`. In `mockApi.ts`, return a short literal script for a finished mock job and reject with the 409 message for a job without a result. Add `jobScript: () => api.jobScript("job-water")` to `contract.test.ts` and `jobScript: (a) => a.jobScript("j")` to `http.test.ts`.

- [ ] **Step 2: Write the component**

```tsx
import { useMutation } from "@tanstack/react-query";
import type { JobOut } from "../api/port";
import { useApi } from "../api/context";
import { Button } from "../ui/button";
import { downloadText } from "../ui/download";
import { ErrorNote, Hint } from "../ui/notes";

/** Saves the job as a PySCF script. The service writes the script; the browser saves it. */
export function ScriptDownload({ job }: { job: JobOut }) {
  const api = useApi();
  const save = useMutation({
    mutationFn: () => api.jobScript(job.job_id),
    onSuccess: (text) => downloadText(scriptFileName(job.name), text, "text/x-python"),
  });
  return (
    <div className="my-2">
      <Button type="button" variant="outline" disabled={save.isPending} onClick={() => save.mutate()}>
        Save as a PySCF script
      </Button>
      <Hint>A Python script that repeats this calculation with PySCF outside the workbench. It gives the
        source of every setting and the engine versions, and it compares its results with these.</Hint>
      <ErrorNote error={save.error} />
    </div>
  );
}
```

Take the import paths of `useApi`, `Button`, `Hint` and `ErrorNote` from `ResultPanels.tsx`. Write `scriptFileName` beside the file-name helper the IR export uses (`grep -rn "for-paper\|\.csv\`" web/app/src/chem/export.ts`), with the service's rule: characters `<>:"/\|?*` and control characters become `_`, then `-pyscf.py`; add a Vitest case `scriptFileName("water dimer: try 2") === "water dimer_ try 2-pyscf.py"`, the same literal as the Python test.

- [ ] **Step 3: Place the button**

In `ExportPanel`, after the paper download block: `<ScriptDownload job={job} />`. In `ProvenancePanel`, at the top of the panel, the same, so a failed calculation's result also offers it. A stand-in result from the stub engine shows the button too, because the script's header says that no calculation was run.

- [ ] **Step 4: Run the interface tests and build**

```bash
cd web/app && npm test && npm run typecheck && cd .. && npm run build
```

Expected: PASS; the build's bundle check passes. Record "interface N bytes" from the build in the commit message.

- [ ] **Step 5: Check by eye**

Run `uv run qcw start --demo`, open a finished job, and check the button on the Export and Provenance tabs, its hint, and that the saved file opens as Python.

- [ ] **Step 6: Commit**

```bash
git add web/app/src/api/port.ts web/app/src/api/http.ts web/app/src/api/mock/mockApi.ts web/app/src/api/contract.test.ts web/app/src/api/http.test.ts web/app/src/api/schema.d.ts web/app/src/results/ScriptDownload.tsx web/app/src/results/ResultPanels.tsx web/app/src/chem/export.ts web/app/src/chem/export.test.ts
git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit -m "Add Save as a PySCF script to the job page's Export and Provenance tabs (interface N bytes)"
```

---

## Task 16: Invariants

**Files:**
- Modify: `tests/invariants/test_invariants.py`

- [ ] **Step 1: Write the invariants**

```python
def test_a_saved_pyscf_script_never_names_the_jobs_target_actor_label_or_folders(
        water, completed_result):
    prov = completed_result.provenance.model_copy(
        update={"target": "lab-cluster-7", "actor": "agent-x"})
    result = completed_result.model_copy(update={"provenance": prov})
    text = pyscf_script(ScriptJob(job_id="j1", name="water", molecule=water, result=result,
                                  saved_at=FIXED_TIME, workbench_version="0.3.0"))
    assert "lab-cluster-7" not in text and "agent-x" not in text
    assert "bundle" not in text.lower() and "\\Users\\" not in text and "/home/" not in text


def test_every_setting_the_resolver_produces_is_written_into_the_pyscf_script_or_left_out():
    from tests.unit.test_script_settings import _resolved_keys

    ground, step = _resolved_keys()
    assert ground <= set(SCRIPT_SETTINGS) | set(LEFT_OUT)
    assert step <= set(UV_SCRIPT_SETTINGS) | set(UV_LEFT_OUT)


def test_every_function_a_pyscf_script_copies_needs_only_numpy_scipy_and_each_other():
    allowed = SCRIPT_GLOBALS | set(PORTABLE)
    assert all(free_globals_in(function_source(n)) <= allowed for n in PORTABLE)
```

If importing from `tests.unit` is not how the invariants file shares helpers, move `_resolved_keys` into `tests/helpers.py` and import it from both.

- [ ] **Step 2: Run them**

Run: `python -m uv run --extra app pytest tests/invariants -q`
Expected: PASS.

- [ ] **Step 3: Commit**

```bash
git add tests/invariants/test_invariants.py tests/helpers.py tests/unit/test_script_settings.py
git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit -m "State the PySCF script guarantees as invariants: no target, actor or folder, every setting covered, copied functions self-contained"
```

---

## Task 17: Documentation, the decision record and the website

**Files:**
- Modify: `docs/decisions.md`, `docs/spec.md`, `CHANGELOG.md`, `README.md` (only if it lists the exports), `docs/superpowers/plans/2026-11-23-roadmap.md` (only if it lists 1.0 features)
- Modify: in `quachem-website` (its own branch and pull request): the roadmap page's "Done since the latest release" and the guide page that describes exports

- [ ] **Step 1: Decision record**

Add "Saving a job as a PySCF script" to `docs/decisions.md`: the three decisions with the developer's answers (licence, numbers without checks, jobs with a result); the single-source design (provenance settings, copied functions by `ast`, the settings-coverage and free-names tests, the engine reproduction test); the tolerances with the evidence folder; the documented limits from the design. Keep it to one short section.

- [ ] **Step 2: Spec and changelog**

In `docs/spec.md`, in the use case "Scripted batch runs" or the export paragraph, add one sentence: a job can be saved as a standalone PySCF script that repeats its calculation outside the workbench (`qcw jobs script`). In `CHANGELOG.md` under Unreleased: "Save a job as a PySCF script from the job page, with `qcw jobs script` or in the download for a paper. The script repeats the calculation outside the workbench and compares its results with the job's."

- [ ] **Step 3: Website**

In `C:\Users\djgra\Claude\Projects\quachem-website`, on a new branch, add the feature to the roadmap's "Done since the latest release" and one paragraph to the exports guide page. Open a pull request there and merge it when its CI is green.

- [ ] **Step 4: Run every host test and lint**

```bash
python -m uv run --extra app pytest tests/unit tests/invariants -q
python -m uv run --extra app ruff check src tests scripts
```

Expected: PASS.

- [ ] **Step 5: Commit and open the second pull request**

```bash
git add docs/decisions.md docs/spec.md CHANGELOG.md
git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit -m "Record the PySCF script decisions and describe the feature in the spec and changelog"
git push
gh pr create --title "Save a job as a PySCF script: API, command, paper download and interface" --body "<summary; ends with the Claude Code line>"
```

Merge when CI is green. Cut a release by `RELEASING.md` if the developer wants one before NMR.
