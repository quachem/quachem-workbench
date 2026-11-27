# Plan 4b: Interface services implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete the interface after Plan 2b merges: the service serves the bundle and signs the browser in to it; the new-job form reads MOL, SDF, PDB and XYZ files, takes a 2D sketch (Ketcher), looks names up in PubChem with its notice and opt-out, and offers the method list with its caveat notes; projects export as archives; measured spectra load from JCAMP-DX files; the researcher chooses how the service starts; and the demonstration path runs against the service's stub target.

**Architecture:** Four backend tasks add routes to Plan 2b's API in new modules (`api/webapp.py`, `api/molecules.py`, `api/admin.py`) with RDKit preparation (`chem/prepare.py`), a PubChem client (`chem/pubchem.py`) and a project archive (`storage/archive.py`); the contract grows from 32 to 38 operations (50 once Plan 3's Task 13 has added its 12). Four interface tasks regenerate the types, follow the contract in the port, adapters and mock, and add the screens. Ketcher runs on its own page in a sandboxed frame, so its wider page policy never applies to the interface.

**Tech Stack:** Plan 2b's Python stack (FastAPI, pydantic, httpx) with RDKit; Plan 4a's interface stack, plus ketcher-react, ketcher-standalone and ketcher-core 3.21.0 and events 3.3.0.

**Roadmap position:** the second half of roadmap plan 4. It starts after Plans 2a and 2b are merged, with Plan 4a's tests passing. Plan 3 owns the SSH and Slurm targets and everything the service and the interface do for them; this plan does not depend on it (see "Boundary with Plan 3").

**Verification of this plan:** written on 2026-11-25 against Plan 2b's contract and API module as of 2026-11-24 (branch `plan-2b`) and the stub engine as of 2026-11-24. The Python modules (`webapp.py`, `prepare.py`, `pubchem.py`, `archive.py`, `molecules.py`, `admin.py`) ran with their tests in a scratch copy of the `plan-2b` source, with the API's credential and context dependencies replaced. The tests that use Plan 2b's `api_env` fixture, Plan 2a's job manager or Plan 2b's later error handlers are written for the merged code and were not run. The interface code of Tasks 5 to 8 ran in a scratch copy of Plan 4a's final state with the 43-operation contract of that draft (it still held the five remote-target operations that Plan 3 now owns): the typecheck, 172 unit, contract and invariant tests, the build with the licence check (509 packages), the bundle check and Plan 4a's browser path. Ketcher ran in Chromium inside the sandboxed frame, with the bundle served by `webapp.py`'s router under both page policies. Task 9's path against the running service did not run, because the service's handlers are not merged yet.

**Revision of 2026-11-25:** the interface steps of Tasks 5 to 8 and Task 9 were revised after Plan 4a's list, target and stub-target changes (branch `plan-4a` as of 2026-11-25). They are written as edits to Plan 4a's files as merged, because the earlier whole-file replacements of `port.ts`, `http.ts`, `mockApi.ts`, `SubmitScreen.tsx`, `ProjectScreen.tsx`, `SpectrumView.tsx`, `invariants.test.tsx` and `vite.config.ts` would have undone Plan 4a's page lists, target events, idle watchdog, stand-in labelling and bundle settings. The code the edits add ran in the scratch copy described above, against the earlier state of Plan 4a; the edits themselves, the two new tests in Task 8 and the 38-operation contract were not run.

**Boundary with Plan 3:** Plan 3 ([2026-11-25-plan-3-remote-executors.md](2026-11-25-plan-3-remote-executors.md)) owns everything about compute targets on other machines, in the service and in the interface: creating and removing targets, connecting and disconnecting, login prompts and the `LoginPrompts` dialog, host keys, automation keys and the guard, engine-image builds, the remote-target forms and `RemoteTargets.tsx` (its Tasks 13, 15 and 16). This plan contains no remote-target route, model, command, screen or test. It keeps start at login (Tasks 4 and 8), which is the only way the researcher chooses how the service starts.

**This plan does not depend on Plan 3.** Its operations are the six listed in Tasks 4 and 5, so the contract holds 38 operations when this plan runs on Plan 2b's 32, and 50 when Plan 3's Task 13 has already added its 12 (`POST /api/v1/targets`, `DELETE /api/v1/targets/{name}`, `POST .../connect`, `POST .../disconnect`, `GET /api/v1/auth/prompts`, `POST .../auth/prompts/{prompt_id}/answer`, `POST .../auth/prompts/{prompt_id}/cancel`, `DELETE .../host-key`, `POST .../automation/key`, `POST .../automation/guard`, `POST .../automation/check` and `POST .../image`). The one coupling is the interface's contract test in Task 5, which fails on any operation in `docs/api/openapi.json` that the port does not map: run Tasks 4 and 5 before Plan 3's Task 13, or after its Task 16 has mapped those operations in `port.ts`, and not between the two. Both plans add lines to `port.ts`, `http.ts`, `mockApi.ts` and `contract.test.ts` on different lines, so the second one applies its edits on top of the first one's result.

## Global Constraints

- Everything in Plan 4a's Global Constraints applies.
- The interface page keeps Plan 2b's Content-Security-Policy with `frame-src 'self'` added; only `sketcher.html` gets the wider policy Ketcher needs, and the interface opens it only in a frame sandboxed to an opaque origin.
- Molecule names leave the computer only through the PubChem lookup, only while `name_lookup` is on, and the interface states this beside the name field (spec section 4). SMILES strings, sketches and structure files are prepared on the researcher's own service.
- The route that changes how the computer starts software accepts only a browser session.
- Before changing a Plan 2b file, read it as merged and apply the change to that code.
- The interface tasks edit Plan 4a's files as merged. Lists answer with a `JobPage` or `SetPage` (`items`, `total`, `limit`, `offset`), newest first, and the interface pages them with `Pager`; the stub target is the target whose `config.kind` is `"stub"`, never one found by its name.

## Decisions this plan makes

The decisions are listed under "Decisions to record" below the tasks; Task 7 appends them to `docs/decisions.md`.

---
### Task 1: The service serves the interface, and the browser signs in to it

Serve the built bundle from the service at `/`, with the strict policy on the interface page and the sketcher's own policy on its page, make `/approvals` open the interface's Approvals page, land the sign-in on the interface, package the bundle in the wheel, and give the dev server a way to sign in to a running service.

**Files:**
- Create: `src/qchem_workbench/api/webapp.py`, `tests/unit/test_webapp.py`, `web/app/scripts/dev-sign-in.mjs`
- Modify: `src/qchem_workbench/api/app.py` (`create_app`), `src/qchem_workbench/api/pages.py`, `src/qchem_workbench/cli/admin_cmds.py` (`qcw open`), `pyproject.toml`, `web/app/vite.config.ts`

**Interfaces:**
- Consumes: Plan 2b's `create_app`, `pages.py` (sign-in) and `qcw open`.
- Produces: `INTERFACE_CSP`, `SKETCHER_CSP`, `web_dir()`, the routes `/`, `/sketcher.html`, `/assets/{name}`, `/third-party-licences.json`, `/approvals` (redirect).

- [ ] **Step 1: Read the merged Plan 2b code first.** This plan was written against Plan 2b's contract as of 2026-11-24 and its plan text. Before each step that changes a Plan 2b file, open that file and apply the change to the code as merged; the names below (`create_app`, `router`, `Ctx`, `Who`, `Browser`, `errors`, `browser_errors`, `ctx.settings`, `ctx.storage`, `ctx.home`, `ctx.manager`) are Plan 2b's.

- [ ] **Step 2: Write the failing tests.**

Create `tests/unit/test_webapp.py`:

```python
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from qchem_workbench.api.webapp import INTERFACE_CSP, SKETCHER_CSP, router


@pytest.fixture
def client(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>qchem-workbench</title>")
    (tmp_path / "sketcher.html").write_text("<!doctype html><title>Sketcher</title>")
    (tmp_path / "assets" / "main-abc.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("not served")
    app = FastAPI()
    app.state.web_dir = tmp_path
    app.include_router(router)
    return TestClient(app)


def test_the_interface_page_carries_the_strict_policy(client):
    r = client.get("/")
    assert r.status_code == 200 and "qchem-workbench" in r.text
    assert r.headers["content-security-policy"] == INTERFACE_CSP
    assert "unsafe" not in INTERFACE_CSP and r.headers["x-frame-options"] == "DENY"


def test_the_sketcher_page_carries_its_own_wider_policy_and_may_be_framed_by_the_interface(client):
    r = client.get("/sketcher.html")
    assert r.headers["content-security-policy"] == SKETCHER_CSP
    assert "frame-ancestors 'self'" in SKETCHER_CSP and "x-frame-options" not in r.headers


def test_bundle_files_are_served_to_the_sandboxed_sketcher(client):
    r = client.get("/assets/main-abc.js")
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == "*"


def test_nothing_outside_the_assets_folder_is_served(client):
    assert client.get("/assets/..%2Fsecret.txt").status_code == 404
    assert client.get("/assets/missing.js").status_code == 404


def test_the_old_approvals_page_opens_the_interfaces_approvals(client):
    r = client.get("/approvals", follow_redirects=False)
    assert (r.status_code, r.headers["location"]) == (303, "/#/approvals")


def test_a_missing_bundle_says_how_to_build_it(tmp_path, monkeypatch):
    import qchem_workbench.api.webapp as webapp

    monkeypatch.setattr(webapp, "web_dir", lambda: None)
    app = FastAPI()
    app.include_router(router)
    r = TestClient(app).get("/")
    assert r.status_code == 503 and "npm run build" in r.text
```

Run (in the repository root): `python -m uv run --extra app pytest tests/unit/test_webapp.py -v`
Expected: FAIL: `ModuleNotFoundError: No module named 'qchem_workbench.api.webapp'`.

Create `src/qchem_workbench/api/webapp.py`:

```python
"""The browser interface, served by the service (spec section 4, "Server and interface"): one
program, one address. The built bundle (web/app/dist) is installed inside the package as
qchem_workbench/web; a source checkout serves web/app/dist directly, and QCW_WEB_DIR names
another folder.

The interface page gets the strict policy of the service's other pages. The 2D sketcher page
(sketcher.html) runs Ketcher, which needs 'unsafe-eval', inline styles and WebAssembly; it gets
a wider policy of its own, and the interface opens it only in a sandboxed frame with an opaque
origin, so code in the sketcher cannot read the interface, its cookie or its session key. The
sketcher's files are fetched from that opaque origin, so files under /assets/ carry
Access-Control-Allow-Origin: * ; they are the public, static code of the bundle and hold no data.
"""

import os
from importlib import resources
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response

INTERFACE_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
                 "font-src 'self'; connect-src 'self'; frame-src 'self'; frame-ancestors 'none'; "
                 "base-uri 'none'; form-action 'self'")
SKETCHER_CSP = ("default-src 'none'; script-src 'self' 'unsafe-eval' 'wasm-unsafe-eval'; "
                "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
                "connect-src 'self' data: blob:; worker-src 'self' blob:; frame-ancestors 'self'; "
                "base-uri 'none'; form-action 'none'")
_PAGE_HEADERS = {"X-Frame-Options": "DENY", "Cache-Control": "no-store",
                 "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}
NOT_BUILT = ("<!doctype html><html lang=en><meta charset=utf-8><title>Interface not built</title>"
             "<h1>The interface is not built</h1><p>Run <code>npm run build</code> in the "
             "<code>web</code> folder of the source checkout, then reload this page.</p></html>")

router = APIRouter(include_in_schema=False)


def web_dir() -> Path | None:
    """The folder that holds index.html: QCW_WEB_DIR, the installed bundle, or the checkout's."""
    candidates = []
    if os.environ.get("QCW_WEB_DIR"):
        candidates.append(Path(os.environ["QCW_WEB_DIR"]))
    candidates.append(Path(str(resources.files("qchem_workbench") / "web")))
    candidates.append(Path(__file__).resolve().parents[3] / "web" / "app" / "dist")
    return next((c for c in candidates if (c / "index.html").is_file()), None)


def _root(request: Request) -> Path | None:
    return getattr(request.app.state, "web_dir", None) or web_dir()


@router.get("/")
def interface(request: Request) -> Response:
    root = _root(request)
    headers = {**_PAGE_HEADERS, "Content-Security-Policy": INTERFACE_CSP}
    if root is None:
        return HTMLResponse(NOT_BUILT, status_code=503, headers=headers)
    return FileResponse(root / "index.html", media_type="text/html", headers=headers)


@router.get("/sketcher.html")
def sketcher(request: Request) -> Response:
    root = _root(request)
    if root is None or not (root / "sketcher.html").is_file():
        return HTMLResponse(NOT_BUILT, status_code=503)
    headers = {**_PAGE_HEADERS, "Content-Security-Policy": SKETCHER_CSP}
    headers.pop("X-Frame-Options")  # the interface frames this page; frame-ancestors 'self' limits it
    return FileResponse(root / "sketcher.html", media_type="text/html", headers=headers)


@router.get("/assets/{name}")
def asset(name: str, request: Request) -> Response:
    root = _root(request)
    folder = (root / "assets").resolve() if root else None
    path = (folder / name).resolve() if folder else None
    if path is None or path.parent != folder or not path.is_file():
        return Response(status_code=404)
    return FileResponse(path, headers={"Access-Control-Allow-Origin": "*", "X-Content-Type-Options": "nosniff",
                                       "Cache-Control": "public, max-age=31536000, immutable"})


@router.get("/third-party-licences.json")
def licences(request: Request) -> Response:
    root = _root(request)
    if root is None or not (root / "third-party-licences.json").is_file():
        return Response(status_code=404)
    return FileResponse(root / "third-party-licences.json", media_type="application/json")


@router.get("/approvals")
def approvals() -> RedirectResponse:
    """Plan 2b's approvals page is replaced by the interface's own (spec section 4)."""
    return RedirectResponse("/#/approvals", status_code=303)
```

Run (in the repository root): `python -m uv run --extra app pytest tests/unit/test_webapp.py -v`
Expected: 6 passed (verified on 2026-11-25 against a scratch copy).

- [ ] **Step 3: Include the routers in `create_app`.** In `src/qchem_workbench/api/app.py`, replace the lines below; Tasks 2 to 4 create `molecules.py` and `admin.py`, so until Task 4 is done, include only the routers that exist.

In `src/qchem_workbench/api/app.py`, replace:

```python
    _add_error_handlers(app)
    app.include_router(router)
```

with:

```python
    _add_error_handlers(app)
    app.include_router(router)
    from .admin import add_handlers as add_admin_handlers, router as admin_router
    from .molecules import add_handlers as add_molecule_handlers, router as molecules_router
    from .webapp import router as webapp_router

    add_molecule_handlers(app)
    add_admin_handlers(app)
    app.include_router(molecules_router)
    app.include_router(admin_router)
    app.include_router(webapp_router)
```

- [ ] **Step 4: Replace Plan 2b's approvals page.** In `src/qchem_workbench/api/pages.py`, delete the `GET /approvals` route and the `approvals.js` and `approvals.css` entries of the static-file table, and delete `src/qchem_workbench/api/static/approvals.js` and `approvals.css`; keep `/auth/browser` and `signin.js`. `webapp.py` answers `/approvals` with a redirect to `/#/approvals`. In `_safe_next`, change the fallback `"/approvals"` to `"/"`, and in `qcw open` (`cli/admin_cmds.py`) change the default `next` from `/approvals` to `/`, so the sign-in lands on the interface. Run Plan 2b's `tests/unit/test_pages.py` and change each expectation of `/approvals` as the landing page to `/`.

