# Plan 6: Validation suite implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the validation suite of spec section 6. It downloads cited reference data and checks each file against a recorded SHA-256, runs tiers A0, A1, B and C through `qcw run` in the pinned engine image so every number carries a real result's provenance, fits the workbench's own frequency scale factors, and generates a report that is committed with the evidence.

**Architecture:** A subpackage `qchem_workbench.validation`, run as `python -m qchem_workbench.validation`, holds one module per reference source (GMTKN55, Psi4, CCCBDB, Shimanouchi), one module per tier, a job runner and a report generator. The job runner writes a one-molecule input file and calls `qcw run --json`, and it names each job folder by a key made from the input file and the engine image digest, so a run of several nights resumes where it stopped and never repeats a finished job. Downloads are cached in `validation-cache/` and runs are kept in `validation-runs/`, and git ignores both. The tiers take any function that turns a `JobSpec` into a `JobOutcome`, so sets too large for one workstation can run through Plan 2's job service or Plan 3's Slurm executor by supplying another runner, with no change to the tiers.

**Tech Stack:** Python 3.12 standard library (`html.parser`, `tarfile`, `urllib.request`, `tomllib`, `argparse`), the pydantic models of `qchem_workbench.core`, pypdf 6.13 (BSD-3-Clause) to read the text layer of the Shimanouchi PDF, pytest and ruff on the host; PySCF 2.15.1 and GPU4PySCF 1.9.2 in the engine container.

**Roadmap position:** plan 6 of 8; see [2026-11-23-roadmap.md](2026-11-23-roadmap.md). It depends on Plan 1 only. The `full` profile runs locally over several nights and can move to a cluster once Plan 3 exists.

## Global Constraints

- Independent identity: the project is described as an open quantum-chemistry workbench in its own name. Commercial packages are mentioned only for file-format interoperability, so no report, data file or comment written by this plan names one (CLAUDE.md, "Independent identity").
- "The project never uses Gaussian or its output." Validation compares against published reference data, with sources cited (CLAUDE.md). The project lead confirmed on 2026-11-23 that validation may use published reference data whatever code produced it (spec section 6, tier A1).
- The suite downloads reference files from their original sources when a source offers them, records a checksum and citation for each file, and commits the transcribed extracts it needs, each with its citation (spec section 6 as the project lead approved it on 2026-11-24; Task 1 applies the wording). "Just cite whatever you use" (the project lead, 2026-11-24): no data file, report or doc makes a copyright claim either way.
- What each reference source states about its terms of use is read from the source and recorded factually in `docs/decisions.md`, with a citation, before the suite downloads it (CLAUDE.md, "Licences checked before code").
- Tier A0 tolerances (spec section 6): CPU against GPU, "1e-6 hartree in total energy, 1e-5 hartree/bohr in gradient and 0.5 cm⁻¹ in harmonic frequencies"; Hartree-Fock against Psi4 "to 1e-6 hartree, after the nuclear-repulsion energy matches to 1e-8 hartree"; DFT against Psi4 "to 5e-5 hartree".
- Tier A1 tolerances (spec section 6): "0.10 kcal/mol per reaction, and each subset's mean absolute deviation to within 0.02 kcal/mol".
- Tier B (spec section 6): ISO34, TAUT15, ACONF, SCONF, BUT14DIOL and Amino20x4; "the report states each method's mean deviation, mean absolute deviation and root-mean-square deviation from the reference values. This tier has no pass or fail threshold."
- Tier C (spec section 6): scaled harmonic frequencies against Shimanouchi's gas-phase fundamentals "for 20 to 30 small organic molecules"; the workbench "fits its own frequency scale factor for each default method against those fundamentals and reports it beside published factors"; geometries and dipole moments against NIST CCCBDB, "recording whether each reference geometry is an equilibrium or a vibrationally averaged structure".
- All tolerances are "provisional until a pilot run and a chemist's review" (spec section 6), and every chemistry choice is marked provisional with its source (CLAUDE.md).
- "Correctness claims need evidence. State a capability only after a test or benchmark shows it, and say which" (CLAUDE.md). The report states only measured values.
- Tests are named for one behaviour and its outcome, use visible fixtures with literal expected values, and the invariants are named in plain English (spec section 7). Page layout and wording are checked by eye.
- The host has no C compiler. Host commands use `python -m uv run --extra app ...`; engine tests run in the engine-test container with `bash scripts/engine-tests.sh <test path>`. Host tests must pass without PySCF.
- Python `>=3.12`, line length 100, ruff rules E, F, I, B and UP (pyproject.toml).
- Commits carry the project lead's identity only, with no co-author trailer and no generated-by footer. The project lead's standing go-ahead covers commits at milestones; ask before pushing.
- READMEs keep each paragraph and list item on one line.
- Prose follows the voice rules in `~/.claude/CLAUDE.md`: the true actor stays in the sentence, software gets literal verbs, no staged antitheses, complete sentences, no performative candor.
- Plans 2 to 5 are being written in parallel. Task 2 adds two optional fields to `Result` and changes nothing else in `core`, so their code and older result files keep working.

## Choices this plan makes

The spec does not settle these. Each is provisional until the chemist collaborator reviews it, and Task 1 records each in `docs/decisions.md`.

| Choice | Value | Source or reason |
|---|---|---|
| A0 molecules | water, ammonia, methane, hydrogen cyanide, acetylene, formaldehyde, methanol, ethylene, formic acid, acetonitrile, from SMILES with the workbench's fixed-seed embedding | "About ten small organic molecules" (spec section 6); the SMILES route is the one researchers use |
| A0 CPU-against-GPU task | `freq` for every method with CPU gradients (B3LYP-D3(BJ), PBE0-D3(BJ), ωB97X-3c, HF), `single-point` for ωB97X-V; r2SCAN-3c is listed as not compared | `MethodSpec.cpu_gradients` and `gpu_enabled` (core/methods.py); a frequency job records energy, gradient and frequencies together |
| A0 Psi4 Hartree-Fock cases | scf1 (BH, cc-pVQZ), castup1 and sad1 (water, cc-pVDZ), scf4 (six water geometries, cc-pVDZ), from tag v1.10 | Conventional (not density-fitted) closed-shell RHF tests that assign both a nuclear-repulsion and an energy reference |
| A0 Psi4 DFT cases | dft-b3lyp (water, aug-cc-pVDZ, B3LYP in the VWN-RPA form) and dft-custom-hybrid (neon, cc-pVDZ, PBE0), compared with the workbench energy minus its recorded dispersion term | The workbench offers these functionals only with D3(BJ); a single atom has no D3(BJ) pair term |
| Unit conversion | PySCF's `BOHR` = 0.52917721092 Å against Psi4's CODATA 2014 value 0.52917721067 Å changes the nuclear repulsion of the A0 water cases by 4.6e-9 hartree at most, inside the 1e-8 tolerance | Computed for the cases in Task 10; Psi4's own `nucenergy` values match CODATA 2014 |
| A1 functionals | r2SCAN-3c on all six subsets, compared with the GMTKN55 r2SCAN-3c results pages; PBE0-D3(BJ)/def2-QZVP on ACONF (all six in the `full` profile), compared with the D3(BJ) column of the PBE0 pages | r2SCAN-3c is the default method and its A1 jobs are the tier B jobs; PBE0 has no variant ambiguity, while GMTKN55's B3LYP variant would need checking |
| A1 published value | The results page's own reference plus its deviation | The ACONF r2SCAN-3c page lists references up to 0.205 kcal/mol away from ACONF's .res file (measured 2026-11-24) |
| Tier B methods | Every offered method, with the def2-TZVP default for the non-composite ones | Spec section 4 method list |
| C molecules | 22 molecules from water to cyclopropane (Task 7 lists them), 198 fundamentals, of which 158 enter the fit | 20 to 30 molecules (spec section 6); molecules with clear gas-phase tables and CCCBDB entries |
| C inclusion rule | Grades A to C, a gas-phase value, and no OC, CF or SF comment | Shimanouchi section 3.6 defines the grades; the comments mark values that were not observed directly |
| C mode matching | Pair by frequency order, counting degeneracy; the report lists every pair | The result has no mode symmetry labels; a documented limit |
| C fit | Least-squares factor s = Σων / Σω² and the relative factor of Tikhonov et al. (2024) equation 5; each distinct fundamental counts once; only minima enter | Scott and Radom, J. Phys. Chem. 1996, 100, 16502; Tikhonov et al., ChemPhysChem 2024, 25, e202400547 |
| C start geometry | CCCBDB's experimental Cartesian coordinates, or the SMILES embedding for methylamine and acetaldehyde, which have none | Starting from the page keeps the atom order that CCCBDB's internal coordinates use |
| CCCBDB structure type | Comments with `re` or `equilibrium` count as equilibrium; `r0`, `rz`, `rg`, `ra` as vibrationally averaged; `rs` and `rm` separately; others as not stated | Spec section 6 asks for the distinction; CCCBDB states it in the comment column |
| CCCBDB dipole | The first configuration of the ground state; nonpolar molecules are listed but left out of the statistics | CCCBDB's table layout; zero by symmetry says nothing about method error |
| CCCBDB request spacing | 15 seconds, and 120 seconds after a rate-limit answer, at most three attempts | Cloudflare answered "error code: 1015" after about twenty requests two seconds apart on 2026-11-24 |
| CCCBDB checksum | SHA-256 of the parsed record, kept in `data/cccbdb.lock.toml` | The pages carry per-request scripts, so their bytes change |
| Energy conversion | 1 hartree = 627.5094740630558 kcal/mol (CODATA 2018) | CODATA 2018 hartree energy, Avogadro constant and the thermochemical calorie |
| Profiles | `smoke`, `workstation` and `full` (Task 11) | Sized for the RTX 3070 (8 GB) and a CPU fallback |

## File structure

New files:

- `src/qchem_workbench/validation/__init__.py`: package docstring.
- `src/qchem_workbench/validation/__main__.py`: the command line (`fetch`, `check-shimanouchi`, `run`, `report`).
- `src/qchem_workbench/validation/sources.py`: loads the source list and the CCCBDB lock.
- `src/qchem_workbench/validation/fetch.py`: cached downloads, checked against SHA-256, with request spacing for CCCBDB.
- `src/qchem_workbench/validation/htmltables.py`: reads HTML tables, including CCCBDB's unclosed cells.
- `src/qchem_workbench/validation/gmtkn55.py`: GMTKN55 .res files, charge files, archives and results pages.
- `src/qchem_workbench/validation/psi4ref.py`: reference values from Psi4 test inputs and outputs.
- `src/qchem_workbench/validation/cccbdb.py`: CCCBDB experimental geometry and property pages.
- `src/qchem_workbench/validation/geometry.py`: bond lengths, angles and dihedrals of a result against CCCBDB.
- `src/qchem_workbench/validation/shimanouchi.py`: the Shimanouchi transcription, its inclusion rule, its PDF check and mode matching.
- `src/qchem_workbench/validation/stats.py`: deviation statistics and scale-factor fits.
- `src/qchem_workbench/validation/jobs.py`: `JobSpec`, `JobOutcome` and `QcwRunner`.
- `src/qchem_workbench/validation/profiles.py`: the `smoke`, `workstation` and `full` profiles.
- `src/qchem_workbench/validation/tier_a0.py`, `tier_gmtkn.py`, `tier_c.py`: the tiers.
- `src/qchem_workbench/validation/suite.py`: runs a profile and collects one results document.
- `src/qchem_workbench/validation/report.py`: the Markdown report and the scale-factor document.
- `src/qchem_workbench/validation/data/sources.toml`, `a0.toml`, `shimanouchi_fundamentals.toml`, `published_scale_factors.toml`; `cccbdb.lock.toml` is written by Task 15.
- `src/qchem_workbench/core/scale_factors.py`: reads the fitted factors for the app; `core/data/frequency_scale_factors.json` is written by Task 16.
- `tests/validation/`: `__init__.py`, `conftest.py` and one test file per module (Tasks 3 to 14).
- `tests/unit/test_result_energy_terms.py`, `tests/engine/test_engine_energy_terms.py`.
- `docs/evidence/<date>-validation-smoke/` and `docs/evidence/<date>-validation-workstation/`, written by the suite's `report` command in Tasks 15 and 16.

Modified files:

- `src/qchem_workbench/core/result.py`: `nuclear_repulsion_hartree` and `dispersion_hartree`.
- `src/qchem_workbench/runner/engine.py`: `energy_terms`.
- `src/qchem_workbench/runner/run.py`: records the two energy terms.
- `pyproject.toml` and `uv.lock`: the `validation` extra with pypdf.
- `.gitignore`: `validation-cache/` and `validation-runs/`.
- `docs/decisions.md`: what each source states, the project lead's decisions and the choices above.
- `docs/spec.md` section 6: the two wording changes the project lead approved on 2026-11-24.
- `README.md`: the validation commands.

---

### Task 1: Record what each reference source states, the project lead's decisions, and the spec wording the project lead approved

The project lead decided on 2026-11-24: "just cite whatever you use, it's so simple." Measured frequencies are facts, so the citation is what matters. This task records his four decisions, so no later task waits on them.

**Files:**
- Modify: `docs/decisions.md` (the Shimanouchi row of the "Validation data sources" table, and a new section after that table)
- Modify: `docs/spec.md` (section 6: tier C and the paragraph on reference data)

**Interfaces:**
- Consumes: nothing.
- Produces: the recorded source statements and decisions that Tasks 3 to 16 rely on.

- [ ] **Step 1: Replace the Shimanouchi row with a plain citation**

In `docs/decisions.md`, in the "Validation data sources" table, replace this row:

```markdown
| [Shimanouchi, NSRDS-NBS 39](https://nvlpubs.nist.gov/nistpubs/Legacy/NSRDS/nbsnsrds39.pdf) | Experimental gas-phase vibrational fundamentals | NIST Technical Series: not subject to US copyright ([NIST statement](https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications)) |
```

with:

```markdown
| [Shimanouchi, NSRDS-NBS 39](https://nvlpubs.nist.gov/nistpubs/Legacy/NSRDS/nbsnsrds39.pdf) | Experimental gas-phase vibrational fundamentals | T. Shimanouchi, Tables of Molecular Vibrational Frequencies, Consolidated Volume I, NSRDS-NBS 39 (National Bureau of Standards, 1972); cited wherever its values are used (see "Validation reference data" below) |
```

- [ ] **Step 2: Apply the spec wording the project lead approved on 2026-11-24**

In `docs/spec.md` section 6, replace:

```markdown
Scaled harmonic frequencies are compared with the gas-phase fundamentals in Shimanouchi's NSRDS-NBS 39 tables, a NIST publication that is not subject to US copyright, for 20 to 30 small organic molecules.
```

with:

```markdown
Scaled harmonic frequencies are compared with the gas-phase fundamentals in T. Shimanouchi, Tables of Molecular Vibrational Frequencies, Consolidated Volume I, NSRDS-NBS 39 (National Bureau of Standards, 1972), for 20 to 30 small organic molecules.
```

and replace:

```markdown
The validation suite downloads reference data from its original sources when it runs, records a checksum and citation for each file, and does not commit copies to the repository.
```

with:

```markdown
The validation suite downloads reference files from their original sources when it runs, where a source offers them, and records a checksum and citation for each file. It commits the transcribed extracts it needs, such as selected values from printed tables, each with its citation (approved by the project lead on 2026-11-24).
```

- [ ] **Step 3: Add the section "Validation reference data"**

Insert this section directly after the "Validation data sources" section (after its paragraph that begins "Not usable: SDBS"):