- [ ] **Step 5: Package the bundle.** In `pyproject.toml`, under `[tool.hatch.build.targets.wheel.force-include]`, add `"web/app/dist" = "qchem_workbench/web"`. The wheel is built after `npm run build` in `web/` (Plan 7's release steps run both).

- [ ] **Step 6: Let the dev server sign in to a running service.** In `web/app/vite.config.ts`, set `host: "127.0.0.1"` in `server` (the sign-in cookie is set for that host), and write the script:

Create `web/app/scripts/dev-sign-in.mjs`:

```js
// Sign the development server's own origin in to a running service, for `VITE_QCW_API=real
// npm run dev`. The session key is per origin, so the dev server (http://127.0.0.1:5173) needs
// its own sign-in: this script asks the service for a sign-in file with the command line's
// token, reads the one-time link out of it, and prints the same link on the dev server's
// address, whose proxy passes /auth and /static to the service.
//   node scripts/dev-sign-in.mjs [service URL]   (QCW_HOME names the data folder, if not default)
import { readFileSync } from "node:fs";
import { homedir, platform } from "node:os";
import { join } from "node:path";

const service = process.argv[2] ?? process.env.QCW_SERVICE_URL ?? "http://127.0.0.1:8765";
const home = process.env.QCW_HOME ?? (platform() === "win32"
  ? join(process.env.LOCALAPPDATA ?? join(homedir(), "AppData", "Local"), "qchem-workbench")
  : platform() === "darwin" ? join(homedir(), "Library", "Application Support", "qchem-workbench")
    : join(homedir(), ".local", "share", "qchem-workbench"));
const token = readFileSync(join(home, "token"), "utf8").trim();
const response = await fetch(`${service}/api/v1/auth/browser-code?next=/`, {
  method: "POST", headers: { Authorization: `Bearer ${token}` } });
if (!response.ok) {
  console.error(`the service answered ${response.status}: ${await response.text()}`);
  process.exit(1);
}
const { path } = await response.json();
const link = /https?:\/\/[^"'\s<>]+\/auth\/browser\?[^"'\s<>]+/.exec(readFileSync(path, "utf8"))?.[0];
if (!link) {
  console.error(`no sign-in link found in ${path}`);
  process.exit(1);
}
const url = new URL(link.replaceAll("&amp;", "&"));
console.log(`Open within 60 seconds: http://127.0.0.1:5173${url.pathname}${url.search}`);
```

Run (in the repository root): `python -m uv run --extra app pytest tests/unit tests/invariants -q`
Expected: all pass.

- [ ] **Step 7: Check it by hand.** Run `npm run build` in `web/`, start the service (`python -m uv run --extra app qcw service start`), and run `qcw open`: the browser lands on the interface signed in, and the connection bar shows Live.

- [ ] **Commit**

```bash
git add src/qchem_workbench/api src/qchem_workbench/cli/admin_cmds.py tests/unit pyproject.toml web/app/vite.config.ts web/app/scripts/dev-sign-in.mjs
git commit -m "Serve the interface from the service with a strict page policy, land the sign-in on it, and package the bundle"
```

---

### Task 2: Molecule services: the method list, structure preparation and the project archive

Add the routes the interface's molecule input and export need: the method list with each method's caveat notes, the preparation of a 3D structure from SMILES, a sketch or a MOL, SDF, PDB or XYZ file, and the project as a ZIP archive with its methods document.

**Files:**
- Create: `src/qchem_workbench/chem/prepare.py`, `src/qchem_workbench/storage/archive.py`, `src/qchem_workbench/api/molecules.py` (the lookup route arrives in Task 3)
- Test: `tests/unit/test_prepare.py`, `tests/unit/test_archive.py`, `tests/unit/test_molecule_routes.py`

**Interfaces:**
- Consumes: `molecule_from_smiles`, `EMBED_SEED` (chem/smiles.py), `Molecule`, `METHODS`, `BASIS_DISPLAY`, `DEFAULTS`, `methods_paragraph`, `citations_for`, `read_result`.
- Produces: `prepare_molecule(fmt, text, *, name=None, charge=None) -> Prepared(molecule, formula, warnings)`, `hill_formula`; `export_project(project_path, out) -> ArchiveReport(files, results)`, `methods_document(project_path)`; `GET /api/v1/methods` (`MethodsOut`), `POST /api/v1/molecules/prepare` (`PrepareIn` -> `PreparedOut`), `GET /api/v1/projects/{project}/archive` (application/zip).

- [ ] **Step 1: Write the failing tests for preparation and the archive.**

Create `tests/unit/test_prepare.py`:

```python
import pytest

from qchem_workbench.chem.prepare import hill_formula, prepare_molecule
from qchem_workbench.core.errors import InputError

# Acetaldehyde as a 2D MOL block, as a sketch gives it (z = 0, no hydrogens).
ACETALDEHYDE_2D = """
  sketch

  3  2  0  0  0  0  0  0  0  0999 V2000
    0.0000    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    1.2990    0.7500    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    2.5981    0.0000    0.0000 O   0  0  0  0  0  0  0  0  0  0  0  0
  1  2  1  0
  2  3  2  0
M  END
"""
WATER_PDB = """HETATM    1  O   HOH A   1       0.000   0.000   0.117  1.00  0.00           O
HETATM    2  H1  HOH A   1       0.000   0.757  -0.469  1.00  0.00           H
HETATM    3  H2  HOH A   1       0.000  -0.757  -0.469  1.00  0.00           H
END
"""


def test_a_2d_sketch_becomes_a_3d_structure_with_its_hydrogens():
    p = prepare_molecule("mol", ACETALDEHYDE_2D, name="acetaldehyde")
    assert p.formula == "C2H4O"
    assert any(abs(z) > 0.1 for _, _, z in p.molecule.coordinates_angstrom)
    assert p.warnings[0].startswith("The structure had no 3D coordinates")


def test_a_3d_pdb_file_keeps_its_coordinates():
    p = prepare_molecule("pdb", WATER_PDB, name="water")
    assert p.molecule.elements == ("O", "H", "H")
    assert p.molecule.coordinates_angstrom[1] == pytest.approx((0.0, 0.757, -0.469))
    assert p.warnings == []


def test_the_same_smiles_always_gives_the_same_structure():
    a = prepare_molecule("smiles", "CC=O").molecule.coordinates_angstrom
    b = prepare_molecule("smiles", "CC=O").molecule.coordinates_angstrom
    assert a == b


def test_a_charge_that_contradicts_the_structure_is_refused():
    with pytest.raises(InputError, match="charge 1 contradicts the SMILES formal charge 0"):
        prepare_molecule("smiles", "CC=O", charge=1)


def test_an_xyz_file_is_read_as_it_is():
    p = prepare_molecule("xyz", "3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n")
    assert (p.formula, p.warnings) == ("H2O", [])


def test_a_file_rdkit_cannot_read_is_refused_with_its_format():
    with pytest.raises(InputError, match="could not read the structure in this MOL or SDF file"):
        prepare_molecule("mol", "not a mol block")


def test_formulas_are_written_in_hill_order():
    assert hill_formula(("O", "C", "H", "H", "C", "H", "H")) == "C2H4O"
    assert hill_formula(("Cl", "H")) == "ClH"
```

Create `tests/unit/test_archive.py`:

```python
import io
import json
import zipfile
from datetime import UTC, datetime

from qchem_workbench.core.bundle import EngineImage
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import Orbitals, Provenance, Result, write_result
from qchem_workbench.storage.archive import export_project

WATER = Molecule.from_xyz("O 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692", name="water")
AT = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)


def _result(job_id: str, status: str = "completed") -> Result:
    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="hf", basis="def2-svp", device="cpu"))
    prov = Provenance(workbench_version="0.1.0.dev0", engine_versions={"pyscf": "2.15.1"},
                      image=EngineImage(reference="qcw-engine:0.1.0.dev0", digest="sha256:" + "a" * 64),
                      task=Task.SINGLE_POINT, settings=calc.settings, device="cpu", gpu=None,
                      gpu_mode=None, molecule_hash=WATER.content_hash, target="local",
                      route="interface", actor=None, started_at=AT, finished_at=AT)
    return Result(result_id=f"r-{job_id}", job_id=job_id, status="completed", energy_hartree=-75.98,
                  final_molecule=WATER, orbitals=Orbitals(homo_hartree=-0.5, lumo_hartree=0.1),
                  scf_converged=True, provenance=prov)


def _project(tmp_path):
    root = tmp_path / "thesis-chapter-3"
    (root / "sets").mkdir(parents=True)
    (root / "project.json").write_text('{"name": "Thesis chapter 3"}')
    for job_id, name in (("job-1", "water"), ("job-2", "water again")):
        job = root / "jobs" / job_id
        (job / "bundle" / "output").mkdir(parents=True)
        (job / "job.json").write_text(json.dumps({"name": name}))
        (job / "events.jsonl").write_text('{"seq": 0}\n')
    write_result(root / "jobs" / "job-1" / "bundle" / "output" / "result.json", _result("job-1"))
    (root / "jobs" / ".tmp-job-3").mkdir()
    (root / "jobs" / ".tmp-job-3" / "job.json").write_text("{}")
    return root


def test_the_archive_holds_the_project_folder_and_its_methods_paragraphs(tmp_path):
    out = io.BytesIO()
    report = export_project(_project(tmp_path), out)
    names = sorted(zipfile.ZipFile(out).namelist())
    assert names == [
        "thesis-chapter-3/METHODS.md", "thesis-chapter-3/README.txt",
        "thesis-chapter-3/jobs/job-1/bundle/output/result.json",
        "thesis-chapter-3/jobs/job-1/events.jsonl", "thesis-chapter-3/jobs/job-1/job.json",
        "thesis-chapter-3/jobs/job-2/events.jsonl", "thesis-chapter-3/jobs/job-2/job.json",
        "thesis-chapter-3/project.json"]
    assert (report.files, report.results) == (6, 1)


def test_the_methods_document_names_each_job_and_states_the_gas_phase(tmp_path):
    out = io.BytesIO()
    export_project(_project(tmp_path), out)
    methods = zipfile.ZipFile(out).read("thesis-chapter-3/METHODS.md").decode()
    assert methods.startswith("# Methods\n\nAll results are gas-phase values.\n")
    assert "## water (job job-1)\n\nAll calculations are gas-phase calculations performed with PySCF 2.15.1" in methods
    assert "References:\n\n1. Q. Sun et al., Recent developments in the PySCF program package" in methods


def test_unfinished_temporary_folders_are_left_out(tmp_path):
    out = io.BytesIO()
    export_project(_project(tmp_path), out)
    assert not any(".tmp-" in n for n in zipfile.ZipFile(out).namelist())
```

Run (in the repository root): `python -m uv run --extra app pytest tests/unit/test_prepare.py tests/unit/test_archive.py -v`
Expected: FAIL: `ModuleNotFoundError` for `qchem_workbench.chem.prepare` and `qchem_workbench.storage.archive`.

Create `src/qchem_workbench/chem/prepare.py`:

```python
"""Turn a molecule as the researcher has it (a SMILES string, a 2D sketch, or a structure file)
into the 3D structure a job runs (spec section 4, "Molecule input and editing").

Everything here runs on the researcher's computer with RDKit; nothing is sent elsewhere. A file
with 3D coordinates keeps them. A SMILES string or a 2D structure (every z coordinate zero, as
from a sketch) is embedded in 3D with the same seeded method as `qcw run`'s SMILES input
(chem/smiles.py), so the same input always gives the same starting geometry.
"""

from dataclasses import dataclass, field
from typing import Literal

from pydantic import ValidationError

from ..core.errors import InputError
from ..core.molecule import Molecule
from .smiles import EMBED_SEED, molecule_from_smiles

Format = Literal["smiles", "xyz", "mol", "sdf", "pdb"]
FORMATS: tuple[str, ...] = ("smiles", "xyz", "mol", "sdf", "pdb")


@dataclass(frozen=True)
class Prepared:
    molecule: Molecule
    formula: str
    warnings: list[str] = field(default_factory=list)


def hill_formula(elements: tuple[str, ...]) -> str:
    counts: dict[str, int] = {}
    for e in elements:
        counts[e] = counts.get(e, 0) + 1
    order = (["C"] + (["H"] if "H" in counts else []) + sorted(k for k in counts if k not in ("C", "H"))
             if "C" in counts else sorted(counts))
    return "".join(f"{k}{counts[k] if counts[k] > 1 else ''}" for k in order)


def _is_flat(mol) -> bool:
    """True for a structure without 3D coordinates, such as a 2D sketch."""
    if mol.GetNumConformers() == 0:
        return True
    conf = mol.GetConformer()
    return all(abs(conf.GetAtomPosition(i).z) < 1e-4 for i in range(mol.GetNumAtoms()))


def _from_rdkit(mol, name: str | None, charge: int | None, warnings: list[str]) -> Molecule:
    from rdkit import Chem
    from rdkit.Chem import AllChem

    if _is_flat(mol):
        mol = Chem.AddHs(mol)
        mol.RemoveAllConformers()
        params = AllChem.ETKDGv3()
        params.randomSeed = EMBED_SEED
        if AllChem.EmbedMolecule(mol, params) != 0:
            raise InputError("RDKit could not generate 3D coordinates for this structure")
        if AllChem.MMFFHasAllMoleculeParams(mol):
            AllChem.MMFFOptimizeMolecule(mol, maxIters=2000)
        else:
            AllChem.UFFOptimizeMolecule(mol, maxIters=2000)
        warnings.append("The structure had no 3D coordinates, so RDKit generated them and cleaned "
                        "them up with a force field; the calculation refines the geometry.")
    elif any(a.GetNumImplicitHs() > 0 for a in mol.GetAtoms()):
        mol = Chem.AddHs(mol, addCoords=True)
        warnings.append("The file has no hydrogen atoms on some heavy atoms, so RDKit added them "
                        "at standard positions; check the structure before you run it.")
    conf = mol.GetConformer()
    formal = Chem.GetFormalCharge(mol)
    if charge is not None and charge != formal:
        raise InputError(f"charge {charge} contradicts the structure's formal charge {formal}")
    radicals = sum(a.GetNumRadicalElectrons() for a in mol.GetAtoms())
    try:
        return Molecule(
            name=name, elements=tuple(a.GetSymbol() for a in mol.GetAtoms()),
            coordinates_angstrom=tuple((float(p.x), float(p.y), float(p.z))
                                       for p in (conf.GetAtomPosition(i) for i in range(mol.GetNumAtoms()))),
            charge=formal, multiplicity=radicals + 1,
            bonds=tuple((b.GetBeginAtomIdx(), b.GetEndAtomIdx(), float(b.GetBondTypeAsDouble()))
                        for b in mol.GetBonds()))
    except ValidationError as exc:
        raise InputError(exc.errors()[0]["msg"]) from exc


def prepare_molecule(fmt: str, text: str, *, name: str | None = None,
                     charge: int | None = None) -> Prepared:
    from rdkit import Chem

    warnings: list[str] = []
    if fmt == "smiles":
        molecule = molecule_from_smiles(text.strip(), name=name)
        if charge is not None and charge != molecule.charge:
            raise InputError(f"charge {charge} contradicts the SMILES formal charge {molecule.charge}")
        warnings.append("RDKit generated the 3D structure from the SMILES string; the calculation "
                        "refines the geometry.")
    elif fmt == "xyz":
        try:
            molecule = Molecule.from_xyz(text, charge=charge or 0, name=name)
        except ValueError as exc:
            raise InputError(str(exc)) from exc
    elif fmt in ("mol", "sdf"):
        block = text.split("$$$$")[0]
        if fmt == "sdf" and text.count("$$$$") > 1 and text.split("$$$$")[1].strip():
            warnings.append("The SDF file holds more than one structure; only the first is used.")
        mol = Chem.MolFromMolBlock(block, removeHs=False)
        if mol is None:
            raise InputError("RDKit could not read the structure in this MOL or SDF file")
        molecule = _from_rdkit(mol, name, charge, warnings)
    elif fmt == "pdb":
        mol = Chem.MolFromPDBBlock(text, removeHs=False)
        if mol is None:
            raise InputError("RDKit could not read the structure in this PDB file")
        molecule = _from_rdkit(mol, name, charge, warnings)
    else:
        raise InputError(f"unknown structure format {fmt!r}; expected one of {', '.join(FORMATS)}")
    return Prepared(molecule=molecule, formula=hill_formula(molecule.elements), warnings=warnings)
```

Create `src/qchem_workbench/storage/archive.py`:

```python
"""A project as one self-contained archive (spec section 4, "Sharing"): its inputs, results,
provenance and raw engine output exactly as the project folder holds them, plus METHODS.md with
the generated methods paragraph and references of every completed result, and README.txt,
which says what the archive holds. Unfinished temporary folders (".tmp-" names) are left out.
"""

import json
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from ..core.methods_text import citations_for, methods_paragraph
from ..core.result import read_result

RESULT = Path("bundle") / "output" / "result.json"
README = """This archive holds one qchem-workbench project folder.

project.json            the project
sets/<set id>.json      job sets, such as isomers compared by energy
jobs/<job id>/job.json  each job's molecule and fully resolved settings
jobs/<job id>/events.jsonl   each job's history
jobs/<job id>/bundle/   the job bundle: its input, and in output/ the result (result.json),
                        its provenance and the raw engine output
METHODS.md              the methods paragraph and references of every completed result

All results are gas-phase values. A result is never changed after it is written; a re-run is a
new job. To work with the project in qchem-workbench, unpack the archive and add the folder
with "Add an existing project folder" or qcw project register.
"""


@dataclass(frozen=True)
class ArchiveReport:
    files: int
    results: int