```markdown
## Validation reference data

Checked on 2026-11-24 for Plan 6. The validation suite downloads each file from its original source when it runs, checks it against the SHA-256 recorded in `src/qchem_workbench/validation/data/sources.toml`, and keeps it in `validation-cache/`, which git ignores. The extracts the suite needs in the repository (`src/qchem_workbench/validation/data/*.toml`) cite their sources. The table records what each source states.

| Dataset | Used for | What the source states | Where | How the suite uses it |
|---|---|---|---|---|
| GMTKN55: the ISO34, TAUT15, ACONF, SCONF, BUT14DIOL and Amino20x4 archives, .res reference files and charge files, and their r2SCAN-3c and PBE0 results pages | Tiers A1 and B | No licence or terms of use on the main page or the subset pages | [GMTKN55 page](https://www.chemie.uni-bonn.de/grimme/de/software/gmtkn/gmtkn55), read 2026-11-24 | Downloads over HTTP, because HTTPS connections to www.thch.uni-bonn.de were refused on 2026-11-24; the checksums protect the files. Cites Goerigk et al., Phys. Chem. Chem. Phys. 2017, 19, 32184. |
| Psi4 test suite at tag v1.10 (commit f2492db10de56b30b188239bdc6b4cfbc4a23bd5): `scf1`, `castup1`, `sad1` and `scf4` inputs; `dft-b3lyp` and `dft-custom-hybrid` outputs | Tier A0 | LGPL-3.0 | [COPYING.LESSER at the commit](https://github.com/psi4/psi4/blob/f2492db10de56b30b188239bdc6b4cfbc4a23bd5/COPYING.LESSER) | Downloads the files and reads the reference values; cites Psi4. |
| Shimanouchi, NSRDS-NBS 39 (1972) | Tier C fundamentals | The PDF's title page (page 5 of the file) reads "© 1972 by the Secretary of Commerce on Behalf of the United States Government"; the author was at the University of Tokyo | The PDF | Downloads the PDF with its checksum and checks the committed transcription (198 selected values with their grades, for 22 molecules, each with its table number and page) against its text layer. |
| NIST CCCBDB, Release 22 (May 2022) | Tier C geometries and dipole moments | The site offers no bulk download or published API | [CCCBDB](https://cccbdb.nist.gov/) | Reads one experimental-geometry page and one experimental-properties page per molecule, at least 15 seconds apart, and caches them locally. Cloudflare answered "error code: 1015" after about twenty requests two seconds apart on 2026-11-24 and served every page at fifteen-second spacing. Cites CCCBDB, DOI 10.18434/T47C7Z. |
| Tikhonov et al., ChemPhysChem 2024, 25, e202400547 | Published scale factors shown beside the fitted ones | CC BY 4.0 | [PMC copy](https://pmc.ncbi.nlm.nih.gov/articles/PMC11614367/) | Three factors (r2SCAN-3c, B3LYP-D3(BJ)/def2-TZVP, PBE0-D3(BJ)/def2-TZVP) with their citation, in `data/published_scale_factors.toml`. |
| Database of Frequency Scale Factors, version 5 (Kanchanakungwankul et al., 2021) | A published scale factor shown beside the fitted ones | No terms stated; the page asks users to cite the journal articles | [freqscale page](https://comp.chem.umn.edu/freqscale/index.html) | One factor (B3LYP/def2-TZVP, fundamentals) with its citation. |
| pypdf 6.13.2 | Reading the PDF text layer | BSD-3-Clause | `License-Expression` in its PyPI metadata, read 2026-11-24 | Host-only optional extra `validation`; not shipped in the engine image. |

Findings from reading the files, which the parsers handle:

- The ACONF r2SCAN-3c results page lists reference values that differ from ACONF's .res file by up to 0.205 kcal/mol (reaction 3: 0.84 against 0.961), while the other five subsets' pages match their .res files. The page's deviations are taken from its own references, so tier A1 compares with the page's reference plus its deviation, and tier B uses the .res values.
- The TAUT15 results pages label reaction 12 as "i12", and TAUT15's .res file starts its reaction lines with `tmer2_GMTKN2`.
- The Amino20x4 results pages shorten some system names (for example "HIS_xa" for "HIS_xaq"), so the parser matches results rows to reactions by position and by name prefix.
- CCCBDB gives no experimental Cartesian coordinates for methylamine or acetaldehyde, so tier C starts those two from SMILES and compares no geometry for them.

### the project lead's decisions (Plan 6)

Decided by the project lead on 2026-11-24: "just cite whatever you use, it's so simple." The citation is what matters. The project's documents make no copyright claims about the sources either way.

1. The Shimanouchi transcription is committed to the repository with a full citation of its source, table by table.
2. The suite reads CCCBDB pages automatically, at least 15 seconds apart, and caches them.
3. The published report shows each reference value beside the workbench's value, each with its citation.
4. Spec section 6 cites Shimanouchi's tables plainly, and says that the suite downloads files from their original sources where a source offers them and commits the transcribed extracts it needs, each with its citation.

### Validation suite choices

Decided by the project lead on 2026-11-24 for Plan 6, provisional until the chemist collaborator reviews them. Plan 6 ("Choices this plan makes") gives the table of choices with their sources: the A0 molecules and cases, the A1 functionals, the tier B methods, the 22 tier C molecules, the rule that selects fundamentals for the fit (grades A to C, gas phase, no OC, CF or SF comment), pairing by frequency order, the scale-factor formulas, the CCCBDB structure classification and dipole choice, the CCCBDB request spacing and record checksums, and the CODATA 2018 energy conversion.
```

- [ ] **Step 4: Check the citations against their DOI records**

For each DOI, run the command and compare authors, title, journal, volume, first page and year with the citation in `src/qchem_workbench/validation/data/sources.toml` (after Task 3), `data/published_scale_factors.toml` (after Task 12) and `report.py` (after Task 14), as Plan 1's citation check did:

```bash
for doi in 10.1039/C7CP04913G 10.1063/5.0006002 10.1002/cphc.202400547 10.1021/jp960976r; do
  curl -s "https://api.crossref.org/works/$doi" | python -c "import json,sys; m=json.load(sys.stdin)['message']; print(m['DOI'], '|', m['title'][0], '|', m.get('container-title',[''])[0], m.get('volume'), m.get('page') or m.get('article-number'), m['issued']['date-parts'][0][0], '|', ', '.join(a.get('family','') for a in m.get('author',[])[:3]))"
done
```

Expected: four lines, one per DOI. Add one line per DOI under a heading "Citation check (Plan 6)" at the end of the new section, in the form `- gmtkn55: verified. https://doi.org/10.1039/C7CP04913G`, and write `corrected` with the change when a field differs. CCCBDB's DOI 10.18434/T47C7Z is a DataCite DOI: check it at `https://api.datacite.org/dois/10.18434/T47C7Z` the same way.

- [ ] **Step 5: Confirm the basis set of GMTKN55's PBE0-D3(BJ) results for the six subsets**

Open the GMTKN55 paper (Goerigk et al., Phys. Chem. Chem. Phys. 2017, 19, 32184, open access at https://doi.org/10.1039/C7CP04913G) and find, in its section on the DFT calculations, which subsets used basis sets with diffuse functions. The supporting information states that all values "were obtained with the (aug')-def2-QZVP AO basis set". Record in the new section which basis the six subsets used. If the paper lists any of ISO34, TAUT15, ACONF, SCONF, BUT14DIOL or Amino20x4 among the subsets with diffuse functions, remove that subset from every `GmtknPlan("pbe0-d3bj", "def2-qzvp", ...)` in Task 11's `profiles.py` before writing it, and record why.

- [ ] **Step 6: Commit**

```bash
git add docs/decisions.md docs/spec.md
git commit -m "Record what each validation source states and the project lead's decisions on citing them, and apply the spec wording the project lead approved"
```

### Task 2: Record the nuclear-repulsion and dispersion energies in every result

Tier A0 checks the nuclear-repulsion energy before it compares a Hartree-Fock energy with Psi4, and it compares DFT energies with Psi4 references that have no dispersion term. Both quantities are standard parts of an energy breakdown, so the result records them for every researcher too.

**Files:**
- Modify: `src/qchem_workbench/core/result.py` (class `Result`)
- Modify: `src/qchem_workbench/runner/engine.py` (append `energy_terms`)
- Modify: `src/qchem_workbench/runner/run.py` (`_execute` and the failed-result filter in `_run`)
- Test: `tests/unit/test_result_energy_terms.py`, `tests/engine/test_engine_energy_terms.py`

**Interfaces:**
- Consumes: `build_scf`, `run_scf` and `to_numpy` (runner/engine.py); `write_bundle` (tests/engine/conftest.py); the `completed_result` fixture (tests/conftest.py).
- Produces: `Result.nuclear_repulsion_hartree: float | None` and `Result.dispersion_hartree: float | None`; `energy_terms(mf) -> tuple[float, float | None]`.

- [ ] **Step 1: Write the failing host tests**

Create `tests/unit/test_result_energy_terms.py`:

```python
import json

from qchem_workbench.core.result import Result


def test_a_result_records_its_nuclear_repulsion_and_dispersion_energies(completed_result):
    result = completed_result.model_copy(update={"nuclear_repulsion_hartree": 9.1681932603,
                                                 "dispersion_hartree": -0.000394})
    again = Result.model_validate_json(result.model_dump_json())
    assert (again.nuclear_repulsion_hartree, again.dispersion_hartree) == (9.1681932603,
                                                                          -0.000394)


def test_a_result_written_before_the_energy_terms_existed_still_reads(completed_result):
    data = json.loads(completed_result.model_dump_json())
    data.pop("nuclear_repulsion_hartree")
    data.pop("dispersion_hartree")
    old = Result.model_validate(data)
    assert old.nuclear_repulsion_hartree is None and old.dispersion_hartree is None
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_result_energy_terms.py -v`

Expected: FAIL, because `Result` forbids the unknown field `nuclear_repulsion_hartree` (extra="forbid").

- [ ] **Step 3: Add the fields**

In `src/qchem_workbench/core/result.py`, in class `Result`, replace:

```python
    energy_hartree: float | None = None
    final_molecule: Molecule | None = None
```

with:

```python
    energy_hartree: float | None = None
    # The nuclear-repulsion energy of the structure energy_hartree belongs to, as the engine's
    # Hamiltonian defines it: with effective core potentials (the vDZP basis of ωB97X-3c), it
    # uses the core-reduced charges.
    nuclear_repulsion_hartree: float | None = None
    # The empirical dispersion energy included in energy_hartree, as PySCF and GPU4PySCF record
    # it in scf_summary["dispersion"]; None for a method without one (Hartree-Fock, ωB97X-V).
    dispersion_hartree: float | None = None
    final_molecule: Molecule | None = None
```

- [ ] **Step 4: Run the host tests**

Run: `python -m uv run --extra app pytest tests/unit tests/invariants -q`

Expected: every test passes, including the 2 new ones.

- [ ] **Step 5: Write the failing engine tests**

Create `tests/engine/test_engine_energy_terms.py`:

```python
import pytest
from pyscf import dft, gto

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import read_result
from qchem_workbench.runner.engine import build_scf, energy_terms, run_scf
from qchem_workbench.runner.run import run_bundle

from .conftest import write_bundle

# The geometry of Psi4's scf1 test: boron and hydrogen 1 angstrom apart.
BH = Molecule.from_xyz("2\nBH\nB 0.0 0.0 0.0\nH 0.0 0.0 1.0\n", name="BH")


def _single_point(**request):
    return resolve(CalculationRequest(task=Task.SINGLE_POINT, **request))


def test_the_nuclear_repulsion_of_bh_at_one_angstrom_is_5_times_bohr_in_hartree():
    mf = build_scf(BH, _single_point(method="hf", basis="def2-svp"), "cpu")
    run_scf(mf)
    nuclear, dispersion = energy_terms(mf)
    # Z_B Z_H / r = 5 / (1 angstrom / 0.52917721092 angstrom per bohr), PySCF's BOHR constant.
    assert nuclear == pytest.approx(2.6458860546, abs=1e-10)
    assert dispersion is None


def test_b3lyp_d3bj_energy_minus_its_recorded_dispersion_equals_plain_b3lyp(water):
    mf = build_scf(water, _single_point(method="b3lyp-d3bj", basis="def2-svp"), "cpu")
    energy = run_scf(mf)
    _, dispersion = energy_terms(mf)
    mol = gto.M(atom=list(zip(water.elements, water.coordinates_angstrom, strict=True)),
                basis="def2-svp", unit="Angstrom", verbose=0)
    plain = dft.RKS(mol, xc="b3lyp")
    plain.conv_tol, plain.grids.level = 1e-9, 3
    assert dispersion < 0
    assert energy - dispersion == pytest.approx(plain.kernel(), abs=1e-8)


def test_a_single_point_result_records_nuclear_repulsion_and_dispersion(tmp_path, water):
    directory = write_bundle(tmp_path, water, task="single-point", method="b3lyp-d3bj",
                             basis="def2-svp", device="cpu")
    assert run_bundle(directory) == 0
    result = read_result(directory / OUTPUT_DIR / RESULT_FILE)
    # 8/r(O-H) twice plus 1/r(H-H) for the water fixture, in bohr with PySCF's BOHR constant.
    assert result.nuclear_repulsion_hartree == pytest.approx(9.1895337629, abs=1e-9)
    assert result.dispersion_hartree < 0


@pytest.mark.gpu
def test_the_gpu_records_the_same_nuclear_repulsion_and_dispersion_as_the_cpu(water):
    calc = _single_point(method="b3lyp-d3bj", basis="def2-svp")
    terms = {}
    for device in ("cpu", "gpu"):
        mf = build_scf(water, calc, device)
        run_scf(mf)
        terms[device] = energy_terms(mf)
    assert terms["gpu"][0] == pytest.approx(terms["cpu"][0], abs=1e-10)
    assert terms["gpu"][1] == pytest.approx(terms["cpu"][1], abs=1e-10)
```

- [ ] **Step 6: Run them to see them fail**

Run: `bash scripts/engine-tests.sh tests/engine/test_engine_energy_terms.py -v`

Expected: FAIL with `ImportError: cannot import name 'energy_terms'`.

- [ ] **Step 7: Record the energy terms in the runner**

Append to `src/qchem_workbench/runner/engine.py`:

```python


def energy_terms(mf) -> tuple[float, float | None]:
    """The nuclear-repulsion energy and the empirical dispersion energy of a converged SCF.

    PySCF 2.15.1 and GPU4PySCF 1.9.2 add the dispersion term to the total energy in
    ``energy_tot`` and record it in ``scf_summary["dispersion"]`` (pyscf/scf/hf.py and
    gpu4pyscf/scf/hf.py); a method without one leaves the key unset.
    """
    dispersion = mf.scf_summary.get("dispersion")
    return (float(to_numpy(mf.energy_nuc())),
            None if dispersion is None else float(to_numpy(dispersion)))
```

In `src/qchem_workbench/runner/run.py`, in `_execute`, replace:

```python
    from .engine import build_scf, run_scf, scf_properties
```

with:

```python
    from .engine import build_scf, energy_terms, run_scf, scf_properties
```

and replace:

```python
    fields["energy_hartree"] = run_scf(mf)
    fields["scf_converged"] = True
```

with:

```python
    fields["energy_hartree"] = run_scf(mf)
    fields["scf_converged"] = True
    fields["nuclear_repulsion_hartree"], fields["dispersion_hartree"] = energy_terms(mf)
```

In `_run`, replace:

```python
                  if k in ("energy_hartree", "final_molecule", "optimisation_converged",
                           "scf_converged")}
```

with:

```python
                  if k in ("energy_hartree", "nuclear_repulsion_hartree", "dispersion_hartree",
                           "final_molecule", "optimisation_converged", "scf_converged")}
```

- [ ] **Step 8: Run the engine tests**

Run: `bash scripts/engine-tests.sh tests/engine/test_engine_energy_terms.py tests/engine/test_engine_run_bundle.py -v`

Expected: PASS, with 4 tests in `test_engine_energy_terms.py` when the GPU is visible (3 passed and 1 skipped without it), and every run-bundle test still passing.

- [ ] **Step 9: Commit**

```bash
git add src/qchem_workbench/core/result.py src/qchem_workbench/runner/engine.py src/qchem_workbench/runner/run.py tests/unit/test_result_energy_terms.py tests/engine/test_engine_energy_terms.py
git commit -m "Record the nuclear-repulsion and dispersion energies in every result"
```

### Task 3: Create the validation package with its source list and verified downloads

**Files:**
- Modify: `pyproject.toml`, `uv.lock`, `.gitignore`
- Create: `src/qchem_workbench/validation/__init__.py`, `src/qchem_workbench/validation/sources.py`, `src/qchem_workbench/validation/fetch.py`, `src/qchem_workbench/validation/data/sources.toml`, `tests/validation/__init__.py`
- Test: `tests/validation/test_sources_and_fetch.py`

**Interfaces:**
- Consumes: nothing from earlier tasks.
- Produces: `Source(key, url, sha256, dataset)`, `Dataset(key, citation, terms, terms_source)`, `load_sources() -> dict[str, Source]`, `load_datasets() -> dict[str, Dataset]`, `load_cccbdb_lock() -> dict[str, str]`, `write_cccbdb_lock(records, path=CCCBDB_LOCK_FILE)`, `DATA_DIR`; `Fetcher(cache_dir, get=http_get, sleep=time.sleep, clock=time.monotonic)` with `.file(source) -> Path`, `.page(url, key) -> Path` and `.download(url) -> bytes`; exceptions `ChecksumMismatch`, `FetchError`, `RateLimited`; `sha256_of(data) -> str`; `USER_AGENT`.

- [ ] **Step 1: Add the optional dependency and the ignored folders**

In `pyproject.toml`, replace:

```toml
[project.optional-dependencies]
app = ["typer>=0.29,<1", "rdkit>=2026.9"]
```

with:

```toml
[project.optional-dependencies]
app = ["typer>=0.29,<1", "rdkit>=2026.9"]
# The validation suite reads the text layer of the Shimanouchi PDF (pypdf, BSD-3-Clause).
validation = ["pypdf>=6.13,<7"]
```

Append to `.gitignore`:

```text
validation-cache/
validation-runs/
```

Run `python -m uv lock`. Expected: `uv.lock` gains `pypdf` under the `validation` extra.

- [ ] **Step 2: Write the failing tests**

Create `tests/validation/__init__.py` as an empty file, then:

Create `tests/validation/test_sources_and_fetch.py`:

```python
import io
import urllib.request

import pytest

from qchem_workbench.validation import fetch as fetch_module
from qchem_workbench.validation.fetch import (
    ChecksumMismatch,
    Fetcher,
    FetchError,
    RateLimited,
    http_get,
    sha256_of,
)
from qchem_workbench.validation.sources import (
    Source,
    load_cccbdb_lock,
    load_datasets,
    load_sources,
    write_cccbdb_lock,
)

HELLO_SHA256 = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"


def test_sha256_of_hello_is_the_published_digest():
    assert sha256_of(b"hello") == HELLO_SHA256


def test_the_source_list_names_31_files_from_three_datasets():
    sources = load_sources()
    assert len(sources) == 31
    assert {s.dataset for s in sources.values()} == {"gmtkn55", "psi4", "shimanouchi"}
    assert sources["gmtkn55/ISO34.tar"].sha256 == (
        "f9aa2508b0d611b4e4d74a1285821b0b767ab9a752272bb8148980d66bc301f0")


def test_every_dataset_records_a_citation_and_its_terms_with_their_source():
    datasets = load_datasets()
    assert set(datasets) == {"gmtkn55", "psi4", "shimanouchi", "cccbdb"}
    for d in datasets.values():
        assert d.citation and d.terms and d.terms_source.startswith("https://")


def test_a_source_with_an_unknown_dataset_is_rejected(tmp_path):
    path = tmp_path / "sources.toml"
    path.write_text('[dataset.a]\ncitation = "c"\nterms = "t"\nterms_source = "https://x"\n'
                    '[[file]]\nkey = "k"\nurl = "https://x/k"\nsha256 = "' + HELLO_SHA256
                    + '"\ndataset = "b"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="unknown dataset 'b'"):
        load_sources(path)


def test_the_cccbdb_lock_round_trips_through_its_file(tmp_path):
    path = tmp_path / "cccbdb.lock.toml"
    write_cccbdb_lock({"geometry-7732185": "sha256:" + "1" * 64}, path)
    assert load_cccbdb_lock(path) == {"geometry-7732185": "sha256:" + "1" * 64}


def test_a_missing_cccbdb_lock_reads_as_empty(tmp_path):
    assert load_cccbdb_lock(tmp_path / "absent.toml") == {}


SOURCE = Source("psi4/a/input.dat", "https://example.org/a", HELLO_SHA256, "psi4")


def test_a_download_that_matches_its_checksum_is_cached_and_returned(tmp_path):
    calls = []
    fetcher = Fetcher(tmp_path, get=lambda url: calls.append(url) or b"hello")
    path = fetcher.file(SOURCE)
    assert path == tmp_path / "psi4" / "a" / "input.dat"
    assert path.read_bytes() == b"hello"
    assert fetcher.file(SOURCE) == path
    assert calls == ["https://example.org/a"]


def test_a_cached_file_that_changed_is_rejected(tmp_path):
    (tmp_path / "psi4" / "a").mkdir(parents=True)
    (tmp_path / "psi4" / "a" / "input.dat").write_bytes(b"hellO")
    with pytest.raises(ChecksumMismatch, match="does not match the recorded"):
        Fetcher(tmp_path, get=lambda url: b"hello").file(SOURCE)


def test_a_download_with_the_wrong_checksum_is_kept_as_rejected_and_not_used(tmp_path):
    with pytest.raises(ChecksumMismatch, match="kept as"):
        Fetcher(tmp_path, get=lambda url: b"tampered").file(SOURCE)
    assert not (tmp_path / "psi4" / "a" / "input.dat").exists()
    assert (tmp_path / "psi4" / "a" / "input.dat.rejected").read_bytes() == b"tampered"


def test_requests_to_cccbdb_are_spaced_fifteen_seconds_apart(tmp_path):
    now, sleeps = [100.0], []

    def sleep(seconds):
        sleeps.append(seconds)
        now[0] += seconds

    fetcher = Fetcher(tmp_path, get=lambda url: b"page", sleep=sleep, clock=lambda: now[0])
    fetcher.page("https://cccbdb.nist.gov/exp2x.asp?casno=1", "cccbdb/a.html")
    fetcher.page("https://cccbdb.nist.gov/exp2x.asp?casno=2", "cccbdb/b.html")
    assert sleeps == [15.0]


def test_a_rate_limited_request_waits_120_seconds_and_retries():
    answers = [RateLimited("slow down"), b"ok"]

    def get(url):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    sleeps = []
    fetcher = Fetcher("unused", get=get, sleep=sleeps.append)
    assert fetcher.download("https://example.org/x") == b"ok"
    assert sleeps == [120.0]


def test_a_request_still_rate_limited_after_three_attempts_fails():
    def get(url):
        raise RateLimited("slow down")

    sleeps = []
    with pytest.raises(FetchError, match="still rate limited after 3 attempts"):
        Fetcher("unused", get=get, sleep=sleeps.append).download("https://example.org/x")
    assert sleeps == [120.0, 120.0]


def test_http_get_treats_a_cloudflare_1015_body_as_rate_limited(monkeypatch):
    seen = {}

    def urlopen(request, timeout):
        seen["agent"] = request.get_header("User-agent")
        return io.BytesIO(b"error code: 1015")

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with pytest.raises(RateLimited):
        http_get("https://cccbdb.nist.gov/exp2x.asp?casno=1")
    assert seen["agent"] == fetch_module.USER_AGENT == "qchem-workbench-validation"
```

- [ ] **Step 3: Run them to see them fail**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_sources_and_fetch.py -v`

Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.validation'`.

- [ ] **Step 4: Write the package, the source list and the fetcher**

Create `src/qchem_workbench/validation/__init__.py`:

```python
"""The validation suite (spec section 6): tiers A0, A1, B and C.

It downloads cited reference data and checks each file's SHA-256, runs every calculation
through ``qcw run`` in the pinned engine image, and writes the published report. Run it with
``python -m qchem_workbench.validation``.
"""
```

Create `src/qchem_workbench/validation/sources.py`:

```python
"""The reference files the validation suite downloads, with their checksums and citations.

``data/sources.toml`` lists every file that has a fixed SHA-256. CCCBDB pages change from
request to request, so ``data/cccbdb.lock.toml`` holds the checksum of what the suite reads
from each page (cccbdb.record_checksum) instead.
"""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
SOURCES_FILE = DATA_DIR / "sources.toml"
CCCBDB_LOCK_FILE = DATA_DIR / "cccbdb.lock.toml"
_SHA256 = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class Dataset:
    key: str
    citation: str
    terms: str
    terms_source: str


@dataclass(frozen=True)
class Source:
    key: str  # the file's path inside the download cache, for example "gmtkn55/ISO34.tar"
    url: str
    sha256: str
    dataset: str


def load_datasets(path: Path = SOURCES_FILE) -> dict[str, Dataset]:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    return {key: Dataset(key, d["citation"], d["terms"], d["terms_source"])
            for key, d in data["dataset"].items()}


def load_sources(path: Path = SOURCES_FILE) -> dict[str, Source]:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    datasets = set(data["dataset"])
    sources: dict[str, Source] = {}
    for entry in data["file"]:
        source = Source(entry["key"], entry["url"], entry["sha256"], entry["dataset"])
        if not _SHA256.fullmatch(source.sha256):
            raise ValueError(f"{source.key}: sha256 must be 64 lower-case hexadecimal digits")
        if source.dataset not in datasets:
            raise ValueError(f"{source.key}: unknown dataset {source.dataset!r}")
        if source.key in sources:
            raise ValueError(f"{source.key} is listed twice")
        sources[source.key] = source
    return sources


def load_cccbdb_lock(path: Path = CCCBDB_LOCK_FILE) -> dict[str, str]:
    if not Path(path).is_file():
        return {}
    return dict(tomllib.loads(Path(path).read_text(encoding="utf-8")).get("records", {}))


def write_cccbdb_lock(records: dict[str, str], path: Path = CCCBDB_LOCK_FILE) -> None:
    lines = ["# Checksums of the records the validation suite reads from CCCBDB pages",
             "# (validation/cccbdb.py, record_checksum). Written by",
             "# `python -m qchem_workbench.validation fetch --update-cccbdb-lock`.",
             "", "[records]"]
    lines += [f'"{key}" = "{value}"' for key, value in sorted(records.items())]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
```

Create `src/qchem_workbench/validation/fetch.py`:

```python
"""Downloads into a local cache, each file verified against its recorded checksum."""

import hashlib
import os
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from .sources import Source

# A generic client name; the suite sends nothing that identifies the researcher.
USER_AGENT = "qchem-workbench-validation"
# CCCBDB answered Cloudflare "error code: 1015" (rate limited) after about twenty requests two
# seconds apart on 2026-11-24, and served every page with fifteen seconds between requests.
MIN_INTERVAL_SECONDS = {"cccbdb.nist.gov": 15.0}
RATE_LIMIT_WAIT_SECONDS = 120.0
ATTEMPTS = 3


class ChecksumMismatch(Exception):
    """A downloaded or cached file does not have its recorded SHA-256."""


class FetchError(Exception):
    """A file could not be downloaded."""


class RateLimited(Exception):
    """The server asked the client to slow down."""


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def http_get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        if exc.code in (429, 503):
            raise RateLimited(f"{url}: HTTP {exc.code}") from exc
        raise FetchError(f"{url}: HTTP {exc.code} {exc.reason}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FetchError(f"{url}: {exc}") from exc
    if body.startswith(b"error code: 1015"):
        raise RateLimited(f"{url}: Cloudflare error 1015")
    return body


def _write_atomically(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix=".part") as fh:
        fh.write(data)
        tmp = Path(fh.name)
    os.replace(tmp, path)


@dataclass
class Fetcher:
    cache_dir: Path
    get: Callable[[str], bytes] = http_get
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    _last_request: dict[str, float] = field(default_factory=dict)

    def file(self, source: Source) -> Path:
        """Return the cached path of ``source``, downloading it first when it is missing. The
        file is checked against its recorded SHA-256 every time, and a download that does not
        match is kept beside the cache as ``<name>.rejected`` and never used."""
        path = Path(self.cache_dir) / source.key
        if path.is_file():
            actual = sha256_of(path.read_bytes())
            if actual != source.sha256:
                raise ChecksumMismatch(
                    f"{path}: SHA-256 {actual} does not match the recorded {source.sha256}; "
                    "delete the file to download it again")
            return path
        data = self.download(source.url)
        actual = sha256_of(data)
        if actual != source.sha256:
            rejected = path.with_name(path.name + ".rejected")
            _write_atomically(rejected, data)
            raise ChecksumMismatch(
                f"{source.url}: SHA-256 {actual} does not match the recorded {source.sha256}; "
                f"the download was kept as {rejected} and not used")
        _write_atomically(path, data)
        return path

    def page(self, url: str, key: str) -> Path:
        """Return a cached page that has no fixed checksum (CCCBDB), downloading it when it is
        missing. The caller checks what it reads from the page against the CCCBDB lock."""
        path = Path(self.cache_dir) / key
        if not path.is_file():
            _write_atomically(path, self.download(url))
        return path

    def download(self, url: str) -> bytes:
        host = urlsplit(url).hostname or ""
        for attempt in range(1, ATTEMPTS + 1):
            interval = MIN_INTERVAL_SECONDS.get(host, 0.0)
            last = self._last_request.get(host)
            if last is not None and self.clock() - last < interval:
                self.sleep(interval - (self.clock() - last))
            self._last_request[host] = self.clock()
            try:
                return self.get(url)
            except RateLimited:
                if attempt == ATTEMPTS:
                    raise FetchError(f"{url}: still rate limited after {ATTEMPTS} attempts; "
                                     "wait and run the command again") from None
                self.sleep(RATE_LIMIT_WAIT_SECONDS)
        raise AssertionError("unreachable")
```

The checksums below were measured on 2026-11-24 from the files at these URLs.

Create `src/qchem_workbench/validation/data/sources.toml`:

```toml
# Reference files downloaded by the validation suite. The suite downloads each file from its
# original source, checks its SHA-256 and keeps it only in the local cache (validation-cache/,
# ignored by git). Extracts the suite needs in the repository (data/*.toml) cite their sources. Checksums were measured on 2026-11-24.
# Licence and terms findings for each dataset are recorded in docs/decisions.md, "Validation
# reference data".

[dataset.gmtkn55]
citation = "L. Goerigk, A. Hansen, C. Bauer, S. Ehrlich, A. Najibi and S. Grimme, Phys. Chem. Chem. Phys. 2017, 19, 32184-32215, https://doi.org/10.1039/C7CP04913G"
terms = "No licence or terms of use stated on the GMTKN55 pages (checked 2026-11-24). Downloaded at run time and cited; not redistributed."
terms_source = "https://www.chemie.uni-bonn.de/grimme/de/software/gmtkn/gmtkn55"

[dataset.psi4]
citation = "D. G. A. Smith et al., Psi4 1.4: Open-source software for high-throughput quantum chemistry, J. Chem. Phys. 2020, 152, 184108, https://doi.org/10.1063/5.0006002; test files from psi4/psi4 at tag v1.10 (commit f2492db10de56b30b188239bdc6b4cfbc4a23bd5)"
terms = "LGPL-3.0 (COPYING.LESSER at the pinned commit). Downloaded at run time; not redistributed."
terms_source = "https://github.com/psi4/psi4/blob/f2492db10de56b30b188239bdc6b4cfbc4a23bd5/COPYING.LESSER"

[dataset.shimanouchi]
citation = "T. Shimanouchi, Tables of Molecular Vibrational Frequencies, Consolidated Volume I, NSRDS-NBS 39 (National Bureau of Standards, Washington, 1972), https://nvlpubs.nist.gov/nistpubs/Legacy/NSRDS/nbsnsrds39.pdf"
terms = "The PDF's title page states: copyright 1972 by the Secretary of Commerce on behalf of the United States Government. The suite downloads the PDF at run time to check its committed, cited transcription."
terms_source = "https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications"

[dataset.cccbdb]
citation = "NIST Computational Chemistry Comparison and Benchmark Database, NIST Standard Reference Database Number 101, Release 22, May 2022, R. D. Johnson III (ed.), https://doi.org/10.18434/T47C7Z"
terms = "The site offers no bulk download. The suite reads two pages per molecule at run time, at most one request every 15 seconds, and keeps the pages only in its local cache."
terms_source = "https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications"

# GMTKN55 serves these files over HTTP only: HTTPS connections to www.thch.uni-bonn.de were
# refused on 2026-11-24. The recorded checksums protect the downloads.

[[file]]
key = "gmtkn55/ISO34.tar"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/ISO34.tar"
sha256 = "f9aa2508b0d611b4e4d74a1285821b0b767ab9a752272bb8148980d66bc301f0"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/CHARGE_MULTIPLICITY_ISO34.txt"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/CHARGE_MULTIPLICITY_ISO34.txt"
sha256 = "ca8b684ea1ccd0c68d0d7ffd67646288d43c16fe5d6c2c9519beabed2754bbea"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/results/ISO34/r2SCAN-3c.html"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/results/ISO34/r2SCAN-3c/result.html"
sha256 = "fcd35aabc517e3dd0cae49a560e64c10225057c555c2742b4263b579539eee5c"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/results/ISO34/PBE0.html"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/results/ISO34/PBE0/result.html"
sha256 = "54bd01ec8ea96c55b86c920b67346f940a41e4a625ee2ba3b41591060d66ca36"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/TAUT15.tar"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/TAUT15.tar"
sha256 = "a117f0f320d42511d26c54e7af519425097c73442f691b1be2b497dd4de3e8d4"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/CHARGE_MULTIPLICITY_TAUT15.txt"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/CHARGE_MULTIPLICITY_TAUT15.txt"
sha256 = "be95f2a7f49ea1a8f01a0ad9caafa23e0cc14e9bacc6d38846e1ea26b74568a0"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/results/TAUT15/r2SCAN-3c.html"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/results/TAUT15/r2SCAN-3c/result.html"
sha256 = "cad7a0fff1774e748bb5a045df07eb07c9cb6a8d8999c89379b787eb8fb72e99"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/results/TAUT15/PBE0.html"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/results/TAUT15/PBE0/result.html"
sha256 = "010779aa567de761057b1f5503ab388c8697ae54a2eb67488394d4f1b958f411"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/ACONF.tar"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/ACONF.tar"
sha256 = "4394352c94c66dc023a3aeac9a9667f054963f2218859c4e5d746c32cc6c66e9"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/CHARGE_MULTIPLICITY_ACONF.txt"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/CHARGE_MULTIPLICITY_ACONF.txt"
sha256 = "b2e6b0a1ad9c68b772ffa1894c03471de346eaec5789e3a973be94c6010d43a1"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/results/ACONF/r2SCAN-3c.html"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/results/ACONF/r2SCAN-3c/result.html"
sha256 = "329b6aa07b664ecaf84eb266557250622d4c4bdb9348baae86ec0b1f34c1e3a5"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/results/ACONF/PBE0.html"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/results/ACONF/PBE0/result.html"
sha256 = "bb5aa4868e9e54019a70487703dcbe0c20c4b6379b138acda77c9334610fd29f"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/SCONF.tar"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/SCONF.tar"
sha256 = "c575af83f0f8a4ac3ef709e4ce128bdc2594277f1983bae6006d56e261740b7a"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/CHARGE_MULTIPLICITY_SCONF.txt"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/CHARGE_MULTIPLICITY_SCONF.txt"
sha256 = "bb7690e1643306f28c241322ef85dfb8b66a12660316d2f35af4c5be5f0c95f3"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/results/SCONF/r2SCAN-3c.html"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/results/SCONF/r2SCAN-3c/result.html"
sha256 = "32f72acc5106b0f3cfa2f567efb786104dfdf93d787fd0a030fbadbd7bb68c08"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/results/SCONF/PBE0.html"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/results/SCONF/PBE0/result.html"
sha256 = "d99c76a7b07288be8a39ba1551da38c247f466c9e9e7aa85b00d51f95dc81fd8"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/BUT14DIOL.tar"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/BUT14DIOL.tar"
sha256 = "834a00aaa9b2019d8a25744e406ae1e1da10226ead9193256bdd6cd7df6f5f74"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/CHARGE_MULTIPLICITY_BUT14DIOL.txt"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/CHARGE_MULTIPLICITY_BUT14DIOL.txt"
sha256 = "9aa2713645d8cdf8cd5e258b2020f33c101471b1ab6c4e0b94e704305b5177ca"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/results/BUT14DIOL/r2SCAN-3c.html"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/results/BUT14DIOL/r2SCAN-3c/result.html"
sha256 = "8186469333a261d7e7261cce3f9c2477ab428e3d6b7c7e1797dff229bd7491df"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/results/BUT14DIOL/PBE0.html"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/results/BUT14DIOL/PBE0/result.html"
sha256 = "a157bf180fed50d35d29229ee768cd48e5bab09753266f8801617bb6cfd066da"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/Amino20x4.tar"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/Amino20x4.tar"
sha256 = "b8744bead1dfabe9aab3e332311fe93fe16a7d26b5b70a035f262fff6006e347"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/CHARGE_MULTIPLICITY_Amino20x4.txt"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/CHARGE_MULTIPLICITY_Amino20x4.txt"
sha256 = "079feac148e5d91204b1abbba6654a36f0314f53f98f3a60ed10cd05f72b64e2"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/results/Amino20x4/r2SCAN-3c.html"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/results/Amino20x4/r2SCAN-3c/result.html"
sha256 = "88c9825154dbdbd5ba323bb76338dcf5b2fc54e9a7877cb51295421b1e083bf2"
dataset = "gmtkn55"

[[file]]
key = "gmtkn55/results/Amino20x4/PBE0.html"
url = "http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/results/Amino20x4/PBE0/result.html"
sha256 = "c7767465a26996934b732dcf18565d925df46762bffbc0567195f6e4271869e7"
dataset = "gmtkn55"

[[file]]
key = "psi4/scf1/input.dat"
url = "https://raw.githubusercontent.com/psi4/psi4/f2492db10de56b30b188239bdc6b4cfbc4a23bd5/tests/scf1/input.dat"
sha256 = "a2ba60536cb207cdfe6c700afd69a36838c6b6d13737e11cb8c10dcf90a20b57"
dataset = "psi4"

[[file]]
key = "psi4/castup1/input.dat"
url = "https://raw.githubusercontent.com/psi4/psi4/f2492db10de56b30b188239bdc6b4cfbc4a23bd5/tests/castup1/input.dat"
sha256 = "3f75a5280c863fa3103059c35ac97d4ebcc76d32a3cac5daf3b70edaad957921"
dataset = "psi4"

[[file]]
key = "psi4/sad1/input.dat"
url = "https://raw.githubusercontent.com/psi4/psi4/f2492db10de56b30b188239bdc6b4cfbc4a23bd5/tests/sad1/input.dat"
sha256 = "4b6434daaf031a6d0f5bcc6e988d59384e9d8622a20d763080caa3c09e4ca910"
dataset = "psi4"

[[file]]
key = "psi4/scf4/input.dat"
url = "https://raw.githubusercontent.com/psi4/psi4/f2492db10de56b30b188239bdc6b4cfbc4a23bd5/tests/scf4/input.dat"
sha256 = "aa2e2b19b5185656170ecf3d870b5b58ab627a826d7f1833abd7666ec74c5646"
dataset = "psi4"

[[file]]
key = "psi4/dft-b3lyp/output.ref"
url = "https://raw.githubusercontent.com/psi4/psi4/f2492db10de56b30b188239bdc6b4cfbc4a23bd5/tests/dft-b3lyp/output.ref"
sha256 = "69c66664030d40eefc18bf4ac0e84cf5e79f043b3272c41b4b3c28f52f150869"
dataset = "psi4"

[[file]]
key = "psi4/dft-custom-hybrid/output.ref"
url = "https://raw.githubusercontent.com/psi4/psi4/f2492db10de56b30b188239bdc6b4cfbc4a23bd5/tests/dft-custom-hybrid/output.ref"
sha256 = "23afdb9b62415a352c48ea9b2ef72fce3e3311bbec983a2d6855e636028a235e"
dataset = "psi4"

[[file]]
key = "shimanouchi/nbsnsrds39.pdf"
url = "https://nvlpubs.nist.gov/nistpubs/Legacy/NSRDS/nbsnsrds39.pdf"
sha256 = "56f86947c83a2e83cdde665ced59c101de1b7d379a9ed1acadac0c61d8db8191"
dataset = "shimanouchi"
```

- [ ] **Step 5: Run the tests**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_sources_and_fetch.py -v`

Expected: 13 passed.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml uv.lock .gitignore src/qchem_workbench/validation/__init__.py src/qchem_workbench/validation/sources.py src/qchem_workbench/validation/fetch.py src/qchem_workbench/validation/data/sources.toml tests/validation/__init__.py tests/validation/test_sources_and_fetch.py
git commit -m "Add the validation package with its checksummed source list and a cached downloader"
```

### Task 4: Read GMTKN55 reactions, charges, geometries and published results

**Files:**
- Create: `src/qchem_workbench/validation/htmltables.py`, `src/qchem_workbench/validation/gmtkn55.py`
- Test: `tests/validation/test_gmtkn55.py`

**Interfaces:**
- Consumes: `Molecule.from_xyz` (core/molecule.py).
- Produces: `Table(title, rows)` and `read_tables(html) -> list[Table]`; `Reaction(index, systems, stoichiometry, reference_kcal_per_mol)`, `PublishedResults(column, references_kcal_per_mol, deviations_kcal_per_mol, md, mad, rmsd)` with `.reaction_energy_kcal_per_mol(index)`, `parse_res(text)`, `parse_charges(text)`, `parse_results_page(html, column, reactions)`, `read_systems(archive, subset, charges, names) -> dict[str, Molecule]`, `reaction_energy_kcal_per_mol(reaction, energies_hartree)`, `HARTREE_TO_KCAL_PER_MOL`, `KCAL_TO_KJ`.

- [ ] **Step 1: Write the failing tests**

The fixtures copy the layout of the GMTKN55 files, including the quirks found on 2026-11-24 (the `tmer2_GMTKN2` prefix, the "i12" row label and shortened names), with made-up names and values.

Create `tests/validation/test_gmtkn55.py`:

```python
import io
import tarfile

import pytest

from qchem_workbench.validation.gmtkn55 import (
    HARTREE_TO_KCAL_PER_MOL,
    Reaction,
    parse_charges,
    parse_res,
    parse_results_page,
    reaction_energy_kcal_per_mol,
    read_systems,
)

# Synthetic files in the GMTKN55 formats; the names and values are made up.
RES = """w=$1
#comment line
tmer2_GMTKN HIS_xaq HIS_xam x -1 1  $1  0.598
tmer2_GMTKN2 HIS_xaq HIS_xab x  -1 1   $w -0.50
"""

RESULTS_HTML = """<table>
<tr><th> # </th><th colspan="2"> Systems </th><th colspan="2"> Stoichiometry </th>
<th> Ref. </th><th> without </th><th> D3(0) </th><th> D3(BJ) </th></tr>
<tr align=right><td> 1 </td><td> HIS_xa </td><td> HIS_xam </td><td> -1 </td><td>1 </td>
<td> 0.58 </td><td> 0.10 </td><td> 0.05 </td><td> -0.02 </td></tr>
<tr align=right><td> i2 </td><td> HIS_xa </td><td> HIS_xab </td><td> -1 </td><td>1 </td>
<td> -0.50 </td><td> 0.20 </td><td> 0.15 </td><td> 0.12 </td></tr>
<tr align=right><td> MD </td><td></td><td></td><td></td><td></td><td></td>
<td> 0.15 </td><td> 0.10 </td><td> 0.05 </td></tr>
<tr align=right><td> MAD </td><td></td><td></td><td></td><td></td><td></td>
<td> 0.15 </td><td> 0.10 </td><td> 0.07 </td></tr>
<tr align=right><td> RMSD </td><td></td><td></td><td></td><td></td><td></td>
<td> 0.16 </td><td> 0.11 </td><td> 0.09 </td></tr>
</table>"""


def test_parse_res_reads_systems_counts_and_reference_including_the_taut15_prefix():
    assert parse_res(RES) == [
        Reaction(1, ("HIS_xaq", "HIS_xam"), (-1, 1), 0.598),
        Reaction(2, ("HIS_xaq", "HIS_xab"), (-1, 1), -0.5),
    ]


def test_parse_res_rejects_a_reaction_line_without_the_x_separator():
    with pytest.raises(ValueError, match="without the 'x' separator"):
        parse_res("tmer2_GMTKN A B -1 1 $w 1.0\n")


def test_parse_charges_reads_charge_and_multiplicity():
    assert parse_charges("E1 0 1\nE2 -1 1\n\n") == {"E1": (0, 1), "E2": (-1, 1)}


def test_parse_results_page_takes_the_named_column_and_matches_rows_by_position():
    published = parse_results_page(RESULTS_HTML, "D3(BJ)", parse_res(RES))
    assert published.deviations_kcal_per_mol == {1: -0.02, 2: 0.12}
    assert published.references_kcal_per_mol == {1: 0.58, 2: -0.5}
    assert (published.md, published.mad, published.rmsd) == (0.05, 0.07, 0.09)


def test_a_published_reaction_energy_is_the_page_reference_plus_its_deviation():
    published = parse_results_page(RESULTS_HTML, "without", parse_res(RES))
    assert published.reaction_energy_kcal_per_mol(1) == pytest.approx(0.68, abs=1e-12)


def test_a_results_row_whose_systems_differ_from_the_res_file_is_rejected():
    html = RESULTS_HTML.replace("HIS_xab", "HIS_xzz")
    with pytest.raises(ValueError, match="does not match reaction 2"):
        parse_results_page(html, "D3(BJ)", parse_res(RES))


def test_a_results_page_without_the_requested_column_is_rejected():
    with pytest.raises(ValueError, match="no column 'r2SCAN-3c'"):
        parse_results_page(RESULTS_HTML, "r2SCAN-3c", parse_res(RES))


def _archive(tmp_path, members: dict[str, str]):
    path = tmp_path / "SUB.tar"
    with tarfile.open(path, "w") as tar:
        for name, text in members.items():
            data = text.encode()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path


def test_read_systems_reads_struc_xyz_from_the_archive_with_its_charge(tmp_path):
    archive = _archive(tmp_path, {"SUB/A1/struc.xyz": "1\nfrom ORCA\nNe 0.0 0.0 0.0\n"})
    molecules = read_systems(archive, "SUB", {"A1": (0, 1)}, ["A1"])
    assert molecules["A1"].elements == ("Ne",)
    assert molecules["A1"].name == "SUB/A1"
    assert molecules["A1"].charge == 0


def test_read_systems_names_a_system_missing_from_the_archive(tmp_path):
    archive = _archive(tmp_path, {"SUB/A1/struc.xyz": "1\n\nNe 0.0 0.0 0.0\n"})
    with pytest.raises(ValueError, match="has no SUB/B2/struc.xyz"):
        read_systems(archive, "SUB", {"B2": (0, 1)}, ["B2"])


def test_a_reaction_energy_of_one_millihartree_is_0_6275_kcal_per_mol():
    reaction = Reaction(1, ("A", "B"), (-1, 1), 0.0)
    energy = reaction_energy_kcal_per_mol(reaction, {"A": -100.0, "B": -99.999})
    assert HARTREE_TO_KCAL_PER_MOL == 627.5094740630558
    assert energy == pytest.approx(0.6275094740630558, abs=1e-9)
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_gmtkn55.py -v`

Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.validation.gmtkn55'`.

- [ ] **Step 3: Write the table reader and the GMTKN55 parsers**

Create `src/qchem_workbench/validation/htmltables.py`:

```python
"""A small HTML table reader for the reference pages that the validation suite downloads.

CCCBDB pages leave many cells unclosed (``<TD>`` with no ``</TD>``), so a cell also ends at
the next cell, row or table tag. A ``<div title="...">`` before a table names it, which is how
CCCBDB labels its boxes.
"""

from dataclasses import dataclass, field
from html.parser import HTMLParser


@dataclass
class Table:
    title: str | None
    rows: list[list[str]] = field(default_factory=list)


class _TableReader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[Table] = []
        self.open: list[Table] = []
        self._cell: list[str] | None = None
        self._title: str | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "div":
            title = dict(attrs).get("title")
            if title:
                self._title = title
        elif tag == "table":
            self.end_cell()
            self.open.append(Table(self._title))
        elif tag == "tr" and self.open:
            self.end_cell()
            self.open[-1].rows.append([])
        elif tag in ("td", "th") and self.open:
            self.end_cell()
            if not self.open[-1].rows:
                self.open[-1].rows.append([])
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th", "tr"):
            self.end_cell()
        elif tag == "table" and self.open:
            self.end_cell()
            self.tables.append(self.open.pop())

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)

    def end_cell(self) -> None:
        if self._cell is not None and self.open:
            self.open[-1].rows[-1].append(" ".join("".join(self._cell).split()))
        self._cell = None


def read_tables(html: str) -> list[Table]:
    """Return every table in ``html`` in the order it closes, each row as a list of cell texts
    with runs of whitespace collapsed to one space."""
    reader = _TableReader()
    reader.feed(html)
    reader.close()
    while reader.open:  # a table the page never closed
        reader.end_cell()
        reader.tables.append(reader.open.pop())
    return reader.tables
```

Create `src/qchem_workbench/validation/gmtkn55.py`:

```python
"""GMTKN55 subsets: reactions, charges, geometries and published per-reaction results.

Source: L. Goerigk, A. Hansen, C. Bauer, S. Ehrlich, A. Najibi and S. Grimme, Phys. Chem. Chem.
Phys. 2017, 19, 32184 (https://doi.org/10.1039/C7CP04913G), and the GMTKN55 web pages that
distribute its geometries, reference values and per-functional results
(https://www.chemie.uni-bonn.de/grimme/de/software/gmtkn/gmtkn55).
"""

import tarfile
from dataclasses import dataclass
from pathlib import Path

from ..core.molecule import Molecule
from .htmltables import read_tables

# CODATA 2018: 1 hartree = 4.3597447222071e-18 J, N_A = 6.02214076e23 /mol, 1 kcal = 4184 J.
HARTREE_TO_KCAL_PER_MOL = 627.5094740630558
KCAL_TO_KJ = 4.184


@dataclass(frozen=True)
class Reaction:
    index: int  # 1-based, in the order of the subset's .res file
    systems: tuple[str, ...]
    stoichiometry: tuple[int, ...]
    reference_kcal_per_mol: float


@dataclass(frozen=True)
class PublishedResults:
    """One column of a GMTKN55 results page, in kcal/mol, keyed by reaction index.

    A page's deviations (result - reference) are taken from the reference values the page
    itself lists, which can differ from the subset's .res file (the r2SCAN-3c page for ACONF
    does), so the published reaction energy is the page's reference plus its deviation.
    """

    column: str
    references_kcal_per_mol: dict[int, float]
    deviations_kcal_per_mol: dict[int, float]
    md: float
    mad: float
    rmsd: float

    def reaction_energy_kcal_per_mol(self, index: int) -> float:
        return self.references_kcal_per_mol[index] + self.deviations_kcal_per_mol[index]


def parse_res(text: str) -> list[Reaction]:
    """Read the reaction lines of a subset's .res file.

    A reaction line starts with ``tmer2_GMTKN`` (``tmer2_GMTKN2`` in TAUT15), names the
    systems, then ``x``, then one stoichiometric count per system, a weight (``$w`` or ``$1``)
    and the reference value in kcal/mol.
    """
    reactions: list[Reaction] = []
    for line in text.splitlines():
        parts = line.split()
        if not parts or not parts[0].startswith("tmer2_GMTKN"):
            continue
        if "x" not in parts:
            raise ValueError(f"reaction line without the 'x' separator: {line!r}")
        x = parts.index("x")
        systems = tuple(parts[1:x])
        counts = parts[x + 1:x + 1 + len(systems)]
        rest = parts[x + 1 + len(systems):]
        if not systems or len(counts) != len(systems) or len(rest) != 2:
            raise ValueError(f"cannot read the reaction line {line!r}")
        reactions.append(Reaction(len(reactions) + 1, systems,
                                  tuple(int(c) for c in counts), float(rest[1])))
    if not reactions:
        raise ValueError("the .res file has no tmer2_GMTKN reaction lines")
    return reactions


def parse_charges(text: str) -> dict[str, tuple[int, int]]:
    """Read a CHARGE_MULTIPLICITY file: one ``system charge multiplicity`` line per system."""
    charges: dict[str, tuple[int, int]] = {}
    for line in text.splitlines():
        parts = line.split()
        if not parts:
            continue
        if len(parts) != 3:
            raise ValueError(f"cannot read the charge line {line!r}")
        charges[parts[0]] = (int(parts[1]), int(parts[2]))
    return charges


def parse_results_page(html: str, column: str, reactions: list[Reaction]) -> PublishedResults:
    """Read one functional's results page for a subset, matching its rows to the .res file.

    The k-th data row belongs to the k-th reaction of the .res file, and each system name on
    the page must equal or begin the reaction's system name, because the pages shorten some
    names (Amino20x4 lists "HIS_xa" for "HIS_xaq"). The row's first cell is not used: one page
    labels a row "i12" (TAUT15).
    """
    tables = [t for t in read_tables(html) if t.rows and "Ref." in t.rows[0]]
    if len(tables) != 1:
        raise ValueError(f"expected one results table, found {len(tables)}")
    rows = tables[0].rows
    labels = rows[0][rows[0].index("Ref.") + 1:]
    if column not in labels:
        raise ValueError(f"the results page has no column {column!r}; it has {labels}")
    from_end = len(labels) - labels.index(column)
    references: dict[int, float] = {}
    deviations: dict[int, float] = {}
    summary: dict[str, float] = {}
    data_rows = 0
    for row in rows[1:]:
        if not row:
            continue
        if row[0] in ("MD", "MAD", "RMSD"):
            summary[row[0]] = float(row[-from_end])
            continue
        data_rows += 1
        if data_rows > len(reactions):
            raise ValueError(f"the results page has more rows than the {len(reactions)} "
                             "reactions of the .res file")
        reaction = reactions[data_rows - 1]
        n = len(reaction.systems)
        shown = row[1:1 + n]
        if len(shown) != n or not all(
                name and full.startswith(name)
                for name, full in zip(shown, reaction.systems, strict=True)):
            raise ValueError(f"row {data_rows} of the results page lists {shown}, which does "
                             f"not match reaction {reaction.index} of the .res file "
                             f"({list(reaction.systems)})")
        references[reaction.index] = float(row[1 + 2 * n])
        deviations[reaction.index] = float(row[-from_end])
    if data_rows != len(reactions):
        raise ValueError(f"the results page has {data_rows} reaction rows but the .res file "
                         f"has {len(reactions)} reactions")
    if set(summary) != {"MD", "MAD", "RMSD"}:
        raise ValueError("the results page lacks its MD, MAD or RMSD row")
    return PublishedResults(column, references, deviations, summary["MD"], summary["MAD"],
                            summary["RMSD"])


def read_systems(archive: Path, subset: str, charges: dict[str, tuple[int, int]],
                 names: list[str]) -> dict[str, Molecule]:
    """Read each named system's struc.xyz from the subset's tar archive without extracting it."""
    molecules: dict[str, Molecule] = {}
    with tarfile.open(archive) as tar:
        for name in names:
            member = f"{subset}/{name}/struc.xyz"
            try:
                handle = tar.extractfile(member)
            except KeyError:
                raise ValueError(f"{Path(archive).name} has no {member}") from None
            if handle is None:
                raise ValueError(f"{Path(archive).name}: {member} is not a regular file")
            if name not in charges:
                raise ValueError(f"{subset}: the charge file has no entry for {name}")
            charge, multiplicity = charges[name]
            molecules[name] = Molecule.from_xyz(handle.read().decode("utf-8"), charge=charge,
                                                multiplicity=multiplicity,
                                                name=f"{subset}/{name}")
    return molecules


def reaction_energy_kcal_per_mol(reaction: Reaction, energies_hartree: dict[str, float]) -> float:
    return HARTREE_TO_KCAL_PER_MOL * sum(
        count * energies_hartree[system]
        for system, count in zip(reaction.systems, reaction.stoichiometry, strict=True))
```

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_gmtkn55.py -v`

Expected: 10 passed.

- [ ] **Step 5: Commit**

```bash
git add src/qchem_workbench/validation/htmltables.py src/qchem_workbench/validation/gmtkn55.py tests/validation/test_gmtkn55.py
git commit -m "Read GMTKN55 reactions, charges, geometries and published per-reaction results"
```

### Task 5: Read reference values from Psi4 test files

**Files:**
- Create: `src/qchem_workbench/validation/psi4ref.py`
- Test: `tests/validation/test_psi4ref.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `assigned_value(text, name) -> float | list[float]` and `output_total_energies(text) -> list[float]`. The function is not named `test_...`, so pytest never collects it.

- [ ] **Step 1: Write the failing tests**

Create `tests/validation/test_psi4ref.py`:

```python
import pytest

from qchem_workbench.validation.psi4ref import assigned_value, output_total_energies

INPUT = """#! RHF test
nucenergy =    2.6458860533     #TEST
refenergy =  -25.10354689562797 #TEST

refENuc = [ 9.78588587740,  9.780670144878629,     #TEST
             8.807297289661147 ] #TEST

compare_values(nucenergy, bh.nuclear_repulsion_energy(), 9, "Nuclear repulsion energy")
"""

OUTPUT = """    Nuclear Repulsion Energy =              9.1638301459659299
    Total Energy =                        -76.4445770970312708
   @DF-RKS iter   1:   -76.40000000000000
    Total Energy =                        -75.9741547597007667
"""


def test_assigned_value_reads_a_number_assigned_at_the_start_of_a_line():
    assert assigned_value(INPUT, "nucenergy") == 2.6458860533
    assert assigned_value(INPUT, "refenergy") == -25.10354689562797


def test_assigned_value_reads_a_list_that_spans_lines_with_test_comments():
    assert assigned_value(INPUT, "refENuc") == [9.7858858774, 9.780670144878629,
                                                8.807297289661147]


def test_assigned_value_rejects_a_name_that_is_never_assigned():
    with pytest.raises(ValueError, match="found 0"):
        assigned_value(INPUT, "refscf")


def test_output_total_energies_lists_every_total_energy_line_in_order():
    assert output_total_energies(OUTPUT) == [-76.44457709703127, -75.97415475970077]
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_psi4ref.py -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Write the reader**

Create `src/qchem_workbench/validation/psi4ref.py`:

```python
"""Reference values from Psi4's test suite (LGPL-3.0, https://github.com/psi4/psi4/tree/master/tests).

A test input assigns its reference values to Python variables, for example
``refenergy = -25.10354689562797 #TEST``, and a test's ``output.ref`` holds the output of the
run that produced them.
"""

import re

_NUMBER = r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?"
_TOTAL_ENERGY = re.compile(rf"^\s*Total Energy =\s+({_NUMBER})\s*$", re.M)


def assigned_value(text: str, name: str) -> float | list[float]:
    """Return the number, or list of numbers, assigned to ``name`` at the start of a line."""
    pattern = re.compile(rf"^\s*{re.escape(name)}\s*=\s*(\[[^\]]*\]|{_NUMBER})", re.M)
    found = pattern.findall(text)
    if len(found) != 1:
        raise ValueError(f"expected one assignment to {name!r}, found {len(found)}")
    value = found[0]
    if value.startswith("["):
        body = re.sub(r"#[^\n]*", "", value[1:-1])
        return [float(v) for v in re.findall(_NUMBER, body)]
    return float(value)


def output_total_energies(text: str) -> list[float]:
    """Return every ``Total Energy =`` value of an output.ref file, in order."""
    return [float(v) for v in _TOTAL_ENERGY.findall(text)]
```

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_psi4ref.py -v`

Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add src/qchem_workbench/validation/psi4ref.py tests/validation/test_psi4ref.py
git commit -m "Read reference values from Psi4 test inputs and outputs"
```

### Task 6: Read CCCBDB experimental geometries and dipoles, and measure internal coordinates

**Files:**
- Create: `src/qchem_workbench/validation/cccbdb.py`, `src/qchem_workbench/validation/geometry.py`
- Test: `tests/validation/test_cccbdb_and_geometry.py`

**Interfaces:**
- Consumes: `read_tables` (Task 4); `normalise_symbol` (core/elements.py); `Molecule`.
- Produces: `GEOMETRY_URL`, `PROPERTIES_URL`, `InternalCoordinate(label, kind, value, atoms, reference, comment)`, `ExperimentalGeometry(release, elements, coordinates_angstrom, internal_coordinates)`, `ExperimentalDipole(release, total_debye, reference, comment)`, `parse_geometry_page(html)`, `parse_properties_page(html) -> ExperimentalDipole | None`, `record_checksum(record) -> str`, `structure_type(comment) -> str`; `distance`, `angle_degrees`, `dihedral_degrees`, `is_linear(coordinates)`, `GeometryComparison` with `.deviation`, `compare_geometry(reference, molecule) -> list[GeometryComparison]`.

- [ ] **Step 1: Write the failing tests**

The fixtures copy CCCBDB's page layout, including its unclosed `<TD>` cells and a dummy atom (index 255) on a symmetry axis, with made-up values.

Create `tests/validation/test_cccbdb_and_geometry.py`:

```python
import pytest

from qchem_workbench.core.molecule import Molecule
from qchem_workbench.validation.cccbdb import (
    InternalCoordinate,
    parse_geometry_page,
    parse_properties_page,
    record_checksum,
    structure_type,
)
from qchem_workbench.validation.geometry import (
    angle_degrees,
    compare_geometry,
    dihedral_degrees,
    distance,
    is_linear,
)

# Synthetic pages in CCCBDB's layout, including its unclosed <TD> cells; the values are made up.
GEOMETRY_HTML = """<html><body>
<p>Release 22 (May 2022) Standard Reference Database 101</p>
<table class="border">
<tr><th rowspan=2>Description</th><th rowspan=2>Value</th><th colspan=4>Connectivity</th>
<th rowspan=2>Reference</th><th rowspan=2>Comment</th></tr>
<tr><th>Atom 1</th><th>Atom 2</th><th>Atom 3</th><th>Atom 4</th></tr>
<tr><td>rOH</td><td>0.96</td><td>1</td><td>2</td><td></td><td></td><td>2000Abc</td><td>re</td></tr>
<tr><td>aHOH</td><td>103.4</td><td>2</td><td>1</td><td>3</td><td></td><td>2000Abc</td>
<td>r0</td></tr>
<tr><td>aXOH</td><td>128.3</td><td>255</td><td>1</td><td>2</td><td></td><td></td>
<td>from symmetry</td></tr>
</table>
<table class="border">
<TR><TH>Atom</TH><TH>x (&Aring;)</TH><TH>y (&Aring;)</TH><TH>z (&Aring;)</TH></TR>
  <TR><TD>O1
      <TD class="num">0.0000
      <TD class="num">0.0000
      <TD class="num">0.1200
  <TR><TD>H2
      <TD class="num">0.0000
      <TD class="num">0.7600
      <TD class="num">-0.4800
  <TR><TD>H3
      <TD class="num">0.0000
      <TD class="num">-0.7600
      <TD class="num">-0.4800
</TABLE>
</body></html>"""

PROPERTIES_HTML = """<html><body>Release 22 (May 2022)
<div class="box" title="Electric dipole moment"><table class="border">
<tr><th>State</th><th>Config</th><th>State description</th><th>Conf description</th>
<th>Exp. min.</th><th colspan=4>Dipole (Debye)</th><th>Reference</th><th>comment</th>
<th>Point Group</th><th colspan=2>Components</th></tr>
<tr><th>x</th><th>y</th><th>z</th><th>total</th><th>dipole</th><th>quadrupole</th></tr>
<tr><td>1</td><td>1</td><td>1A1</td><td>C2v</td><td>True</td><td></td><td></td><td></td>
<td>1.900</td><td>2000Abc/Def:1</td><td>MW &mu;0</td><td>C2v</td><td>1</td><td>2</td></tr>
<tr><td>1</td><td>2</td><td>1A'</td><td>Cs</td><td></td><td></td><td></td><td></td>
<td>2.500</td><td>2001Ghi</td><td>MW</td><td>Cs</td><td>2</td><td>3</td></tr>
</table></div></body></html>"""


def test_parse_geometry_page_reads_coordinates_and_internal_coordinates():
    geometry = parse_geometry_page(GEOMETRY_HTML)
    assert geometry.release == "Release 22 (May 2022)"
    assert geometry.elements == ("O", "H", "H")
    assert geometry.coordinates_angstrom == ((0.0, 0.0, 0.12), (0.0, 0.76, -0.48),
                                             (0.0, -0.76, -0.48))
    assert geometry.internal_coordinates[0] == InternalCoordinate(
        "rOH", "distance", 0.96, (1, 2), "2000Abc", "re")
    assert [c.atoms for c in geometry.internal_coordinates] == [(1, 2), (2, 1, 3), (255, 1, 2)]


def test_a_geometry_page_without_cartesian_rows_gives_no_atoms():
    html = GEOMETRY_HTML.split("<TR><TD>O1")[0] + "</TABLE>"
    assert parse_geometry_page(html).elements == ()


def test_parse_properties_page_takes_the_first_configuration_of_the_ground_state():
    dipole = parse_properties_page(PROPERTIES_HTML)
    assert (dipole.total_debye, dipole.reference, dipole.comment) == (1.9, "2000Abc/Def:1",
                                                                      "MW μ0")


def test_a_properties_page_without_a_dipole_table_gives_none():
    assert parse_properties_page("<html>Release 22 (May 2022)<table></table></html>") is None


def test_a_record_checksum_is_stable_and_changes_with_any_value():
    first = record_checksum(parse_properties_page(PROPERTIES_HTML))
    again = record_checksum(parse_properties_page(PROPERTIES_HTML))
    changed = record_checksum(parse_properties_page(PROPERTIES_HTML.replace("1.900", "1.901")))
    assert first == again and first != changed
    assert first.startswith("sha256:") and len(first) == 71


@pytest.mark.parametrize("comment, kind", [
    ("re", "equilibrium"), ("re values", "equilibrium"), ("equilibrium", "equilibrium"),
    ("r0", "vibrationally averaged"), ("rz", "vibrationally averaged"),
    ("rs, H in COC plane", "substitution"), ("rm structure", "mass-dependent"),
    ("from symmetry", "not stated"), ("", "not stated"),
])
def test_structure_type_classifies_cccbdb_comments(comment, kind):
    assert structure_type(comment) == kind


def test_distance_and_angle_of_the_synthetic_water_geometry():
    o, h1, h2 = (0.0, 0.0, 0.12), (0.0, 0.76, -0.48), (0.0, -0.76, -0.48)
    assert distance(o, h1) == pytest.approx(0.9682974749528164, abs=1e-12)
    assert angle_degrees(h1, o, h2) == pytest.approx(103.41967361551387, abs=1e-9)


def test_dihedral_of_a_quarter_turn_is_90_degrees_and_of_a_trans_chain_180():
    assert dihedral_degrees((1, 0, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1)) == pytest.approx(90.0)
    assert dihedral_degrees((1, 0, 0), (0, 0, 0), (0, 0, 1), (-1, 0, 1)) == pytest.approx(180.0)


def test_compare_geometry_measures_each_coordinate_and_skips_a_dummy_atom():
    geometry = parse_geometry_page(GEOMETRY_HTML)
    molecule = Molecule(elements=geometry.elements,
                        coordinates_angstrom=geometry.coordinates_angstrom)
    rows = compare_geometry(geometry, molecule)
    assert [r.label for r in rows] == ["rOH", "aHOH"]
    assert rows[0].deviation == pytest.approx(0.008297474952816408, abs=1e-12)
    assert rows[0].structure_type == "equilibrium"
    assert rows[1].structure_type == "vibrationally averaged"


def test_compare_geometry_refuses_a_structure_with_different_atoms():
    geometry = parse_geometry_page(GEOMETRY_HTML)
    molecule = Molecule(elements=("O", "H", "H", "H"), charge=1,
                        coordinates_angstrom=geometry.coordinates_angstrom + ((1.0, 1.0, 1.0),))
    with pytest.raises(ValueError, match="differ from the CCCBDB page's atoms"):
        compare_geometry(geometry, molecule)


def test_is_linear_accepts_carbon_dioxide_and_rejects_water():
    assert is_linear(((0.0, 0.0, 0.0), (0.0, 0.0, 1.162), (0.0, 0.0, -1.162)))
    assert not is_linear(((0.0, 0.0, 0.12), (0.0, 0.76, -0.48), (0.0, -0.76, -0.48)))
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_cccbdb_and_geometry.py -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Write the CCCBDB reader and the geometry comparison**

Create `src/qchem_workbench/validation/cccbdb.py`:

```python
"""Experimental geometries and dipole moments from NIST CCCBDB.

Source: NIST Computational Chemistry Comparison and Benchmark Database, NIST Standard Reference
Database 101 (https://cccbdb.nist.gov/, DOI 10.18434/T47C7Z). The suite reads one molecule's
experimental-geometry page and experimental-properties page at run time and keeps the pages in
its local cache; it never redistributes them.
"""

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from typing import Literal

from ..core.elements import normalise_symbol
from .htmltables import read_tables

GEOMETRY_URL = "https://cccbdb.nist.gov/expgeom2x.asp?casno={casno}&charge=0"
PROPERTIES_URL = "https://cccbdb.nist.gov/exp2x.asp?casno={casno}&charge=0"
_RELEASE = re.compile(r"Release\s+(\d+)\s*\(([^)]*)\)")
_KINDS = {"r": ("distance", 2), "a": ("angle", 3), "d": ("dihedral", 4)}


@dataclass(frozen=True)
class InternalCoordinate:
    label: str  # CCCBDB's description, for example "rOH" or "aHOH"
    kind: Literal["distance", "angle", "dihedral"]
    value: float  # angstrom for a distance, degrees for an angle or dihedral
    atoms: tuple[int, ...]  # 1-based indices into the page's Cartesian coordinates
    reference: str
    comment: str


@dataclass(frozen=True)
class ExperimentalGeometry:
    release: str
    elements: tuple[str, ...]  # empty when the page gives no Cartesian coordinates
    coordinates_angstrom: tuple[tuple[float, float, float], ...]
    internal_coordinates: tuple[InternalCoordinate, ...]


@dataclass(frozen=True)
class ExperimentalDipole:
    release: str
    total_debye: float
    reference: str
    comment: str


def _release(html: str) -> str:
    match = _RELEASE.search(html)
    if match is None:
        raise ValueError("the page names no CCCBDB release")
    return f"Release {match.group(1)} ({match.group(2)})"


def parse_geometry_page(html: str) -> ExperimentalGeometry:
    elements: list[str] = []
    coordinates: list[tuple[float, float, float]] = []
    internal: list[InternalCoordinate] = []
    for table in read_tables(html):
        if not table.rows:
            continue
        head = table.rows[0]
        if head[:4] == ["Atom", "x (Å)", "y (Å)", "z (Å)"]:
            for row in table.rows[1:]:
                if len(row) < 4:
                    continue
                elements.append(normalise_symbol(re.sub(r"\d+$", "", row[0])))
                x, y, z = (float(v) for v in row[1:4])
                coordinates.append((x, y, z))
        elif "Description" in head and "Connectivity" in head:
            for row in table.rows[2:]:
                if len(row) < 8 or not row[0] or row[0][0] not in _KINDS:
                    continue
                kind, count = _KINDS[row[0][0]]
                try:
                    value = float(row[1])
                    atoms = tuple(int(a) for a in row[2:2 + count])
                except ValueError:
                    continue
                internal.append(InternalCoordinate(row[0], kind, value, atoms, row[6], row[7]))
    return ExperimentalGeometry(_release(html), tuple(elements), tuple(coordinates),
                                tuple(internal))


def parse_properties_page(html: str) -> ExperimentalDipole | None:
    """The dipole of the ground state's first configuration, or None when the page has none."""
    for table in read_tables(html):
        if not any("Dipole (Debye)" in cell for row in table.rows for cell in row):
            continue
        for row in table.rows:
            if len(row) >= 11 and row[0] == "1" and row[1] == "1" and row[8]:
                return ExperimentalDipole(_release(html), float(row[8]), row[9], row[10])
    return None


def record_checksum(record: ExperimentalGeometry | ExperimentalDipole | None) -> str:
    """The SHA-256 of a parsed record. CCCBDB pages carry per-request scripts, so the suite
    checksums what it reads from a page and not the page's bytes."""
    payload = json.dumps(asdict(record) if record is not None else None, sort_keys=True,
                         ensure_ascii=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(payload.encode()).hexdigest()


def structure_type(comment: str) -> str:
    """Classify a CCCBDB geometry comment as the kind of structure the value belongs to."""
    words = set(re.findall(r"[a-z0-9]+", comment.lower()))
    if words & {"re", "equilibrium"}:
        return "equilibrium"
    if words & {"r0", "rz", "rg", "ra", "ralpha"}:
        return "vibrationally averaged"
    if "rs" in words:
        return "substitution"
    if "rm" in words:
        return "mass-dependent"
    return "not stated"
```

Create `src/qchem_workbench/validation/geometry.py`:

```python
"""Internal coordinates of a computed structure, compared with CCCBDB's experimental values."""

import math
from dataclasses import dataclass

from ..core.molecule import Molecule
from .cccbdb import ExperimentalGeometry, structure_type

Vector = tuple[float, float, float]


def _sub(a: Vector, b: Vector) -> Vector:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a: Vector, b: Vector) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vector, b: Vector) -> Vector:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def distance(a: Vector, b: Vector) -> float:
    return math.dist(a, b)


def angle_degrees(a: Vector, b: Vector, c: Vector) -> float:
    """The angle a-b-c in degrees."""
    u, v = _sub(a, b), _sub(c, b)
    cosine = _dot(u, v) / math.sqrt(_dot(u, u) * _dot(v, v))
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def dihedral_degrees(a: Vector, b: Vector, c: Vector, d: Vector) -> float:
    """The signed dihedral a-b-c-d in degrees, between -180 and 180."""
    b0, b1, b2 = _sub(a, b), _sub(c, b), _sub(d, c)
    norm = math.sqrt(_dot(b1, b1))
    axis = (b1[0] / norm, b1[1] / norm, b1[2] / norm)
    v = _sub(b0, tuple(_dot(b0, axis) * x for x in axis))
    w = _sub(b2, tuple(_dot(b2, axis) * x for x in axis))
    return math.degrees(math.atan2(_dot(_cross(axis, v), w), _dot(v, w)))


@dataclass(frozen=True)
class GeometryComparison:
    label: str
    kind: str
    atoms: tuple[int, ...]  # 1-based
    reference: float
    computed: float
    structure_type: str
    reference_source: str

    @property
    def deviation(self) -> float:
        return self.computed - self.reference


def compare_geometry(reference: ExperimentalGeometry,
                     molecule: Molecule) -> list[GeometryComparison]:
    """Measure each of CCCBDB's internal coordinates on ``molecule``, which must list the same
    atoms in the same order as the CCCBDB page (the suite starts each optimisation from the
    page's coordinates). Coordinates that name an atom the page does not list, such as a dummy
    atom on a symmetry axis, are skipped. Dihedrals compare their absolute values, because
    CCCBDB gives them without a sign convention."""
    if tuple(molecule.elements) != reference.elements:
        raise ValueError(f"the structure's atoms {molecule.elements} differ from the CCCBDB "
                         f"page's atoms {reference.elements}")
    xyz = molecule.coordinates_angstrom
    out = []
    for coordinate in reference.internal_coordinates:
        if any(not 1 <= i <= len(xyz) for i in coordinate.atoms):
            continue
        points = [xyz[i - 1] for i in coordinate.atoms]
        if coordinate.kind == "distance":
            computed, ref = distance(*points), coordinate.value
        elif coordinate.kind == "angle":
            computed, ref = angle_degrees(*points), coordinate.value
        else:
            computed, ref = abs(dihedral_degrees(*points)), abs(coordinate.value)
        out.append(GeometryComparison(coordinate.label, coordinate.kind, coordinate.atoms, ref,
                                      computed, structure_type(coordinate.comment),
                                      coordinate.reference))
    return out


def is_linear(coordinates: tuple[Vector, ...], tolerance_angstrom: float = 1e-3) -> bool:
    """True when every atom lies within ``tolerance_angstrom`` of one line."""
    if len(coordinates) <= 2:
        return True
    origin = coordinates[0]
    far = max(coordinates, key=lambda p: distance(origin, p))
    axis = _sub(far, origin)
    length = math.sqrt(_dot(axis, axis))
    if length == 0.0:
        return True
    for point in coordinates:
        offset = _cross(axis, _sub(point, origin))
        if math.sqrt(_dot(offset, offset)) / length > tolerance_angstrom:
            return False
    return True
```

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_cccbdb_and_geometry.py -v`

Expected: 19 passed.

- [ ] **Step 5: Commit**

```bash
git add src/qchem_workbench/validation/cccbdb.py src/qchem_workbench/validation/geometry.py tests/validation/test_cccbdb_and_geometry.py
git commit -m "Read CCCBDB experimental geometries and dipoles and compare internal coordinates"
```

### Task 7: Add the Shimanouchi transcription, its inclusion rule and its PDF check

**Files:**
- Create: `src/qchem_workbench/validation/data/shimanouchi_fundamentals.toml` (committed with its citation, the project lead's decision 1 in Task 1), `src/qchem_workbench/validation/shimanouchi.py`
- Test: `tests/validation/test_shimanouchi.py`

**Interfaces:**
- Consumes: `DATA_DIR` (Task 3).
- Produces: `Fundamental(n, cm1, grade, deg=1, note="", phase="gas")` with `.included` and `.exclusion_reason`; `FrequencyMolecule(id, name, cccbdb_casno, smiles, shimanouchi_no, pdf_page, modes)` with `.mode_count`; `FUNDAMENTALS_FILE`, `load_fundamentals(path=FUNDAMENTALS_FILE)`, `pdf_page_text(pdf_path) -> Callable[[int], str]`, `check_transcription(molecules, page_text) -> list[str]`, `match_by_order(modes, harmonic_cm1) -> list[tuple[Fundamental, float]]`.

- [ ] **Step 1: Write the failing tests**

Create `tests/validation/test_shimanouchi.py`:

```python
import pytest

from qchem_workbench.validation.shimanouchi import (
    FrequencyMolecule,
    Fundamental,
    check_transcription,
    load_fundamentals,
    match_by_order,
)

MODE_COUNTS = {
    "water": 3, "ammonia": 6, "carbon-dioxide": 4, "hydrogen-cyanide": 4, "formaldehyde": 6,
    "methane": 9, "carbon-tetrafluoride": 9, "fluoromethane": 9, "chloromethane": 9,
    "formic-acid": 9, "methanol": 12, "methylamine": 15, "acetylene": 7, "ethylene": 12,
    "acetonitrile": 12, "ethylene-oxide": 15, "acetaldehyde": 15, "ethane": 18,
    "dimethyl-ether": 21, "allene": 15, "propyne": 15, "cyclopropane": 21,
}


def test_the_transcription_holds_22_molecules_with_3n_minus_6_or_5_modes_each():
    molecules = load_fundamentals()
    assert {m.id: m.mode_count for m in molecules} == MODE_COUNTS


def test_158_of_the_198_transcribed_fundamentals_enter_the_fit():
    modes = [f for m in load_fundamentals() for f in m.modes]
    assert (len(modes), sum(f.included for f in modes)) == (198, 158)


def test_only_methylamine_and_acetaldehyde_start_from_smiles():
    assert {m.id: m.smiles for m in load_fundamentals() if m.smiles} == {
        "methylamine": "CN", "acetaldehyde": "CC=O"}


@pytest.mark.parametrize("fundamental, reason", [
    (Fundamental(1, 1000.0, "C"), None),
    (Fundamental(1, 1000.0, "A", note="FR"), None),
    (Fundamental(1, 1000.0, "B", note="OV"), None),
    (Fundamental(1, 1000.0, "D"), "grade D"),
    (Fundamental(1, 1000.0, ""), "no grade"),
    (Fundamental(1, 1000.0, "B", phase="condensed"), "condensed-phase value"),
    (Fundamental(1, 1000.0, "C", note="OC"), "comment OC"),
])
def test_the_fit_uses_grades_a_to_c_of_observed_gas_phase_values(fundamental, reason):
    assert fundamental.exclusion_reason == reason
    assert fundamental.included is (reason is None)


def test_match_by_order_gives_a_degenerate_mode_the_mean_of_its_frequencies():
    modes = (Fundamental(1, 3000.0, "A"), Fundamental(2, 1500.0, "A", deg=2))
    pairs = match_by_order(modes, [3100.0, 1510.0, 1490.0])
    assert [(f.n, w) for f, w in pairs] == [(1, 3100.0), (2, 1500.0)]


def test_match_by_order_rejects_a_different_number_of_frequencies():
    with pytest.raises(ValueError, match="2 computed frequencies but 3 fundamentals"):
        match_by_order((Fundamental(1, 1500.0, "A", deg=3),), [1500.0, 1501.0])


def test_check_transcription_reports_a_value_missing_from_its_page():
    molecule = FrequencyMolecule("water", "Water", "7732185", None, 4, 18,
                                 (Fundamental(1, 3657.0, "A"), Fundamental(2, 1595.0, "A")))
    pages = {18: "Molecule: Water No. 4 ... V1 Sym. stretch 3657 A 3656.65"}
    assert check_transcription([molecule], pages.__getitem__) == [
        "water mode 2: 1595 cm-1 does not appear on PDF page 18"]


def test_a_transcription_with_modes_out_of_order_is_rejected(tmp_path):
    path = tmp_path / "f.toml"
    path.write_text('[[molecule]]\nid = "x"\nname = "X"\ncccbdb_casno = "1"\n'
                    'shimanouchi_no = 1\npdf_page = 1\nmodes = [\n'
                    '  { n = 2, cm1 = 100, grade = "A" },\n'
                    '  { n = 1, cm1 = 200, grade = "A" },\n]\n', encoding="utf-8")
    with pytest.raises(ValueError, match="numbered 1 to 2 in order"):
        load_fundamentals(path)
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_shimanouchi.py -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Write the transcription**

The values were read on 2026-11-24 from the PDF whose SHA-256 is recorded in `sources.toml`, and every value was found in the text layer of its page by the check in `shimanouchi.py`. Task 15 repeats that check and adds a check by eye against the page images.

Create `src/qchem_workbench/validation/data/shimanouchi_fundamentals.toml`:

```toml
# Selected gas-phase fundamentals transcribed from T. Shimanouchi, Tables of Molecular Vibrational
# Frequencies, Consolidated Volume I, NSRDS-NBS 39 (National Bureau of Standards, 1972).
# Source file: https://nvlpubs.nist.gov/nistpubs/Legacy/NSRDS/nbsnsrds39.pdf
# Every value below is cited to this source, table by table.
#
# Each molecule gives its table number (shimanouchi_no) and the 1-based page of the PDF file that
# holds the table (pdf_page). Each mode gives Shimanouchi's mode number (n), the selected value in
# cm-1 (cm1), the accuracy grade (A: 0-1, B: 1-3, C: 3-6, D: 6-15, E: 15-30 cm-1; "" when the
# table gives none), the degeneracy (deg, 1 when omitted), the comment codes that bear on whether
# the value was observed (note: FR Fermi resonance, OV overlapped band, OC estimated from an
# overtone or combination, CF calculated, SF from the solid or another state), and phase =
# "condensed" when the selected value comes from a liquid, solid or solution spectrum.
# Transcribed by eye from the PDF on 2026-11-24 and cross-checked against the PDF's text layer by
# `python -m qchem_workbench.validation check-shimanouchi`.

[[molecule]]
id = "water"
name = "Water"
cccbdb_casno = "7732185"
shimanouchi_no = 4
pdf_page = 18
modes = [
  { n = 1, cm1 = 3657, grade = "A" },
  { n = 2, cm1 = 1595, grade = "A" },
  { n = 3, cm1 = 3756, grade = "A" },
]

[[molecule]]
id = "ammonia"
name = "Ammonia"
cccbdb_casno = "7664417"
shimanouchi_no = 14
pdf_page = 23
modes = [
  { n = 1, cm1 = 3337, grade = "A" },
  { n = 2, cm1 = 950, grade = "C" },
  { n = 3, cm1 = 3444, grade = "A", deg = 2 },
  { n = 4, cm1 = 1627, grade = "A", deg = 2 },
]

[[molecule]]
id = "carbon-dioxide"
name = "Carbon dioxide"
cccbdb_casno = "124389"
shimanouchi_no = 58
pdf_page = 47
modes = [
  { n = 1, cm1 = 1333, grade = "C", note = "FR" },
  { n = 2, cm1 = 667, grade = "A", deg = 2 },
  { n = 3, cm1 = 2349, grade = "A" },
]

[[molecule]]
id = "hydrogen-cyanide"
name = "Hydrogen cyanide"
cccbdb_casno = "74908"
shimanouchi_no = 62
pdf_page = 49
modes = [
  { n = 1, cm1 = 3311, grade = "A" },
  { n = 2, cm1 = 712, grade = "A", deg = 2 },
  { n = 3, cm1 = 2097, grade = "A" },
]

[[molecule]]
id = "formaldehyde"
name = "Formaldehyde"
cccbdb_casno = "50000"
shimanouchi_no = 68
pdf_page = 52
modes = [
  { n = 1, cm1 = 2783, grade = "A" },
  { n = 2, cm1 = 1746, grade = "A" },
  { n = 3, cm1 = 1500, grade = "A" },
  { n = 4, cm1 = 2843, grade = "A" },
  { n = 5, cm1 = 1249, grade = "A" },
  { n = 6, cm1 = 1167, grade = "A" },
]

[[molecule]]
id = "methane"
name = "Methane"
cccbdb_casno = "74828"
shimanouchi_no = 71
pdf_page = 53
modes = [
  { n = 1, cm1 = 2917, grade = "A" },
  { n = 2, cm1 = 1534, grade = "A", deg = 2 },
  { n = 3, cm1 = 3019, grade = "A", deg = 3 },
  { n = 4, cm1 = 1306, grade = "C", deg = 3 },
]

[[molecule]]
id = "carbon-tetrafluoride"
name = "Carbon tetrafluoride"
cccbdb_casno = "75730"
shimanouchi_no = 76
pdf_page = 56
modes = [
  { n = 1, cm1 = 909, grade = "B" },
  { n = 2, cm1 = 435, grade = "B", deg = 2 },
  { n = 3, cm1 = 1281, grade = "D", deg = 3, note = "FR" },
  { n = 4, cm1 = 632, grade = "B", deg = 3 },
]

[[molecule]]
id = "fluoromethane"
name = "Fluoromethane"
cccbdb_casno = "593533"
shimanouchi_no = 80
pdf_page = 58
modes = [
  { n = 1, cm1 = 2930, grade = "E", note = "FR" },
  { n = 2, cm1 = 1464, grade = "A" },
  { n = 3, cm1 = 1049, grade = "A" },
  { n = 4, cm1 = 3006, grade = "A", deg = 2 },
  { n = 5, cm1 = 1467, grade = "A", deg = 2 },
  { n = 6, cm1 = 1182, grade = "A", deg = 2 },
]

[[molecule]]
id = "chloromethane"
name = "Chloromethane"
cccbdb_casno = "74873"
shimanouchi_no = 82
pdf_page = 59
modes = [
  { n = 1, cm1 = 2937, grade = "E", note = "FR" },
  { n = 2, cm1 = 1355, grade = "A" },
  { n = 3, cm1 = 732, grade = "A" },
  { n = 4, cm1 = 3039, grade = "B", deg = 2, note = "FR" },
  { n = 5, cm1 = 1452, grade = "A", deg = 2 },
  { n = 6, cm1 = 1017, grade = "A", deg = 2 },
]

[[molecule]]
id = "formic-acid"
name = "Formic acid"
cccbdb_casno = "64186"
shimanouchi_no = 105
pdf_page = 70
modes = [
  { n = 1, cm1 = 3570, grade = "D" },
  { n = 2, cm1 = 2943, grade = "C" },
  { n = 3, cm1 = 1770, grade = "C" },
  { n = 4, cm1 = 1387, grade = "C" },
  { n = 5, cm1 = 1229, grade = "C" },
  { n = 6, cm1 = 1105, grade = "C" },
  { n = 7, cm1 = 625, grade = "C" },
  { n = 8, cm1 = 1033, grade = "C" },
  { n = 9, cm1 = 638, grade = "C" },
]

[[molecule]]
id = "methanol"
name = "Methanol"
cccbdb_casno = "67561"
shimanouchi_no = 107
pdf_page = 71
modes = [
  { n = 1, cm1 = 3681, grade = "A" },
  { n = 2, cm1 = 3000, grade = "C" },
  { n = 3, cm1 = 2844, grade = "A" },
  { n = 4, cm1 = 1477, grade = "B", note = "OV" },
  { n = 5, cm1 = 1455, grade = "A" },
  { n = 6, cm1 = 1345, grade = "B" },
  { n = 7, cm1 = 1060, grade = "D" },
  { n = 8, cm1 = 1033, grade = "A" },
  { n = 9, cm1 = 2960, grade = "C" },
  { n = 10, cm1 = 1477, grade = "B", note = "OV" },
  { n = 11, cm1 = 1165, grade = "C", phase = "condensed" },
  # The table gives no selected torsion frequency: "the value of v12 is undefined because of the
  # large coupling between internal and overall rotations". 295 cm-1 is its microwave A level,
  # kept for ordering only.
  { n = 12, cm1 = 295, grade = "" },
]

[[molecule]]
id = "methylamine"
name = "Methylamine"
cccbdb_casno = "74895"
# CCCBDB gives no experimental Cartesian coordinates for methylamine, so the optimisation
# starts from the workbench's own embedding of this SMILES string.
smiles = "CN"
shimanouchi_no = 114
pdf_page = 75
modes = [
  { n = 1, cm1 = 3361, grade = "B" },
  { n = 2, cm1 = 2961, grade = "B" },
  { n = 3, cm1 = 2820, grade = "B" },
  { n = 4, cm1 = 1623, grade = "B" },
  { n = 5, cm1 = 1473, grade = "B" },
  { n = 6, cm1 = 1430, grade = "B" },
  { n = 7, cm1 = 1130, grade = "A" },
  { n = 8, cm1 = 1044, grade = "A" },
  { n = 9, cm1 = 780, grade = "A" },
  { n = 10, cm1 = 3427, grade = "C" },
  { n = 11, cm1 = 2985, grade = "C" },
  { n = 12, cm1 = 1485, grade = "D" },
  { n = 13, cm1 = 1419, grade = "D", note = "CF" },
  { n = 14, cm1 = 1195, grade = "D" },
  { n = 15, cm1 = 268, grade = "B" },
]

[[molecule]]
id = "acetylene"
name = "Acetylene"
cccbdb_casno = "74862"
shimanouchi_no = 118
pdf_page = 79
modes = [
  { n = 1, cm1 = 3374, grade = "C" },
  { n = 2, cm1 = 1974, grade = "C" },
  { n = 3, cm1 = 3289, grade = "B", note = "FR" },
  { n = 4, cm1 = 612, grade = "C", deg = 2 },
  { n = 5, cm1 = 730, grade = "A", deg = 2 },
]

[[molecule]]
id = "ethylene"
name = "Ethylene"
cccbdb_casno = "74851"
shimanouchi_no = 124
pdf_page = 82
modes = [
  { n = 1, cm1 = 3026, grade = "B" },
  { n = 2, cm1 = 1623, grade = "D", note = "FR" },
  { n = 3, cm1 = 1342, grade = "B" },
  { n = 4, cm1 = 1023, grade = "E", note = "OC" },
  { n = 5, cm1 = 3103, grade = "B" },
  { n = 6, cm1 = 1236, grade = "C", phase = "condensed" },
  { n = 7, cm1 = 949, grade = "A" },
  { n = 8, cm1 = 943, grade = "C", phase = "condensed" },
  { n = 9, cm1 = 3106, grade = "B" },
  { n = 10, cm1 = 826, grade = "A" },
  { n = 11, cm1 = 2989, grade = "A" },
  { n = 12, cm1 = 1444, grade = "B" },
]

[[molecule]]
id = "acetonitrile"
name = "Acetonitrile"
cccbdb_casno = "75058"
shimanouchi_no = 143
pdf_page = 92
modes = [
  { n = 1, cm1 = 2954, grade = "A" },
  { n = 2, cm1 = 2267, grade = "A" },
  { n = 3, cm1 = 1385, grade = "C", note = "OC" },
  { n = 4, cm1 = 920, grade = "A" },
  { n = 5, cm1 = 3009, grade = "A", deg = 2 },
  { n = 6, cm1 = 1448, grade = "D", deg = 2 },
  { n = 7, cm1 = 1041, grade = "A", deg = 2 },
  { n = 8, cm1 = 362, grade = "B", deg = 2 },
]

[[molecule]]
id = "ethylene-oxide"
name = "Ethylene oxide"
cccbdb_casno = "75218"
shimanouchi_no = 149
pdf_page = 95
modes = [
  { n = 1, cm1 = 3006, grade = "C" },
  { n = 2, cm1 = 1498, grade = "B" },
  { n = 3, cm1 = 1271, grade = "B" },
  { n = 4, cm1 = 1120, grade = "D", phase = "condensed" },
  { n = 5, cm1 = 877, grade = "B" },
  { n = 6, cm1 = 3063, grade = "D", note = "OV" },
  { n = 7, cm1 = 1300, grade = "E" },
  { n = 8, cm1 = 860, grade = "E" },
  { n = 9, cm1 = 3006, grade = "C", note = "OV" },
  { n = 10, cm1 = 1472, grade = "B" },
  { n = 11, cm1 = 1151, grade = "D" },
  { n = 12, cm1 = 892, grade = "D" },
  { n = 13, cm1 = 3065, grade = "B" },
  { n = 14, cm1 = 1142, grade = "D" },
  { n = 15, cm1 = 822, grade = "B" },
]

[[molecule]]
id = "acetaldehyde"
name = "Acetaldehyde"
cccbdb_casno = "75070"
# CCCBDB gives no experimental Cartesian coordinates for acetaldehyde.
smiles = "CC=O"
shimanouchi_no = 151
pdf_page = 97
modes = [
  { n = 1, cm1 = 3005, grade = "C" },
  { n = 2, cm1 = 2917, grade = "D", phase = "condensed" },
  { n = 3, cm1 = 2822, grade = "C" },
  { n = 4, cm1 = 1743, grade = "C" },
  { n = 5, cm1 = 1441, grade = "C" },
  { n = 6, cm1 = 1400, grade = "C" },
  { n = 7, cm1 = 1352, grade = "C" },
  { n = 8, cm1 = 1113, grade = "C" },
  { n = 9, cm1 = 919, grade = "C" },
  { n = 10, cm1 = 509, grade = "C" },
  { n = 11, cm1 = 2967, grade = "C" },
  { n = 12, cm1 = 1420, grade = "C" },
  { n = 13, cm1 = 867, grade = "C" },
  { n = 14, cm1 = 763, grade = "C" },
  { n = 15, cm1 = 150, grade = "C" },
]

[[molecule]]
id = "ethane"
name = "Ethane"
cccbdb_casno = "74840"
shimanouchi_no = 154
pdf_page = 100
modes = [
  { n = 1, cm1 = 2954, grade = "B" },
  { n = 2, cm1 = 1388, grade = "B" },
  { n = 3, cm1 = 995, grade = "A" },
  { n = 4, cm1 = 289, grade = "B" },
  { n = 5, cm1 = 2896, grade = "B" },
  { n = 6, cm1 = 1379, grade = "A" },
  { n = 7, cm1 = 2969, grade = "A", deg = 2 },
  { n = 8, cm1 = 1468, grade = "A", deg = 2 },
  { n = 9, cm1 = 1190, grade = "E", deg = 2, note = "OC" },
  { n = 10, cm1 = 2985, grade = "A", deg = 2 },
  { n = 11, cm1 = 1469, grade = "C", deg = 2, note = "FR" },
  { n = 12, cm1 = 822, grade = "A", deg = 2 },
]

[[molecule]]
id = "dimethyl-ether"
name = "Dimethyl ether"
cccbdb_casno = "115106"
shimanouchi_no = 176
pdf_page = 121
modes = [
  { n = 1, cm1 = 2996, grade = "B" },
  { n = 2, cm1 = 2817, grade = "B" },
  { n = 3, cm1 = 1464, grade = "D" },
  { n = 4, cm1 = 1452, grade = "D" },
  { n = 5, cm1 = 1244, grade = "B" },
  { n = 6, cm1 = 928, grade = "B" },
  { n = 7, cm1 = 418, grade = "C" },
  { n = 8, cm1 = 2952, grade = "C", phase = "condensed" },
  { n = 9, cm1 = 1464, grade = "D", note = "SF" },
  { n = 10, cm1 = 1150, grade = "C", phase = "condensed" },
  { n = 11, cm1 = 203, grade = "E", note = "CF" },
  { n = 12, cm1 = 2996, grade = "B", note = "OV" },
  { n = 13, cm1 = 2817, grade = "B", note = "OV" },
  { n = 14, cm1 = 1464, grade = "D", note = "OV" },
  { n = 15, cm1 = 1452, grade = "D", note = "OV" },
  { n = 16, cm1 = 1227, grade = "C" },
  { n = 17, cm1 = 1102, grade = "B" },
  { n = 18, cm1 = 2925, grade = "B" },
  { n = 19, cm1 = 1464, grade = "D", note = "OV" },
  { n = 20, cm1 = 1179, grade = "B" },
  { n = 21, cm1 = 242, grade = "C" },
]

[[molecule]]
id = "allene"
name = "Allene"
cccbdb_casno = "463490"
shimanouchi_no = 178
pdf_page = 123
modes = [
  { n = 1, cm1 = 3015, grade = "A" },
  { n = 2, cm1 = 1443, grade = "A" },
  { n = 3, cm1 = 1073, grade = "A" },
  { n = 4, cm1 = 865, grade = "C", phase = "condensed" },
  { n = 5, cm1 = 3007, grade = "A" },
  { n = 6, cm1 = 1957, grade = "C" },
  { n = 7, cm1 = 1398, grade = "C" },
  { n = 8, cm1 = 3086, grade = "A", deg = 2 },
  { n = 9, cm1 = 999, grade = "A", deg = 2 },
  { n = 10, cm1 = 841, grade = "A", deg = 2 },
  { n = 11, cm1 = 355, grade = "A", deg = 2 },
]

[[molecule]]
id = "propyne"
name = "Propyne"
cccbdb_casno = "74997"
shimanouchi_no = 179
pdf_page = 124
modes = [
  { n = 1, cm1 = 3334, grade = "C" },
  { n = 2, cm1 = 2918, grade = "E", note = "FR" },
  { n = 3, cm1 = 2142, grade = "A" },
  { n = 4, cm1 = 1382, grade = "D" },
  { n = 5, cm1 = 931, grade = "C" },
  { n = 6, cm1 = 3008, grade = "A", deg = 2 },
  { n = 7, cm1 = 1452, grade = "B", deg = 2 },
  { n = 8, cm1 = 1053, grade = "A", deg = 2 },
  { n = 9, cm1 = 633, grade = "C", deg = 2 },
  { n = 10, cm1 = 328, grade = "C", deg = 2 },
]

[[molecule]]
id = "cyclopropane"
name = "Cyclopropane"
cccbdb_casno = "75194"
shimanouchi_no = 186
pdf_page = 128
modes = [
  { n = 1, cm1 = 3038, grade = "C" },
  { n = 2, cm1 = 1479, grade = "D", note = "FR" },
  { n = 3, cm1 = 1188, grade = "C" },
  { n = 4, cm1 = 1126, grade = "D" },
  { n = 5, cm1 = 1070, grade = "D", note = "OC" },
  { n = 6, cm1 = 3103, grade = "C" },
  { n = 7, cm1 = 854, grade = "C" },
  { n = 8, cm1 = 3025, grade = "C", deg = 2 },
  { n = 9, cm1 = 1438, grade = "C", deg = 2 },
  { n = 10, cm1 = 1029, grade = "C", deg = 2 },
  { n = 11, cm1 = 866, grade = "C", deg = 2 },
  { n = 12, cm1 = 3082, grade = "C", deg = 2 },
  { n = 13, cm1 = 1188, grade = "C", deg = 2 },
  { n = 14, cm1 = 739, grade = "C", deg = 2 },
]
```

- [ ] **Step 4: Write the module**

Create `src/qchem_workbench/validation/shimanouchi.py`:

```python
"""Experimental gas-phase fundamentals from Shimanouchi's tables (NSRDS-NBS 39).

The selection and its transcription are in ``data/shimanouchi_fundamentals.toml``. Which
fundamentals the scale-factor fit uses is a workbench choice, provisional until the chemist
collaborator reviews it: grades A to C (an uncertainty of 6 cm-1 or less, Shimanouchi section
3.6), a gas-phase value, and no comment that marks the value as estimated or calculated (OC,
CF, SF).
"""

import re
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .sources import DATA_DIR

FUNDAMENTALS_FILE = DATA_DIR / "shimanouchi_fundamentals.toml"
INCLUDED_GRADES = frozenset({"A", "B", "C"})
EXCLUDED_NOTES = frozenset({"OC", "CF", "SF"})
_GRADES = {"A", "B", "C", "D", "E", ""}
_NOTES = {"", "FR", "OV", "OC", "CF", "SF"}
_PHASES = {"gas", "condensed"}


@dataclass(frozen=True)
class Fundamental:
    n: int
    cm1: float
    grade: str
    deg: int = 1
    note: str = ""
    phase: str = "gas"

    @property
    def exclusion_reason(self) -> str | None:
        if self.grade not in INCLUDED_GRADES:
            return f"grade {self.grade}" if self.grade else "no grade"
        if self.phase != "gas":
            return "condensed-phase value"
        if self.note in EXCLUDED_NOTES:
            return f"comment {self.note}"
        return None

    @property
    def included(self) -> bool:
        return self.exclusion_reason is None


@dataclass(frozen=True)
class FrequencyMolecule:
    id: str
    name: str
    cccbdb_casno: str
    smiles: str | None
    shimanouchi_no: int
    pdf_page: int
    modes: tuple[Fundamental, ...]

    @property
    def mode_count(self) -> int:
        return sum(f.deg for f in self.modes)


def load_fundamentals(path: Path = FUNDAMENTALS_FILE) -> list[FrequencyMolecule]:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    molecules = []
    for entry in data["molecule"]:
        modes = tuple(Fundamental(n=m["n"], cm1=float(m["cm1"]), grade=m["grade"],
                                  deg=m.get("deg", 1), note=m.get("note", ""),
                                  phase=m.get("phase", "gas")) for m in entry["modes"])
        for f in modes:
            if f.grade not in _GRADES or f.note not in _NOTES or f.phase not in _PHASES:
                raise ValueError(f"{entry['id']} mode {f.n}: unknown grade, note or phase")
            if f.deg not in (1, 2, 3) or f.cm1 <= 0:
                raise ValueError(f"{entry['id']} mode {f.n}: bad degeneracy or frequency")
        if [f.n for f in modes] != list(range(1, len(modes) + 1)):
            raise ValueError(f"{entry['id']}: modes must be numbered 1 to {len(modes)} in order")
        molecules.append(FrequencyMolecule(
            id=entry["id"], name=entry["name"], cccbdb_casno=entry["cccbdb_casno"],
            smiles=entry.get("smiles"), shimanouchi_no=entry["shimanouchi_no"],
            pdf_page=entry["pdf_page"], modes=modes))
    ids = [m.id for m in molecules]
    if len(set(ids)) != len(ids):
        raise ValueError("a molecule id appears twice")
    return molecules


def pdf_page_text(pdf_path: Path) -> Callable[[int], str]:
    """Return a function that gives the text layer of a 1-based page of ``pdf_path``."""
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    return lambda page: reader.pages[page - 1].extract_text() or ""


def check_transcription(molecules: list[FrequencyMolecule],
                        page_text: Callable[[int], str]) -> list[str]:
    """Return a problem for each transcribed value that does not appear in the text layer of its
    page. The text layer is an OCR of the 1972 print, so a match shows the digits are on the
    page, and the transcription still needs a check by eye against the page image."""
    problems = []
    for molecule in molecules:
        text = re.sub(r"\s+", "", page_text(molecule.pdf_page))
        for f in molecule.modes:
            if f"{f.cm1:g}" not in text:
                problems.append(f"{molecule.id} mode {f.n}: {f.cm1:g} cm-1 does not appear "
                                f"on PDF page {molecule.pdf_page}")
    return problems


def match_by_order(modes: tuple[Fundamental, ...],
                   harmonic_cm1: list[float]) -> list[tuple[Fundamental, float]]:
    """Pair each fundamental with the mean of the computed harmonic frequencies it takes.

    Both lists are sorted by frequency, with each fundamental repeated by its degeneracy, and
    paired in order. This assumes no mode changes place between experiment and calculation, a
    documented limit that the report makes visible by listing every pair.
    """
    expanded = sorted((f.cm1, f.n) for f in modes for _ in range(f.deg))
    computed = sorted(harmonic_cm1)
    if len(expanded) != len(computed):
        raise ValueError(f"{len(computed)} computed frequencies but {len(expanded)} "
                         "fundamentals, counting degeneracy")
    taken: dict[int, list[float]] = {}
    for (_, n), w in zip(expanded, computed, strict=True):
        taken.setdefault(n, []).append(w)
    return [(f, sum(taken[f.n]) / len(taken[f.n])) for f in modes]
```

- [ ] **Step 5: Run the tests**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_shimanouchi.py -v`

Expected: 14 passed.

- [ ] **Step 6: Commit**

```bash
git add src/qchem_workbench/validation/data/shimanouchi_fundamentals.toml src/qchem_workbench/validation/shimanouchi.py tests/validation/test_shimanouchi.py
git commit -m "Add the Shimanouchi fundamentals for 22 molecules with their inclusion rule and PDF check"
```

### Task 8: Compute deviation statistics and fit frequency scale factors

**Files:**
- Create: `src/qchem_workbench/validation/stats.py`
- Test: `tests/validation/test_stats.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `DeviationStats(n, md, mad, rmsd, max_abs)`, `deviation_stats(deviations)`, `ScaleFactorFit(n, factor, relative_factor, rms_residual_cm1, ratio_spread, standard_error)`, `fit_scale_factor(pairs)` with pairs of (harmonic, fundamental) in cm⁻¹. Deviations are always calculated minus reference.

- [ ] **Step 1: Write the failing tests**

The expected values were computed by hand: for the pairs (100, 95), (200, 192) and (300, 290), s = (9500 + 38400 + 87000) / (10000 + 40000 + 90000) = 134900 / 140000 = 0.96357142857.

Create `tests/validation/test_stats.py`:

```python
import pytest

from qchem_workbench.validation.stats import deviation_stats, fit_scale_factor


def test_deviation_stats_of_three_deviations():
    stats = deviation_stats([0.5, 0.5, -1.0])
    assert stats.n == 3
    assert stats.md == pytest.approx(0.0, abs=1e-15)
    assert stats.mad == pytest.approx(0.6666666666666666)
    assert stats.rmsd == pytest.approx(0.7071067811865476)
    assert stats.max_abs == 1.0


def test_deviation_stats_of_nothing_is_an_error():
    with pytest.raises(ValueError, match="no deviations"):
        deviation_stats([])


def test_fit_scale_factor_of_three_frequency_pairs():
    fit = fit_scale_factor([(100.0, 95.0), (200.0, 192.0), (300.0, 290.0)])
    assert fit.n == 3
    assert fit.factor == pytest.approx(0.9635714285714285, abs=1e-15)
    assert fit.relative_factor == pytest.approx(0.9587907883936201, abs=1e-15)
    assert fit.rms_residual_cm1 == pytest.approx(1.035098339013527, abs=1e-12)
    assert fit.ratio_spread == pytest.approx(0.004791574237499529, abs=1e-15)
    assert fit.standard_error == pytest.approx(0.003388154635894678, abs=1e-15)


def test_a_scale_factor_needs_two_positive_frequency_pairs():
    with pytest.raises(ValueError, match="at least two"):
        fit_scale_factor([(100.0, 95.0)])
    with pytest.raises(ValueError, match="must be positive"):
        fit_scale_factor([(100.0, 95.0), (-50.0, 40.0)])
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_stats.py -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Write the statistics**

Create `src/qchem_workbench/validation/stats.py`:

```python
"""Deviation statistics and frequency scale-factor fits."""

import math
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class DeviationStats:
    """Statistics of deviations (calculated minus reference)."""

    n: int
    md: float  # mean signed deviation
    mad: float  # mean absolute deviation
    rmsd: float  # root-mean-square deviation
    max_abs: float  # largest absolute deviation


def deviation_stats(deviations: Sequence[float]) -> DeviationStats:
    if not deviations:
        raise ValueError("no deviations to summarise")
    n = len(deviations)
    return DeviationStats(
        n=n,
        md=sum(deviations) / n,
        mad=sum(abs(d) for d in deviations) / n,
        rmsd=math.sqrt(sum(d * d for d in deviations) / n),
        max_abs=max(abs(d) for d in deviations),
    )


@dataclass(frozen=True)
class ScaleFactorFit:
    """A least-squares scale factor for harmonic frequencies against fundamentals.

    ``factor`` minimises the sum of (s * harmonic - fundamental)^2 (Scott and Radom, J. Phys.
    Chem. 1996, 100, 16502; equation 4 of Tikhonov et al., ChemPhysChem 2024, 25, e202400547).
    ``relative_factor`` minimises the sum of (s * harmonic / fundamental - 1)^2 (their
    equation 5).
    """

    n: int
    factor: float
    relative_factor: float
    rms_residual_cm1: float  # RMS of factor * harmonic - fundamental
    ratio_spread: float  # sqrt(sum of residuals^2 / sum of harmonic^2)
    standard_error: float  # standard error of factor from the fit, with n - 1 degrees of freedom


def fit_scale_factor(pairs: Sequence[tuple[float, float]]) -> ScaleFactorFit:
    """Fit from (harmonic, fundamental) pairs in cm-1."""
    if len(pairs) < 2:
        raise ValueError("a scale factor needs at least two frequencies")
    if any(w <= 0 or v <= 0 for w, v in pairs):
        raise ValueError("every harmonic and fundamental frequency must be positive")
    sum_ww = sum(w * w for w, _ in pairs)
    factor = sum(w * v for w, v in pairs) / sum_ww
    ratios = [w / v for w, v in pairs]
    relative = sum(ratios) / sum(r * r for r in ratios)
    residual_sq = sum((factor * w - v) ** 2 for w, v in pairs)
    n = len(pairs)
    return ScaleFactorFit(
        n=n,
        factor=factor,
        relative_factor=relative,
        rms_residual_cm1=math.sqrt(residual_sq / n),
        ratio_spread=math.sqrt(residual_sq / sum_ww),
        standard_error=math.sqrt(residual_sq / ((n - 1) * sum_ww)),
    )
```

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_stats.py -v`

Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add src/qchem_workbench/validation/stats.py tests/validation/test_stats.py
git commit -m "Compute deviation statistics and least-squares frequency scale factors"
```

### Task 9: Run validation jobs through qcw run, resumably

**Files:**
- Create: `src/qchem_workbench/validation/jobs.py`, `tests/validation/conftest.py`
- Test: `tests/validation/test_jobs.py`

**Interfaces:**
- Consumes: `Molecule`, `Result`, `read_result`, `write_result`, `OUTPUT_DIR`, `RESULT_FILE` (core); `load_job_input` (core/inputfile.py) and `build_molecules` (chem/materialise.py) in the tests; the `qcw.run.v1` document and exit codes of `qcw run` (cli/main.py).
- Produces: `JobSpec(tier, label, molecule, calculation)` with `JobSpec.make(tier, label, molecule, **calculation)`, `.input_toml()` and `.key(image_digest)`; `JobOutcome(spec, status, directory, result, failure)`; `QcwRunner(runs_dir, image, image_digest, command=run_command, log=print)` with `.run(spec) -> JobOutcome`, `.folder(spec)` and `.environment`; `JobRunError`; the test fixtures `make_result` and `fake_runner` (`FakeRunner(answer)` with `.run` and `.specs`).

- [ ] **Step 1: Write the shared fixtures and the failing tests**

Create `tests/validation/conftest.py`:

```python
from pathlib import Path

import pytest

from qchem_workbench.core.calculation import Task
from qchem_workbench.core.result import ResidualGradient, Result, Vibrations
from qchem_workbench.validation.jobs import JobOutcome


@pytest.fixture
def make_result(make_prov, water):
    """Build a completed Result as qcw run would write it, with only the fields a test sets."""

    def _make(energy, *, method="b3lyp-d3bj", basis=None, task=Task.SINGLE_POINT,
              device="cpu", molecule=None, frequencies=None, intensities=None, gradient=None,
              dipole=(0.0, 0.0, 0.0), nuclear=None, dispersion=None) -> Result:
        molecule = molecule or water
        request = {"method": method} | ({"basis": basis} if basis else {})
        provenance = make_prov(molecule, task=task, device=device, **request)
        vibrations = None
        if frequencies is not None:
            grid = None if method == "hf" else provenance.settings["grid_level"].value
            rows = gradient or tuple((0.0, 0.0, 0.0) for _ in molecule.elements)
            vibrations = Vibrations(
                frequencies_cm1=frequencies,
                ir_intensities_km_mol=intensities or [0.0] * len(frequencies),
                residual_gradient=ResidualGradient(
                    gradient_hartree_per_bohr=rows, rms_threshold_hartree_per_bohr=3e-4,
                    max_threshold_hartree_per_bohr=4.5e-4, grid_level=grid))
        return Result(result_id="11111111-1111-4111-8111-111111111111",
                      job_id="22222222-2222-4222-8222-222222222222", status="completed",
                      energy_hartree=energy, final_molecule=molecule, dipole_debye=dipole,
                      dipole_origin="centre_of_mass", vibrations=vibrations,
                      nuclear_repulsion_hartree=nuclear, dispersion_hartree=dispersion,
                      provenance=provenance)

    return _make


class FakeRunner:
    """Answers each JobSpec with ``answer(spec)``: a Result, or None for a failed job."""

    def __init__(self, answer):
        self.answer = answer
        self.specs = []

    def run(self, spec) -> JobOutcome:
        self.specs.append(spec)
        result = self.answer(spec)
        if result is None:
            return JobOutcome(spec, "failed", Path("failed-job"), None,
                              {"reason": "scf_not_converged",
                               "message": "The SCF did not converge in 100 cycles."})
        return JobOutcome(spec, "completed", Path("completed-job"), result, None)


@pytest.fixture
def fake_runner():
    return FakeRunner
```

Create `tests/validation/test_jobs.py`:

```python
import json
import subprocess
import sys
from pathlib import Path

import pytest

from qchem_workbench.chem.materialise import build_molecules
from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE
from qchem_workbench.core.inputfile import load_job_input
from qchem_workbench.core.result import write_result
from qchem_workbench.validation.jobs import JobRunError, JobSpec, QcwRunner

DIGEST = "sha256:" + "a" * 64

EXPECTED_INPUT = '''# Written by the qchem-workbench validation suite.
[calculation]
device = "auto"
method = "r2scan-3c"
task = "single-point"

[[molecule]]
name = "ACONF/B_T r2scan-3c"
charge = 0
multiplicity = 1
xyz = """
3
water
O 0.0000000000 0.0000000000 0.1173000000
H 0.0000000000 0.7572000000 -0.4692000000
H 0.0000000000 -0.7572000000 -0.4692000000
"""
'''


def _spec(water):
    return JobSpec.make("gmtkn", "ACONF/B_T r2scan-3c", water, task="single-point",
                        method="r2scan-3c", device="auto")


def test_a_job_input_lists_the_calculation_and_the_molecule_as_inline_xyz(water):
    assert _spec(water).input_toml() == EXPECTED_INPUT


def test_a_job_input_reads_back_through_qcw_as_the_same_molecule(tmp_path, water):
    path = tmp_path / "input.toml"
    path.write_text(_spec(water).input_toml(), encoding="utf-8")
    job = load_job_input(path)
    assert job.calculation.method == "r2scan-3c"
    assert build_molecules(job)[0].content_hash == water.content_hash


def test_a_smiles_job_input_names_the_smiles_string():
    spec = JobSpec.make("a0", "water hf cpu", "O", task="freq", method="hf", device="cpu")
    assert 'smiles = "O"' in spec.input_toml()
    assert "xyz" not in spec.input_toml()


def test_the_job_key_depends_on_the_input_and_the_image_digest(water):
    spec = _spec(water)
    other = JobSpec.make("gmtkn", "ACONF/B_T r2scan-3c", water, task="single-point",
                         method="r2scan-3c", device="cpu")
    assert spec.key(DIGEST) == spec.key(DIGEST)
    assert len(spec.key(DIGEST)) == 20
    assert spec.key(DIGEST) != spec.key("sha256:" + "b" * 64)
    assert spec.key(DIGEST) != other.key(DIGEST)


class FakeQcw:
    """Stands in for `qcw run --json`: writes a result into a new job folder and prints
    qcw.run.v1, or exits with a given code."""

    def __init__(self, result=None, code=0):
        self.result, self.code, self.calls = result, code, []

    def __call__(self, args):
        self.calls.append(args)
        out = Path(args[args.index("--out") + 1])
        directory = out / "job-0001"
        if self.result is not None:
            (directory / OUTPUT_DIR).mkdir(parents=True)
            write_result(directory / OUTPUT_DIR / RESULT_FILE, self.result)
        status = "completed" if self.code == 0 else "failed"
        document = {"schema": "qcw.run.v1", "jobs": [{
            "directory": str(directory), "status": status,
            "failure": None if self.code == 0 else {"reason": "scf_not_converged",
                                                    "message": "The SCF did not converge."}}]}
        stdout = json.dumps(document) if self.code in (0, 3) else '{"error": "engine"}'
        return subprocess.CompletedProcess(args, self.code, stdout=stdout, stderr="")


def test_the_runner_calls_qcw_run_once_and_reuses_the_saved_result(tmp_path, water,
                                                                   make_result):
    qcw = FakeQcw(make_result(-76.4))
    runner = QcwRunner(tmp_path, "qcw-engine:test", DIGEST, command=qcw, log=lambda m: None)
    first = runner.run(_spec(water))
    second = runner.run(_spec(water))
    assert len(qcw.calls) == 1
    assert first.status == second.status == "completed"
    assert second.result.energy_hartree == -76.4
    assert (runner.folder(_spec(water)) / "input.toml").read_text(encoding="utf-8") == \
        EXPECTED_INPUT


def test_the_runner_runs_the_workbench_command_line_with_the_engine_image(tmp_path, water,
                                                                          make_result):
    qcw = FakeQcw(make_result(-76.4))
    QcwRunner(tmp_path, "qcw-engine:test", DIGEST, command=qcw, log=lambda m: None).run(
        _spec(water))
    args = qcw.calls[0]
    assert args[:4] == [sys.executable, "-m", "qchem_workbench.cli.main", "run"]
    assert args[args.index("--image") + 1] == "qcw-engine:test"
    assert args[args.index("--actor") + 1] == "validation-suite"
    assert "--json" in args


def test_a_failed_job_is_an_outcome_with_its_failure(tmp_path, water):
    outcome = QcwRunner(tmp_path, "img", DIGEST, command=FakeQcw(None, code=3),
                        log=lambda m: None).run(_spec(water))
    assert outcome.status == "failed" and outcome.result is None
    assert outcome.failure["reason"] == "scf_not_converged"


def test_an_engine_that_is_unavailable_stops_the_run_and_caches_nothing(tmp_path, water):
    qcw = FakeQcw(None, code=4)
    runner = QcwRunner(tmp_path, "img", DIGEST, command=qcw, log=lambda m: None)
    for _ in range(2):
        with pytest.raises(JobRunError, match="exited with code 4"):
            runner.run(_spec(water))
    assert len(qcw.calls) == 2


def test_an_interrupted_qcw_run_interrupts_the_validation_run(tmp_path, water):
    with pytest.raises(KeyboardInterrupt):
        QcwRunner(tmp_path, "img", DIGEST, command=FakeQcw(None, code=130),
                  log=lambda m: None).run(_spec(water))


def test_the_runner_records_the_environment_its_results_report(tmp_path, water, make_result):
    runner = QcwRunner(tmp_path, "img", DIGEST, command=FakeQcw(make_result(-76.4)),
                       log=lambda m: None)
    runner.run(_spec(water))
    assert runner.environment["image"]["digest"] == "sha256:" + "a" * 64
    assert runner.environment["engine_versions"]["pyscf"] == "2.15.1"
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_jobs.py -v`

Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.validation.jobs'`.

- [ ] **Step 3: Write the runner**

Create `src/qchem_workbench/validation/jobs.py`:

```python
"""Validation jobs, run through the workbench's own command line so results carry provenance.

Each job is one ``qcw run`` of a one-molecule input file. A job's folder is named by a key
computed from its input file and the engine image digest, and the ``qcw.run.v1`` document that
``qcw run --json`` printed is saved in it, so a run that stops part-way resumes where it
stopped and never repeats a finished job.
"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ..core.bundle import OUTPUT_DIR, RESULT_FILE
from ..core.molecule import Molecule
from ..core.result import Result, read_result

ACTOR = "validation-suite"
RUN_DOCUMENT = "qcw-run.json"
INPUT_FILE = "input.toml"
# qcw exit codes (cli/main.py): 0 every job completed, 3 a job failed. Both leave a result.
_FINISHED_CODES = (0, 3)


class JobRunError(Exception):
    """qcw run could not run a job (an input error, or the engine is unavailable)."""


def _toml_value(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=True)
    raise TypeError(f"cannot write {value!r} as a TOML value")


@dataclass(frozen=True)
class JobSpec:
    """One calculation on one molecule.

    ``molecule`` is either a Molecule (written as inline XYZ with its charge) or a SMILES
    string, which qcw run embeds with the workbench's fixed seed.
    """

    tier: str
    label: str
    molecule: Molecule | str
    calculation: tuple[tuple[str, object], ...]  # sorted (key, value) pairs of [calculation]

    @staticmethod
    def make(tier: str, label: str, molecule: Molecule | str, **calculation) -> "JobSpec":
        return JobSpec(tier, label, molecule, tuple(sorted(calculation.items())))

    def input_toml(self) -> str:
        lines = ["# Written by the qchem-workbench validation suite.", "[calculation]"]
        lines += [f"{key} = {_toml_value(value)}" for key, value in self.calculation]
        lines += ["", "[[molecule]]", f"name = {_toml_value(self.label)}"]
        if isinstance(self.molecule, str):
            lines.append(f"smiles = {_toml_value(self.molecule)}")
        else:
            lines.append(f"charge = {self.molecule.charge}")
            lines.append(f"multiplicity = {self.molecule.multiplicity}")
            lines += ['xyz = """', self.molecule.to_xyz().rstrip("\n"), '"""']
        return "\n".join(lines) + "\n"

    def key(self, image_digest: str) -> str:
        text = image_digest + "\n" + self.input_toml()
        return hashlib.sha256(text.encode()).hexdigest()[:20]


@dataclass(frozen=True)
class JobOutcome:
    spec: JobSpec
    status: Literal["completed", "failed"]
    directory: Path
    result: Result | None  # None when the engine stopped without writing a result
    failure: dict | None


def run_command(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8")


def _write_atomically(path: Path, text: str) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, suffix=".part",
                                     encoding="utf-8") as fh:
        fh.write(text)
        tmp = Path(fh.name)
    os.replace(tmp, path)


class QcwRunner:
    """Runs JobSpecs with ``qcw run --json`` on the local executor."""

    def __init__(self, runs_dir: Path, image: str, image_digest: str,
                 command: Callable[[list[str]], subprocess.CompletedProcess] = run_command,
                 log: Callable[[str], None] = print):
        self.runs_dir = Path(runs_dir).resolve()
        self.image = image
        self.image_digest = image_digest
        self.command = command
        self.log = log
        # What the results report about where they ran, for the report's environment section.
        self.environment: dict = {}

    def folder(self, spec: JobSpec) -> Path:
        return self.runs_dir / spec.tier / spec.key(self.image_digest)

    def run(self, spec: JobSpec) -> JobOutcome:
        folder = self.folder(spec)
        document_path = folder / RUN_DOCUMENT
        if not document_path.is_file():
            folder.mkdir(parents=True, exist_ok=True)
            (folder / INPUT_FILE).write_text(spec.input_toml(), encoding="utf-8")
            self.log(f"running {spec.tier} {spec.label}")
            args = [sys.executable, "-m", "qchem_workbench.cli.main", "run",
                    str(folder / INPUT_FILE), "--out", str(folder / "jobs"),
                    "--image", self.image, "--actor", ACTOR, "--json"]
            proc = self.command(args)
            if proc.returncode == 130:
                raise KeyboardInterrupt
            if proc.returncode not in _FINISHED_CODES:
                raise JobRunError(f"qcw run exited with code {proc.returncode} for "
                                  f"{spec.label}: {proc.stdout.strip() or proc.stderr.strip()}")
            document = json.loads(proc.stdout)
            if document.get("schema") != "qcw.run.v1" or len(document.get("jobs", [])) != 1:
                raise JobRunError(f"qcw run printed an unexpected document for {spec.label}")
            _write_atomically(document_path, json.dumps(document, indent=2))
        return self._outcome(spec, json.loads(document_path.read_text(encoding="utf-8")))

    def _outcome(self, spec: JobSpec, document: dict) -> JobOutcome:
        job = document["jobs"][0]
        directory = Path(job["directory"])
        result_path = directory / OUTPUT_DIR / RESULT_FILE
        result = read_result(result_path) if result_path.is_file() else None
        if result is not None:
            self._record_environment(result)
        status = "completed" if job["status"] == "completed" else "failed"
        return JobOutcome(spec, status, directory, result, job.get("failure"))

    def _record_environment(self, result: Result) -> None:
        p = result.provenance
        env = self.environment
        env.setdefault("workbench_version", p.workbench_version)
        env.setdefault("engine_versions", p.engine_versions)
        env.setdefault("image", p.image.model_dump())
        if p.gpu is not None:
            env.setdefault("gpu", p.gpu.model_dump())
            env.setdefault("gpu_mode", p.gpu_mode)
```

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_jobs.py -v`

Expected: 10 passed.

- [ ] **Step 5: Commit**

```bash
git add src/qchem_workbench/validation/jobs.py tests/validation/conftest.py tests/validation/test_jobs.py
git commit -m "Run validation jobs through qcw run, keyed by input and image digest so a run resumes"
```

### Task 10: Tier A0, CPU against GPU and against Psi4

**Files:**
- Create: `src/qchem_workbench/validation/data/a0.toml`, `src/qchem_workbench/validation/tier_a0.py`
- Test: `tests/validation/test_tier_a0.py`

**Interfaces:**
- Consumes: `METHODS` (core/methods.py), `JobSpec`, `JobOutcome` (Task 9), `assigned_value`, `output_total_energies` (Task 5), `DATA_DIR` (Task 3), `Result.nuclear_repulsion_hartree` and `Result.dispersion_hartree` (Task 2).
- Produces: `TOLERANCES`, `TOLERANCE_SOURCE`, `A0Molecule(id, smiles)`, `Psi4Case(id, kind, method, basis, source, molecule, nuclear_repulsion, energy)`, `load_a0() -> tuple[list[A0Molecule], list[Psi4Case]]`, `psi4_reference_value(spec, text)`, `compare_devices(cpu, gpu) -> dict`, `run_device_comparison(run, molecules, methods) -> tuple[list[dict], list[dict]]`, `run_psi4_comparison(run, cases, texts, urls) -> list[dict]`. `run` is any function from `JobSpec` to `JobOutcome`.

- [ ] **Step 1: Write the failing tests**

Create `tests/validation/test_tier_a0.py`:

```python
import pytest

from qchem_workbench.core.calculation import Task
from qchem_workbench.validation.tier_a0 import (
    A0Molecule,
    compare_devices,
    load_a0,
    psi4_reference_value,
    run_device_comparison,
    run_psi4_comparison,
)

ROWS_CPU = ((0.0, 0.0, 1.0e-6), (0.0, 1.0e-6, -0.5e-6), (0.0, -1.0e-6, -0.5e-6))
ROWS_GPU = ((0.0, 0.0, 1.2e-6), (0.0, 1.0e-6, -0.5e-6), (0.0, -1.0e-6, -0.5e-6))


def test_the_a0_data_lists_ten_molecules_and_eleven_psi4_cases():
    molecules, cases = load_a0()
    assert len(molecules) == 10 and len(cases) == 11
    scf1 = next(c for c in cases if c.id == "scf1")
    assert (scf1.method, scf1.basis, scf1.molecule.elements) == ("hf", "cc-pvqz", ("B", "H"))


def test_psi4_reference_values_come_from_a_variable_a_list_entry_or_an_output_line():
    text = "nucenergy = 2.5 #TEST\nrefSCF = [ -1.0, -2.0 ]\n    Total Energy =   -3.5\n"
    assert psi4_reference_value({"variable": "nucenergy"}, text) == 2.5
    assert psi4_reference_value({"variable": "refSCF", "index": 1}, text) == -2.0
    assert psi4_reference_value({"total_energy_occurrence": 1}, text) == -3.5


def test_devices_that_agree_within_the_spec_tolerances_pass(make_result):
    cpu = make_result(-76.0, task=Task.FREQ, frequencies=[1600.0, 3800.0, 3900.0],
                      gradient=ROWS_CPU)
    gpu = make_result(-76.0 + 3e-12, task=Task.FREQ, device="gpu",
                      frequencies=[1600.004, 3800.0, 3900.0], gradient=ROWS_GPU)
    record = compare_devices(cpu, gpu)
    assert record["energy_difference_hartree"] == pytest.approx(3e-12, rel=1e-3)
    assert record["gradient_difference_hartree_per_bohr"] == pytest.approx(2e-7, rel=1e-6)
    assert record["frequency_difference_cm1"] == pytest.approx(0.004, rel=1e-6)
    assert record["passed"] is True


def test_a_frequency_difference_above_half_a_wavenumber_fails(make_result):
    cpu = make_result(-76.0, task=Task.FREQ, frequencies=[1600.0, 3800.0, 3900.0])
    gpu = make_result(-76.0, task=Task.FREQ, device="gpu", frequencies=[1600.6, 3800.0, 3900.0])
    assert compare_devices(cpu, gpu)["passed"] is False


def test_methods_are_compared_with_the_task_their_cpu_engine_supports(make_result,
                                                                      fake_runner):
    def answer(spec):
        calc = dict(spec.calculation)
        if calc["task"] == "freq":
            return make_result(-1.0, method=calc["method"], task=Task.FREQ,
                               device=calc["device"], frequencies=[1600.0, 3800.0, 3900.0])
        return make_result(-1.0, method=calc["method"], device=calc["device"])

    runner = fake_runner(answer)
    rows, skipped = run_device_comparison(runner.run, [A0Molecule("water", "O")],
                                          ("r2scan-3c", "wb97x-v", "hf"))
    assert [(r["method"], r["task"], r["passed"]) for r in rows] == [
        ("wb97x-v", "single-point", True), ("hf", "freq", True)]
    assert skipped[0]["method"] == "r2scan-3c"
    assert "GPU4PySCF 1.9.2" in skipped[0]["reason"]
    assert [dict(s.calculation)["device"] for s in runner.specs] == ["cpu", "gpu"] * 2


def test_a_gpu_job_that_ran_on_the_cpu_is_reported_as_a_failure(make_result, fake_runner):
    runner = fake_runner(lambda spec: make_result(-1.0, method="hf"))
    rows, _ = run_device_comparison(runner.run, [A0Molecule("water", "O")], ("wb97x-v",))
    assert rows[0]["passed"] is False
    assert rows[0]["problem"] == "the gpu job ran on cpu"


@pytest.fixture
def psi4_cases():
    _, cases = load_a0()
    return {c.id: c for c in cases}


SCF1_TEXT = "nucenergy =    2.6458860533     #TEST\nrefenergy =  -25.10354689562797 #TEST\n"
URLS = {"psi4/scf1/input.dat": "https://example.org/scf1",
        "psi4/dft-b3lyp/output.ref": "https://example.org/dft-b3lyp"}


def test_a_hartree_fock_case_passes_when_nuclear_repulsion_and_energy_match(
        psi4_cases, make_result, fake_runner):
    runner = fake_runner(lambda spec: make_result(-25.1035468960, method="hf",
                                                  nuclear=2.6458860546))
    row = run_psi4_comparison(runner.run, [psi4_cases["scf1"]],
                              {"psi4/scf1/input.dat": SCF1_TEXT}, URLS)[0]
    assert row["nuclear_repulsion_difference"] == pytest.approx(1.3e-9, abs=1e-12)
    assert row["energy_difference"] == pytest.approx(3.72e-10, abs=1e-12)
    assert row["passed"] is True
    assert dict(runner.specs[0].calculation) == {"task": "single-point", "method": "hf",
                                                 "basis": "cc-pvqz", "device": "cpu"}


def test_a_hartree_fock_case_fails_when_nuclear_repulsion_is_off_by_2e_8(
        psi4_cases, make_result, fake_runner):
    runner = fake_runner(lambda spec: make_result(-25.10354689562797, method="hf",
                                                  nuclear=2.6458860733))
    row = run_psi4_comparison(runner.run, [psi4_cases["scf1"]],
                              {"psi4/scf1/input.dat": SCF1_TEXT}, URLS)[0]
    assert row["passed"] is False


def test_a_dft_case_compares_the_energy_without_its_dispersion_term(
        psi4_cases, make_result, fake_runner):
    text = "    Total Energy =                        -76.4445770970312708\n"
    runner = fake_runner(lambda spec: make_result(-76.4645770970, dispersion=-0.02))
    row = run_psi4_comparison(runner.run, [psi4_cases["dft-b3lyp"]],
                              {"psi4/dft-b3lyp/output.ref": text}, URLS)[0]
    assert row["energy_computed"] == pytest.approx(-76.444577097, abs=1e-10)
    assert row["dispersion_removed_hartree"] == -0.02
    assert row["passed"] is True
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_tier_a0.py -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Write the A0 data**

The Z-matrix conversions were computed with O at the origin, the first H at (0, 0, R) and the second at (R sin A, 0, R cos A). With PySCF's `BOHR` constant they reproduce Psi4's `nucenergy`, `Nref` and `refENuc` values to 3.8e-9 to 4.6e-9 hartree, and the BH geometry of scf1 to 1.3e-9 hartree (computed 2026-11-24). A check during planning, which ran `build_scf`, `run_scf` and Task 2's `energy_terms` with the default settings in the engine-test image (PySCF 2.15.1, CPU) on 2026-11-24, gave these differences from the Psi4 references: scf1 -3.2e-12 hartree in energy and 1.3e-9 in nuclear repulsion, castup1 -8.7e-10 and 4.1e-9, dft-b3lyp 2.1e-7 after removing a dispersion term of -5.74e-4, and neon PBE0 6.6e-9 with a dispersion term of exactly 0. Task 15 measures them again through `qcw run`.

Create `src/qchem_workbench/validation/data/a0.toml`:

```toml
# Tier A0 inputs (spec section 6). Workbench choices, provisional until the chemist
# collaborator reviews them.
#
# [[molecule]]: small organic molecules for the CPU-against-GPU comparison. Each starts from the
# workbench's own SMILES embedding (chem/smiles.py, fixed seed), so the comparison runs the
# route a researcher uses, and both devices receive the identical structure.
#
# [[psi4]]: Psi4 test-suite cases. The geometry is the test's own: Cartesian input is copied,
# and a water Z-matrix (O; H 1 R; H 1 R 2 A) is converted with O at the origin, the first H on
# +z and the second H in the xz plane, to 12 decimals. The nuclear-repulsion check confirms that
# the geometry matches the reference. For "variable", the reference is the value the test input
# assigns to that name (index picks one entry of a list); for "total_energy_occurrence", it is
# the n-th "Total Energy =" line of the test's output.ref, counting from 1.

[[molecule]]
id = "water"
smiles = "O"

[[molecule]]
id = "ammonia"
smiles = "N"

[[molecule]]
id = "methane"
smiles = "C"

[[molecule]]
id = "hydrogen-cyanide"
smiles = "C#N"

[[molecule]]
id = "acetylene"
smiles = "C#C"

[[molecule]]
id = "formaldehyde"
smiles = "C=O"

[[molecule]]
id = "methanol"
smiles = "CO"

[[molecule]]
id = "ethylene"
smiles = "C=C"

[[molecule]]
id = "formic-acid"
smiles = "OC=O"

[[molecule]]
id = "acetonitrile"
smiles = "CC#N"

[[psi4]]
id = "scf1"
kind = "hf"
method = "hf"
basis = "cc-pvqz"
source = "psi4/scf1/input.dat"
nuclear_repulsion = { variable = "nucenergy" }
energy = { variable = "refenergy" }
xyz = """
2
BH, scf1
B 0.0 0.0 0.0
H 0.0 0.0 1.0
"""

[[psi4]]
id = "castup1"
kind = "hf"
method = "hf"
basis = "cc-pvdz"
source = "psi4/castup1/input.dat"
nuclear_repulsion = { variable = "nucenergy" }
energy = { variable = "refenergy" }
xyz = """
3
water R = 1.0 A = 104.5, castup1
O 0.0 0.0 0.0
H 0.0 0.0 1.0
H 0.968147640378 0.0 -0.250380004054
"""

[[psi4]]
id = "sad1"
kind = "hf"
method = "hf"
basis = "cc-pvdz"
source = "psi4/sad1/input.dat"
nuclear_repulsion = { variable = "Nref" }
energy = { variable = "Eref" }
xyz = """
3
water R = 1.0 A = 90, sad1
O 0.0 0.0 0.0
H 0.0 0.0 1.0
H 1.0 0.0 0.0
"""

[[psi4]]
id = "scf4-1"
kind = "hf"
method = "hf"
basis = "cc-pvdz"
source = "psi4/scf4/input.dat"
nuclear_repulsion = { variable = "refENuc", index = 0 }
energy = { variable = "refSCF", index = 0 }
xyz = """
3
water R = 0.9 A = 102, scf4
O 0.0 0.0 0.0
H 0.0 0.0 0.9
H 0.880332840660 0.0 -0.187120521736
"""

[[psi4]]
id = "scf4-2"
kind = "hf"
method = "hf"
basis = "cc-pvdz"
source = "psi4/scf4/input.dat"
nuclear_repulsion = { variable = "refENuc", index = 1 }
energy = { variable = "refSCF", index = 1 }
xyz = """
3
water R = 0.9 A = 104, scf4
O 0.0 0.0 0.0
H 0.0 0.0 0.9
H 0.873266153648 0.0 -0.217729706040
"""

[[psi4]]
id = "scf4-3"
kind = "hf"
method = "hf"
basis = "cc-pvdz"
source = "psi4/scf4/input.dat"
nuclear_repulsion = { variable = "refENuc", index = 2 }
energy = { variable = "refSCF", index = 2 }
xyz = """
3
water R = 1.0 A = 102, scf4
O 0.0 0.0 0.0
H 0.0 0.0 1.0
H 0.978147600734 0.0 -0.207911690818
"""

[[psi4]]
id = "scf4-4"
kind = "hf"
method = "hf"
basis = "cc-pvdz"
source = "psi4/scf4/input.dat"
nuclear_repulsion = { variable = "refENuc", index = 3 }
energy = { variable = "refSCF", index = 3 }
xyz = """
3
water R = 1.0 A = 104, scf4
O 0.0 0.0 0.0
H 0.0 0.0 1.0
H 0.970295726276 0.0 -0.241921895600
"""

[[psi4]]
id = "scf4-5"
kind = "hf"
method = "hf"
basis = "cc-pvdz"
source = "psi4/scf4/input.dat"
nuclear_repulsion = { variable = "refENuc", index = 4 }
energy = { variable = "refSCF", index = 4 }
xyz = """
3
water R = 1.1 A = 102, scf4
O 0.0 0.0 0.0
H 0.0 0.0 1.1
H 1.075962360807 0.0 -0.228702859900
"""

[[psi4]]
id = "scf4-6"
kind = "hf"
method = "hf"
basis = "cc-pvdz"
source = "psi4/scf4/input.dat"
nuclear_repulsion = { variable = "refENuc", index = 5 }
energy = { variable = "refSCF", index = 5 }
xyz = """
3
water R = 1.1 A = 104, scf4
O 0.0 0.0 0.0
H 0.0 0.0 1.1
H 1.067325298904 0.0 -0.266114085160
"""

# B3LYP in Psi4 is the VWN-RPA variant, the same as the workbench's (Libxc functional 402;
# Psi4's dft-b3lyp test compares it with NWChem's default). The workbench offers B3LYP only with
# D3(BJ), so the comparison uses the workbench energy without its recorded dispersion term.
[[psi4]]
id = "dft-b3lyp"
kind = "dft"
method = "b3lyp-d3bj"
basis = "aug-cc-pvdz"
source = "psi4/dft-b3lyp/output.ref"
energy = { total_energy_occurrence = 1 }
xyz = """
3
water, dft-b3lyp
O -1.551007 -0.114520 0.000000
H -1.934259 0.762503 0.000000
H -0.599677 0.040712 0.000000
"""

# A single atom has no D3(BJ) pair term, so PBE0-D3(BJ) on neon is PBE0.
[[psi4]]
id = "dft-custom-hybrid-pbe0"
kind = "dft"
method = "pbe0-d3bj"
basis = "cc-pvdz"
source = "psi4/dft-custom-hybrid/output.ref"
energy = { total_energy_occurrence = 2 }
xyz = """
1
neon, dft-custom-hybrid
Ne 0.0 0.0 0.0
"""
```

- [ ] **Step 4: Write the tier**

Create `src/qchem_workbench/validation/tier_a0.py`:

```python
"""Tier A0: CPU-against-GPU agreement, and Hartree-Fock and DFT energies against Psi4.

Tolerances from spec section 6, tier A0, provisional until a pilot run and a chemist's review.
"""

import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..core.methods import METHODS
from ..core.molecule import Molecule
from ..core.result import Result
from .jobs import JobOutcome, JobSpec
from .psi4ref import assigned_value, output_total_energies
from .sources import DATA_DIR

A0_FILE = DATA_DIR / "a0.toml"
TOLERANCE_SOURCE = ("Spec section 6, tier A0 (provisional until a pilot run and a chemist's "
                    "review)")
TOLERANCES = {
    "energy_hartree": 1e-6,
    "gradient_hartree_per_bohr": 1e-5,
    "frequency_cm1": 0.5,
    "psi4_nuclear_repulsion_hartree": 1e-8,
    "psi4_hf_energy_hartree": 1e-6,
    "psi4_dft_energy_hartree": 5e-5,
}


@dataclass(frozen=True)
class A0Molecule:
    id: str
    smiles: str


@dataclass(frozen=True)
class Psi4Case:
    id: str
    kind: str  # "hf" or "dft"
    method: str
    basis: str
    source: str  # key in data/sources.toml
    molecule: Molecule
    nuclear_repulsion: dict | None
    energy: dict


def load_a0(path: Path = A0_FILE) -> tuple[list[A0Molecule], list[Psi4Case]]:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    molecules = [A0Molecule(m["id"], m["smiles"]) for m in data["molecule"]]
    cases = []
    for c in data["psi4"]:
        if c["kind"] not in ("hf", "dft"):
            raise ValueError(f"psi4 case {c['id']}: kind must be hf or dft")
        cases.append(Psi4Case(c["id"], c["kind"], c["method"], c["basis"], c["source"],
                              Molecule.from_xyz(c["xyz"], name=c["id"]),
                              c.get("nuclear_repulsion"), c["energy"]))
    return molecules, cases


def psi4_reference_value(spec: dict, text: str) -> float:
    if "variable" in spec:
        value = assigned_value(text, spec["variable"])
        if "index" in spec:
            if not isinstance(value, list):
                raise ValueError(f"{spec['variable']} is a number, not a list")
            return value[spec["index"]]
        if isinstance(value, list):
            raise ValueError(f"{spec['variable']} is a list; the case needs an index")
        return value
    energies = output_total_energies(text)
    occurrence = spec["total_energy_occurrence"]
    if not 1 <= occurrence <= len(energies):
        raise ValueError(f"the output has {len(energies)} Total Energy lines, not {occurrence}")
    return energies[occurrence - 1]


def _max_abs_difference(a, b) -> float:
    return max(abs(x - y) for x, y in zip(a, b, strict=True))


def compare_devices(cpu: Result, gpu: Result) -> dict:
    """The largest CPU-against-GPU differences of two results for the same job."""
    record = {"energy_difference_hartree": abs(cpu.energy_hartree - gpu.energy_hartree)}
    if cpu.vibrations is not None and gpu.vibrations is not None:
        cg = cpu.vibrations.residual_gradient.gradient_hartree_per_bohr
        gg = gpu.vibrations.residual_gradient.gradient_hartree_per_bohr
        record["gradient_difference_hartree_per_bohr"] = max(
            _max_abs_difference(a, b) for a, b in zip(cg, gg, strict=True))
        record["frequency_difference_cm1"] = _max_abs_difference(
            cpu.vibrations.frequencies_cm1, gpu.vibrations.frequencies_cm1)
        record["intensity_difference_km_mol"] = _max_abs_difference(
            cpu.vibrations.ir_intensities_km_mol, gpu.vibrations.ir_intensities_km_mol)
    limits = (("energy_difference_hartree", "energy_hartree"),
              ("gradient_difference_hartree_per_bohr", "gradient_hartree_per_bohr"),
              ("frequency_difference_cm1", "frequency_cm1"))
    record["passed"] = all(record[k] <= TOLERANCES[t] for k, t in limits if k in record)
    return record


def run_device_comparison(run: Callable[[JobSpec], JobOutcome], molecules: list[A0Molecule],
                          methods: tuple[str, ...]) -> tuple[list[dict], list[dict]]:
    rows, skipped = [], []
    for method in methods:
        spec = METHODS[method]
        if not spec.gpu_enabled:
            skipped.append({"method": method, "reason": spec.gpu_source})
            continue
        task = "freq" if spec.cpu_gradients else "single-point"
        for molecule in molecules:
            outcomes = {device: run(JobSpec.make("a0", f"{molecule.id} {method} {device}",
                                                 molecule.smiles, task=task, method=method,
                                                 device=device))
                        for device in ("cpu", "gpu")}
            row = {"molecule": molecule.id, "method": method, "task": task}
            problems = [f"{d} job {o.status}" for d, o in outcomes.items()
                        if o.status != "completed" or o.result is None]
            problems += [f"the {d} job ran on {o.result.provenance.device}"
                         for d, o in outcomes.items() if o.result is not None
                         and o.status == "completed" and o.result.provenance.device != d]
            if problems:
                row.update(passed=False, problem="; ".join(problems))
            else:
                row.update(compare_devices(outcomes["cpu"].result, outcomes["gpu"].result))
            rows.append(row)
    return rows, skipped


def run_psi4_comparison(run: Callable[[JobSpec], JobOutcome], cases: list[Psi4Case],
                        texts: dict[str, str], urls: dict[str, str]) -> list[dict]:
    rows = []
    for case in cases:
        outcome = run(JobSpec.make("a0", f"psi4 {case.id}", case.molecule, task="single-point",
                                   method=case.method, basis=case.basis, device="cpu"))
        row = {"case": case.id, "kind": case.kind, "method": case.method, "basis": case.basis,
               "reference_source": urls[case.source]}
        text = texts[case.source]
        energy_ref = psi4_reference_value(case.energy, text)
        result = outcome.result
        if outcome.status != "completed" or result is None:
            row.update(passed=False, problem=f"job {outcome.status}", energy_reference=energy_ref)
            rows.append(row)
            continue
        passed = True
        if case.nuclear_repulsion is not None:
            nuc_ref = psi4_reference_value(case.nuclear_repulsion, text)
            nuc_diff = abs(result.nuclear_repulsion_hartree - nuc_ref)
            row.update(nuclear_repulsion_reference=nuc_ref,
                       nuclear_repulsion_computed=result.nuclear_repulsion_hartree,
                       nuclear_repulsion_difference=nuc_diff)
            passed = nuc_diff <= TOLERANCES["psi4_nuclear_repulsion_hartree"]
        # The workbench's DFT methods include a dispersion correction that Psi4's references
        # lack, so the comparison removes the term the result records.
        computed = result.energy_hartree - (result.dispersion_hartree or 0.0)
        tolerance = TOLERANCES["psi4_hf_energy_hartree" if case.kind == "hf"
                               else "psi4_dft_energy_hartree"]
        difference = abs(computed - energy_ref)
        row.update(energy_reference=energy_ref, energy_computed=computed,
                   energy_difference=difference, energy_tolerance=tolerance,
                   dispersion_removed_hartree=result.dispersion_hartree or 0.0,
                   passed=passed and difference <= tolerance)
        rows.append(row)
    return rows
```

- [ ] **Step 5: Run the tests**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_tier_a0.py -v`

Expected: 9 passed.

- [ ] **Step 6: Commit**

```bash
git add src/qchem_workbench/validation/data/a0.toml src/qchem_workbench/validation/tier_a0.py tests/validation/test_tier_a0.py
git commit -m "Add validation tier A0: CPU against GPU, and Hartree-Fock and DFT energies against Psi4"
```

### Task 11: Tiers A1 and B on the GMTKN55 isomer and conformer subsets, and the profiles

**Files:**
- Create: `src/qchem_workbench/validation/profiles.py`, `src/qchem_workbench/validation/tier_gmtkn.py`
- Test: `tests/validation/test_tier_gmtkn.py`

**Interfaces:**
- Consumes: Task 4's parsers; `Fetcher` and `Source` (Task 3); `JobSpec`, `JobOutcome` (Task 9); `deviation_stats` (Task 8).
- Produces: `GmtknPlan(method, basis, subsets, published_page=None, published_column=None, first_reactions=None)`, `Profile(name, a0_molecules, a0_methods, psi4_cases, gmtkn, c_molecules, c_methods)`, `PROFILES`, `ALL_METHODS`, `SMALL_SUBSETS`, `ALL_SUBSETS`, `A0_DEVICE_METHODS`; `SubsetData(name, reactions, molecules, published)`, `load_subset(fetcher, sources, name, published)`, `run_plan(run, plan, subsets) -> dict`, `A1_REACTION_TOLERANCE_KCAL`, `A1_MAD_TOLERANCE_KCAL`, `TOLERANCE_SOURCE`.

- [ ] **Step 1: Write the failing tests**

The expected values: reaction A→B is 0.001 hartree = 0.6275094740630558 kcal/mol against a reference of 0.60, and A→C is -0.0005 hartree = -0.3137547370315279 kcal/mol against -0.30, so the deviations are 0.02751 and -0.01375 kcal/mol.

Create `tests/validation/test_tier_gmtkn.py`:

```python
import io
import tarfile

import pytest

from qchem_workbench.core.molecule import Molecule
from qchem_workbench.validation.gmtkn55 import PublishedResults, Reaction
from qchem_workbench.validation.profiles import GmtknPlan
from qchem_workbench.validation.sources import Source
from qchem_workbench.validation.tier_gmtkn import SubsetData, load_subset, run_plan

NEON = Molecule.from_xyz("1\n\nNe 0.0 0.0 0.0\n")
ENERGIES = {"A": -100.0, "B": -99.999, "C": -100.0005}
REACTIONS = [Reaction(1, ("A", "B"), (-1, 1), 0.60), Reaction(2, ("A", "C"), (-1, 1), -0.30)]
PUBLISHED = PublishedResults("r2SCAN-3c", {1: 0.60, 2: -0.30}, {1: 0.03, 2: -0.01},
                             md=0.01, mad=0.02, rmsd=0.0224)


def _subset():
    return {"SUB": SubsetData("SUB", REACTIONS, {s: NEON.model_copy(update={"name": s})
                                                 for s in "ABC"},
                              {("r2SCAN-3c", "r2SCAN-3c"): PUBLISHED})}


def _answer(make_result, fail=()):
    def answer(spec):
        system = spec.label.split()[0].split("/")[1]
        return None if system in fail else make_result(ENERGIES[system], method="r2scan-3c")
    return answer


PLAN = GmtknPlan("r2scan-3c", None, ("SUB",), published_page="r2SCAN-3c",
                 published_column="r2SCAN-3c")


def test_tier_b_reports_deviations_from_the_reference_values(make_result, fake_runner):
    section = run_plan(fake_runner(_answer(make_result)).run, PLAN, _subset())
    subset = section["subsets"][0]
    assert [r["computed"] for r in subset["reactions"]] == pytest.approx(
        [0.6275094740630558, -0.3137547370315279], abs=1e-9)
    assert subset["b_stats"]["md"] == pytest.approx(0.006877368515763954, abs=1e-9)
    assert subset["b_stats"]["mad"] == pytest.approx(0.020632105547291862, abs=1e-9)
    assert subset["b_stats"]["rmsd"] == pytest.approx(0.021748148818145716, abs=1e-9)
    assert section["pooled_b_stats"]["n"] == 2


def test_tier_a1_passes_reactions_within_0_10_and_a_mad_within_0_02(make_result, fake_runner):
    a1 = run_plan(fake_runner(_answer(make_result)).run, PLAN, _subset())["subsets"][0]["a1"]
    assert (a1["reactions_compared"], a1["reactions_within_tolerance"]) == (2, 2)
    assert a1["computed_mad"] == pytest.approx(0.020632105547291862, abs=1e-9)
    assert a1["mad_difference"] == pytest.approx(0.000632105547291862, abs=1e-9)
    assert a1["passed"] is True


def test_a_failed_system_leaves_its_reactions_uncomputed_and_the_mad_uncompared(
        make_result, fake_runner):
    subset = run_plan(fake_runner(_answer(make_result, fail=("C",))).run, PLAN,
                      _subset())["subsets"][0]
    assert "computed" not in subset["reactions"][1]
    assert subset["failed_systems"][0]["system"] == "C"
    assert subset["complete"] is False
    assert subset["a1"]["passed"] is False
    assert subset["a1"]["note"] == "The subset is incomplete, so its MAD is not compared."


def test_a_plan_with_a_basis_passes_it_to_every_job(make_result, fake_runner):
    runner = fake_runner(_answer(make_result))
    run_plan(runner.run, GmtknPlan("pbe0-d3bj", "def2-tzvp", ("SUB",)), _subset())
    assert [dict(s.calculation)["basis"] for s in runner.specs] == ["def2-tzvp"] * 3
    assert runner.specs[0].label == "SUB/A pbe0-d3bj def2-tzvp"


def _add(tar, name, text):
    data = text.encode()
    info = tarfile.TarInfo(name)
    info.size = len(data)
    tar.addfile(info, io.BytesIO(data))


class FakeFetcher:
    def __init__(self, files):
        self.files = files

    def file(self, source):
        return self.files[source.key]


def test_load_subset_reads_reactions_charges_geometries_and_published_results(tmp_path):
    archive = tmp_path / "SUB.tar"
    with tarfile.open(archive, "w") as tar:
        _add(tar, "SUB/.res", "tmer2_GMTKN A B x -1 1 $w 0.60\n")
        for s in "AB":
            _add(tar, f"SUB/{s}/struc.xyz", "1\n\nNe 0.0 0.0 0.0\n")
    charges = tmp_path / "charges.txt"
    charges.write_text("A 0 1\nB 0 1\n", encoding="utf-8")
    page = tmp_path / "page.html"
    page.write_text("<table><tr><th>#</th><th>Systems</th><th>Stoichiometry</th><th>Ref.</th>"
                    "<th>r2SCAN-3c</th></tr><tr><td>1</td><td>A</td><td>B</td><td>-1</td>"
                    "<td>1</td><td>0.60</td><td>0.05</td></tr><tr><td>MD</td><td>0.05</td></tr>"
                    "<tr><td>MAD</td><td>0.05</td></tr><tr><td>RMSD</td><td>0.05</td></tr>"
                    "</table>", encoding="utf-8")
    keys = {"gmtkn55/SUB.tar": archive, "gmtkn55/CHARGE_MULTIPLICITY_SUB.txt": charges,
            "gmtkn55/results/SUB/r2SCAN-3c.html": page}
    sources = {k: Source(k, "https://example.org/" + k, "0" * 64, "gmtkn55") for k in keys}
    data = load_subset(FakeFetcher(keys), sources, "SUB", {("r2SCAN-3c", "r2SCAN-3c")})
    assert data.reactions == [Reaction(1, ("A", "B"), (-1, 1), 0.6)]
    assert sorted(data.molecules) == ["A", "B"]
    assert data.published[("r2SCAN-3c", "r2SCAN-3c")].reaction_energy_kcal_per_mol(1) == \
        pytest.approx(0.65)
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_tier_gmtkn.py -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Write the profiles**

Task 1 step 5 checked this against the paper (see `docs/decisions.md`, "GMTKN55 PBE0-D3(BJ) basis set for the six subsets"): GMTKN55 used diffuse functions only for WATER27, G21EA, AHB21 and IL16, so none of the six subsets is removed from the `pbe0-d3bj`/`def2-qzvp` plans.

Create `src/qchem_workbench/validation/profiles.py`:

```python
"""Validation profiles: which molecules, methods and subsets a run covers.

``smoke`` checks the pipeline end to end in a few jobs. ``workstation`` is sized for one
workstation with an 8 GB GPU: every tier A0 and tier C job, tier A1 and tier B for every GMTKN55
subset with the two 3c methods, and tier B with the four def2-TZVP methods on the subsets of 26
atoms or fewer. ``full`` adds Amino20x4 (up to 36 atoms) for the def2-TZVP methods and the
PBE0-D3(BJ)/def2-QZVP reproduction on every subset; it runs locally over several nights, or on
a cluster once the Slurm executor (Plan 3) exists. Workbench choices, provisional.
"""

from dataclasses import dataclass

ALL_METHODS = ("r2scan-3c", "wb97x-3c", "b3lyp-d3bj", "pbe0-d3bj", "wb97x-v", "hf")
SMALL_SUBSETS = ("ISO34", "TAUT15", "ACONF", "SCONF", "BUT14DIOL")
ALL_SUBSETS = SMALL_SUBSETS + ("Amino20x4",)
A0_DEVICE_METHODS = ("b3lyp-d3bj", "pbe0-d3bj", "wb97x-3c", "wb97x-v", "hf", "r2scan-3c")


@dataclass(frozen=True)
class GmtknPlan:
    method: str
    basis: str | None  # None: the method's own basis
    subsets: tuple[str, ...]
    # The GMTKN55 results page (functional folder) and column whose per-reaction values tier
    # A1 reproduces; None for a tier B-only plan.
    published_page: str | None = None
    published_column: str | None = None
    first_reactions: int | None = None  # only the first n reactions of each subset (smoke)


@dataclass(frozen=True)
class Profile:
    name: str
    a0_molecules: tuple[str, ...] | None  # None: every molecule in data/a0.toml
    a0_methods: tuple[str, ...]
    psi4_cases: tuple[str, ...] | None  # None: every case in data/a0.toml
    gmtkn: tuple[GmtknPlan, ...]
    c_molecules: tuple[str, ...] | None  # None: every molecule in the Shimanouchi selection
    c_methods: tuple[str, ...]


_R2SCAN_A1 = dict(published_page="r2SCAN-3c", published_column="r2SCAN-3c")
_PBE0_A1 = dict(published_page="PBE0", published_column="D3(BJ)")

PROFILES: dict[str, Profile] = {
    "smoke": Profile(
        name="smoke",
        a0_molecules=("water",),
        a0_methods=("b3lyp-d3bj", "hf"),
        psi4_cases=("scf1", "dft-custom-hybrid-pbe0"),
        gmtkn=(GmtknPlan("r2scan-3c", None, ("ACONF",), first_reactions=1, **_R2SCAN_A1),),
        c_molecules=("water",),
        c_methods=("b3lyp-d3bj",),
    ),
    "workstation": Profile(
        name="workstation",
        a0_molecules=None,
        a0_methods=A0_DEVICE_METHODS,
        psi4_cases=None,
        gmtkn=(
            GmtknPlan("r2scan-3c", None, ALL_SUBSETS, **_R2SCAN_A1),
            GmtknPlan("wb97x-3c", None, ALL_SUBSETS),
            GmtknPlan("pbe0-d3bj", "def2-qzvp", ("ACONF",), **_PBE0_A1),
            GmtknPlan("b3lyp-d3bj", "def2-tzvp", SMALL_SUBSETS),
            GmtknPlan("pbe0-d3bj", "def2-tzvp", SMALL_SUBSETS),
            GmtknPlan("wb97x-v", "def2-tzvp", SMALL_SUBSETS),
            GmtknPlan("hf", "def2-tzvp", SMALL_SUBSETS),
        ),
        c_molecules=None,
        c_methods=ALL_METHODS,
    ),
    "full": Profile(
        name="full",
        a0_molecules=None,
        a0_methods=A0_DEVICE_METHODS,
        psi4_cases=None,
        gmtkn=(
            GmtknPlan("r2scan-3c", None, ALL_SUBSETS, **_R2SCAN_A1),
            GmtknPlan("wb97x-3c", None, ALL_SUBSETS),
            GmtknPlan("pbe0-d3bj", "def2-qzvp", ALL_SUBSETS, **_PBE0_A1),
            GmtknPlan("b3lyp-d3bj", "def2-tzvp", ALL_SUBSETS),
            GmtknPlan("pbe0-d3bj", "def2-tzvp", ALL_SUBSETS),
            GmtknPlan("wb97x-v", "def2-tzvp", ALL_SUBSETS),
            GmtknPlan("hf", "def2-tzvp", ALL_SUBSETS),
        ),
        c_molecules=None,
        c_methods=ALL_METHODS,
    ),
}
```

- [ ] **Step 4: Write the tier**

Create `src/qchem_workbench/validation/tier_gmtkn.py`:

```python
"""Tiers A1 and B on GMTKN55 isomer and conformer subsets.

Tier B reports each method's deviations from the GMTKN55 reference values. Tier A1 compares the
workbench's reaction energies with GMTKN55's published results for the same functional, basis
and geometry: 0.10 kcal/mol per reaction, and each subset's MAD within 0.02 kcal/mol of the
published MAD (spec section 6, provisional until a pilot run and a chemist's review).
"""

import tarfile
from collections.abc import Callable
from dataclasses import dataclass

from ..core.molecule import Molecule
from .fetch import Fetcher
from .gmtkn55 import (
    PublishedResults,
    Reaction,
    parse_charges,
    parse_res,
    parse_results_page,
    reaction_energy_kcal_per_mol,
    read_systems,
)
from .jobs import JobOutcome, JobSpec
from .profiles import GmtknPlan
from .sources import Source
from .stats import deviation_stats

A1_REACTION_TOLERANCE_KCAL = 0.10
A1_MAD_TOLERANCE_KCAL = 0.02
TOLERANCE_SOURCE = ("Spec section 6, tier A1 (provisional until a pilot run and a chemist's "
                    "review)")


@dataclass(frozen=True)
class SubsetData:
    name: str
    reactions: list[Reaction]
    molecules: dict[str, Molecule]
    published: dict[tuple[str, str], PublishedResults]  # (results page, column) -> results


def load_subset(fetcher: Fetcher, sources: dict[str, Source], name: str,
                published: set[tuple[str, str]]) -> SubsetData:
    archive = fetcher.file(sources[f"gmtkn55/{name}.tar"])
    with tarfile.open(archive) as tar:
        handle = tar.extractfile(f"{name}/.res")
        if handle is None:
            raise ValueError(f"{archive.name} has no {name}/.res")
        reactions = parse_res(handle.read().decode("utf-8"))
    charges = parse_charges(fetcher.file(
        sources[f"gmtkn55/CHARGE_MULTIPLICITY_{name}.txt"]).read_text(encoding="utf-8"))
    names = sorted({s for r in reactions for s in r.systems})
    molecules = read_systems(archive, name, charges, names)
    pages = {}
    for page, column in published:
        html = fetcher.file(sources[f"gmtkn55/results/{name}/{page}.html"]).read_text(
            encoding="utf-8")
        pages[(page, column)] = parse_results_page(html, column, reactions)
    return SubsetData(name, reactions, molecules, pages)


def _stats_dict(deviations: list[float]) -> dict | None:
    return vars(deviation_stats(deviations)) if deviations else None


def run_plan(run: Callable[[JobSpec], JobOutcome], plan: GmtknPlan,
             subsets: dict[str, SubsetData]) -> dict:
    section = {"method": plan.method, "basis": plan.basis, "subsets": [],
               "published_page": plan.published_page,
               "published_column": plan.published_column}
    pooled: list[float] = []
    for name in plan.subsets:
        data = subsets[name]
        reactions = data.reactions[:plan.first_reactions] if plan.first_reactions else \
            data.reactions
        calculation = {"task": "single-point", "method": plan.method, "device": "auto"}
        if plan.basis is not None:
            calculation["basis"] = plan.basis
        energies: dict[str, float] = {}
        failed: list[dict] = []
        for system in sorted({s for r in reactions for s in r.systems}):
            outcome = run(JobSpec.make(
                "gmtkn", f"{name}/{system} {plan.method} {plan.basis or 'own basis'}",
                data.molecules[system], **calculation))
            if outcome.status == "completed" and outcome.result is not None:
                energies[system] = outcome.result.energy_hartree
            else:
                failed.append({"system": system, "failure": outcome.failure})
        published = (data.published[(plan.published_page, plan.published_column)]
                     if plan.published_page else None)
        rows, deviations, a1_rows = [], [], []
        for reaction in reactions:
            row = {"index": reaction.index, "systems": list(reaction.systems),
                   "reference": reaction.reference_kcal_per_mol}
            if all(s in energies for s in reaction.systems):
                computed = reaction_energy_kcal_per_mol(reaction, energies)
                row.update(computed=computed,
                           deviation=computed - reaction.reference_kcal_per_mol)
                deviations.append(row["deviation"])
                if published is not None:
                    value = published.reaction_energy_kcal_per_mol(reaction.index)
                    row.update(published=value,
                               published_reference=published.references_kcal_per_mol[
                                   reaction.index],
                               difference_from_published=computed - value,
                               within_a1_tolerance=abs(computed - value)
                               <= A1_REACTION_TOLERANCE_KCAL)
                    a1_rows.append(row)
            rows.append(row)
        pooled += deviations
        entry = {"name": name, "reactions": rows, "failed_systems": failed,
                 "complete": len(deviations) == len(data.reactions),
                 "b_stats": _stats_dict(deviations)}
        if published is not None:
            entry["a1"] = _a1_summary(a1_rows, published, entry["complete"], reactions)
        section["subsets"].append(entry)
    section["pooled_b_stats"] = _stats_dict(pooled)
    return section


def _a1_summary(rows: list[dict], published: PublishedResults, complete: bool,
                reactions: list[Reaction]) -> dict:
    within = sum(1 for r in rows if r["within_a1_tolerance"])
    page_ref_gap = max(abs(published.references_kcal_per_mol[r.index]
                           - r.reference_kcal_per_mol) for r in reactions)
    summary = {"reactions_compared": len(rows), "reactions_within_tolerance": within,
               "published_mad": published.mad,
               "largest_page_reference_difference": page_ref_gap}
    if complete:
        # The published MAD is taken against the page's own reference values.
        mad = sum(abs(r["computed"] - r["published_reference"]) for r in rows) / len(rows)
        summary.update(computed_mad=mad, mad_difference=mad - published.mad,
                       mad_within_tolerance=abs(mad - published.mad) <= A1_MAD_TOLERANCE_KCAL)
        summary["passed"] = within == len(rows) and summary["mad_within_tolerance"]
    else:
        summary["passed"] = False
        summary["note"] = "The subset is incomplete, so its MAD is not compared."
    return summary
```

- [ ] **Step 5: Run the tests**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_tier_gmtkn.py -v`

Expected: 5 passed.

- [ ] **Step 6: Commit**

```bash
git add src/qchem_workbench/validation/profiles.py src/qchem_workbench/validation/tier_gmtkn.py tests/validation/test_tier_gmtkn.py
git commit -m "Add validation tiers A1 and B on six GMTKN55 subsets, and the smoke, workstation and full profiles"
```

### Task 12: Tier C, frequencies, scale factors, geometries and dipoles against experiment

**Files:**
- Create: `src/qchem_workbench/validation/data/published_scale_factors.toml`, `src/qchem_workbench/validation/tier_c.py`
- Test: `tests/validation/test_tier_c.py`

**Interfaces:**
- Consumes: Task 6 (`parse_geometry_page`, `parse_properties_page`, `record_checksum`, `compare_geometry`, `is_linear`, `GEOMETRY_URL`, `PROPERTIES_URL`); Task 7 (`FrequencyMolecule`, `match_by_order`); Task 8 (`fit_scale_factor`, `deviation_stats`); Task 9; `ChecksumMismatch` and `Fetcher.page` (Task 3); `METHODS`.
- Produces: `CccbdbData(geometries, dipoles, checksums)`, `load_cccbdb(fetcher, molecules, lock, update_lock) -> CccbdbData`, `load_published_factors()`, `run_method(run, method, molecules, cccbdb, published) -> dict`.

- [ ] **Step 1: Write the failing tests**

The expected fit: for (1650, 1595), (3830, 3657) and (3940, 3756), s = 0.955087346194744 and the relative factor is 0.9581914813377725.

Create `tests/validation/test_tier_c.py`:

```python
import pytest

from qchem_workbench.core.calculation import Task
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.validation.cccbdb import (
    ExperimentalDipole,
    ExperimentalGeometry,
    InternalCoordinate,
)
from qchem_workbench.validation.fetch import ChecksumMismatch
from qchem_workbench.validation.shimanouchi import FrequencyMolecule, Fundamental
from qchem_workbench.validation.tier_c import (
    CccbdbData,
    load_cccbdb,
    load_published_factors,
    run_method,
)

from .test_cccbdb_and_geometry import GEOMETRY_HTML, PROPERTIES_HTML

WATER_COORDS = ((0.0, 0.0, 0.12), (0.0, 0.76, -0.48), (0.0, -0.76, -0.48))
GEOMETRY = ExperimentalGeometry(
    "Release 22 (May 2022)", ("O", "H", "H"), WATER_COORDS,
    (InternalCoordinate("rOH", "distance", 0.96, (1, 2), "2000Abc", "re"),))
DIPOLE = ExperimentalDipole("Release 22 (May 2022)", 1.9, "2000Abc", "MW")
WATER = FrequencyMolecule("water", "Water", "7732185", None, 4, 18, (
    Fundamental(1, 3657.0, "A"), Fundamental(2, 1595.0, "A"), Fundamental(3, 3756.0, "A")))


def _data(geometry=GEOMETRY):
    return CccbdbData({"water": geometry}, {"water": DIPOLE}, {})


def _answer(make_result, frequencies):
    def answer(spec):
        start = spec.molecule if isinstance(spec.molecule, Molecule) else None
        return make_result(-76.0, method=dict(spec.calculation)["method"], task=Task.OPT_FREQ,
                           molecule=start, frequencies=frequencies, dipole=(0.0, 0.0, 1.95))
    return answer


def test_tier_c_fits_a_scale_factor_and_compares_dipole_and_geometry(make_result, fake_runner):
    runner = fake_runner(_answer(make_result, [1650.0, 3830.0, 3940.0]))
    section = run_method(runner.run, "b3lyp-d3bj", [WATER], _data(), [])
    assert section["fit"]["factor"] == pytest.approx(0.955087346194744, abs=1e-12)
    assert section["fit"]["relative_factor"] == pytest.approx(0.9581914813377725, abs=1e-12)
    assert section["unscaled_stats_cm1"]["md"] == pytest.approx(137.33333333333334)
    assert section["scaled_stats_cm1"]["rmsd"] == pytest.approx(11.77035654642785, abs=1e-9)
    record = section["molecules"][0]
    assert [(m["n"], m["harmonic"]) for m in record["modes"]] == [
        (1, 3830.0), (2, 1650.0), (3, 3940.0)]
    assert record["dipole"]["deviation"] == pytest.approx(0.05, abs=1e-12)
    assert record["geometry"][0]["deviation"] == pytest.approx(0.008297474952816408, abs=1e-12)
    assert section["dipole_stats_debye"]["n"] == 1
    assert dict(runner.specs[0].calculation) == {"task": "opt-freq", "method": "b3lyp-d3bj",
                                                 "device": "auto"}


def test_a_result_that_is_not_a_minimum_is_listed_and_left_out_of_the_fit(make_result,
                                                                          fake_runner):
    runner = fake_runner(_answer(make_result, [-150.0, 3830.0, 3940.0]))
    section = run_method(runner.run, "b3lyp-d3bj", [WATER], _data(), [])
    assert section["not_minimum"] == ["water"]
    assert "fit" not in section


def test_a_molecule_without_cccbdb_coordinates_starts_from_its_smiles(make_result, fake_runner):
    methylamine = FrequencyMolecule("methylamine", "Methylamine", "74895", "CN", 114, 75,
                                    WATER.modes)
    data = CccbdbData({"methylamine": ExperimentalGeometry("Release 22 (May 2022)", (), (), ())},
                      {"methylamine": None}, {})
    runner = fake_runner(lambda spec: None)
    section = run_method(runner.run, "hf", [methylamine], data, [])
    assert runner.specs[0].molecule == "CN"
    assert section["molecules"][0]["started_from"] == "SMILES"


def test_published_factors_are_matched_by_method_and_basis(make_result, fake_runner):
    section = run_method(fake_runner(lambda spec: None).run, "b3lyp-d3bj", [WATER], _data(),
                         load_published_factors())
    assert [p["factor"] for p in section["published_factors"]] == [0.9671, 0.959]


class FakePages:
    def __init__(self, tmp_path, geometry_html=GEOMETRY_HTML):
        self.tmp_path, self.geometry_html = tmp_path, geometry_html

    def page(self, url, key):
        path = self.tmp_path / key.replace("/", "_")
        path.write_text(self.geometry_html if "expgeom" in key else PROPERTIES_HTML,
                        encoding="utf-8")
        return path


def test_load_cccbdb_records_checksums_and_then_holds_the_pages_to_them(tmp_path):
    data = load_cccbdb(FakePages(tmp_path), [WATER], {}, update_lock=True)
    assert sorted(data.checksums) == ["dipole-7732185", "geometry-7732185"]
    again = load_cccbdb(FakePages(tmp_path), [WATER], data.checksums, update_lock=False)
    assert again.dipoles["water"].total_debye == 1.9
    changed = FakePages(tmp_path, GEOMETRY_HTML.replace("0.96", "0.97"))
    with pytest.raises(ChecksumMismatch, match="geometry-7732185"):
        load_cccbdb(changed, [WATER], data.checksums, update_lock=False)


def test_load_cccbdb_rejects_a_transcription_whose_mode_count_does_not_fit_the_atoms(tmp_path):
    four = FrequencyMolecule("water", "Water", "7732185", None, 4, 18,
                             WATER.modes + (Fundamental(4, 100.0, "A"),))
    with pytest.raises(ValueError, match="give 3 modes, but the Shimanouchi transcription has 4"):
        load_cccbdb(FakePages(tmp_path), [four], {}, update_lock=True)
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_tier_c.py -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Write the published factors**

Tikhonov et al. (2024), Table 1, and the version 5 database, read on 2026-11-24. No published factor was found for ωB97X-3c, ωB97X-V/def2-TZVP or HF/def2-TZVP, and the report says so.

Create `src/qchem_workbench/validation/data/published_scale_factors.toml`:

```toml
# Published fundamental-frequency scale factors, shown in the report beside the workbench's own
# fitted factors. Each entry keeps the model chemistry exactly as the source labels it, so a
# reader can see where it differs from the workbench's method (for example B3LYP without D3).
# Read on 2026-11-24.

[[factor]]
method = "r2scan-3c"
basis = "def2-mtzvpp"
label = "r2SCAN-3c"
factor = 0.9688
relative_factor = 0.982
source = "D. S. Tikhonov et al., ChemPhysChem 2024, 25, e202400547, Table 1 (s_abs and s_rel), https://doi.org/10.1002/cphc.202400547 (CC BY 4.0); fitted against CCCBDB experimental fundamentals"

[[factor]]
method = "b3lyp-d3bj"
basis = "def2-tzvp"
label = "B3LYP, D3BJ, def2-TZVP"
factor = 0.9671
relative_factor = 0.979
source = "D. S. Tikhonov et al., ChemPhysChem 2024, 25, e202400547, Table 1 (s_abs and s_rel), https://doi.org/10.1002/cphc.202400547 (CC BY 4.0); fitted against CCCBDB experimental fundamentals"

[[factor]]
method = "b3lyp-d3bj"
basis = "def2-tzvp"
label = "B3LYP/def2-TZVP (no dispersion correction)"
factor = 0.959
source = "S. Kanchanakungwankul et al., Database of Frequency Scale Factors for Electronic Model Chemistries, Version 5 (2021), fundamentals (F) column, https://comp.chem.umn.edu/freqscale/210722_Database_of_Freq_Scale_Factors_v5.pdf; obtained there by the reduced scale factor optimisation model (method R)"

[[factor]]
method = "pbe0-d3bj"
basis = "def2-tzvp"
label = "PBE0, D3BJ, def2-TZVP"
factor = 0.9591
relative_factor = 0.967
source = "D. S. Tikhonov et al., ChemPhysChem 2024, 25, e202400547, Table 1 (s_abs and s_rel), https://doi.org/10.1002/cphc.202400547 (CC BY 4.0); fitted against CCCBDB experimental fundamentals"
```

- [ ] **Step 4: Write the tier**

Create `src/qchem_workbench/validation/tier_c.py`:

```python
"""Tier C: harmonic frequencies, geometries and dipole moments against experiment.

Each molecule is optimised and its frequencies computed (opt-freq) with each method, starting
from CCCBDB's experimental Cartesian coordinates, or from the workbench's SMILES embedding when
CCCBDB gives none. The fitted scale factor uses only results that are minima.
"""

import math
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..core.methods import METHODS
from ..core.molecule import Molecule
from .cccbdb import (
    GEOMETRY_URL,
    PROPERTIES_URL,
    ExperimentalDipole,
    ExperimentalGeometry,
    parse_geometry_page,
    parse_properties_page,
    record_checksum,
)
from .fetch import ChecksumMismatch, Fetcher
from .geometry import compare_geometry, is_linear
from .jobs import JobOutcome, JobSpec
from .shimanouchi import FrequencyMolecule, match_by_order
from .sources import DATA_DIR
from .stats import deviation_stats, fit_scale_factor

PUBLISHED_FACTORS_FILE = DATA_DIR / "published_scale_factors.toml"


@dataclass(frozen=True)
class CccbdbData:
    geometries: dict[str, ExperimentalGeometry]
    dipoles: dict[str, ExperimentalDipole | None]
    checksums: dict[str, str]


def load_cccbdb(fetcher: Fetcher, molecules: list[FrequencyMolecule], lock: dict[str, str],
                update_lock: bool) -> CccbdbData:
    """Read each molecule's CCCBDB pages and check what the suite reads from them against the
    lock, unless ``update_lock`` asks for new checksums."""
    geometries, dipoles, checksums = {}, {}, {}
    for molecule in molecules:
        casno = molecule.cccbdb_casno
        geometry = parse_geometry_page(fetcher.page(
            GEOMETRY_URL.format(casno=casno), f"cccbdb/expgeom2x-{casno}.html").read_text(
            encoding="utf-8"))
        dipole = parse_properties_page(fetcher.page(
            PROPERTIES_URL.format(casno=casno), f"cccbdb/exp2x-{casno}.html").read_text(
            encoding="utf-8"))
        for key, record in ((f"geometry-{casno}", geometry), (f"dipole-{casno}", dipole)):
            checksums[key] = record_checksum(record)
            if not update_lock and lock.get(key) != checksums[key]:
                raise ChecksumMismatch(
                    f"CCCBDB {key} ({molecule.id}) reads as {checksums[key]}, but "
                    f"data/cccbdb.lock.toml records {lock.get(key)}. Compare the cached page "
                    "with the report of the earlier run before updating the lock.")
        if geometry.elements:
            n = len(geometry.elements)
            expected = 3 * n - (5 if is_linear(geometry.coordinates_angstrom) else 6)
            if expected != molecule.mode_count:
                raise ValueError(f"{molecule.id}: CCCBDB CAS {casno} lists {n} atoms, which "
                                 f"give {expected} modes, but the Shimanouchi transcription "
                                 f"has {molecule.mode_count}")
        elif molecule.smiles is None:
            raise ValueError(f"{molecule.id}: CCCBDB gives no coordinates and the selection "
                             "names no SMILES string to start from")
        geometries[molecule.id], dipoles[molecule.id] = geometry, dipole
    return CccbdbData(geometries, dipoles, checksums)


def load_published_factors(path: Path = PUBLISHED_FACTORS_FILE) -> list[dict]:
    return tomllib.loads(Path(path).read_text(encoding="utf-8"))["factor"]


def _start(molecule: FrequencyMolecule, geometry: ExperimentalGeometry) -> Molecule | str:
    if geometry.elements:
        return Molecule(name=molecule.id, elements=geometry.elements,
                        coordinates_angstrom=geometry.coordinates_angstrom)
    return molecule.smiles


def _molecule_record(molecule: FrequencyMolecule, outcome: JobOutcome,
                     geometry: ExperimentalGeometry, dipole: ExperimentalDipole | None) -> dict:
    record = {"molecule": molecule.id, "status": outcome.status,
              "started_from": "CCCBDB coordinates" if geometry.elements else "SMILES"}
    result = outcome.result
    if outcome.status != "completed" or result is None or result.vibrations is None:
        record["failure"] = outcome.failure
        return record
    vibrations = result.vibrations
    record["is_minimum"] = vibrations.is_minimum
    try:
        pairs = match_by_order(molecule.modes, list(vibrations.frequencies_cm1))
    except ValueError as exc:
        record["frequency_problem"] = str(exc)
    else:
        record["modes"] = [{"n": f.n, "fundamental": f.cm1, "grade": f.grade, "deg": f.deg,
                            "harmonic": w, "included": f.included,
                            "exclusion_reason": f.exclusion_reason} for f, w in pairs]
    if dipole is not None and result.dipole_debye is not None:
        computed = math.sqrt(sum(c * c for c in result.dipole_debye))
        record["dipole"] = {"reference": dipole.total_debye, "computed": computed,
                            "deviation": computed - dipole.total_debye,
                            "reference_source": dipole.reference, "comment": dipole.comment}
    if geometry.elements and result.final_molecule is not None:
        record["geometry"] = [vars(c) | {"deviation": c.deviation}
                              for c in compare_geometry(geometry, result.final_molecule)]
    return record


def run_method(run: Callable[[JobSpec], JobOutcome], method: str,
               molecules: list[FrequencyMolecule], cccbdb: CccbdbData,
               published: list[dict]) -> dict:
    basis = METHODS[method].default_basis
    records = []
    for molecule in molecules:
        geometry = cccbdb.geometries[molecule.id]
        outcome = run(JobSpec.make("c", f"{molecule.id} {method}", _start(molecule, geometry),
                                   task="opt-freq", method=method, device="auto"))
        records.append(_molecule_record(molecule, outcome, geometry,
                                        cccbdb.dipoles[molecule.id]))
    pairs = [(m["harmonic"], m["fundamental"]) for r in records if r.get("is_minimum")
             for m in r.get("modes", []) if m["included"]]
    section = {"method": method, "basis": basis, "molecules": records,
               "not_minimum": [r["molecule"] for r in records if r.get("is_minimum") is False],
               "published_factors": [p for p in published
                                     if p["method"] == method and p["basis"] == basis]}
    if len(pairs) >= 2:
        fit = fit_scale_factor(pairs)
        section["fit"] = vars(fit)
        section["unscaled_stats_cm1"] = vars(deviation_stats([w - v for w, v in pairs]))
        section["scaled_stats_cm1"] = vars(deviation_stats([fit.factor * w - v
                                                            for w, v in pairs]))
    polar = [r["dipole"]["deviation"] for r in records
             if "dipole" in r and r["dipole"]["reference"] > 0]
    section["dipole_stats_debye"] = vars(deviation_stats(polar)) if polar else None
    section["nonpolar_dipoles_debye"] = {r["molecule"]: r["dipole"]["computed"] for r in records
                                         if "dipole" in r and r["dipole"]["reference"] == 0}
    section["geometry_stats"] = _geometry_stats(records)
    return section


def _geometry_stats(records: list[dict]) -> dict:
    out = {}
    for kind, unit in (("distance", "angstrom"), ("angle", "degree")):
        for scope in ("all", "equilibrium"):
            values = [c["deviation"] for r in records for c in r.get("geometry", [])
                      if c["kind"] == kind
                      and (scope == "all" or c["structure_type"] == "equilibrium")]
            out[f"{kind}_{scope}_{unit}"] = vars(deviation_stats(values)) if values else None
    return out
```

- [ ] **Step 5: Run the tests**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_tier_c.py -v`

Expected: 6 passed.

- [ ] **Step 6: Commit**

```bash
git add src/qchem_workbench/validation/data/published_scale_factors.toml src/qchem_workbench/validation/tier_c.py tests/validation/test_tier_c.py
git commit -m "Add validation tier C: scale-factor fits, geometries and dipoles against experiment"
```

### Task 13: Run a profile and collect one results document, with the suite's invariants

**Files:**
- Create: `src/qchem_workbench/validation/suite.py`
- Test: `tests/validation/test_suite_and_invariants.py`

**Interfaces:**
- Consumes: Tasks 3 and 7 to 12.
- Produces: `TIERS = ("a0", "gmtkn", "c")`, `RESULTS_SCHEMA = "qcw.validation.v1"`, `fetch_profile(profile, fetcher, tiers, update_cccbdb_lock) -> dict[str, str] | None`, `run_profile(profile, fetcher, runner, tiers) -> dict`, `write_results(results, runs_dir) -> Path`. `runner` needs `.run`, `.image_digest` and `.environment`.

- [ ] **Step 1: Write the failing tests**

Create `tests/validation/test_suite_and_invariants.py`:

```python
import sys
from pathlib import Path

import pytest

from qchem_workbench.core.calculation import Task
from qchem_workbench.validation.fetch import ChecksumMismatch, Fetcher
from qchem_workbench.validation.jobs import JobSpec, QcwRunner
from qchem_workbench.validation.profiles import PROFILES, Profile
from qchem_workbench.validation.sources import load_sources
from qchem_workbench.validation.suite import RESULTS_SCHEMA, run_profile
from qchem_workbench.validation.tier_a0 import TOLERANCE_SOURCE as A0_SOURCE
from qchem_workbench.validation.tier_c import load_published_factors
from qchem_workbench.validation.tier_gmtkn import TOLERANCE_SOURCE as A1_SOURCE

REPO = Path(__file__).parents[2]


class TextFetcher:
    def __init__(self, tmp_path, texts):
        self.tmp_path, self.texts = tmp_path, texts

    def file(self, source):
        path = self.tmp_path / source.key.replace("/", "_")
        path.write_text(self.texts[source.key], encoding="utf-8")
        return path


def test_run_profile_collects_the_requested_tiers_into_one_document(tmp_path, make_result,
                                                                    fake_runner):
    profile = Profile("test", ("water",), ("hf",), ("scf1",), (), (), ())
    fetcher = TextFetcher(tmp_path, {"psi4/scf1/input.dat":
                                     "nucenergy = 2.6458860533\nrefenergy = -25.1035468956\n"})

    def answer(spec):
        calc = dict(spec.calculation)
        if calc["task"] == "freq":
            return make_result(-76.0, method="hf", task=Task.FREQ, device=calc["device"],
                               frequencies=[1600.0, 3800.0, 3900.0])
        return make_result(-25.1035468956, method="hf", nuclear=2.6458860546)

    runner = fake_runner(answer)
    runner.image_digest, runner.environment = "sha256:" + "a" * 64, {}
    results = run_profile(profile, fetcher, runner, ("a0",))
    assert results["schema"] == RESULTS_SCHEMA == "qcw.validation.v1"
    assert set(results["tiers"]) == {"a0"}
    assert results["tiers"]["a0"]["psi4"][0]["passed"] is True
    assert results["tiers"]["a0"]["devices"][0]["passed"] is True


def test_a_profile_that_names_an_unknown_molecule_is_rejected(tmp_path, fake_runner):
    profile = Profile("test", ("unobtainium",), ("hf",), (), (), (), ())
    runner = fake_runner(lambda spec: None)
    runner.image_digest, runner.environment = "sha256:" + "a" * 64, {}
    with pytest.raises(ValueError, match="unknown A0 molecules"):
        run_profile(profile, TextFetcher(tmp_path, {}), runner, ("a0",))


def test_every_profile_names_only_known_methods_and_subsets():
    sources = load_sources()
    for profile in PROFILES.values():
        for plan in profile.gmtkn:
            for subset in plan.subsets:
                assert f"gmtkn55/{subset}.tar" in sources
                if plan.published_page:
                    assert f"gmtkn55/results/{subset}/{plan.published_page}.html" in sources


# Invariants: one test per guarantee, named in plain English.

def test_every_reference_file_is_checked_against_its_recorded_sha256_before_use(tmp_path):
    source = load_sources()["psi4/scf1/input.dat"]
    (tmp_path / "psi4" / "scf1").mkdir(parents=True)
    (tmp_path / "psi4" / "scf1" / "input.dat").write_text("edited", encoding="utf-8")
    with pytest.raises(ChecksumMismatch):
        Fetcher(tmp_path, get=lambda url: b"").file(source)


def test_downloaded_reference_data_and_validation_runs_are_never_committed():
    ignored = (REPO / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "validation-cache/" in ignored and "validation-runs/" in ignored


def test_every_validation_job_runs_through_qcw_run_on_the_named_engine_image(tmp_path, water):
    calls = []

    def command(args):
        calls.append(args)
        raise RuntimeError("stop after recording the command")

    runner = QcwRunner(tmp_path, "qcw-engine:test", "sha256:" + "a" * 64, command=command,
                       log=lambda m: None)
    with pytest.raises(RuntimeError):
        runner.run(JobSpec.make("a0", "water hf cpu", water, task="freq", method="hf",
                                device="cpu"))
    assert calls[0][:4] == [sys.executable, "-m", "qchem_workbench.cli.main", "run"]
    assert calls[0][calls[0].index("--image") + 1] == "qcw-engine:test"


def test_every_published_scale_factor_names_its_source():
    for factor in load_published_factors():
        assert "https://" in factor["source"]


def test_every_validation_tolerance_names_the_spec_section_it_comes_from():
    assert A0_SOURCE.startswith("Spec section 6, tier A0")
    assert A1_SOURCE.startswith("Spec section 6, tier A1")
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_suite_and_invariants.py -v`

Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.validation.suite'`.

- [ ] **Step 3: Write the suite**

Create `src/qchem_workbench/validation/suite.py`:

```python
"""Runs a validation profile and collects its results into one JSON document."""

import json
from datetime import UTC, datetime
from pathlib import Path

from .fetch import Fetcher
from .jobs import QcwRunner
from .profiles import Profile
from .shimanouchi import FUNDAMENTALS_FILE, load_fundamentals
from .sources import load_cccbdb_lock, load_datasets, load_sources
from .tier_a0 import TOLERANCE_SOURCE as A0_SOURCE
from .tier_a0 import TOLERANCES as A0_TOLERANCES
from .tier_a0 import load_a0, run_device_comparison, run_psi4_comparison
from .tier_c import load_cccbdb, load_published_factors, run_method
from .tier_gmtkn import (
    A1_MAD_TOLERANCE_KCAL,
    A1_REACTION_TOLERANCE_KCAL,
    load_subset,
    run_plan,
)
from .tier_gmtkn import TOLERANCE_SOURCE as A1_SOURCE

TIERS = ("a0", "gmtkn", "c")
RESULTS_SCHEMA = "qcw.validation.v1"


def _select(items, ids, what):
    if ids is None:
        return list(items)
    by_id = {item.id: item for item in items}
    missing = [i for i in ids if i not in by_id]
    if missing:
        raise ValueError(f"the profile names unknown {what}: {missing}")
    return [by_id[i] for i in ids]


def profile_molecules(profile: Profile):
    return _select(load_fundamentals(FUNDAMENTALS_FILE), profile.c_molecules, "molecules")


def fetch_profile(profile: Profile, fetcher: Fetcher, tiers: tuple[str, ...],
                  update_cccbdb_lock: bool) -> dict[str, str] | None:
    """Download and verify every file the profile needs. Returns the new CCCBDB checksums when
    ``update_cccbdb_lock`` is set, otherwise None."""
    sources = load_sources()
    if "a0" in tiers:
        _, cases = load_a0()
        for case in _select(cases, profile.psi4_cases, "Psi4 cases"):
            fetcher.file(sources[case.source])
    if "gmtkn" in tiers:
        for name in sorted({s for plan in profile.gmtkn for s in plan.subsets}):
            pages = {(p.published_page, p.published_column) for p in profile.gmtkn
                     if p.published_page and name in p.subsets}
            load_subset(fetcher, sources, name, pages)
    if "c" in tiers:
        fetcher.file(sources["shimanouchi/nbsnsrds39.pdf"])
        data = load_cccbdb(fetcher, profile_molecules(profile), load_cccbdb_lock(),
                           update_lock=update_cccbdb_lock)
        return data.checksums if update_cccbdb_lock else None
    return None


def run_profile(profile: Profile, fetcher: Fetcher, runner: QcwRunner,
                tiers: tuple[str, ...]) -> dict:
    sources = load_sources()
    datasets = load_datasets()
    started = datetime.now(UTC)
    results: dict = {"schema": RESULTS_SCHEMA, "profile": profile.name,
                     "image_digest": runner.image_digest, "started_at": started.isoformat(),
                     "datasets": {k: vars(v) for k, v in datasets.items()}, "tiers": {}}
    if "a0" in tiers:
        molecules, cases = load_a0()
        cases = _select(cases, profile.psi4_cases, "Psi4 cases")
        texts = {c.source: fetcher.file(sources[c.source]).read_text(encoding="utf-8")
                 for c in cases}
        urls = {c.source: sources[c.source].url for c in cases}
        devices, skipped = run_device_comparison(
            runner.run, _select(molecules, profile.a0_molecules, "A0 molecules"),
            profile.a0_methods)
        results["tiers"]["a0"] = {
            "tolerances": A0_TOLERANCES, "tolerance_source": A0_SOURCE,
            "devices": devices, "skipped_methods": skipped,
            "psi4": run_psi4_comparison(runner.run, cases, texts, urls)}
    if "gmtkn" in tiers:
        subsets = {}
        for name in sorted({s for plan in profile.gmtkn for s in plan.subsets}):
            pages = {(p.published_page, p.published_column) for p in profile.gmtkn
                     if p.published_page and name in p.subsets}
            subsets[name] = load_subset(fetcher, sources, name, pages)
        results["tiers"]["gmtkn"] = {
            "a1_reaction_tolerance_kcal": A1_REACTION_TOLERANCE_KCAL,
            "a1_mad_tolerance_kcal": A1_MAD_TOLERANCE_KCAL, "tolerance_source": A1_SOURCE,
            "plans": [run_plan(runner.run, plan, subsets) for plan in profile.gmtkn]}
    if "c" in tiers:
        molecules = profile_molecules(profile)
        cccbdb = load_cccbdb(fetcher, molecules, load_cccbdb_lock(), update_lock=False)
        published = load_published_factors()
        results["tiers"]["c"] = {
            "methods": [run_method(runner.run, m, molecules, cccbdb, published)
                        for m in profile.c_methods],
            "cccbdb_release": sorted({g.release for g in cccbdb.geometries.values()})}
    results["finished_at"] = datetime.now(UTC).isoformat()
    results["environment"] = runner.environment
    return results


def write_results(results: dict, runs_dir: Path) -> Path:
    path = Path(runs_dir) / f"results-{results['profile']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    return path
```

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_suite_and_invariants.py -v`

Expected: 8 passed.

- [ ] **Step 5: Commit**

```bash
git add src/qchem_workbench/validation/suite.py tests/validation/test_suite_and_invariants.py
git commit -m "Run a validation profile into one results document, with the suite's invariants"
```

### Task 14: Generate the report, give the app the fitted factors, and add the command line

**Files:**
- Create: `src/qchem_workbench/validation/report.py`, `src/qchem_workbench/validation/__main__.py`, `src/qchem_workbench/core/scale_factors.py`
- Modify: `README.md`
- Test: `tests/validation/test_report_and_cli.py`

**Interfaces:**
- Consumes: Tasks 3, 7, 9, 10 and 13; `LocalDockerExecutor.image_reference()` and `EngineUnavailable` (executors).
- Produces: `render_report(results) -> str`, `scale_factor_document(results, report_path) -> dict`, `write_report(results, evidence_root) -> Path`, `SCALE_FACTORS_SCHEMA`; `main(argv) -> int` with exit codes 0 (done), 1 (`check-shimanouchi` found problems), 2 (input, checksum or download error) and 4 (engine unavailable); `ScaleFactor(method, basis, factor, relative_factor, n_fundamentals, rms_residual_cm1, source, provisional=True)` and `load_scale_factors(path=SCALE_FACTORS_FILE) -> dict[tuple[str, str], ScaleFactor]`.

- [ ] **Step 1: Write the failing tests**

Create `tests/validation/test_report_and_cli.py`:

```python
import json

import pytest

from qchem_workbench.core.scale_factors import load_scale_factors
from qchem_workbench.executors.base import EngineUnavailable
from qchem_workbench.validation import __main__ as cli
from qchem_workbench.validation.report import (
    render_report,
    scale_factor_document,
    write_report,
)
from qchem_workbench.validation.tier_a0 import TOLERANCE_SOURCE, TOLERANCES

STATS = {"n": 1, "md": 0.012, "mad": 0.012, "rmsd": 0.012, "max_abs": 0.012}
RESULTS = {
    "schema": "qcw.validation.v1", "profile": "smoke", "image_digest": "sha256:" + "a" * 64,
    "started_at": "2026-11-25T01:00:00+00:00", "finished_at": "2026-11-25T02:00:00+00:00",
    "datasets": {"psi4": {"key": "psi4", "citation": "Psi4 citation", "terms": "LGPL-3.0",
                          "terms_source": "https://example.org/licence"}},
    "environment": {"workbench_version": "0.1.0.dev0", "engine_versions": {"pyscf": "2.15.1"},
                    "gpu": {"name": "NVIDIA GeForce RTX 3070", "compute_capability": "8.6"},
                    "gpu_mode": "synchronous"},
    "tiers": {
        "a0": {"tolerances": TOLERANCES, "tolerance_source": TOLERANCE_SOURCE,
               "devices": [{"molecule": "water", "method": "b3lyp-d3bj", "task": "freq",
                            "energy_difference_hartree": 3e-12,
                            "gradient_difference_hartree_per_bohr": 2e-7,
                            "frequency_difference_cm1": 0.004,
                            "intensity_difference_km_mol": 0.0007, "passed": True}],
               "skipped_methods": [{"method": "r2scan-3c", "reason": "not supported"}],
               "psi4": [{"case": "scf1", "kind": "hf", "method": "hf", "basis": "cc-pvqz",
                         "reference_source": "https://example.org/scf1",
                         "nuclear_repulsion_reference": 2.6458860533,
                         "nuclear_repulsion_computed": 2.6458860546,
                         "nuclear_repulsion_difference": 1.3e-9,
                         "energy_reference": -25.10354689562797,
                         "energy_computed": -25.103546896, "energy_difference": 3.72e-10,
                         "energy_tolerance": 1e-6, "dispersion_removed_hartree": 0.0,
                         "passed": True}]},
        "gmtkn": {"a1_reaction_tolerance_kcal": 0.1, "a1_mad_tolerance_kcal": 0.02,
                  "tolerance_source": "Spec section 6, tier A1",
                  "plans": [{"method": "r2scan-3c", "basis": None,
                             "published_page": "r2SCAN-3c", "published_column": "r2SCAN-3c",
                             "subsets": [{"name": "ACONF", "reactions": [
                                 {"index": 1, "systems": ["B_T", "B_G"], "reference": 0.598,
                                  "computed": 0.61, "deviation": 0.012, "published": 0.56}],
                                 "failed_systems": [], "complete": True, "b_stats": STATS,
                                 "a1": {"reactions_compared": 1,
                                        "reactions_within_tolerance": 1,
                                        "published_mad": 0.07, "computed_mad": 0.05,
                                        "largest_page_reference_difference": 0.205,
                                        "passed": True}}],
                             "pooled_b_stats": STATS}]},
        "c": {"cccbdb_release": ["Release 22 (May 2022)"], "methods": [{
            "method": "b3lyp-d3bj", "basis": "def2-tzvp",
            "fit": {"n": 3, "factor": 0.955087346194744, "relative_factor": 0.9581914813377725,
                    "rms_residual_cm1": 11.77035654642785, "ratio_spread": 0.002,
                    "standard_error": 0.003},
            "unscaled_stats_cm1": STATS, "scaled_stats_cm1": STATS,
            "published_factors": [{"factor": 0.9671, "label": "B3LYP, D3BJ, def2-TZVP",
                                   "source": "D. S. Tikhonov et al., ChemPhysChem 2024"}],
            "not_minimum": [],
            "molecules": [{"molecule": "water", "status": "completed", "modes": [
                {"n": 1, "fundamental": 3657.0, "grade": "A", "deg": 1, "harmonic": 3830.0,
                 "included": True, "exclusion_reason": None}]}],
            "dipole_stats_debye": STATS, "nonpolar_dipoles_debye": {},
            "geometry_stats": {"distance_all_angstrom": {"n": 1, "md": 0.0083, "mad": 0.0083,
                                                         "rmsd": 0.0083, "max_abs": 0.0083},
                               "distance_equilibrium_angstrom": None,
                               "angle_all_degree": None, "angle_equilibrium_degree": None}}]},
    },
}


@pytest.mark.parametrize("line", [
    "| water | b3lyp-d3bj | freq | 3.0e-12 | 2.0e-07 | 0.004 | pass |",
    "| scf1 | hf/cc-pvqz | -25.1035468956 | -25.1035468960 | 1.3e-09 | 3.7e-10 | pass |",
    "| r2scan-3c/own basis | ACONF | 1 of 1 | 0.07 | 0.05 | 0.205 | pass |",
    "| ACONF | 1 | 0.01 | 0.01 | 0.01 | 0.01 |",
    "| b3lyp-d3bj | def2-tzvp | 0.9551 | 0.9582 | 3 | 11.8 | 0.9671 (B3LYP, D3BJ, def2-TZVP; "
    "D. S. Tikhonov et al.) |",
    "| b3lyp-d3bj | bond lengths, all (Å) | 1 | 0.0083 | 0.0083 | 0.0083 | 0.0083 |",
    "| b3lyp-d3bj | bond lengths, equilibrium only (Å) | 0 | n/a | n/a | n/a | n/a |",
    "| 1 | 3657 | A | 3830.0 | yes |",
    "r2scan-3c is not compared, because it does not run on the GPU in this engine version: "
    "not supported.",
    "- Engine image digest: `sha256:" + "a" * 64 + "`.",
])
def test_the_report_shows_each_measured_value_beside_its_reference(line):
    assert line in render_report(RESULTS).splitlines()


def test_the_scale_factor_document_names_the_report_and_the_image(tmp_path):
    document = scale_factor_document(RESULTS, "docs/evidence/x/report.md")
    assert document["factors"] == [{"method": "b3lyp-d3bj", "basis": "def2-tzvp",
                                    "factor": 0.955087346194744,
                                    "relative_factor": 0.9581914813377725,
                                    "n_fundamentals": 3,
                                    "rms_residual_cm1": 11.77035654642785}]
    path = tmp_path / "factors.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    factor = load_scale_factors(path)[("b3lyp-d3bj", "def2-tzvp")]
    assert factor.factor == 0.955087346194744 and factor.provisional is True
    assert "docs/evidence/x/report.md" in factor.source


def test_no_scale_factors_are_known_before_the_first_fit(tmp_path):
    assert load_scale_factors(tmp_path / "absent.json") == {}


def test_a_scale_factor_file_with_another_schema_is_rejected(tmp_path):
    path = tmp_path / "factors.json"
    path.write_text('{"schema": "other"}', encoding="utf-8")
    with pytest.raises(ValueError, match="expected schema"):
        load_scale_factors(path)


def test_write_report_puts_the_report_and_results_in_a_dated_evidence_folder(tmp_path):
    folder = write_report(RESULTS, tmp_path)
    assert folder == tmp_path / "2026-11-25-validation-smoke"
    assert (folder / "report.md").read_text(encoding="utf-8").startswith(
        "# Validation report (smoke profile)\n")
    assert json.loads((folder / "results.json").read_text(encoding="utf-8")) == RESULTS


def test_the_report_command_writes_the_report_and_the_fitted_factors(tmp_path, monkeypatch):
    results = tmp_path / "results-smoke.json"
    results.write_text(json.dumps(RESULTS), encoding="utf-8")
    factors = tmp_path / "core" / "frequency_scale_factors.json"
    monkeypatch.setattr(cli, "SCALE_FACTORS_FILE", factors)
    assert cli.main(["report", "--results", str(results), "--evidence", str(tmp_path),
                     "--scale-factors"]) == 0
    assert (tmp_path / "2026-11-25-validation-smoke" / "report.md").is_file()
    assert json.loads(factors.read_text(encoding="utf-8"))["factors"][0]["method"] == \
        "b3lyp-d3bj"


def test_the_run_command_exits_4_when_the_engine_image_is_unavailable(monkeypatch, capsys):
    class NoEngine:
        def __init__(self, image):
            pass

        def image_reference(self):
            raise EngineUnavailable("Docker was not found.")

    monkeypatch.setattr("qchem_workbench.executors.local.LocalDockerExecutor", NoEngine)
    assert cli.main(["run", "--profile", "smoke"]) == 4
    assert "Docker was not found." in capsys.readouterr().err


def test_an_unknown_tier_is_a_usage_error():
    with pytest.raises(SystemExit) as exc:
        cli.main(["run", "--profile", "smoke", "--tiers", "a0,z"])
    assert exc.value.code == 2
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_report_and_cli.py -v`

Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Write the report, the scale-factor loader and the command line**

Create `src/qchem_workbench/validation/report.py`:

```python
"""The published validation report, generated from a results document.

The report states each measured value beside its reference and the reference's source, and it
labels every tolerance and chemistry choice as provisional where the spec does.
"""

import json
from pathlib import Path

from .gmtkn55 import KCAL_TO_KJ

SCALE_FACTORS_SCHEMA = "qcw.frequency-scale-factors.v1"

PROVISIONAL_CHOICES = (
    "Tier A0, A1 and C tolerances are those of spec section 6, provisional until a pilot run "
    "and a chemist's review.",
    "Tier C uses fundamentals of grades A to C, observed in the gas phase, and not marked as "
    "estimated or calculated (OC, CF, SF).",
    "Tier C pairs computed harmonic frequencies with fundamentals by frequency order, counting "
    "degeneracy; the per-mode tables below let a reader check each pair.",
    "Tier C counts each distinct fundamental once in the scale-factor fit.",
    "CCCBDB geometry comments are classified as equilibrium, vibrationally averaged, "
    "substitution, mass-dependent or not stated; only comments that say re or equilibrium "
    "count as equilibrium structures.",
)


def _f(value, spec: str) -> str:
    return "n/a" if value is None else format(value, spec)


def _verdict(passed) -> str:
    return "pass" if passed else "FAIL"


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return lines + [""]


def _stats_row(label: list[str], stats: dict | None, spec: str) -> list[str]:
    if stats is None:
        return label + ["0"] + ["n/a"] * 4
    return label + [str(stats["n"])] + [format(stats[k], spec)
                                        for k in ("md", "mad", "rmsd", "max_abs")]


def _environment(results: dict) -> list[str]:
    env = results.get("environment", {})
    lines = ["## Run", ""]
    lines.append(f"- Profile: {results['profile']}, from {results['started_at']} to "
                 f"{results.get('finished_at', 'n/a')}.")
    lines.append(f"- Engine image digest: `{results['image_digest']}`.")
    if env.get("workbench_version"):
        lines.append(f"- Workbench version: {env['workbench_version']}.")
    if env.get("engine_versions"):
        versions = ", ".join(f"{k} {v}" for k, v in sorted(env["engine_versions"].items()))
        lines.append(f"- Engine packages: {versions}.")
    if env.get("gpu"):
        lines.append(f"- GPU: {env['gpu']['name']} (compute capability "
                     f"{env['gpu']['compute_capability']}), launch mode {env.get('gpu_mode')}.")
    return lines + [""]


def _sources(results: dict) -> list[str]:
    lines = ["## Reference data", ""]
    for key, d in sorted(results["datasets"].items()):
        lines.append(f"- {key}: {d['citation']}. Terms: {d['terms']} ({d['terms_source']})")
    return lines + [""]


def _a0(section: dict) -> list[str]:
    tol = section["tolerances"]
    lines = ["## Tier A0: pipeline correctness", "",
             f"Tolerances ({section['tolerance_source']}): energy {tol['energy_hartree']:g} "
             f"hartree, gradient {tol['gradient_hartree_per_bohr']:g} hartree/bohr, "
             f"frequencies {tol['frequency_cm1']:g} cm-1 between the CPU and the GPU; "
             f"nuclear repulsion {tol['psi4_nuclear_repulsion_hartree']:g} hartree, "
             f"Hartree-Fock energy {tol['psi4_hf_energy_hartree']:g} hartree and DFT energy "
             f"{tol['psi4_dft_energy_hartree']:g} hartree against Psi4.", "",
             "### CPU against GPU", ""]
    rows = []
    for r in section["devices"]:
        if "problem" in r:
            rows.append([r["molecule"], r["method"], r["task"], "n/a", "n/a", "n/a",
                         f"FAIL ({r['problem']})"])
            continue
        rows.append([r["molecule"], r["method"], r["task"],
                     _f(r["energy_difference_hartree"], ".1e"),
                     _f(r.get("gradient_difference_hartree_per_bohr"), ".1e"),
                     _f(r.get("frequency_difference_cm1"), ".3f"), _verdict(r["passed"])])
    lines += _table(["Molecule", "Method", "Task", "Energy (hartree)",
                     "Gradient (hartree/bohr)", "Frequency (cm-1)", "Result"], rows)
    for s in section["skipped_methods"]:
        lines.append(f"{s['method']} is not compared, because it does not run on the GPU in "
                     f"this engine version: {s['reason']}.")
        lines.append("")
    lines += ["### Against Psi4", ""]
    rows = []
    for r in section["psi4"]:
        nuc = (_f(r.get("nuclear_repulsion_difference"), ".1e")
               if "nuclear_repulsion_reference" in r else "not given")
        rows.append([r["case"], f"{r['method']}/{r['basis']}", _f(r.get("energy_reference"),
                     ".10f"), _f(r.get("energy_computed"), ".10f"), nuc,
                     _f(r.get("energy_difference"), ".1e"),
                     _verdict(r["passed"]) if "problem" not in r else f"FAIL ({r['problem']})"])
    lines += _table(["Psi4 test", "Method/basis", "Reference (hartree)",
                     "Workbench (hartree)", "Nuclear repulsion difference",
                     "Energy difference", "Result"], rows)
    lines += ["For DFT cases the workbench energy is shown without its dispersion term, which "
              "Psi4's reference does not include.", ""]
    return lines


def _gmtkn(section: dict) -> list[str]:
    lines = ["## Tier A1: reproduction of published GMTKN55 results", "",
             f"Tolerances ({section['tolerance_source']}): "
             f"{section['a1_reaction_tolerance_kcal']:g} kcal/mol per reaction, and each "
             f"subset's MAD within {section['a1_mad_tolerance_kcal']:g} kcal/mol of the "
             "published MAD.", ""]
    rows = []
    for plan in section["plans"]:
        for s in plan["subsets"]:
            a1 = s.get("a1")
            if a1 is None:
                continue
            rows.append([f"{plan['method']}/{plan['basis'] or 'own basis'}", s["name"],
                         f"{a1['reactions_within_tolerance']} of {a1['reactions_compared']}",
                         _f(a1["published_mad"], ".2f"), _f(a1.get("computed_mad"), ".2f"),
                         _f(a1["largest_page_reference_difference"], ".3f"),
                         "incomplete" if "note" in a1 else _verdict(a1["passed"])])
    lines += _table(["Method/basis", "Subset", "Reactions within tolerance",
                     "Published MAD (kcal/mol)", "Workbench MAD (kcal/mol)",
                     "Largest page-reference difference (kcal/mol)", "Result"], rows)
    lines += ["The published values are GMTKN55's own reference plus its published deviation, "
              "both from the results page; the last numeric column shows where that page's "
              "reference values differ from the subset's reference file.", "",
              "## Tier B: method error against GMTKN55 reference values", "",
              "Deviations are the workbench's reaction energy minus the reference, in kcal/mol "
              f"(1 kcal/mol = {KCAL_TO_KJ} kJ/mol). Tier B has no pass or fail threshold.", ""]
    for plan in section["plans"]:
        rows = [_stats_row([s["name"]], s["b_stats"], ".2f") for s in plan["subsets"]]
        rows.append(_stats_row(["all"], plan["pooled_b_stats"], ".2f"))
        lines += [f"### {plan['method']}/{plan['basis'] or 'own basis'}", ""]
        lines += _table(["Subset", "n", "MD", "MAD", "RMSD", "Max"], rows)
        mad = plan["pooled_b_stats"]["mad"] if plan["pooled_b_stats"] else None
        lines += [f"Pooled MAD: {_f(mad and mad * KCAL_TO_KJ, '.2f')} kJ/mol.", ""]
        failed = [f"{s['name']}/{f['system']}" for s in plan["subsets"]
                  for f in s["failed_systems"]]
        if failed:
            lines += [f"Systems without a result: {', '.join(failed)}.", ""]
    return lines


def _c(section: dict) -> list[str]:
    lines = ["## Tier C: comparison with experiment", "",
             "Harmonic frequencies are compared with Shimanouchi's gas-phase fundamentals "
             "(NSRDS-NBS 39); geometries and dipole moments with CCCBDB "
             f"({', '.join(section['cccbdb_release'])}).", "",
             "### Frequency scale factors", ""]
    rows = []
    for m in section["methods"]:
        fit = m.get("fit")
        published = "; ".join(f"{p['factor']:g} ({p['label']}; {p['source'].split(',')[0]})"
                              for p in m["published_factors"]) or "none found"
        rows.append([m["method"], m["basis"], _f(fit and fit["factor"], ".4f"),
                     _f(fit and fit["relative_factor"], ".4f"), str(fit["n"]) if fit else "0",
                     _f(fit and fit["rms_residual_cm1"], ".1f"), published])
    lines += _table(["Method", "Basis", "Fitted factor", "Relative factor", "Fundamentals",
                     "RMS after scaling (cm-1)", "Published factors"], rows)
    lines += ["The fitted factor minimises the squared error of the scaled harmonic "
              "frequencies (Scott and Radom, J. Phys. Chem. 1996, 100, 16502); the relative "
              "factor minimises the squared relative error (Tikhonov et al., ChemPhysChem "
              "2024, 25, e202400547, equation 5). Both are provisional until the chemist "
              "collaborator reviews them.", "", "### Frequency errors", ""]
    rows = []
    for m in section["methods"]:
        rows.append(_stats_row([m["method"], "unscaled"], m.get("unscaled_stats_cm1"), ".1f"))
        rows.append(_stats_row([m["method"], "scaled"], m.get("scaled_stats_cm1"), ".1f"))
    lines += _table(["Method", "Frequencies", "n", "MD", "MAD", "RMSD", "Max"], rows)
    lines += ["### Dipole moments (debye)", ""]
    lines += _table(["Method", "n", "MD", "MAD", "RMSD", "Max"],
                    [_stats_row([m["method"]], m["dipole_stats_debye"], ".3f")
                     for m in section["methods"]])
    lines += ["### Geometries", ""]
    rows = []
    for m in section["methods"]:
        g = m["geometry_stats"]
        for key, label, spec in (("distance_all_angstrom", "bond lengths, all (Å)", ".4f"),
                                 ("distance_equilibrium_angstrom",
                                  "bond lengths, equilibrium only (Å)", ".4f"),
                                 ("angle_all_degree", "angles, all (degrees)", ".2f"),
                                 ("angle_equilibrium_degree",
                                  "angles, equilibrium only (degrees)", ".2f")):
            rows.append(_stats_row([m["method"], label], g[key], spec))
    lines += _table(["Method", "Quantity", "n", "MD", "MAD", "RMSD", "Max"], rows)
    for m in section["methods"]:
        if m["not_minimum"]:
            lines += [f"{m['method']}: not a minimum, so left out of the fit: "
                      f"{', '.join(m['not_minimum'])}.", ""]
    return lines


def _appendix(results: dict) -> list[str]:
    lines = ["## Appendix: every compared value", ""]
    gmtkn = results["tiers"].get("gmtkn")
    if gmtkn:
        for plan in gmtkn["plans"]:
            for s in plan["subsets"]:
                rows = [[str(r["index"]), " ".join(r["systems"]), f"{r['reference']:.3f}",
                         _f(r.get("computed"), ".3f"), _f(r.get("deviation"), ".3f"),
                         _f(r.get("published"), ".2f")] for r in s["reactions"]]
                lines += [f"### {s['name']}, {plan['method']}/{plan['basis'] or 'own basis'}",
                          ""]
                lines += _table(["#", "Systems", "Reference", "Workbench", "Deviation",
                                 "Published"], rows)
    c = results["tiers"].get("c")
    if c:
        for m in c["methods"]:
            for r in m["molecules"]:
                if "modes" not in r:
                    reason = r.get("frequency_problem") or r.get("failure") or r["status"]
                    lines += [f"### {r['molecule']}, {m['method']}: no frequencies compared "
                              f"({reason})", ""]
                    continue
                rows = [[str(x["n"]), f"{x['fundamental']:g}", x["grade"] or "-",
                         f"{x['harmonic']:.1f}",
                         "yes" if x["included"] else f"no ({x['exclusion_reason']})"]
                        for x in r["modes"]]
                lines += [f"### {r['molecule']}, {m['method']}", ""]
                lines += _table(["Mode", "Fundamental (cm-1)", "Grade", "Harmonic (cm-1)",
                                 "In fit"], rows)
    return lines


def render_report(results: dict) -> str:
    lines = [f"# Validation report ({results['profile']} profile)", "",
             "Every value below was computed by the workbench through `qcw run` in the pinned "
             "engine image and compared with published reference data, cited under Reference "
             "data.", "",
             "Provisional choices, for the chemist collaborator's review:", ""]
    lines += [f"- {c}" for c in PROVISIONAL_CHOICES] + [""]
    lines += _environment(results) + _sources(results)
    tiers = results["tiers"]
    if "a0" in tiers:
        lines += _a0(tiers["a0"])
    if "gmtkn" in tiers:
        lines += _gmtkn(tiers["gmtkn"])
    if "c" in tiers:
        lines += _c(tiers["c"])
    lines += _appendix(results)
    return "\n".join(lines).rstrip("\n") + "\n"


def scale_factor_document(results: dict, report_path: str) -> dict:
    factors = [{"method": m["method"], "basis": m["basis"], "factor": m["fit"]["factor"],
                "relative_factor": m["fit"]["relative_factor"],
                "n_fundamentals": m["fit"]["n"],
                "rms_residual_cm1": m["fit"]["rms_residual_cm1"]}
               for m in results["tiers"]["c"]["methods"] if m.get("fit")]
    return {"schema": SCALE_FACTORS_SCHEMA, "report": report_path,
            "image_digest": results["image_digest"], "provisional": True, "factors": factors}


def write_report(results: dict, evidence_root: Path) -> Path:
    """Write report.md and results.json into docs/evidence/<date>-validation-<profile>/."""
    folder = Path(evidence_root) / f"{results['started_at'][:10]}-validation-{results['profile']}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "report.md").write_text(render_report(results), encoding="utf-8")
    (folder / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False),
                                         encoding="utf-8")
    return folder
```

Create `src/qchem_workbench/core/scale_factors.py`:

```python
"""The workbench's own frequency scale factors, fitted by validation tier C.

``data/frequency_scale_factors.json`` is written by
``python -m qchem_workbench.validation report --scale-factors`` from a validation run, and names
the report it came from. Every factor is provisional until the chemist collaborator reviews it
(spec section 4, chemistry defaults table).
"""

import json
from dataclasses import dataclass
from pathlib import Path

SCALE_FACTORS_FILE = Path(__file__).parent / "data" / "frequency_scale_factors.json"
SCHEMA = "qcw.frequency-scale-factors.v1"


@dataclass(frozen=True)
class ScaleFactor:
    method: str
    basis: str
    factor: float
    relative_factor: float
    n_fundamentals: int
    rms_residual_cm1: float
    source: str
    provisional: bool = True


def load_scale_factors(path: Path = SCALE_FACTORS_FILE) -> dict[tuple[str, str], ScaleFactor]:
    """Return the fitted factors keyed by (method, basis); empty before the first fit."""
    path = Path(path)
    if not path.is_file():
        return {}
    document = json.loads(path.read_text(encoding="utf-8"))
    if document.get("schema") != SCHEMA:
        raise ValueError(f"{path}: expected schema {SCHEMA}, found {document.get('schema')}")
    source = (f"Fitted by validation tier C against Shimanouchi's fundamentals (NSRDS-NBS 39); "
              f"{document['report']}; engine image {document['image_digest']}")
    return {(f["method"], f["basis"]): ScaleFactor(
                method=f["method"], basis=f["basis"], factor=f["factor"],
                relative_factor=f["relative_factor"], n_fundamentals=f["n_fundamentals"],
                rms_residual_cm1=f["rms_residual_cm1"], source=source,
                provisional=document["provisional"])
            for f in document["factors"]}
```

Create `src/qchem_workbench/validation/__main__.py`:

```python
"""Command line of the validation suite: python -m qchem_workbench.validation <command>.

Commands:
  fetch              download and verify the reference files a profile needs
  check-shimanouchi  check the Shimanouchi transcription against the PDF's text layer
  run                run a profile's jobs through qcw run and write results-<profile>.json
  report             write the report and results into docs/evidence/<date>-validation-<profile>/
"""

import argparse
import json
import sys
from pathlib import Path

from .. import __version__
from ..executors.base import EngineUnavailable
from .fetch import ChecksumMismatch, Fetcher, FetchError
from .jobs import JobRunError, QcwRunner
from .profiles import PROFILES
from .report import scale_factor_document, write_report
from .shimanouchi import check_transcription, load_fundamentals, pdf_page_text
from .sources import load_sources, write_cccbdb_lock
from .suite import TIERS, fetch_profile, run_profile, write_results

DEFAULT_CACHE = Path("validation-cache")
DEFAULT_RUNS = Path("validation-runs")
DEFAULT_IMAGE = f"qcw-engine:{__version__}"
SCALE_FACTORS_FILE = Path(__file__).parents[1] / "core" / "data" / "frequency_scale_factors.json"


def _tiers(text: str) -> tuple[str, ...]:
    tiers = tuple(t.strip() for t in text.split(",") if t.strip())
    unknown = [t for t in tiers if t not in TIERS]
    if unknown:
        raise argparse.ArgumentTypeError(f"unknown tiers {unknown}; choose from {TIERS}")
    return tiers


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m qchem_workbench.validation")
    sub = parser.add_subparsers(dest="command", required=True)
    fetch = sub.add_parser("fetch", help="download and verify a profile's reference files")
    fetch.add_argument("--profile", choices=sorted(PROFILES), required=True)
    fetch.add_argument("--tiers", type=_tiers, default=TIERS)
    fetch.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    fetch.add_argument("--update-cccbdb-lock", action="store_true",
                       help="record new checksums for the CCCBDB records instead of checking")
    check = sub.add_parser("check-shimanouchi", help="check the transcription against the PDF")
    check.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    run = sub.add_parser("run", help="run a profile through qcw run")
    run.add_argument("--profile", choices=sorted(PROFILES), required=True)
    run.add_argument("--tiers", type=_tiers, default=TIERS)
    run.add_argument("--image", default=DEFAULT_IMAGE)
    run.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    run.add_argument("--runs", type=Path, default=DEFAULT_RUNS)
    report = sub.add_parser("report", help="write the report into docs/evidence")
    report.add_argument("--results", type=Path, required=True)
    report.add_argument("--evidence", type=Path, default=Path("docs/evidence"))
    report.add_argument("--scale-factors", action="store_true",
                        help="also write the fitted factors to core/data for the app to use")
    args = parser.parse_args(argv)

    try:
        if args.command == "fetch":
            fetcher = Fetcher(args.cache)
            checksums = fetch_profile(PROFILES[args.profile], fetcher, args.tiers,
                                      args.update_cccbdb_lock)
            if checksums is not None:
                write_cccbdb_lock(checksums)
                print(f"recorded {len(checksums)} CCCBDB checksums in data/cccbdb.lock.toml")
            print(f"all reference files for the {args.profile} profile are in {args.cache}")
        elif args.command == "check-shimanouchi":
            pdf = Fetcher(args.cache).file(load_sources()["shimanouchi/nbsnsrds39.pdf"])
            problems = check_transcription(load_fundamentals(), pdf_page_text(pdf))
            for problem in problems:
                print(problem)
            if problems:
                return 1
            print("every transcribed value appears on its PDF page")
        elif args.command == "run":
            from ..executors.local import LocalDockerExecutor

            try:
                digest = LocalDockerExecutor(args.image).image_reference().digest
            except EngineUnavailable as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 4
            runner = QcwRunner(args.runs, args.image, digest)
            results = run_profile(PROFILES[args.profile], Fetcher(args.cache), runner,
                                  args.tiers)
            print(f"wrote {write_results(results, args.runs)}")
        elif args.command == "report":
            results = json.loads(args.results.read_text(encoding="utf-8"))
            folder = write_report(results, args.evidence)
            print(f"wrote {folder / 'report.md'} and {folder / 'results.json'}")
            if args.scale_factors:
                document = scale_factor_document(results, (folder / "report.md").as_posix())
                SCALE_FACTORS_FILE.parent.mkdir(parents=True, exist_ok=True)
                SCALE_FACTORS_FILE.write_text(json.dumps(document, indent=2) + "\n",
                                              encoding="utf-8")
                print(f"wrote {SCALE_FACTORS_FILE}")
    except (ChecksumMismatch, FetchError, JobRunError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app --extra validation pytest tests/validation/test_report_and_cli.py -v`

Expected: 17 passed.

- [ ] **Step 5: Document the commands in the README**

In `README.md`, after the line that begins "- Print the result of a run as JSON", add these list items, each on one line:

```markdown
- Install the validation suite's extra with `uv sync --extra app --extra validation`, and run its tests with `uv run pytest tests/validation`.
- Download and verify the reference data for a validation profile with `uv run python -m qchem_workbench.validation fetch --profile workstation`; the files are kept in `validation-cache/`, which git ignores, and docs/decisions.md records their sources and terms.
- Run a validation profile with `uv run python -m qchem_workbench.validation run --profile smoke`, which runs every job through `qcw run` and resumes where it stopped, and publish its report with `uv run python -m qchem_workbench.validation report --results validation-runs/results-smoke.json`.
```

- [ ] **Step 6: Run every host test and the linter**

Run: `python -m uv run --extra app --extra validation pytest tests/unit tests/invariants tests/validation -q; python -m uv run ruff check .`

Expected: every test passes (119 in `tests/validation`), and ruff prints "All checks passed!".

- [ ] **Step 7: Commit**

```bash
git add src/qchem_workbench/validation/report.py src/qchem_workbench/validation/__main__.py src/qchem_workbench/core/scale_factors.py README.md tests/validation/test_report_and_cli.py
git commit -m "Generate the validation report, give the app the fitted scale factors, and add the suite's command line"
```

### Task 15: Fetch the reference data, check the transcription, and run the smoke profile

This task runs on the development machine (RTX 3070, Docker Desktop with WSL2) and follows the project lead's decisions 2 and 3 in Task 1. It produces the first measured evidence and the timings that size the workstation run.

**Files:**
- Create: `src/qchem_workbench/validation/data/cccbdb.lock.toml` (written by the `fetch` command)
- Create: `docs/evidence/<run date>-validation-smoke/report.md` and `results.json` (written by the `report` command, which names the folder from the run's start date), and `timings.txt` in the same folder
- Modify: `docs/decisions.md` (the record of the check by eye)

**Interfaces:**
- Consumes: the command line of Task 14 and the engine image built from this branch.
- Produces: the CCCBDB lock that Task 16's run checks against, and per-job timings.

- [ ] **Step 1: Rebuild the engine image, because Task 2 changed the runner**

Run: `python -m uv run --extra app qcw engine build --json`

Expected: one `qcw.engine-build.v1` document naming `qcw-engine:0.1.0.dev0` and a new image digest. Record the digest; every result of this task must carry it.

- [ ] **Step 2: Download and verify the workstation profile's reference data, and record the CCCBDB checksums**

Run: `python -m uv run --extra app --extra validation python -m qchem_workbench.validation fetch --profile workstation --update-cccbdb-lock`

Expected, after about eleven minutes (44 CCCBDB pages at 15-second spacing): `recorded 44 CCCBDB checksums in data/cccbdb.lock.toml`, then `all reference files for the workstation profile are in validation-cache`. If a file with a recorded checksum does not match, the command stops with `ChecksumMismatch` and keeps the download as `<name>.rejected`. Stop and report that to the project lead: a changed upstream file needs a look at what changed before its checksum is replaced.

- [ ] **Step 3: Check what the suite reads from CCCBDB**

Run:

```bash
python -m uv run --extra app --extra validation python -c "
from qchem_workbench.validation.cccbdb import parse_geometry_page, parse_properties_page
from qchem_workbench.validation.shimanouchi import load_fundamentals
for m in load_fundamentals():
    g = parse_geometry_page(open(f'validation-cache/cccbdb/expgeom2x-{m.cccbdb_casno}.html', encoding='utf-8').read())
    d = parse_properties_page(open(f'validation-cache/cccbdb/exp2x-{m.cccbdb_casno}.html', encoding='utf-8').read())
    print(m.id, len(g.elements), len(g.internal_coordinates), d and d.total_debye)
"
```

Expected: 22 lines. On 2026-11-24 the pages gave `water 3 2 1.857`, `methylamine 0 6 1.31` and `acetaldehyde 0 7 2.75`; every other molecule has at least 3 atoms. Open the CCCBDB pages of water and formic acid in a browser and confirm that the numbers match the experimental-geometry and dipole tables.

- [ ] **Step 4: Check the transcription against the PDF's text layer**

Run: `python -m uv run --extra app --extra validation python -m qchem_workbench.validation check-shimanouchi`

Expected: `every transcribed value appears on its PDF page`, exit code 0.

- [ ] **Step 5: Check the transcription by eye against the page images**

Run:

```bash
python -m uv run --extra app --extra validation python -c "
from pathlib import Path
from pypdf import PdfReader
from qchem_workbench.validation.shimanouchi import load_fundamentals
reader = PdfReader('validation-cache/shimanouchi/nbsnsrds39.pdf')
out = Path('validation-cache/shimanouchi/pages'); out.mkdir(exist_ok=True)
for m in load_fundamentals():
    for i, image in enumerate(reader.pages[m.pdf_page - 1].images):
        (out / f'page-{m.pdf_page:03d}-{i}{Path(image.name).suffix}').write_bytes(image.data)
print(sorted(p.name for p in out.iterdir()))
"
```

Expected: at least one image file for each of the 22 pages. Open each image and compare every row of the molecule's table with `shimanouchi_fundamentals.toml`: the selected value, the grade, the degeneracy implied by the symmetry species (e and π are 2, f and t are 3), the comment codes and whether the selected value comes from a liquid, solid or solution spectrum. Correct any difference in the TOML file, run `python -m uv run --extra app --extra validation pytest tests/validation/test_shimanouchi.py` again (update the mode counts or the 158 included fundamentals only if the page shows a different count, and say why in the commit message), and record under "Validation reference data" in `docs/decisions.md`: "The Shimanouchi transcription was checked row by row against the page images on <date>", with the corrections made.

- [ ] **Step 6: Run the smoke profile**

Run: `python -m uv run --extra app --extra validation python -m qchem_workbench.validation run --profile smoke`

Expected: one `running ...` line per job (4 A0 device jobs, 2 Psi4 jobs, 2 GMTKN55 jobs and 1 tier C job), then `wrote validation-runs/results-smoke.json`, exit code 0. Running the command a second time prints only the last line, because every job is already done.

- [ ] **Step 7: Write the smoke report and read it**

Run: `python -m uv run --extra app --extra validation python -m qchem_workbench.validation report --results validation-runs/results-smoke.json`

Expected: `wrote docs/evidence/<run date>-validation-smoke/report.md and docs/evidence/<run date>-validation-smoke/results.json`. Read the report. Every A0 row and both Psi4 rows should read `pass`, and the ACONF row should show 1 of 1 reactions within tolerance and the result `incomplete`, because the smoke profile runs one reaction and so its MAD is not compared. If any row reads `FAIL`, stop: use superpowers:systematic-debugging to find the cause, and report the failing rows to the project lead before changing a tolerance or any code, since a tolerance changed to make a test pass would hide the problem it found.

- [ ] **Step 8: Record the per-job timings**

Run:

```bash
python -m uv run --extra app python -c "
from pathlib import Path
from qchem_workbench.core.result import read_result
for p in sorted(Path('validation-runs').glob('*/*/jobs/*/output/result.json')):
    r = read_result(p)
    s = r.provenance.settings
    print(p.parts[1], r.provenance.task, s['method'].value, s['basis'].value, r.provenance.device,
          len(r.final_molecule.elements), round((r.provenance.finished_at - r.provenance.started_at).total_seconds(), 1))
" > timings.txt
```

Move `timings.txt` into the smoke evidence folder, and add below its lines an estimate of the workstation profile's run time: the number of jobs of each kind in the `workstation` profile (A0: 10 molecules × 4 frequency methods × 2 devices plus 10 × 2 ωB97X-V single points and 11 Psi4 jobs; GMTKN55: 290 systems for each 3c method, 18 for PBE0-D3(BJ)/def2-QZVP and 190 for each of the four def2-TZVP methods; tier C: 22 molecules × 6 methods) times the measured time of the closest job, with the molecule sizes stated.

- [ ] **Step 9: Commit**

```bash
git add src/qchem_workbench/validation/data/cccbdb.lock.toml docs/decisions.md docs/evidence/
git commit -m "Record the CCCBDB checksums, check the Shimanouchi transcription by eye, and publish the smoke validation run"
```

### Task 16: Run the workstation profile, publish its report and the fitted scale factors

**Files:**
- Create: `docs/evidence/<run date>-validation-workstation/report.md` and `results.json` (written by the `report` command)
- Create: `src/qchem_workbench/core/data/frequency_scale_factors.json` (written by `report --scale-factors`)
- Modify: `docs/decisions.md`

**Interfaces:**
- Consumes: everything above.
- Produces: the published validation report, and the fitted factors that `core.scale_factors.load_scale_factors()` returns to the app.

- [ ] **Step 1: Run the workstation profile**

Run: `python -m uv run --extra app --extra validation python -m qchem_workbench.validation run --profile workstation`

The run takes as long as Task 15's estimate, likely several nights. Run it in a terminal that stays open, or in the background with its output sent to a log file. If it stops (a reboot, Ctrl-C, Docker restarting), run the same command again: finished jobs are read from `validation-runs/` and only the rest run. Expected at the end: `wrote validation-runs/results-workstation.json`, exit code 0. A job that fails (for example an SCF that does not converge) is recorded as failed and the run continues; the report lists it.

- [ ] **Step 2: Write the report and the fitted factors**

Run: `python -m uv run --extra app --extra validation python -m qchem_workbench.validation report --results validation-runs/results-workstation.json --scale-factors`

Expected: the report and results in `docs/evidence/<run date>-validation-workstation/`, and `wrote ...src/qchem_workbench/core/data/frequency_scale_factors.json`.

- [ ] **Step 3: Review the report**

Read the whole report and check:

- Tier A0: every CPU-against-GPU row and every Psi4 row reads `pass`. A `FAIL` stops the task, as in Task 15 step 7.
- Tier A1: for each subset, how many reactions are within 0.10 kcal/mol and whether the MAD is within 0.02 kcal/mol. A1 failures are findings, not code errors: r2SCAN-3c's published values come from other programs' implementations of the D4 and gCP corrections, grids and density fitting. Report them to the project lead with the size of the largest difference, and do not adjust anything to make them pass.
- Tier B: one MD, MAD and RMSD row per subset and method, and no unexpected failed systems.
- Tier C: a fitted factor for each of the six methods, beside the published ones where they exist; the per-mode tables, where any pair whose scaled harmonic frequency differs from its fundamental by more than 100 cm⁻¹ may be a wrongly ordered pair and goes on the list for the chemist collaborator; and the list of results that are not minima.

- [ ] **Step 4: Run the full test suites**

Run: `python -m uv run --extra app --extra validation pytest tests/unit tests/invariants tests/validation -q`, then `bash scripts/engine-tests.sh -v`, then `python -m uv run ruff check .`

Expected: every host test passes; every engine test passes with the GPU visible; ruff prints "All checks passed!".

- [ ] **Step 5: Record the outcome in the docs**

Add to `docs/decisions.md`, under "Validation reference data", a paragraph that names the workstation report, the engine image digest it ran on, and the fitted factor for each method, each marked provisional. In the summary for the project lead (step 7), propose for the open question "Where do validation runs too large for the RTX 3070 run" that the `full` profile runs on the development machine over several nights until Plan 3's Slurm executor can run it on a cluster.

- [ ] **Step 6: Commit**

```bash
git add docs/evidence/ src/qchem_workbench/core/data/frequency_scale_factors.json docs/decisions.md
git commit -m "Publish the workstation validation report and the workbench's fitted frequency scale factors"
```

- [ ] **Step 7: Report to the project lead**

Send the project lead a short summary: the pass counts for tiers A0 and A1, the tier B MAD of each method over the 225 reactions (in kcal/mol and kJ/mol), the fitted factors beside the published ones, every `FAIL` and every pair flagged for the chemist, and the link to the report. Ask before pushing.

## Self-review

**Spec coverage.**

| Spec requirement (section 6 unless stated) | Task |
|---|---|
| Tier A0: CPU against GPU on about ten small organic molecules, 1e-6 hartree, 1e-5 hartree/bohr, 0.5 cm⁻¹ | 10 (code), 15 and 16 (runs) |
| Tier A0: Hartree-Fock against Psi4 after the nuclear repulsion matches; DFT against Psi4 | 2 (energy terms), 5, 10 |
| Tier A1: GMTKN55 per-reaction results to 0.10 kcal/mol and subset MAD to 0.02 kcal/mol | 4, 11 |
| Tier B: MD, MAD and RMSD on ISO34, TAUT15, ACONF, SCONF, BUT14DIOL and Amino20x4 | 4, 11 (Amino20x4 for the def2-TZVP methods in the `full` profile) |
| Tier C: Shimanouchi fundamentals for 20 to 30 molecules; fitted factor beside published factors | 7, 8, 12, 14 |
| Tier C: CCCBDB geometries and dipoles, equilibrium or vibrationally averaged | 6, 12 |
| Downloads from original sources with a checksum and a citation; no copies committed | 1 (spec wording), 3, 7 (the committed, cited transcription) |
| Runs through the normal executors, so results carry provenance | 9 |
| Large sets through a cluster | the runner interface of Task 9; the `full` profile waits for Plan 3 |
| Published report | 14, 15, 16 |
| Chemistry defaults table: "the workbench's own fitted factor for each method" | 14 (`core/scale_factors.py`), 16 |
| Licences of new dependencies recorded | 1 (pypdf) |
| Tests of the suite's own code with literal values, and invariants in plain English (section 7) | 3 to 14 |

PCONF21 and MCONF, which the spec defers "once runs of 30 to 45 atoms are routine", are not in any profile.

**Placeholder scan.** The only angle-bracket names in commands are `<run date>` and `<date>`: the `report` command derives the folder name from the run's start date, and the date of the check by eye is the day it happens.

**Type consistency.** `JobSpec.make(tier, label, molecule, **calculation)` is used with the same keyword names (`task`, `method`, `basis`, `device`) in Tasks 9 to 12; `run(spec) -> JobOutcome` is the only runner interface the tiers use; the results document keys that `report.py` reads (`tiers.a0.devices`, `tiers.a0.psi4`, `tiers.gmtkn.plans[].subsets[].a1`, `tiers.c.methods[].fit`) are the keys that `suite.py`, `tier_a0.py`, `tier_gmtkn.py` and `tier_c.py` write, and Task 14's test builds its fixture from those keys.