def _job_name(job_dir: Path) -> str:
    try:
        return json.loads((job_dir / "job.json").read_text(encoding="utf-8")).get("name", job_dir.name)
    except (FileNotFoundError, json.JSONDecodeError):
        return job_dir.name


def methods_document(project_path: Path) -> tuple[str, int]:
    sections = ["# Methods\n\nAll results are gas-phase values.\n"]
    count = 0
    for job_dir in sorted((project_path / "jobs").glob("*")):
        path = job_dir / RESULT
        if job_dir.name.startswith(".tmp-") or not path.is_file():
            continue
        result = read_result(path)
        if result.status != "completed":
            continue
        count += 1
        refs = "\n".join(f"{i}. {c.full}" for i, c in enumerate(citations_for(result), 1))
        sections.append(f"## {_job_name(job_dir)} (job {result.job_id})\n\n{methods_paragraph(result)}\n\n"
                        f"References:\n\n{refs}\n")
    return "\n".join(sections), count


def export_project(project_path: Path, out: BinaryIO) -> ArchiveReport:
    project_path = Path(project_path)
    root = project_path.name
    files = 0
    methods, results = methods_document(project_path)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(project_path.rglob("*")):
            rel = path.relative_to(project_path)
            if not path.is_file() or any(part.startswith(".tmp-") for part in rel.parts):
                continue
            archive.write(path, f"{root}/{rel.as_posix()}")
            files += 1
        archive.writestr(f"{root}/METHODS.md", methods)
        archive.writestr(f"{root}/README.txt", README)
    return ArchiveReport(files=files, results=results)
```

Run (in the repository root): `python -m uv run --extra app pytest tests/unit/test_prepare.py tests/unit/test_archive.py -v`
Expected: 10 passed (verified).

- [ ] **Step 2: Write the routes.** `molecules.py` below includes the lookup route of Task 3 and imports its client; write `chem/pubchem.py` from Task 3, Step 2 first if you take the tasks in order, or remove the lookup route until then. The route tests use Plan 2b's `api_env` fixture.

Create `src/qchem_workbench/api/molecules.py`:

```python
"""Routes for getting a molecule in and for taking a project out (spec section 4, "Molecule input
and editing", "Molecule name lookup" and "Sharing"): the method list with its caveat notes, the
preparation of a structure from SMILES, a sketch or a file, the PubChem name lookup, and the
project archive. They use the same credentials and error documents as every other route.
"""

import io
from typing import Annotated, Literal

from fastapi import APIRouter, FastAPI, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from ..chem.prepare import prepare_molecule
from ..chem.pubchem import LookupNotFound, LookupTurnedOff, LookupUnavailable
from ..core.defaults import DEFAULTS
from ..core.methods import BASIS_DISPLAY, METHODS
from ..core.molecule import Molecule
from ..storage.archive import export_project
from .app import Ctx, Who, errors

router = APIRouter(prefix="/api/v1")
MAX_STRUCTURE_CHARS = 1_000_000


class MethodOut(BaseModel):
    name: str
    display: str
    default_basis: str
    basis_fixed: bool
    gpu_enabled: bool
    cpu_gradients: bool
    notes: str = Field(description="Plain-language caveats, shown wherever a researcher chooses a method.")
    source: str


class BasisOut(BaseModel):
    name: str
    display: str


class MethodsOut(BaseModel):
    methods: list[MethodOut]
    bases: list[BasisOut]
    default_method: str
    default_method_source: str
    default_method_provisional: bool


class PrepareIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["smiles", "xyz", "mol", "sdf", "pdb"]
    text: str = Field(min_length=1, max_length=MAX_STRUCTURE_CHARS)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    charge: int | None = Field(default=None, ge=-20, le=20)


class PreparedOut(BaseModel):
    molecule: Molecule
    formula: str
    xyz: str = Field(description="The structure as XYZ text, which the job input then carries.")
    warnings: list[str]


class NameLookupOut(BaseModel):
    query: str
    cid: int
    title: str
    smiles: str
    formula: str
    charge: int
    url: str
    attribution: str


@router.get("/methods", response_model=MethodsOut, responses=errors())
def list_methods(ctx: Ctx, who: Who) -> MethodsOut:
    default = DEFAULTS["method"]
    return MethodsOut(
        methods=[MethodOut(name=m.name, display=m.display, default_basis=m.default_basis,
                           basis_fixed=m.basis_fixed, gpu_enabled=m.gpu_enabled,
                           cpu_gradients=m.cpu_gradients, notes=m.notes, source=m.source)
                 for m in METHODS.values()],
        bases=[BasisOut(name=k, display=v) for k, v in sorted(BASIS_DISPLAY.items())],
        default_method=default.value, default_method_source=default.source,
        default_method_provisional=default.provisional)


@router.post("/molecules/prepare", response_model=PreparedOut, responses=errors(403, 413))
def prepare(body: PrepareIn, ctx: Ctx, who: Who) -> PreparedOut:
    """Build the 3D structure a job would run from SMILES, a sketch's MOL block or a structure
    file, on this computer with RDKit. Nothing is stored; the job input carries the result."""
    prepared = prepare_molecule(body.format, body.text, name=body.name, charge=body.charge)
    return PreparedOut(molecule=prepared.molecule, formula=prepared.formula,
                       xyz=prepared.molecule.to_xyz(), warnings=prepared.warnings)


@router.get("/lookup/name", response_model=NameLookupOut, responses=errors(404, 409))
def lookup_name(q: Annotated[str, Query(min_length=1, max_length=200)], ctx: Ctx,
                who: Who) -> NameLookupOut:
    """Look a molecule name up in PubChem. The name is sent to PubChem (NCBI), so this answers
    409 without sending anything while name lookup is turned off in the settings."""
    if not ctx.settings.load().name_lookup:
        raise LookupTurnedOff("name lookup is turned off in the settings, so no name is sent "
                              "to PubChem; turn it on in the settings to look names up")
    return NameLookupOut(**ctx.pubchem.lookup(q).model_dump())


@router.get("/projects/{project}/archive", response_class=Response, responses={
    **errors(404),
    200: {"description": "The project folder as a ZIP archive, with METHODS.md and README.txt.",
          "content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}}}})
def project_archive(project: str, ctx: Ctx, who: Who) -> Response:
    info = ctx.storage.find_project(project)
    out = io.BytesIO()
    export_project(info.path, out)
    filename = f"{info.path.name}.zip"
    return Response(out.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"',
                             "Cache-Control": "no-store"})


def add_handlers(app: FastAPI) -> None:
    """The error documents of the lookup: 404 for an unknown name, 409 while lookup is off and
    503 while PubChem cannot answer."""
    for exc_type, status in ((LookupNotFound, 404), (LookupTurnedOff, 409), (LookupUnavailable, 503)):
        async def handle(request: Request, exc: Exception, status: int = status) -> JSONResponse:
            return JSONResponse({"detail": str(exc)}, status_code=status)
        app.add_exception_handler(exc_type, handle)
```

Create `tests/unit/test_molecule_routes.py`:

```python
import io
import zipfile

import httpx

from qchem_workbench.chem.pubchem import PubChemClient

ACETALDEHYDE = {"PropertyTable": {"Properties": [{"CID": 177, "MolecularFormula": "C2H4O",
                                                  "SMILES": "CC=O", "Charge": 0, "Title": "Acetaldehyde"}]}}


def _pubchem(api_env, tmp_path, sent):
    def handler(request):
        sent.append(request.content.decode())
        return httpx.Response(200, json=ACETALDEHYDE)

    api_env.ctx.pubchem = PubChemClient(tmp_path / "cache.json", transport=httpx.MockTransport(handler))


def test_the_method_list_carries_each_methods_caveat_notes(api_env):
    body = api_env.client.get("/api/v1/methods", headers=api_env.auth()).json()
    r2 = next(m for m in body["methods"] if m["name"] == "r2scan-3c")
    assert (r2["display"], r2["basis_fixed"], r2["gpu_enabled"]) == ("r2SCAN-3c", True, False)
    assert body["default_method"] == "r2scan-3c" and body["default_method_provisional"] is True


def test_preparing_smiles_returns_the_3d_structure_and_its_xyz(api_env):
    body = api_env.client.post("/api/v1/molecules/prepare", headers=api_env.auth(),
                               json={"format": "smiles", "text": "CC=O", "name": "acetaldehyde"}).json()
    assert body["formula"] == "C2H4O" and body["xyz"].startswith("7\nacetaldehyde\n")


def test_a_structure_rdkit_cannot_read_is_refused_with_422(api_env):
    r = api_env.client.post("/api/v1/molecules/prepare", headers=api_env.auth(),
                            json={"format": "mol", "text": "nonsense"})
    assert r.status_code == 422 and "could not read the structure" in r.json()["detail"]


def test_a_name_is_looked_up_in_pubchem_when_lookup_is_on(api_env, tmp_path):
    sent = []
    _pubchem(api_env, tmp_path, sent)
    body = api_env.client.get("/api/v1/lookup/name", params={"q": "acetaldehyde"},
                              headers=api_env.auth()).json()
    assert (body["cid"], body["smiles"]) == (177, "CC=O") and sent == ["name=acetaldehyde"]


def test_no_name_is_sent_to_pubchem_while_lookup_is_off(api_env, tmp_path):
    sent = []
    _pubchem(api_env, tmp_path, sent)
    api_env.ctx.settings.update(name_lookup=False)
    r = api_env.client.get("/api/v1/lookup/name", params={"q": "acetaldehyde"}, headers=api_env.auth())
    assert r.status_code == 409 and "turned off" in r.json()["detail"] and sent == []


def test_a_project_archive_is_a_zip_with_its_methods_document(api_env):
    r = api_env.client.get(f"/api/v1/projects/{api_env.project_id}/archive", headers=api_env.auth())
    assert r.headers["content-type"] == "application/zip"
    assert r.headers["content-disposition"] == 'attachment; filename="project.zip"'
    assert "project/METHODS.md" in zipfile.ZipFile(io.BytesIO(r.content)).namelist()
```

Run (in the repository root): `python -m uv run --extra app pytest tests/unit/test_molecule_routes.py -v`
Expected: 6 passed.

Run (in the repository root): `python -m uv run --extra app python -m qchem_workbench.api.openapi docs/api/openapi.json`
Expected: The contract gains `/api/v1/methods`, `/api/v1/molecules/prepare`, `/api/v1/lookup/name` and `/api/v1/projects/{project}/archive`.

- [ ] **Commit**

```bash
git add src/qchem_workbench/chem/prepare.py src/qchem_workbench/storage/archive.py src/qchem_workbench/api/molecules.py tests/unit docs/api/openapi.json
git commit -m "Add the method list, structure preparation with RDKit and the project archive to the API"
```

---

### Task 3: PubChem name lookup with its notice and opt-out

Look molecule names up in PubChem within PubChem's published limits, cache every answer, attribute PubChem, and let the researcher turn lookup off, after which no name leaves the computer.

**Files:**
- Create: `src/qchem_workbench/chem/pubchem.py`, `tests/unit/test_pubchem.py`
- Modify: `src/qchem_workbench/service/settings.py` (`Settings`), `src/qchem_workbench/api/models.py` (`SettingsPatch`), `src/qchem_workbench/api/context.py` (`ApiContext`), `src/qchem_workbench/service/host.py` (`build_service`), `tests/invariants/test_invariants.py`

**Interfaces:**
- Produces: `PubChemClient(cache_path, *, transport=None, clock=time.monotonic, sleep=time.sleep)` with `lookup(name) -> NameLookup`; `LookupNotFound` (404), `LookupUnavailable` (503), `LookupTurnedOff` (409); `throttle_pause(header)`; `Settings.name_lookup: bool = True`; `ApiContext.pubchem`.

- [ ] **Step 1: Write the failing tests.** The recorded answer is PubChem's own for "acetaldehyde" on 2026-11-24.

Create `tests/unit/test_pubchem.py`:

```python
import httpx
import pytest

from qchem_workbench.chem.pubchem import (
    LookupNotFound,
    LookupUnavailable,
    PubChemClient,
    throttle_pause,
)

# A live answer for "acetaldehyde", recorded on 2026-11-24 (the property list is PROPERTIES).
ACETALDEHYDE = {"PropertyTable": {"Properties": [{"CID": 177, "MolecularFormula": "C2H4O",
                                                  "SMILES": "CC=O", "Charge": 0,
                                                  "Title": "Acetaldehyde"}]}}
GREEN = ("Request Count status: Green (0%), Request Time status: Green (0%), "
         "Service status: Green (43%)")


class Clock:
    def __init__(self):
        self.now = 100.0
        self.slept: list[float] = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(round(seconds, 3))
        self.now += seconds


def client(tmp_path, handler, clock=None):
    clock = clock or Clock()
    return PubChemClient(tmp_path / "pubchem-cache.json", transport=httpx.MockTransport(handler),
                         clock=clock, sleep=clock.sleep), clock


def test_a_name_returns_the_compound_with_its_smiles_and_attribution(tmp_path):
    sent = []

    def handler(request):
        sent.append((request.url.path, request.content.decode()))
        return httpx.Response(200, json=ACETALDEHYDE, headers={"X-Throttling-Control": GREEN})

    pubchem, _ = client(tmp_path, handler)
    found = pubchem.lookup("  Acetaldehyde ")
    assert (found.cid, found.smiles, found.formula, found.title) == (177, "CC=O", "C2H4O", "Acetaldehyde")
    assert found.url == "https://pubchem.ncbi.nlm.nih.gov/compound/177"
    assert sent == [("/rest/pug/compound/name/property/Title,SMILES,MolecularFormula,Charge/JSON",
                     "name=Acetaldehyde")]


def test_a_name_is_sent_once_and_then_read_from_the_cache(tmp_path):
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(200, json=ACETALDEHYDE)

    pubchem, _ = client(tmp_path, handler)
    pubchem.lookup("acetaldehyde")
    pubchem.lookup("ACETALDEHYDE")
    again, _ = client(tmp_path, handler)  # a new client reads the cache file
    again.lookup("acetaldehyde")
    assert len(calls) == 1


def test_requests_are_spaced_at_least_a_fifth_of_a_second_apart(tmp_path):
    names = iter(["a", "b"])
    pubchem, clock = client(tmp_path, lambda r: httpx.Response(200, json={"PropertyTable": {
        "Properties": [{"CID": 1, "SMILES": "C", "Title": next(names)}]}}))
    pubchem.lookup("methane")
    pubchem.lookup("ethane")
    assert clock.slept == [0.2]


def test_an_unknown_name_is_reported_as_not_found(tmp_path):
    pubchem, _ = client(tmp_path, lambda r: httpx.Response(404, json={"Fault": {"Code": "PUGREST.NotFound"}}))
    with pytest.raises(LookupNotFound, match="PubChem has no compound named 'notamolecule'"):
        pubchem.lookup("notamolecule")


def test_a_black_throttling_status_pauses_every_lookup_for_a_minute(tmp_path):
    black = "Request Count status: Black (100%), Request Time status: Green (0%), Service status: Green (10%)"
    pubchem, clock = client(tmp_path, lambda r: httpx.Response(503, headers={"X-Throttling-Control": black}))
    with pytest.raises(LookupUnavailable, match="HTTP 503"):
        pubchem.lookup("benzene")
    clock.now += 30
    with pytest.raises(LookupUnavailable, match="PubChem asked clients to pause; try again in 30 s"):
        pubchem.lookup("toluene")


def test_the_worst_throttling_status_sets_the_pause():
    assert throttle_pause(GREEN) == 0.0
    assert throttle_pause("Request Count status: Yellow (60%), Request Time status: Red (80%)") == 10.0
    assert throttle_pause(None) == 0.0


def test_a_network_failure_is_reported_as_unavailable(tmp_path):
    def handler(request):
        raise httpx.ConnectError("no route to host")

    pubchem, _ = client(tmp_path, handler)
    with pytest.raises(LookupUnavailable, match="PubChem did not answer"):
        pubchem.lookup("benzene")
```

Run (in the repository root): `python -m uv run --extra app pytest tests/unit/test_pubchem.py -v`
Expected: FAIL: `ModuleNotFoundError: No module named 'qchem_workbench.chem.pubchem'`.

- [ ] **Step 2: Write the client.**

Create `src/qchem_workbench/chem/pubchem.py`:

```python
"""Molecule name lookup through PubChem's PUG REST service (spec section 4, "Molecule name
lookup"; docs/decisions.md, "Dependency licences", PubChem PUG REST).

This is the workbench's only call to an outside service with a researcher's input: the name
typed in the interface is sent to PubChem, which the interface states beside the name field,
and the researcher can turn lookup off in the settings. The client sends at most five requests
a second, waits 30 seconds at most for an answer, slows down or pauses when PubChem's
X-Throttling-Control header reports a Red or Black status, keeps every answer in a cache in the
workbench's data folder so that a name is sent once, and attributes PubChem with a link to the
compound's page. SMILES strings and structure files never reach this module.
"""

import json
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path

import httpx
from pydantic import BaseModel, ConfigDict

from ..core.errors import InputError

PUG_REST = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
# "SMILES" is the full SMILES with stereochemistry; PubChem no longer returns IsomericSMILES
# (checked against a live answer on 2026-11-24).
PROPERTIES = "Title,SMILES,MolecularFormula,Charge"
MIN_INTERVAL_S = 0.2  # five requests a second
TIMEOUT_S = 30.0
PAUSE_S = {"Yellow": 1.0, "Red": 10.0, "Black": 60.0}
_STATUS = re.compile(r"(Green|Yellow|Red|Black)")
USER_AGENT = "qchem-workbench (an open quantum-chemistry workbench)"


class NameLookup(BaseModel):
    model_config = ConfigDict(frozen=True)

    query: str
    cid: int
    title: str
    smiles: str
    formula: str
    charge: int
    url: str
    attribution: str


class LookupNotFound(InputError):
    """PubChem has no compound with this name (404)."""


class LookupUnavailable(Exception):
    """PubChem did not answer, is busy, or asked clients to pause (503)."""


class LookupTurnedOff(Exception):
    """The researcher turned name lookup off in the settings (409)."""


def throttle_pause(header: str | None) -> float:
    """Seconds to wait before the next request, from the worst status in X-Throttling-Control,
    for example "Request Count status: Green (0%), Request Time status: Yellow (52%), Service
    status: Green (43%)"."""
    if not header:
        return 0.0
    return max((PAUSE_S.get(s, 0.0) for s in _STATUS.findall(header)), default=0.0)


class PubChemClient:
    def __init__(self, cache_path: Path, *, transport: httpx.BaseTransport | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        self.cache_path = Path(cache_path)
        self._client = httpx.Client(transport=transport, timeout=TIMEOUT_S,
                                    headers={"User-Agent": USER_AGENT})
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._next_at = 0.0
        self._paused_until = 0.0
        try:
            self._cache = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            self._cache = {}

    def lookup(self, name: str) -> NameLookup:
        query = " ".join(name.split())
        if not query:
            raise InputError("type a molecule name to look up")
        key = query.lower()
        with self._lock:
            if key in self._cache:
                return NameLookup.model_validate(self._cache[key])
            now = self._clock()
            if now < self._paused_until:
                raise LookupUnavailable(
                    f"PubChem asked clients to pause; try again in {self._paused_until - now:.0f} s")
            if now < self._next_at:
                self._sleep(self._next_at - now)
            try:
                response = self._client.post(f"{PUG_REST}/compound/name/property/{PROPERTIES}/JSON",
                                             data={"name": query})
            except httpx.HTTPError as exc:
                raise LookupUnavailable(f"PubChem did not answer: {exc}") from exc
            finally:
                self._next_at = self._clock() + MIN_INTERVAL_S
            pause = throttle_pause(response.headers.get("X-Throttling-Control"))
            if pause >= PAUSE_S["Black"]:
                self._paused_until = self._clock() + pause
            elif pause > 0:
                self._next_at = self._clock() + pause
            if response.status_code == 404:
                raise LookupNotFound(f"PubChem has no compound named {query!r}")
            if response.status_code != 200:
                raise LookupUnavailable(f"PubChem answered with HTTP {response.status_code}; "
                                        "try again later")
            row = response.json()["PropertyTable"]["Properties"][0]
            cid = int(row["CID"])
            result = NameLookup(
                query=query, cid=cid, title=row.get("Title", query), smiles=row["SMILES"],
                formula=row.get("MolecularFormula", ""), charge=int(row.get("Charge", 0)),
                url=f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}",
                attribution=f"Structure from PubChem (National Library of Medicine), compound {cid}")
            self._cache[key] = result.model_dump()
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(self._cache, indent=1, sort_keys=True), encoding="utf-8")
            return result
```

Run (in the repository root): `python -m uv run --extra app pytest tests/unit/test_pubchem.py -v`
Expected: 7 passed (verified).

- [ ] **Step 3: Add the setting and give the API its client.** In `service/settings.py`:

In `src/qchem_workbench/service/settings.py`, replace:

```python
    approval: ApprovalLimits = ApprovalLimits()
    notifications: NotificationSettings = NotificationSettings()
```

with:

```python
    approval: ApprovalLimits = ApprovalLimits()
    notifications: NotificationSettings = NotificationSettings()
    # Name lookup sends the typed name to PubChem (NCBI); the interface says so beside the name
    # field. False: no name leaves this computer, and lookups answer 409.
    name_lookup: bool = True
```

In `api/models.py`, in `SettingsPatch`:

In `src/qchem_workbench/api/models.py`, replace:

```python
    notifications: NotificationSettings | None = None
```

with:

```python
    notifications: NotificationSettings | None = None
    name_lookup: bool | None = None
```

In `api/context.py`, add the field `pubchem: Any = None  # chem.pubchem.PubChemClient` to `ApiContext` after `startup_report`, and in `service/host.py`'s `build_service`, pass `pubchem=PubChemClient(home.root / "pubchem-cache.json")` when it builds the `ApiContext`.

- [ ] **Step 4: Add the invariant.** Append to `tests/invariants/test_invariants.py`:

```python
def test_molecule_names_are_sent_to_pubchem_only_when_name_lookup_is_enabled(api_env, tmp_path):
    import httpx

    from qchem_workbench.chem.pubchem import PubChemClient

    sent = []
    api_env.ctx.pubchem = PubChemClient(tmp_path / "c.json", transport=httpx.MockTransport(
        lambda r: sent.append(r) or httpx.Response(404, json={})))
    api_env.ctx.settings.update(name_lookup=False)
    api_env.client.get("/api/v1/lookup/name", params={"q": "benzene"}, headers=api_env.auth())
    assert sent == []
```

Run (in the repository root): `python -m uv run --extra app pytest tests/unit tests/invariants -q`
Expected: all pass.

Run (in the repository root): `python -m uv run --extra app python -m qchem_workbench.api.openapi docs/api/openapi.json`
Expected: `Settings` and `SettingsPatch` gain `name_lookup`.

- [ ] **Commit**

```bash
git add src/qchem_workbench/chem/pubchem.py src/qchem_workbench/service src/qchem_workbench/api tests docs/api/openapi.json
git commit -m "Add the PubChem name lookup within PubChem's limits, cached and attributed, with a setting that keeps every name on the computer"
```

---

### Task 4: Start at login

Add the browser-only routes that report and change how the service starts (none, at login, at boot), with the caveats of each. Remote compute targets are not part of this task; Plan 3's Task 13 adds their routes (see "Boundary with Plan 3" in the header).

**Files:**
- Create: `src/qchem_workbench/api/admin.py`, `tests/unit/test_admin_routes.py`

**Interfaces:**
- Consumes: Plan 2b's `plan_install`, `plan_uninstall`, `apply_plan`, `AutostartError`, `record_change`; `Settings.start_mode` and `SettingsStore.update`.
- Produces: `GET`/`PUT /api/v1/service/start-mode`; `StartModeOut`, `StartModeIn`, `START_MODE_HELP`; `add_handlers(app)`, which answers `AutostartError` with 409.

- [ ] **Step 1: Write the failing tests.**

Create `tests/unit/test_admin_routes.py`:

```python
def test_the_start_mode_comes_with_the_caveats_of_each_choice(api_env):
    body = api_env.client.get("/api/v1/service/start-mode", headers=api_env.auth()).json()
    assert body["mode"] == "none" and "administrator rights" in body["help"]["boot"]


def test_only_the_browser_changes_how_the_service_starts(api_env):
    r = api_env.client.put("/api/v1/service/start-mode", json={"mode": "login"}, headers=api_env.auth())
    assert r.status_code == 403
```

Run (in the repository root): `python -m uv run --extra app pytest tests/unit/test_admin_routes.py -v`
Expected: FAIL: the routes answer 404.

- [ ] **Step 2: Write the routes.**

Create `src/qchem_workbench/api/admin.py`:

```python
"""The route that changes how the service starts on the researcher's computer (spec section 4,
Scheduling: the service "starts with the computer"). It changes more than a setting, so only a
browser session may call it; the command line has `qcw service install` and `qcw service
uninstall` for the same change.

Compute targets on other machines (SSH and Slurm) are not handled here: Plan 3 owns their routes,
the login prompts and the connections (its Task 13).
"""

import os
import sys
from pathlib import Path
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from ..service.settings import Settings
from .app import Browser, Ctx, Who, browser_errors, errors

router = APIRouter(prefix="/api/v1")

StartMode = Literal["none", "login", "boot"]
START_MODE_HELP = {
    "none": "The service starts when a command or the workbench window needs it, and stops when "
            "the computer restarts.",
    "login": "The service starts when you log in. No administrator rights are needed.",
    "boot": "The service starts when the computer starts, before anyone logs in, so scheduled "
            "jobs resume after an unattended restart. Installing it needs administrator rights, "
            "and on Windows and macOS Docker Desktop itself starts only at login, so local jobs "
            "wait until someone logs in.",
}


class StartModeOut(BaseModel):
    mode: StartMode
    help: dict[str, str]


class StartModeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: StartMode


@router.get("/service/start-mode", response_model=StartModeOut, responses=errors())
def show_start_mode(ctx: Ctx, who: Who) -> StartModeOut:
    return StartModeOut(mode=ctx.settings.load().start_mode, help=START_MODE_HELP)


@router.put("/service/start-mode", response_model=Settings, responses=browser_errors(409, 413))
def set_start_mode(body: StartModeIn, ctx: Ctx, who: Browser) -> Settings:
    """Install or remove the service's autostart entry, as `qcw service install` and
    `qcw service uninstall` do, and record the mode. Boot mode needs administrator rights; the
    service answers 409 with the command to run in an administrator terminal when it lacks them."""
    from ..service.audit import record_change
    from ..service.autostart import apply_plan, plan_install, plan_uninstall

    current = ctx.settings.load().start_mode
    common = {"home": ctx.home, "user_home": Path.home(), "uid": getattr(os, "getuid", lambda: None)()}
    if current != "none" and current != body.mode:
        apply_plan(plan_uninstall(sys.platform, mode=current, **common))
    if body.mode != "none":
        apply_plan(plan_install(sys.platform, python=Path(sys.executable), mode=body.mode, **common))
    settings = ctx.settings.update(start_mode=body.mode)
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="start-mode",
                  data={"mode": body.mode})
    return settings


def add_handlers(app) -> None:
    from fastapi.responses import JSONResponse

    from ..service.autostart import AutostartError

    async def autostart(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    app.add_exception_handler(AutostartError, autostart)
```

Run (in the repository root): `python -m uv run --extra app pytest tests/unit/test_admin_routes.py -v`
Expected: 2 passed. (On 2026-11-25 the routes were checked against Plan 2b's `create_app` with stand-in dependencies; the cases that need Plan 2a's job manager ran only after it merges.)

Run (in the repository root): `python -m uv run --extra app python -m qchem_workbench.api.openapi docs/api/openapi.json`
Expected: The contract has 38 operations: Plan 2b's 32, the four of Tasks 2 and 3 (`GET /api/v1/methods`, `POST /api/v1/molecules/prepare`, `GET /api/v1/lookup/name`, `GET /api/v1/projects/{project}/archive`) and these two. If Plan 3's Task 13 has already added its 12 operations to the contract, the count is 50.

- [ ] **Commit**

```bash
git add src/qchem_workbench/api/admin.py tests/unit/test_admin_routes.py docs/api/openapi.json
git commit -m "Add browser-only routes for how the service starts"
```

---

### Task 5: The interface follows the extended contract

Regenerate the TypeScript types from the extended contract and add its six operations (the method list, structure preparation, the name lookup, the project archive and the two start-mode operations) to the port, both adapters and the mock, so the contract test passes again. Every step is an edit to the Plan 4a file as merged on branch `plan-4a` (checked on 2026-11-25): open the file, add what the step names, and keep the rest. In particular, `jobs()` answers a `JobPage`, `sets()` answers a `SetPage`, `JobQuery` has `order` and `q`, the event stream carries `target` events, and `TargetOut` has `checked_at` and `checking`; none of that changes here.

**Files:**
- Modify: `web/app/src/api/schema.d.ts` (generated), `types.ts`, `port.ts`, `http.ts`, `mock/mockApi.ts`, `contract.test.ts`, `http.test.ts` (in `web/app/src/api/`); `web/app/scripts/make_mock_results.py`
- Create: `web/app/src/api/mock/zip.ts`, `web/app/src/api/mock/methods.json` (generated)

**Interfaces:**
- Produces: `methods()`, `prepareMolecule(body)`, `lookupName(name)`, `projectArchive(project) -> Blob`, `startMode()`, `setStartMode(mode)` on `WorkbenchApi`; `zipFiles(files)`, `crc32(bytes)`.
- Order against Plan 3: this task and Plan 3's Task 16 add different operations to the same files (`port.ts`, `http.ts`, `mockApi.ts`, `contract.test.ts`), so either may run first. The contract test fails on any operation in `docs/api/openapi.json` that the port neither maps nor lists in `NOT_USED`, so run this task before Plan 3's Task 13 or after its Task 16, not between them.

Run (in `web/app`): `npm run gen:api`
Expected: `schema.d.ts` is regenerated.

Run (in `web/app`): `npx vitest run src/api`
Expected: FAIL: the contract test reports the new operations and `name_lookup` (the contract has changed and the mock has not).

- [ ] **Step 1: Add the ZIP writer for the mock's archive.** The mock's method list comes from the service's own route function, so `make_mock_results.py` writes it too (Step 8).

Create `web/app/src/api/mock/zip.ts`:

```ts
// A minimal ZIP writer (stored entries, no compression) for the mock API's project archive, so
// that the interface's download path is exercised with a real ZIP file. The service builds the
// real archive with Python's zipfile (storage/archive.py).

const CRC_TABLE = Array.from({ length: 256 }, (_, n) => {
  let c = n;
  for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  return c >>> 0;
});

export function crc32(bytes: Uint8Array): number {
  let c = 0xffffffff;
  for (const b of bytes) c = CRC_TABLE[(c ^ b) & 0xff]! ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

export function zipFiles(files: Record<string, string>): Uint8Array<ArrayBuffer> {
  const enc = new TextEncoder();
  const parts: Uint8Array[] = [];
  const central: Uint8Array[] = [];
  let offset = 0;
  for (const [name, text] of Object.entries(files)) {
    const nameBytes = enc.encode(name);
    const data = enc.encode(text);
    const crc = crc32(data);
    const local = new DataView(new ArrayBuffer(30));
    local.setUint32(0, 0x04034b50, true);
    local.setUint16(4, 20, true);
    local.setUint16(6, 0x0800, true); // UTF-8 names
    local.setUint32(14, crc, true);
    local.setUint32(18, data.length, true);
    local.setUint32(22, data.length, true);
    local.setUint16(26, nameBytes.length, true);
    parts.push(new Uint8Array(local.buffer), nameBytes, data);
    const entry = new DataView(new ArrayBuffer(46));
    entry.setUint32(0, 0x02014b50, true);
    entry.setUint16(4, 20, true);
    entry.setUint16(6, 20, true);
    entry.setUint16(8, 0x0800, true);
    entry.setUint32(16, crc, true);
    entry.setUint32(20, data.length, true);
    entry.setUint32(24, data.length, true);
    entry.setUint16(28, nameBytes.length, true);
    entry.setUint32(42, offset, true);
    central.push(new Uint8Array(entry.buffer), nameBytes);
    offset += 30 + nameBytes.length + data.length;
  }
  const centralSize = central.reduce((n, p) => n + p.length, 0);
  const end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true);
  end.setUint16(8, Object.keys(files).length, true);
  end.setUint16(10, Object.keys(files).length, true);
  end.setUint32(12, centralSize, true);
  end.setUint32(16, offset, true);
  const all = [...parts, ...central, new Uint8Array(end.buffer)];
  const out = new Uint8Array(all.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const p of all) {
    out.set(p, at);
    at += p.length;
  }
  return out;
}
```

- [ ] **Step 2: Edit `web/app/src/api/types.ts`.** After `export type RebuildOut = Schemas["RebuildOut"];` add:

```ts
export type MethodsOut = Schemas["MethodsOut"];
export type MethodOut = Schemas["MethodOut"];
export type PrepareIn = Schemas["PrepareIn"];
export type PreparedOut = Schemas["PreparedOut"];
export type NameLookupOut = Schemas["NameLookupOut"];
export type StartModeOut = Schemas["StartModeOut"];
export type StartModeIn = Schemas["StartModeIn"];
```

In `REQUIRED_SCHEMAS`, change the last line `"RebuildOut", "JobPage", "SetPage", "ErrorOut",` to:

```ts
  "RebuildOut", "JobPage", "SetPage", "ErrorOut", "MethodsOut", "MethodOut", "PrepareIn", "PreparedOut",
  "NameLookupOut", "StartModeOut", "StartModeIn",
```

- [ ] **Step 3: Edit `web/app/src/api/port.ts`.** In the type import, add `MethodsOut`, `NameLookupOut`, `PrepareIn`, `PreparedOut`, `StartModeIn` and `StartModeOut` to the list. In `WorkbenchApi`, after `setEmailPassword(password: string): Promise<void>;` add:

```ts
  methods(): Promise<MethodsOut>;
  /** Build the 3D structure a job would run, on this computer; nothing is stored. */
  prepareMolecule(body: PrepareIn): Promise<PreparedOut>;
  /** Send a molecule name to PubChem through the service; refused while lookup is off. */
  lookupName(name: string): Promise<NameLookupOut>;
  /** The project folder as a ZIP archive. */
  projectArchive(project: string): Promise<Blob>;
  startMode(): Promise<StartModeOut>;
  /** Install or remove the service's autostart entry; only a browser session may. */
  setStartMode(mode: StartModeIn["mode"]): Promise<Settings>;
```

Below `type Method = ...;` add `type Op = { method: Method; path: string; status: number; contentType?: string };` and change the declaration `export const OPERATIONS: Record<Operation, { method: Method; path: string; status: number }> = {` to `export const OPERATIONS: Record<Operation, Op> = {`. After the `setEmailPassword` entry of `OPERATIONS` add:

```ts
  methods: { method: "get", path: "/api/v1/methods", status: 200 },
  prepareMolecule: { method: "post", path: "/api/v1/molecules/prepare", status: 200 },
  lookupName: { method: "get", path: "/api/v1/lookup/name", status: 200 },
  projectArchive: { method: "get", path: "/api/v1/projects/{project}/archive", status: 200,
    contentType: "application/zip" },
  startMode: { method: "get", path: "/api/v1/service/start-mode", status: 200 },
  setStartMode: { method: "put", path: "/api/v1/service/start-mode", status: 200 },
```

`NOT_USED` and `LiveEvent` stay as Plan 4a has them.

- [ ] **Step 4: Edit `web/app/src/api/http.ts`.** In the type import, add `MethodsOut`, `NameLookupOut`, `PrepareIn`, `PreparedOut`, `StartModeIn` and `StartModeOut`. After the `setEmailPassword` method add:

```ts
  methods(): Promise<MethodsOut> { return this.call(() => this.client.GET("/api/v1/methods")); }
  prepareMolecule(body: PrepareIn): Promise<PreparedOut> {
    return this.call(() => this.client.POST("/api/v1/molecules/prepare", { body }));
  }
  lookupName(q: string): Promise<NameLookupOut> {
    return this.call(() => this.client.GET("/api/v1/lookup/name", { params: { query: { q } } }));
  }
  startMode(): Promise<StartModeOut> { return this.call(() => this.client.GET("/api/v1/service/start-mode")); }
  setStartMode(mode: StartModeIn["mode"]): Promise<Settings> {
    return this.call(() => this.client.PUT("/api/v1/service/start-mode", { body: { mode } }));
  }
  projectArchive(project: string): Promise<Blob> {
    return this.call(() => this.client.GET("/api/v1/projects/{project}/archive",
      { params: { path: { project } }, parseAs: "blob" }));
  }
```

`subscribe()`, the idle watchdog and the 507 message stay as Plan 4a has them.

- [ ] **Step 5: Edit `web/app/src/api/mock/mockApi.ts`.** (a) In the import from `"../types"`, add `MethodsOut`, `Molecule`, `NameLookupOut`, `PrepareIn`, `PreparedOut`, `StartModeIn` and `StartModeOut`. After the `import resultsJson ...` line add:

```ts
import methodsJson from "./methods.json";
import { zipFiles } from "./zip";
import { moleculeXyz } from "../../chem/export";
```

The file already exports its own `hillFormula`, so it needs no import of one. (b) After `const RESULTS = ...;` add:

```ts
const METHODS = methodsJson as MethodsOut;
/** Demonstration answers for the name lookup; the service asks PubChem. */
const NAMES: Record<string, { cid: number; title: string; smiles: string; formula: string }> = {
  water: { cid: 962, title: "Water", smiles: "O", formula: "H2O" },
  acetaldehyde: { cid: 177, title: "Acetaldehyde", smiles: "CC=O", formula: "C2H4O" },
  oxirane: { cid: 6354, title: "Ethylene Oxide", smiles: "C1CO1", formula: "C2H4O" },
  "vinyl alcohol": { cid: 11583, title: "Vinyl alcohol", smiles: "C=CO", formula: "C2H4O" },
};
```

(c) In the constructor's `this.currentSettings = {...}` literal, add `name_lookup: true,` after the `notifications` entry. (d) In `patchSettings`, change `notifications: body.notifications ?? s.notifications };` to:

```ts
      notifications: body.notifications ?? s.notifications,
      name_lookup: body.name_lookup ?? s.name_lookup };
```

(e) After `setEmailPassword` and before `subscribe`, add:

```ts
  async methods(): Promise<MethodsOut> {
    this.ready();
    return structuredClone(METHODS);
  }

  /** The service builds structures with RDKit; the mock knows the demonstration molecules'
   * SMILES and reads XYZ text, and refuses everything else with the service's 422. */
  async prepareMolecule(body: PrepareIn): Promise<PreparedOut> {
    this.ready();
    let molecule: Molecule | null = null;
    if (body.format === "smiles") {
      const known = resultFor(body.text.trim());
      if (body.text.trim() === "O" || known !== "job-water") molecule = RESULTS[known]!.result.final_molecule ?? null;
    } else if (body.format === "xyz") {
      const rows = body.text.split(/\r?\n/).map((l) => l.trim().split(/\s+/))
        .filter((p) => p.length >= 4 && Number.isFinite(Number(p[1])));
      if (rows.length > 0) {
        molecule = { schema_version: 1, name: null, charge: body.charge ?? 0, multiplicity: 1, bonds: null,
          parent_hash: null, elements: rows.map((p) => p[0]!),
          coordinates_angstrom: rows.map((p) => [Number(p[1]), Number(p[2]), Number(p[3])] as [number, number, number]) };
      }
    }
    if (molecule === null) {
      throw new ApiError(422, "the mock API prepares only the demonstration molecules' SMILES " +
        "(O, CC=O, C=CO, C1CO1) and XYZ text; the service reads every format with RDKit");
    }
    molecule = { ...molecule, name: body.name ?? molecule.name ?? null };
    return { molecule, formula: hillFormula(molecule.elements),
      xyz: moleculeXyz(molecule, molecule.name ?? ""),
      warnings: body.format === "smiles"
        ? ["RDKit generated the 3D structure from the SMILES string; the calculation refines the geometry."] : [] };
  }

  async lookupName(name: string): Promise<NameLookupOut> {
    this.ready();
    if (!this.currentSettings.name_lookup) {
      throw new ApiError(409, "name lookup is turned off in the settings, so no name is sent to " +
        "PubChem; turn it on in the settings to look names up");
    }
    const query = name.trim().replace(/\s+/g, " ");
    const found = NAMES[query.toLowerCase()];
    if (!found) throw new ApiError(404, `PubChem has no compound named '${query}'`);
    return { query, ...found, charge: 0, url: `https://pubchem.ncbi.nlm.nih.gov/compound/${found.cid}`,
      attribution: `Structure from PubChem (National Library of Medicine), compound ${found.cid}` };
  }

  async startMode(): Promise<StartModeOut> {
    this.ready();
    return { mode: this.currentSettings.start_mode ?? "none", help: {
      none: "The service starts when a command or the workbench window needs it, and stops when the computer restarts.",
      login: "The service starts when you log in. No administrator rights are needed.",
      boot: "The service starts when the computer starts, before anyone logs in. Installing it needs administrator rights." } };
  }

  async setStartMode(mode: StartModeIn["mode"]): Promise<Settings> {
    this.ready();
    this.currentSettings = { ...this.currentSettings, start_mode: mode };
    return structuredClone(this.currentSettings);
  }

  async projectArchive(project: string): Promise<Blob> {
    this.ready();
    const p = this.findProject(project);
    const folder = p.path.split("/").pop() ?? "project";
    return new Blob([zipFiles({ [`${folder}/README.txt`]: "A demonstration archive from the mock API.\n" })],
      { type: "application/zip" });
  }

```

The mock's `targets()`, its `checked_at` and `checking` fields, its paged `jobs()` and `sets()` and its `startTargetCheck()` stay as Plan 4a has them.

- [ ] **Step 6: Edit `web/app/src/api/contract.test.ts`.** (a) Replace the helper `responseSchema` and the first lines of `expectValid` so that a file answer is checked by its content type:

```ts
/** The schema of an operation's success response; null for a response without a body, and
 * "binary" for a file such as the project archive. */
function responseSchema(op: Operation): object | null | "binary" {
  const { method, path, status, contentType } = OPERATIONS[op];
  const response = document.paths[path]?.[method]?.responses[String(status)];
  if (!response) throw new Error(`docs/api/openapi.json has no ${status} response for ${method} ${path}`);
  if (contentType !== undefined) {
    if (!response.content?.[contentType]) throw new Error(`${method} ${path} does not answer ${contentType}`);
    return "binary";
  }
  if (!response.content) return null;
  const schema = response.content["application/json"]?.schema;
  if (!schema) throw new Error(`the ${status} response of ${method} ${path} is not JSON`);
  return schema;
}
```

and begin `expectValid` with:

```ts
function expectValid(schema: object | null | "binary", value: unknown, label: string): void {
  if (schema === "binary") {
    expect(value, `${label} answers with a file`).toBeInstanceOf(Blob);
    return;
  }
```

keeping the rest of the function (the `schema === null` check and the Ajv validation). (b) In the `calls` record, after the `setEmailPassword` entry, add:

```ts
    methods: () => api.methods(),
    prepareMolecule: () => api.prepareMolecule({ format: "smiles", text: "CC=O", name: "acetaldehyde" }),
    lookupName: () => api.lookupName("acetaldehyde"),
    projectArchive: () => api.projectArchive("prj-thesis"),
    startMode: () => api.startMode(),
    setStartMode: () => api.setStartMode("login"),
```

- [ ] **Step 7: Edit `web/app/src/api/http.test.ts`.** In `CALLS`, after `rebuildIndex: (a) => a.rebuildIndex(), setEmailPassword: (a) => a.setEmailPassword("pw"),` add:

```ts
  methods: (a) => a.methods(), prepareMolecule: (a) => a.prepareMolecule({ format: "smiles", text: "O" }),
  lookupName: (a) => a.lookupName("water"), projectArchive: (a) => a.projectArchive("p"),
  startMode: (a) => a.startMode(), setStartMode: (a) => a.setStartMode("login"),
```

- [ ] **Step 8: Edit `web/app/scripts/make_mock_results.py`.** The mock shows what a demonstration against the service shows, so the script also writes the method list exactly as `GET /api/v1/methods` answers it. Add `from qchem_workbench.api.molecules import list_methods` to the imports (alphabetically, before `from qchem_workbench.chem.smiles import molecule_from_smiles`), change the docstring's first line, `Write the mock API's results: web/app/src/api/mock/results.json.`, to `Write the mock API's results and method list: web/app/src/api/mock/results.json and methods.json.`, and replace the last line of the `__main__` block, `print(f"wrote {len(data)} stub-engine results to {OUT}", file=sys.stderr)`, with:

```python
    # The method list exactly as GET /api/v1/methods answers it (api/molecules.py).
    methods = list_methods(ctx=None, who=None).model_dump(mode="json")
    (OUT.parent / "methods.json").write_text(json.dumps(methods, indent=2, sort_keys=True) + "\n",
                                             encoding="utf-8")
    print(f"wrote {len(data)} stub-engine results and the method list to {OUT.parent}", file=sys.stderr)
```

Run (in the repository root): `python -m uv run --extra app python web/app/scripts/make_mock_results.py`
Expected: writes `results.json` (unchanged) and `methods.json`.

Run (in `web/app`): `npx vitest run src/api`
Expected: PASS.

- [ ] **Commit**

```bash
git add web/app/src/api web/app/scripts/make_mock_results.py
git commit -m "Follow the extended API contract in the interface's port, adapters and mock"
```

---

### Task 6: Molecule input: structure files, the name lookup and the method list; project export and JCAMP-DX spectra

Complete the new-job form: read MOL, SDF, PDB and XYZ files through the service, look names up in PubChem with the notice beside the field (the opt-out in Settings is Task 8), and choose the method and basis set with each method's caveat notes. Add the project archive download and JCAMP-DX measured spectra.

**Files:**
- Create: `web/app/src/submit/MoleculeSources.tsx`, `MethodPicker.tsx`, `SketchDialog.tsx`, `sources.test.ts` (in `web/app/src/submit/`); `web/app/src/chem/jcamp.ts`, `jcamp.test.ts`
- Modify (edited in place): `web/app/src/submit/draft.ts`, `draft.test.ts`, `web/app/src/screens/SubmitScreen.tsx`, `ProjectScreen.tsx`, `web/app/src/ui/download.ts`, `web/app/src/results/SpectrumView.tsx`

**Interfaces:**
- Produces: `MoleculeSources({m, onChange})`, `formatOf(filename)`, `LOOKUP_NOTICE`; `MethodPicker(...)`, `deviceCaveat(method, task, device)`; `parseJcamp(text) -> JcampSpectrum`, `tokenize(line)`; `downloadBlob(filename, blob)`; `Draft.method`, `Draft.basis`, `DraftMolecule.origin`.

- [ ] **Step 1: Write the failing tests.** The JCAMP-DX tests use literal tables in the 4.24 compressed forms (SQZ, DIF and DUP).

Create `web/app/src/chem/jcamp.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { parseJcamp, tokenize } from "./jcamp";

describe("JCAMP-DX spectra", () => {
  it("reads the compressed characters of JCAMP-DX 4.24", () => {
    expect(tokenize("100@A1%J2T").map((t) => `${t.kind}:${t.value}`))
      .toEqual(["abs:100", "abs:0", "abs:11", "dif:0", "dif:12", "dup:2"]);
  });

  it("reads an uncompressed (AFFN) table with its factors and transmittance units", () => {
    const s = parseJcamp(["##TITLE=test", "##JCAMP-DX=4.24", "##XUNITS=1/CM", "##YUNITS=TRANSMITTANCE",
      "##XFACTOR=1", "##YFACTOR=0.5", "##FIRSTX=4000", "##LASTX=3997", "##NPOINTS=4",
      "##XYDATA=(X++(Y..Y))", "4000 190 188", "3998 186 184", "##END="].join("\n"));
    expect(s).toEqual({ title: "test", x: [4000, 3999, 3998, 3997], y: [95, 94, 93, 92], kind: "transmittance" });
  });

  it("reads a DIF/DUP compressed table and drops each line's repeated check value", () => {
    // Values 10, 11, 12, 12, 12, 13 written as SQZ starts, DIF steps and a DUP count, over three
    // lines; the second and third lines start with the previous line's last value as a check.
    const s = parseJcamp(["##TITLE=difdup", "##XUNITS=1/CM", "##YUNITS=ABSORBANCE", "##FIRSTX=1000",
      "##LASTX=1005", "##NPOINTS=6", "##XYDATA=(X++(Y..Y))", "1000A0JJ", "1002A2%T", "1004A2J", "##END="].join("\n"));
    expect(s.y).toEqual([10, 11, 12, 12, 12, 13]);
    expect(s.kind).toBe("absorbance");
  });

  it("reads a peak table as x,y pairs", () => {
    expect(parseJcamp("##TITLE=p\n##XUNITS=1/CM\n##PEAK TABLE=(XY..XY)\n1715,0.9 2970,0.3\n##END=").x)
      .toEqual([1715, 2970]);
  });

  it("refuses a spectrum whose x axis is not in wavenumbers", () => {
    expect(() => parseJcamp("##XUNITS=MICROMETERS\n##PEAK TABLE=(XY..XY)\n5.8,1\n##END="))
      .toThrow("the x axis is in MICROMETERS, and the comparison needs wavenumbers in 1/cm");
  });
});
```

Create `web/app/src/submit/sources.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import methods from "../api/mock/methods.json";
import { MockWorkbench } from "../api/mock/mockApi";
import { crc32 } from "../api/mock/zip";
import type { MethodsOut } from "../api/types";
import { deviceCaveat } from "./MethodPicker";
import { formatOf } from "./MoleculeSources";
import { isSketchMessage, molfileAtoms } from "./SketchDialog";

const LIST = methods as MethodsOut;
const method = (name: string) => LIST.methods.find((m) => m.name === name)!;
const clock = { now: () => Date.parse("2026-11-24T09:00:00Z") };

describe("molecule sources", () => {
  it("reads XYZ, MOL, SDF and PDB files and nothing else", () => {
    expect(["w.xyz", "a.MOL", "b.sdf", "c.sd", "d.pdb", "e.cif"].map(formatOf))
      .toEqual(["xyz", "mol", "sdf", "sdf", "pdb", null]);
  });

  it("counts the atoms on a MOL block's counts line, so an empty drawing is refused", () => {
    const empty = "\n  -INDIGO-\n\n  0  0  0  0  0  0  0  0  0  0999 V2000\nM  END\n";
    const three = "\n  -INDIGO-\n\n  3  2  0  0  0  0  0  0  0  0999 V2000\n";
    expect([molfileAtoms(empty), molfileAtoms(three)]).toEqual([0, 3]);
  });

  it("hears only the sketcher's three messages", () => {
    expect(isSketchMessage({ type: "qcw:molfile", molfile: "x" })).toBe(true);
    expect(isSketchMessage({ type: "qcw:molfile", molfile: 3 })).toBe(false);
    expect(isSketchMessage({ type: "other" })).toBe(false);
  });
});

describe("the method list", () => {
  it("warns that a CPU optimisation with ωB97X-V needs the GPU", () => {
    expect(deviceCaveat(method("wb97x-v"), "opt", "cpu")).toMatch(/^ωB97X-V has no CPU gradients/);
    expect(deviceCaveat(method("wb97x-v"), "single-point", "cpu")).toBeNull();
  });

  it("warns that r2SCAN-3c runs on the CPU only", () => {
    expect(deviceCaveat(method("r2scan-3c"), "opt-freq", "gpu")).toBe(
      "r2SCAN-3c runs on the CPU only for now, so the service refuses a GPU request for it.");
  });
});

describe("the mock's name lookup and archive", () => {
  it("sends no name anywhere while lookup is off, and says so", async () => {
    const api = new MockWorkbench({ clock });
    await api.patchSettings({ name_lookup: false });
    await expect(api.lookupName("acetaldehyde")).rejects.toMatchObject({ status: 409 });
  });

  it("writes ZIP entries with the standard CRC-32", () => {
    expect(crc32(new TextEncoder().encode("123456789"))).toBe(0xcbf43926);
  });
});
```

Run (in `web/app`): `npx vitest run src/chem/jcamp.test.ts src/submit/sources.test.ts`
Expected: FAIL: the modules do not exist.

Create `web/app/src/chem/jcamp.ts`:

```ts
// A reader for infrared spectra in JCAMP-DX 4.24 (McDonald and Wilks, Appl. Spectrosc. 1988, 42,
// 151), the format of the NIST Chemistry WebBook's IR spectra and of many instruments' exports.
// It reads ##XYDATA=(X++(Y..Y)) tables in plain numbers (AFFN) and in the compressed ASDF forms
// (SQZ, DIF and DUP characters), and ##PEAK TABLE=(XY..XY) lists.
import type { TraceKind } from "./spectrum";

export interface JcampSpectrum {
  title: string;
  x: number[]; // cm-1
  y: number[];
  kind: TraceKind;
}

const SQZ: Record<string, number> = { "@": 0, A: 1, B: 2, C: 3, D: 4, E: 5, F: 6, G: 7, H: 8, I: 9,
  a: -1, b: -2, c: -3, d: -4, e: -5, f: -6, g: -7, h: -8, i: -9 };
const DIF: Record<string, number> = { "%": 0, J: 1, K: 2, L: 3, M: 4, N: 5, O: 6, P: 7, Q: 8, R: 9,
  j: -1, k: -2, l: -3, m: -4, n: -5, o: -6, p: -7, q: -8, r: -9 };
const DUP: Record<string, number> = { S: 1, T: 2, U: 3, V: 4, W: 5, X: 6, Y: 7, Z: 8, s: 9 };

type Token = { kind: "abs" | "dif" | "dup"; value: number };

/** Split one line of an ASDF or AFFN table into tokens. */
export function tokenize(line: string): Token[] {
  const tokens: Token[] = [];
  const re = /([@A-Ia-i])(\d*)|([%J-Rj-r])(\d*)|([S-Zs])(\d*)|([+-]?\d+\.?\d*(?:[Ee][+-]?\d+)?)|([+-]?\.\d+)/g;
  for (const m of line.matchAll(re)) {
    if (m[1] !== undefined) tokens.push({ kind: "abs", value: Number(`${SQZ[m[1]]! < 0 ? "-" : ""}${Math.abs(SQZ[m[1]]!)}${m[2]}`) });
    else if (m[3] !== undefined) tokens.push({ kind: "dif", value: Number(`${DIF[m[3]]! < 0 ? "-" : ""}${Math.abs(DIF[m[3]]!)}${m[4]}`) });
    else if (m[5] !== undefined) tokens.push({ kind: "dup", value: Number(`${DUP[m[5]]}${m[6]}`) });
    else tokens.push({ kind: "abs", value: Number(m[7] ?? m[8]) });
  }
  return tokens;
}

/** The y values of one table line, after its leading x value; `last` carries a DIF line's start. */
function lineValues(tokens: Token[]): number[] {
  const values: number[] = [];
  let lastToken: Token | null = null;
  for (const t of tokens) {
    if (t.kind === "abs") values.push(t.value);
    else if (t.kind === "dif") values.push(values[values.length - 1]! + t.value);
    else {
      const repeat = lastToken?.kind === "dif" ? lastToken.value : null;
      for (let i = 1; i < t.value; i++) {
        values.push(repeat === null ? values[values.length - 1]! : values[values.length - 1]! + repeat);
      }
    }
    if (t.kind !== "dup") lastToken = t;
  }
  return values;
}

export function parseJcamp(text: string): JcampSpectrum {
  const labels = new Map<string, string>();
  const tableLines: string[] = [];
  let table: "xydata" | "peaks" | null = null;
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.replace(/\$\$.*$/, "").trim();
    const label = /^##([^=]+)=(.*)$/.exec(line);
    if (label) {
      const key = label[1]!.toUpperCase().replace(/[\s\-/_]/g, "");
      table = key === "XYDATA" ? "xydata" : key === "PEAKTABLE" || key === "XYPOINTS" ? "peaks" : null;
      if (!labels.has(key)) labels.set(key, label[2]!.trim());
      continue;
    }
    if (table !== null && line !== "") tableLines.push(line);
  }
  if (tableLines.length === 0) throw new Error("the file has no ##XYDATA or ##PEAK TABLE data");
  const num = (key: string, fallback: number) => {
    const v = Number(labels.get(key));
    return Number.isFinite(v) && labels.has(key) ? v : fallback;
  };
  const xFactor = num("XFACTOR", 1);
  const yFactor = num("YFACTOR", 1);
  let x: number[] = [];
  let y: number[] = [];
  const form = (labels.get("XYDATA") ?? "").replace(/\s/g, "").toUpperCase();
  if (form.startsWith("(X++(Y..Y))")) {
    const firstX = num("FIRSTX", NaN);
    const lastX = num("LASTX", NaN);
    const points = num("NPOINTS", NaN);
    const raw: number[] = [];
    let previousLast: number | null = null;
    for (const line of tableLines) {
      const tokens = tokenize(line);
      const values = lineValues(tokens.slice(1));
      // A DIF line repeats the previous line's last value as its first, as a check.
      if (previousLast !== null && tokens[1]?.kind === "abs" && values[0] === previousLast &&
          tableLines.length > 1 && /[%J-Rj-r]/.test(line)) {
        values.shift();
      }
      raw.push(...values);
      previousLast = values[values.length - 1] ?? previousLast;
    }
    const n = Number.isFinite(points) ? Math.min(points, raw.length) : raw.length;
    const step = n > 1 ? (lastX - firstX) / (n - 1) : 0;
    x = Array.from({ length: n }, (_, i) => firstX + i * step);
    y = raw.slice(0, n).map((v) => v * yFactor);
  } else {
    for (const line of tableLines) {
      const nums = line.split(/[\s,;]+/).filter(Boolean).map(Number);
      for (let i = 0; i + 1 < nums.length; i += 2) {
        x.push(nums[i]! * xFactor);
        y.push(nums[i + 1]! * yFactor);
      }
    }
  }
  const xUnits = (labels.get("XUNITS") ?? "1/CM").toUpperCase();
  if (!/1\/CM|CM-1|WAVENUMBER/.test(xUnits)) {
    throw new Error(`the x axis is in ${labels.get("XUNITS")}, and the comparison needs wavenumbers in 1/cm`);
  }
  const yUnits = (labels.get("YUNITS") ?? "").toUpperCase();
  return { title: labels.get("TITLE") ?? "", x, y, kind: yUnits.includes("TRANSMITTANCE") ? "transmittance" : "absorbance" };
}
```

Create `web/app/src/submit/MethodPicker.tsx`:

```tsx
// The method and basis set, with each method's plain-language caveats beside the choice (spec
// section 4, chemistry defaults: "let them choose with notes about the caveats"). The list and
// its notes come from the service (GET /api/v1/methods), so the interface never keeps its own
// copy. Leaving the choice at "Default" lets the service apply its provisional default.
import { useQuery } from "@tanstack/react-query";
import { useId } from "react";
import type { MethodOut, MethodsOut } from "../api/types";
import { useApi } from "../app/api-context";
import { ErrorNote } from "../ui/Badges";
import type { Task } from "./jobInput";

/** A caveat about running `method` for `task` on `device`, or null. */
export function deviceCaveat(method: MethodOut, task: Task, device: "auto" | "cpu" | "gpu"): string | null {
  const needsGradients = task !== "single-point";
  if (needsGradients && !method.cpu_gradients && device === "cpu") {
    return `${method.display} has no CPU gradients in this engine, so this task needs a usable NVIDIA GPU; ` +
      "choose the automatic device or the GPU, or a method such as ωB97X-3c.";
  }
  if (!method.gpu_enabled && device === "gpu") {
    return `${method.display} runs on the CPU only for now, so the service refuses a GPU request for it.`;
  }
  return null;
}

export function methodLabel(m: MethodOut, list: MethodsOut): string {
  return m.name === list.default_method ? `${m.display} (default, provisional)` : m.display;
}

export function MethodPicker({ method, basis, task, device, onChange }: {
  method: string | null; basis: string | null; task: Task; device: "auto" | "cpu" | "gpu";
  onChange: (v: { method: string | null; basis: string | null }) => void;
}) {
  const api = useApi();
  const ids = { method: useId(), basis: useId(), bases: useId() };
  const list = useQuery({ queryKey: ["methods"], queryFn: () => api.methods(), staleTime: Infinity });
  if (!list.data) return <ErrorNote error={list.error} />;
  const chosen = list.data.methods.find((m) => m.name === (method ?? list.data.default_method));
  const caveat = chosen ? deviceCaveat(chosen, task, device) : null;
  return (
    <div className="method-picker">
      <label className="field" htmlFor={ids.method}><span>Method</span>
        <select id={ids.method} value={method ?? ""} onChange={(e) => onChange({ method: e.target.value || null, basis: null })}>
          <option value="">Default: {list.data.methods.find((m) => m.name === list.data.default_method)?.display} (provisional)</option>
          {list.data.methods.map((m) => <option key={m.name} value={m.name}>{methodLabel(m, list.data)}</option>)}
        </select></label>
      {chosen && <p className="hint">{chosen.notes}</p>}
      {list.data.default_method_provisional && method === null && (
        <p className="note provisional">The default method is provisional until a chemist reviews it. Source: {list.data.default_method_source}</p>
      )}
      {chosen && (chosen.basis_fixed ? (
        <p className="hint">Basis set: {list.data.bases.find((b) => b.name === chosen.default_basis)?.display ?? chosen.default_basis}, which
          the method defines.</p>
      ) : (
        <label className="field" htmlFor={ids.basis}><span>Basis set</span>
          <input id={ids.basis} list={ids.bases} value={basis ?? ""} placeholder={`default: ${chosen.default_basis}`}
            onChange={(e) => onChange({ method, basis: e.target.value.trim() || null })} />
          <datalist id={ids.bases}>{list.data.bases.map((b) => <option key={b.name} value={b.name}>{b.display}</option>)}</datalist>
        </label>
      ))}
      {caveat && <p className="marking tone-warning" role="note">{caveat}</p>}
    </div>
  );
}
```

Create `web/app/src/submit/MoleculeSources.tsx`:

```tsx
// The ways a molecule gets into the new-job form besides typed SMILES and XYZ (spec section 4):
// a structure file read by RDKit on this computer, a 2D sketch, and a name looked up in PubChem.
// The lookup is the only one that sends anything off this computer, and the form says so
// beside the name field.
import { useMutation, useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";
import type { PrepareIn } from "../api/types";
import { useApi } from "../app/api-context";
import { ErrorNote } from "../ui/Badges";
import type { DraftMolecule } from "./draft";
import { SketchDialog } from "./SketchDialog";

export const FILE_FORMATS: Record<string, PrepareIn["format"]> = {
  xyz: "xyz", mol: "mol", sdf: "sdf", sd: "sdf", pdb: "pdb", ent: "pdb",
};

export const LOOKUP_NOTICE = "Looking a name up sends the name you type to PubChem, a service of " +
  "the US National Library of Medicine, to find its structure. SMILES strings, sketches and " +
  "structure files stay on this computer. You can turn name lookup off in Settings.";

/** The format of a structure file from its name, or null when RDKit cannot read it. */
export function formatOf(filename: string): PrepareIn["format"] | null {
  const ext = filename.toLowerCase().split(".").pop() ?? "";
  return FILE_FORMATS[ext] ?? null;
}

export function MoleculeSources({ m, onChange }: { m: DraftMolecule; onChange: (m: DraftMolecule) => void }) {
  const api = useApi();
  const ids = { name: useId() };
  const [query, setQuery] = useState("");
  const [sketching, setSketching] = useState(false);
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api.settings() });
  const lookupOn = settings.data?.name_lookup !== false;
  const prepare = useMutation({ mutationFn: (body: PrepareIn) => api.prepareMolecule(body),
    onSuccess: (p, body) => onChange({ ...m, kind: "xyz", text: p.xyz, name: m.name || (body.name ?? ""),
      charge: String(p.molecule.charge ?? 0), origin: `${p.formula}; ${p.warnings.join(" ")}`.trim() }) });
  const lookup = useMutation({ mutationFn: (q: string) => api.lookupName(q),
    onSuccess: (r) => onChange({ ...m, kind: "smiles", text: r.smiles, name: m.name || r.title,
      charge: "", origin: `${r.title} (${r.formula}). ${r.attribution}: ${r.url}` }) });
  const readFile = async (file: File) => {
    const format = formatOf(file.name);
    if (format === null) {
      prepare.reset();
      onChange({ ...m, origin: `${file.name}: the workbench reads XYZ, MOL, SDF and PDB files` });
      return;
    }
    prepare.mutate({ format, text: await file.text(), name: m.name || file.name.replace(/\.[^.]+$/, "") });
  };
  return (
    <div className="sources">
      <label>Read a structure file (XYZ, MOL, SDF or PDB) <input type="file" accept=".xyz,.mol,.sdf,.sd,.pdb,.ent"
        onChange={(e) => { const f = e.target.files?.[0]; if (f) void readFile(f); }} /></label>{" "}
      <button type="button" onClick={() => setSketching(true)}>Draw it</button>
      <div className="lookup">
        <label htmlFor={ids.name}>Look up a name</label>{" "}
        <input id={ids.name} value={query} onChange={(e) => setQuery(e.target.value)} disabled={!lookupOn}
          placeholder="for example, acetaldehyde" />{" "}
        <button type="button" disabled={!lookupOn || query.trim() === "" || lookup.isPending}
          onClick={() => lookup.mutate(query)}>Look up in PubChem</button>
        <p className="hint" role="note">{lookupOn ? LOOKUP_NOTICE
          : "Name lookup is turned off in Settings, so no name is sent to PubChem."}</p>
      </div>
      {m.origin && <p className="hint">{m.origin}</p>}
      <ErrorNote error={prepare.error ?? lookup.error} />
      {sketching && (
        <SketchDialog onClose={() => setSketching(false)}
          onUse={(molfile) => { setSketching(false); prepare.mutate({ format: "mol", text: molfile, name: m.name || null }); }} />
      )}
    </div>
  );
}
```

Create `web/app/src/submit/SketchDialog.tsx`: Task 7 adds the sketcher page this dialog opens; until then the Draw button opens an empty frame.

```tsx
// The 2D sketcher (Ketcher) in a sandboxed frame. Ketcher needs 'unsafe-eval', inline styles
// and WebAssembly, which the main page's Content-Security-Policy refuses. The service serves
// sketcher.html with its own, wider policy, and the frame's sandbox gives it an opaque origin,
// so the sketcher cannot read this page, its cookie or the session key. The two talk only by
// postMessage: the frame says "qcw:ready", the page asks "qcw:get", and the frame answers
// "qcw:molfile" with the drawing as a MOL block.
import { useEffect, useRef, useState } from "react";

export type SketchMessage =
  | { type: "qcw:ready" }
  | { type: "qcw:molfile"; molfile: string }
  | { type: "qcw:error"; message: string };

export function isSketchMessage(data: unknown): data is SketchMessage {
  const d = data as { type?: unknown; molfile?: unknown; message?: unknown } | null;
  return !!d && (d.type === "qcw:ready" || (d.type === "qcw:molfile" && typeof d.molfile === "string")
    || (d.type === "qcw:error" && typeof d.message === "string"));
}

/** The atom count on a MOL block's counts line (its fourth line), or 0 when it has none. */
export function molfileAtoms(molfile: string): number {
  const counts = molfile.split(/\r?\n/)[3] ?? "";
  const n = Number(counts.slice(0, 3));
  return Number.isFinite(n) ? n : 0;
}

export function SketchDialog({ onUse, onClose }: { onUse: (molfile: string) => void; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const frame = useRef<HTMLIFrameElement>(null);
  const [ready, setReady] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    dialog.current?.showModal();
    const listen = (event: MessageEvent) => {
      // Only the sketcher's own frame is heard; its origin is "null" because of the sandbox.
      if (event.source !== frame.current?.contentWindow || !isSketchMessage(event.data)) return;
      if (event.data.type === "qcw:ready") setReady(true);
      else if (event.data.type === "qcw:error") setProblem(event.data.message);
      else if (molfileAtoms(event.data.molfile) === 0) {
        setProblem("The drawing is empty. Draw a molecule, then choose Use this structure.");
      } else onUse(event.data.molfile);
    };
    window.addEventListener("message", listen);
    return () => window.removeEventListener("message", listen);
  }, [onUse]);
  return (
    <dialog ref={dialog} className="dialog sketch" onClose={onClose} aria-labelledby="sketch-title">
      <h2 id="sketch-title">Draw the molecule</h2>
      <p className="hint">The drawing stays on this computer. The workbench adds hydrogens and builds a 3D
        structure from it with RDKit.</p>
      <iframe ref={frame} title="2D sketcher" src="sketcher.html" sandbox="allow-scripts" />
      {!ready && <p role="status">Loading the sketcher...</p>}
      {problem && <p className="marking tone-warning" role="alert">{problem}</p>}
      <p>
        <button type="button" className="primary" disabled={!ready}
          onClick={() => { setProblem(null); frame.current?.contentWindow?.postMessage({ type: "qcw:get" }, "*"); }}>
          Use this structure</button>{" "}
        <button type="button" onClick={() => dialog.current?.close()}>Cancel</button>
      </p>
    </dialog>
  );
}
```

- [ ] **Step 2: Edit the changed screens and helpers.** Each edit applies to the Plan 4a file as merged. Open the file first and keep everything the edit does not name: Plan 4a's `Pager` and page sizes, its target choice by `config.kind === "stub"`, its delayed `revokeObjectURL` and its stand-in labelling stay as they are. The settings form (name-lookup control) is edited in Task 8.

**`web/app/src/submit/draft.ts`.** (a) In `DraftMolecule`, after the `charge` line, add:

```ts
  /** Where the structure came from, shown under it: a file, a sketch or a PubChem lookup. */
  origin?: string;
```

(b) In `Draft`, after `task: Task;`, add:

```ts
  /** null leaves the method or basis set to the service's provisional defaults. */
  method: string | null;
  basis: string | null;
```

(c) In `toSubmission`, change `buildJobInput({ task: d.task, method: null, basis: null }, molecules)` to `buildJobInput({ task: d.task, method: d.method, basis: d.basis }, molecules)`.

**`web/app/src/submit/draft.test.ts`.** In the `draft` helper, after `task: "opt-freq",` add `method: null, basis: null,`.

**`web/app/src/ui/download.ts`.** Replace the file with:

```ts
/** Offer `text` to the browser as a file download. */
export function downloadText(filename: string, text: string, type = "text/plain"): void {
  downloadBlob(filename, new Blob([text], { type: `${type};charset=utf-8` }));
}

/** Offer a file the service sent, such as a project archive, as a download. */
export function downloadBlob(filename: string, blob: Blob): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  // Safari and older Firefox cancel the download if the URL is revoked at once.
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
```

**`web/app/src/screens/SubmitScreen.tsx`.** (a) Replace the header comment with:

```tsx
// New job (spec section 2, jobs 1 to 3; molecule input and scheduling in section 4). Molecules
// come in as SMILES or XYZ text, a structure file, a sketch or a PubChem name lookup; the service
// builds 3D structures with RDKit. The method list and its caveat notes come from the service.
```

(b) After `import { Pager } from "../ui/Pager";` add:

```tsx
import { MethodPicker } from "../submit/MethodPicker";
import { MoleculeSources } from "../submit/MoleculeSources";
```

(c) In `MoleculeRow`, replace `<p className="hint">SMILES and XYZ files are read on this computer; nothing is sent elsewhere.</p>` with `<MoleculeSources m={m} onChange={onChange} />`.

(d) In the initial `Draft` of `SubmitScreen`, add `method: null, basis: null,` before `target: "",`.

(e) Replace the paragraph `<p className="note provisional">Method and basis set: the workbench default, ...</p>` with:

```tsx
            <MethodPicker method={d.method} basis={d.basis} task={d.task} device={d.device}
              onChange={(v) => setD({ ...d, ...v })} />
```

**`web/app/src/screens/ProjectScreen.tsx`.** (a) Change the first import to `import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";` and add `import { downloadBlob } from "../ui/download";` after the `ErrorNote` import. (b) After the `sets` query add:

```tsx
  const archive = useMutation({ mutationFn: () => api.projectArchive(projectId),
    onSuccess: (blob) => downloadBlob(`${project.data?.path.split(/[\\/]/).pop() ?? "project"}.zip`, blob) });
```

(c) In the `actions` div, after the "New job in this project" link, add:

```tsx
            <button type="button" onClick={() => archive.mutate()} disabled={archive.isPending}>Export the project (ZIP)</button>
```

(d) After the line `{p && <p className="hint mono">{p.path}</p>}` add:

```tsx
        <p className="hint">The archive holds the project folder as it is (inputs, results, provenance and raw
          engine output) with the methods paragraph of every result, for sharing with a group.</p>
        <ErrorNote error={archive.error} />
```

**`web/app/src/results/SpectrumView.tsx`.** (a) After `import { isStub } from "../chem/stub";` add `import { parseJcamp } from "../chem/jcamp";`. (b) In `loadTrace`, replace

```ts
      const data = parseSpectrum(await file.text(), traceKind);
      setTrace({ ...data, name: file.name });
```

with:

```ts
      const text = await file.text();
      if (/\.(jdx|dx|jcamp)$/i.test(file.name) || text.trimStart().startsWith("##")) {
        // JCAMP-DX states its own units; scale it to 0..1 the same way as a two-column file.
        const j = parseJcamp(text);
        const rows = j.x.map((x, i) => `${x} ${j.y[i]}`).join("\n");
        setTraceKind(j.kind);
        setTrace({ ...parseSpectrum(rows, j.kind), name: j.title ? `${file.name} (${j.title})` : file.name });
      } else {
        setTrace({ ...parseSpectrum(text, traceKind), name: file.name });
      }
```

(c) Change the legend to `Measured spectrum file (JCAMP-DX, or two columns: wavenumber, value)` and the file input's `accept` to `.jdx,.dx,.jcamp,.csv,.txt,.tsv,.dat`.


Run (in `web/app`): `npx vitest run`
Expected: PASS.

Run (in `web/app`): `npm run typecheck`
Expected: No output, exit code 0.

- [ ] **Commit**

```bash
git add web/app/src
git commit -m "Add structure files, the PubChem lookup with its notice, the method list with caveat notes, project export and JCAMP-DX spectra to the interface"
```

---

### Task 7: The 2D sketcher (Ketcher) in a sandboxed frame

Add Ketcher as its own page, opened in a frame sandboxed to an opaque origin, so its wider page policy never applies to the interface and it cannot read the session key; the drawing comes back as a MOL block that the service prepares.

**Files:**
- Create: `web/app/sketcher.html`, `web/app/src/sketcher/main.tsx`, `storage-shim.ts`, `sketcher.css` (in `web/app/src/sketcher/`)
- Modify: `web/app/package.json`, `web/package.json` (overrides), `web/licence-exceptions.json`, `web/app/vite.config.ts`, `web/app/src/invariants/invariants.test.tsx`, `docs/decisions.md`

**Interfaces:**
- Consumes: `SketchDialog` (Task 6), the sketcher policy served by `webapp.py` (Task 1).
- Produces: the page `sketcher.html` and its messages `qcw:ready`, `qcw:get`, `qcw:molfile`, `qcw:error`.

- [ ] **Step 1: Read the licences.** Ketcher's packages (`ketcher-react`, `ketcher-standalone`, `ketcher-core` 3.21.0) are Apache-2.0 ([LICENSE](https://github.com/epam/ketcher/blob/master/LICENSE), copyright 2021 EPAM Systems), and Indigo, which `ketcher-standalone` runs as WebAssembly (`indigo-ketcher` 1.49.0), is Apache-2.0 ([LICENSE](https://github.com/epam/Indigo/blob/master/LICENSE)). The npm `events` package 3.3.0, which stands in for Node's events module, is MIT ([LICENSE](https://github.com/browserify/events/blob/main/LICENSE)). Confirm each; stop if any differs.

- [ ] **Step 2: Install, pin one React, and record the reviewed exceptions.** Add `"overrides": { "react": "19.3.1", "react-dom": "19.3.1" }` to `web/package.json`; without it npm gives Ketcher's peers React 18 and the sketcher breaks. Then run, in `web/app`: `npm install --save-exact ketcher-react@3.21.0 ketcher-standalone@3.21.0 ketcher-core@3.21.0 events@3.3.0`. If an earlier install left React 18 in `web/node_modules`, delete `web/node_modules` and `web/package-lock.json` and run `npm install` in `web/` again. Replace `web/licence-exceptions.json` with:

Create `web/licence-exceptions.json`:

```json
{
  "isbot@5.2.4": "Unlicense, a public-domain dedication (https://github.com/omrilotan/isbot/blob/main/LICENSE, read 2026-11-24); TanStack Router uses it to recognise crawlers",
  "asap@1.0.0": "MIT, read from LICENSE.md at https://github.com/kriskowal/asap and in the package on 2026-11-24; the lockfile records none (Ketcher, through font-face-observer and promise)",
  "eve-raphael@0.5.0": "Apache-2.0, read from https://github.com/tomasAlabes/eve/blob/master/LICENSE and the package on 2026-11-24; the lockfile records none (Ketcher, through raphael)",
  "font-face-observer@1.0.0": "BSD-2-Clause, read from https://github.com/cymen/font-face-observer/blob/master/LICENSE on 2026-11-24; the package declares only 'BSD' (Ketcher)",
  "robust-predicates@3.0.3": "Unlicense, read from https://github.com/mourner/robust-predicates/blob/main/LICENSE on 2026-11-24 (Ketcher, through d3-delaunay)"
}
```

Run (in `web`): `npm run check-licences`
Expected: `Every licence is within the policy.` (509 packages checked on 2026-11-25). If npm resolved other versions of the excepted packages, read their licences again and change the keys.

- [ ] **Step 3: Write the sketcher page.** The storage shim loads before Ketcher, which reads `localStorage` at start; the sandbox refuses real storage.

Create `web/app/sketcher.html`:

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>Sketcher</title>
  </head>
  <body>
    <div id="sketcher"></div>
    <script type="module" src="/src/sketcher/main.tsx"></script>
  </body>
</html>
```

Create `web/app/src/sketcher/storage-shim.ts`:

```ts
// The sketcher runs in a sandboxed frame with an opaque origin, where the browser refuses
// localStorage and sessionStorage. Ketcher keeps its own preferences there, so it gets an
// in-memory store that lasts as long as the frame.
class MemoryStorage implements Storage {
  private items = new Map<string, string>();
  get length() { return this.items.size; }
  clear() { this.items.clear(); }
  getItem(key: string) { return this.items.get(key) ?? null; }
  key(index: number) { return [...this.items.keys()][index] ?? null; }
  removeItem(key: string) { this.items.delete(key); }
  setItem(key: string, value: string) { this.items.set(key, String(value)); }
}
for (const name of ["localStorage", "sessionStorage"] as const) {
  try {
    void window[name].length;
  } catch {
    Object.defineProperty(window, name, { value: new MemoryStorage(), configurable: true });
  }
}
export {};
```

Create `web/app/src/sketcher/main.tsx`:

```tsx
// The 2D sketcher page, sketcher.html, which the new-job form opens in a sandboxed frame
// (src/submit/SketchDialog.tsx). It answers the parent's "qcw:get" with the drawing as a MOL
// block and talks to nothing else. The storage shim must load before Ketcher, which reads
// localStorage when it starts.
import "./storage-shim";
import { Editor } from "ketcher-react";
import { StandaloneStructServiceProvider } from "ketcher-standalone";
import { createRoot } from "react-dom/client";
import "ketcher-react/dist/index.css";
import "./sketcher.css";

const provider = new StandaloneStructServiceProvider();

function reply(message: object): void {
  window.parent.postMessage(message, "*"); // the parent's origin is checked by the parent
}

createRoot(document.getElementById("sketcher")!).render(
  <Editor staticResourcesUrl="" structServiceProvider={provider as never}
    errorHandler={(message) => reply({ type: "qcw:error", message: String(message) })}
    onInit={(ketcher) => {
      window.addEventListener("message", (event) => {
        if (event.source !== window.parent || (event.data as { type?: unknown })?.type !== "qcw:get") return;
        ketcher.getMolfile().then((molfile) => reply({ type: "qcw:molfile", molfile }),
          (error: unknown) => reply({ type: "qcw:error", message: String(error) }));
      });
      reply({ type: "qcw:ready" });
    }} />,
);
```

Create `web/app/src/sketcher/sketcher.css`:

```css
html, body, #sketcher { margin: 0; height: 100%; }
```

The interface's invariant about the session key now leaves out the sketcher page, which has no session and gives Ketcher an in-memory store. In `web/app/src/invariants/invariants.test.tsx` (Plan 4a's file; keep its other tests), replace the last line of the test "The session key is read in one place and never stored outside sessionStorage", `expect(files.filter((f) => readFileSync(f, "utf8").includes("localStorage"))).toEqual([]);`, with:

```tsx
    // The sketcher page (src/sketcher) runs in a sandboxed frame with an opaque origin and no
    // session; its storage shim gives Ketcher an in-memory localStorage.
    const interfaceFiles = files.filter((f) => !f.replace(/\\/g, "/").includes("/src/sketcher/"));
    expect(interfaceFiles.filter((f) => readFileSync(f, "utf8").includes("localStorage"))).toEqual([]);
```

- [ ] **Step 4: Build both pages.** In `web/app/vite.config.ts` (the file Task 1 gave `host: "127.0.0.1"`), replace the line `build: { outDir: "dist", sourcemap: false },` with the block below. `sourcemap` stays `false`, as Plan 4a's final review set it.

```ts
  // Ketcher uses Node's "events" module and reads process.env and global; the npm "events"
  // package and these definitions stand in for them in the browser.
  resolve: { alias: { events: "events/events.js" } },
  define: { "process.env": "{}", global: "globalThis" },
  build: {
    outDir: "dist",
    sourcemap: false,
    chunkSizeWarningLimit: 40_000, // the sketcher's chunk carries Indigo's WebAssembly (about 29 MB)
    rollupOptions: { input: { main: "index.html", sketcher: "sketcher.html" } },
  },
```

Run (in `web/app`): `npx vitest run`
Expected: PASS.

Run (in `web`): `npm run build`
Expected: Vite writes `dist/index.html` and `dist/sketcher.html`; the sketcher's chunk is about 29 MB and the main page does not load it; `bundle check passed`.

- [ ] **Step 5: Check it in a browser against the service.** Start the service with the new bundle, open the new-job form and choose Draw it: Ketcher loads in the frame, a drawn acetaldehyde comes back through the service as a 3D structure with seven atoms, and the browser console shows no policy violations. (On 2026-11-24 this was checked in Chromium with the bundle served by `webapp.py`'s router and its two policies: the sandboxed frame's origin read `"null"`, and it returned a MOL block.)

- [ ] **Step 6: Record the decisions.** Append the section "Decisions to record" below the tasks to `docs/decisions.md`.

- [ ] **Commit**

```bash
git add web/package.json web/package-lock.json web/licence-exceptions.json web/app docs/decisions.md
git commit -m "Add Ketcher as a 2D sketcher on its own page in a sandboxed frame, with its licences reviewed"
```

---

### Task 8: Start at login and the name-lookup setting in the interface

Let the researcher choose how the service starts, with each choice's caveats, and turn the PubChem name lookup on or off. Remote compute targets, their login prompts and the connection bar's remote chips belong to Plan 3 (its Tasks 15 and 16, which add `RemoteTargets.tsx` and the `LoginPrompts` dialog); this task leaves `connection.ts`, `LiveProvider.tsx`, `ConnectionBar.tsx`, `Layout.tsx` and `TargetsScreen.tsx` as Plan 4a has them.

**Files:**
- Create: `web/app/src/screens/StartMode.tsx`
- Modify: `web/app/src/screens/SettingsScreen.tsx`, `web/app/src/screens/SettingsScreen.test.tsx`

**Interfaces:**
- Consumes: `startMode()`, `setStartMode(mode)` and `Settings.name_lookup` (Task 5), and the mock's `lookupName()` refusal while `name_lookup` is off.
- Produces: `StartMode`; a name-lookup control in the settings form.

- [ ] **Step 1: Write the failing tests.** In `web/app/src/screens/SettingsScreen.test.tsx`, add these tests inside the `describe` block after the existing one. They use the same render setup as the existing test.

```tsx
  it("turns the name lookup off, and the service then refuses a lookup", async () => {
    const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
    render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
      <SettingsScreen /></QueryClientProvider></ApiProvider>);
    const user = userEvent.setup();
    await user.click(await screen.findByLabelText("Look molecule names up in PubChem"));
    await user.click(screen.getByRole("button", { name: "Save the settings" }));
    expect(await screen.findByText("Saved.")).toBeTruthy();
    expect((await api.settings()).name_lookup).toBe(false);
    await expect(api.lookupName("water")).rejects.toMatchObject({ status: 409 });
  });

  it("applies the start choice the researcher picks", async () => {
    const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
    render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
      <SettingsScreen /></QueryClientProvider></ApiProvider>);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("radio", { name: /When the computer starts/ }));
    await user.click(screen.getByRole("button", { name: "Apply" }));
    expect(await screen.findByText(/The service now starts when the computer starts/)).toBeTruthy();
    expect((await api.settings()).start_mode).toBe("boot");
  });
```

Run (in `web/app`): `npx vitest run src/screens/SettingsScreen.test.tsx`
Expected: FAIL: no label "Look molecule names up in PubChem", and no radio "When the computer starts".

- [ ] **Step 2: Add the start-mode control.**

Create `web/app/src/screens/StartMode.tsx`:

```tsx
// How the workbench service starts (spec section 4, Scheduling): on demand, at login, or at
// boot. Each choice comes with its caveats from the service, and the researcher chooses.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type { StartModeIn } from "../api/types";
import { useApi } from "../app/api-context";
import { ErrorNote } from "../ui/Badges";

const LABEL: Record<StartModeIn["mode"], string> = {
  none: "When needed", login: "When I log in", boot: "When the computer starts",
};

export function StartMode() {
  const api = useApi();
  const client = useQueryClient();
  const current = useQuery({ queryKey: ["start-mode"], queryFn: () => api.startMode() });
  const [mode, setMode] = useState<StartModeIn["mode"] | null>(null);
  const save = useMutation({ mutationFn: (m: StartModeIn["mode"]) => api.setStartMode(m),
    onSuccess: () => { void client.invalidateQueries({ queryKey: ["start-mode"] }); void client.invalidateQueries({ queryKey: ["settings"] }); } });
  if (!current.data) return <ErrorNote error={current.error} />;
  const chosen = mode ?? current.data.mode;
  return (
    <fieldset>
      <legend>Start the workbench service</legend>
      {(Object.keys(LABEL) as StartModeIn["mode"][]).map((m) => (
        <label key={m} className="field" style={{ flexDirection: "row", alignItems: "flex-start" }}>
          <input type="radio" name="start-mode" checked={chosen === m} onChange={() => setMode(m)} />
          <span><strong>{LABEL[m]}</strong><br /><span className="hint">{current.data.help[m]}</span></span>
        </label>
      ))}
      <button type="button" disabled={chosen === current.data.mode || save.isPending} onClick={() => save.mutate(chosen)}>
        Apply</button>
      {save.isSuccess && <span className="hint" role="status"> The service now starts {LABEL[chosen].toLowerCase()}.</span>}
      <ErrorNote error={save.error} />
    </fieldset>
  );
}
```

- [ ] **Step 3: Edit `web/app/src/screens/SettingsScreen.tsx`.** The file is Plan 4a's; apply these edits and keep the rest.

(a) Add `import { StartMode } from "./StartMode";` after the `ErrorNote` import.

(b) In `SettingsForm`, after `const [password, setPassword] = useState("");` add:

```tsx
  const [lookup, setLookup] = useState(s.name_lookup ?? true);
```

(c) In the `save` mutation, change `projects_root: root.trim() || null, notifications: { desktop, kinds, email } }),` to:

```tsx
    projects_root: root.trim() || null, notifications: { desktop, kinds, email }, name_lookup: lookup }),
```

(d) After the "Folder for new projects" label and before the Notifications fieldset, add:

```tsx
      <fieldset>
        <legend>Molecule name lookup</legend>
        <label><input type="checkbox" checked={lookup} onChange={(e) => setLookup(e.target.checked)} /> Look molecule
          names up in PubChem</label>
        <p className="hint">A lookup sends the name you type to PubChem, a service of the US National Library of
          Medicine. Turn this off for unpublished or restricted work; SMILES strings, sketches and structure files
          stay on this computer either way.</p>
      </fieldset>
```

(e) In the paragraph that ends "Change it with qcw service install.", replace that sentence with "The service section below changes it."

(f) In `SettingsScreen`, inside the "The workbench service" panel, add `<StartMode />` after the closing `</dl>`.

Run (in `web/app`): `npx vitest run`
Expected: PASS.

Run (in `web/app`): `npm run typecheck`
Expected: No output, exit code 0.

- [ ] **Step 4: Check it by eye against the mock.** In Settings, the name-lookup box carries its notice, and the start choices show their caveats; choosing "When the computer starts" and applying it shows the confirmation.

- [ ] **Commit**

```bash
git add web/app/src
git commit -m "Add start at login and the name-lookup setting to the interface"
```

---

### Task 9: The demonstration path against the service's stub target, and close-out

Run Plan 4a's demonstration path against the running service, signed in as a browser, with jobs on the service's stub target; then record the README lines.

**Files:**
- Create: `web/app/playwright.service.config.ts`, `web/app/e2e/service-sign-in.ts`
- Modify: `README.md`

**Interfaces:**
- Consumes: the service's stub target (Plan 2b's `DEMO_TARGET`: name `stub`, kind `stub`, which the service offers only when started with `--demo`) and the stub engine (`executors/stub.py`), and the bundle served by `webapp.py`.

- [ ] **Step 1: Write the configuration and the sign-in.** The path is Plan 4a's `e2e/demo-path.spec.ts`, which the form's target choice serves unchanged (the form preselects the target whose kind is `stub`, and the spec checks that its value is `stub`, the name of Plan 2b's demonstration target): its fast-forward step does nothing against the service, where the stub engine finishes in seconds. The sign-in saves the session cookie; the session key is per tab in `sessionStorage`, so the setup passes it to the test through `QCW_SESSION_KEY`, and the test page stores it before loading.

Create `web/app/playwright.service.config.ts`:

```ts
import { defineConfig, devices } from "@playwright/test";

// The demonstration path against the running service and its stub target. Start the service
// first (python -m uv run --extra app qcw service start --demo; only a service started with
// --demo offers the stub target), with the bundle built
// (npm run build in web/). The test signs itself in with the command line's token.
export default defineConfig({
  testDir: "e2e",
  testMatch: "demo-path.spec.ts",
  timeout: 120_000,
  reporter: "list",
  globalSetup: "./e2e/service-sign-in.ts",
  use: { baseURL: process.env.QCW_SERVICE_URL ?? "http://127.0.0.1:8765", storageState: "test-results/service-session.json" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
```

Create `web/app/e2e/service-sign-in.ts`:

```ts
// Signs a browser in to the running service before the demonstration path runs: it asks for a
// sign-in file with the command line's token, opens the link in it, and saves the session
// (the cookie, and the session key in sessionStorage) for the test.
import { chromium, type FullConfig } from "@playwright/test";
import { readFileSync } from "node:fs";
import { homedir, platform } from "node:os";
import { join } from "node:path";

export default async function signIn(config: FullConfig) {
  const base = config.projects[0]!.use.baseURL!;
  const home = process.env.QCW_HOME ?? (platform() === "win32"
    ? join(process.env.LOCALAPPDATA ?? join(homedir(), "AppData", "Local"), "qchem-workbench")
    : platform() === "darwin" ? join(homedir(), "Library", "Application Support", "qchem-workbench")
      : join(homedir(), ".local", "share", "qchem-workbench"));
  const token = readFileSync(join(home, "token"), "utf8").trim();
  const response = await fetch(`${base}/api/v1/auth/browser-code?next=/`, {
    method: "POST", headers: { Authorization: `Bearer ${token}` } });
  const { path } = (await response.json()) as { path: string };
  const link = /https?:\/\/[^"'\s<>]+\/auth\/browser\?[^"'\s<>]+/.exec(readFileSync(path, "utf8"))![0].replaceAll("&amp;", "&");
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto(link);
  await page.waitForURL((url) => url.pathname === "/");
  // Playwright's storage state keeps the cookie but not sessionStorage, so the key travels to
  // the test in QCW_SESSION_KEY, which Playwright passes on to its workers.
  process.env.QCW_SESSION_KEY = (await page.evaluate(() => sessionStorage.getItem("qcwSessionKey"))) ?? "";
  await page.context().storageState({ path: "test-results/service-session.json" });
  await browser.close();
}
```

In `web/app/e2e/demo-path.spec.ts`, add at the start of the test body: `if (process.env.QCW_SESSION_KEY) await page.addInitScript((key) => sessionStorage.setItem("qcwSessionKey", key), process.env.QCW_SESSION_KEY);` and change the first `page.goto("/?seed=empty#/projects")` to `page.goto(process.env.QCW_SESSION_KEY ? "/#/projects" : "/?seed=empty#/projects")`.

- [ ] **Step 2: Run it.** Build the bundle (`npm run build` in `web/`), start the service with a fresh data folder and the demonstration target (`QCW_HOME=<empty folder> python -m uv run --extra app qcw service start --demo`; a service started without `--demo` has no stub target), and run, in `web/app`: `npx playwright test --config playwright.service.config.ts`. Expected: `1 passed`; the result carries the stand-in label, and the methods paragraph is the stub engine's notice.

- [ ] **Step 3: README.** Under "Development setup", add one line per item: `Run the interface against a running service with VITE_QCW_API=real npm run dev in web/app, after node scripts/dev-sign-in.mjs prints the sign-in link.`, `Run the demonstration path against the service's stub target with npx playwright test --config playwright.service.config.ts in web/app, after starting the service with qcw service start --demo.`

- [ ] **Commit**

```bash
git add web/app/playwright.service.config.ts web/app/e2e README.md
git commit -m "Run the demonstration path against the service's stub target"
```

---


## Decisions to record

## Interface services (Plan 4b)

Decided 2026-11-25 by Claude for the project lead.

- The service serves the interface's bundle at `/` (`api/webapp.py`). The installed package carries it as `qchem_workbench/web`; a source checkout serves `web/app/dist`, and `QCW_WEB_DIR` names another folder. `/approvals` now opens the interface's Approvals page, which replaces Plan 2b's approvals page.
- Ketcher (Apache-2.0, version 3.21.0) is the 2D sketcher. It needs `'unsafe-eval'`, inline styles and WebAssembly (checked in Chromium on 2026-11-24: without `'unsafe-eval'` it stops with "Evaluating a string as JavaScript violates the following Content Security Policy directive"). It therefore runs on its own page, `sketcher.html`, with its own policy (`script-src 'self' 'unsafe-eval' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'`), inside a frame sandboxed to an opaque origin (`sandbox="allow-scripts"`), so it cannot read the interface, its cookie or its session key. The two exchange only postMessage messages. Files under `/assets/` carry `Access-Control-Allow-Origin: *`, because the sandboxed frame fetches them from the opaque origin; they are the bundle's public code. Ketcher reads `localStorage` at start, which the sandbox refuses, so the sketcher page gives it an in-memory store. The main page's policy stays as Plan 2b set it, with `frame-src 'self'` added.
- Ketcher's dependency tree asks npm for React 18 through its peers; `overrides` in `web/package.json` pins React 19.3.1 for the whole workspace, because two React copies break the sketcher ("Cannot read properties of null (reading 'useEffect')"). Its sketcher chunk carries Indigo's WebAssembly (about 29 MB, 8.6 MB compressed) and loads only when the sketcher opens.
- Four packages under Ketcher and the router are reviewed exceptions in `web/licence-exceptions.json`, each read from its repository: asap 1.0.0 (MIT, no licence in the lockfile), eve-raphael 0.5.0 (Apache-2.0, none in the lockfile), font-face-observer 1.0.0 (BSD-2-Clause text, declared only as "BSD") and robust-predicates 3.0.3 (Unlicense).
- Name lookup asks PubChem's PUG REST service for `Title,SMILES,MolecularFormula,Charge` by POST (so any name is sent safely); PubChem no longer returns `IsomericSMILES` (a live answer on 2026-11-24 carried `SMILES` and `ConnectivitySMILES`). The client keeps to five requests a second and a 30-second timeout, reads the `X-Throttling-Control` header (for example `Request Count status: Green (0%), Request Time status: Green (0%), Service status: Green (43%)`), waits 1 s after a Yellow status and 10 s after Red, pauses every lookup for 60 s after Black, caches every answer in `pubchem-cache.json` in the data folder, and attributes PubChem with the compound's link. The setting `name_lookup` (default on) turns it off; while it is off, no name leaves the computer and the route answers 409.
- A structure from SMILES, a sketch, a MOL, SDF or PDB file is prepared by RDKit on the service (`POST /api/v1/molecules/prepare`): a structure without 3D coordinates is embedded with the same seeded ETKDG and force-field clean-up as `qcw run`'s SMILES input, and a 3D file without hydrogens gets them at standard positions, with a warning. The job input then carries the structure as XYZ, so what the researcher saw is what runs.
- How the service starts changes through a browser-only route that runs Plan 2b's own `plan_install` and `apply_plan`, as `qcw service install` does; boot mode needs administrator rights, and the service answers 409 with the command to run when it lacks them.

## Self-review notes

| Requirement | Where |
|---|---|
| The bundle served by the service: one program, one address (spec section 4) | Task 1 |
| Molecule input: Ketcher sketch, SMILES, structure files, PubChem lookup with its notice and opt-out (spec section 4) | Tasks 2, 3, 6 and 7 |
| Method choice with caveat notes (spec section 4, chemistry defaults) | Tasks 2 and 6 |
| Project export as an archive with the methods paragraph (spec section 4, Sharing) | Tasks 2 and 6 |
| The service starts with the computer (spec section 4, Scheduling) | Tasks 4 and 8 |
| Remote targets: SSH, Slurm over SSH, automation hosts, login prompts in the browser (spec section 3) | Plan 3 (Tasks 13, 15 and 16), not this plan |
| Measured spectra imported by the researcher (spec section 6) | Task 6 (JCAMP-DX) |
| One Playwright path against the stub engine (the project lead, 2026-11-25) | Task 9 |
