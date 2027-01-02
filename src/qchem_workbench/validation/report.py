"""The published validation report, generated from a results document.

The report states each measured value beside its reference and the reference's source, and it
labels every tolerance and chemistry choice as provisional where the spec does.
"""

import json
import tomllib
from pathlib import Path

from .gmtkn55 import ERRATA_FILE, KCAL_TO_KJ, REFERENCE_COLUMN_METHOD_RESULTS
from .tier_c import BAND_GROUP_GAP_CM1, CHEMIST_FLAGS, INTERNAL_ROTORS
from .tier_gmtkn import A1_SCORING
from .uvvis import B_TDA_NOTE

SCALE_FACTORS_SCHEMA = "qcw.frequency-scale-factors.v1"
SUBSET_REFERENCES_FILE = Path(__file__).parent / "data" / "gmtkn55_subsets.toml"
RESULTS_SCHEMA = "qcw.validation.v1"
# Only a run of the full reference sets fits factors the app may use.
SCALE_FACTOR_PROFILES = ("workstation", "full")


class ResultsError(Exception):
    """The results file is missing, unreadable or not a validation results document."""


def read_results(path: Path) -> dict:
    try:
        results = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ResultsError(f"{path}: cannot read the results ({exc})") from exc
    if not isinstance(results, dict) or results.get("schema") != RESULTS_SCHEMA:
        raise ResultsError(f"{path}: expected schema {RESULTS_SCHEMA}")
    return results

PROVISIONAL_CHOICES = (
    "Tier A0, A1 and C tolerances are those of spec section 6, provisional until "
    "a chemist's review.",
    "Tier C uses fundamentals of grades A to C, observed in the gas phase, and not marked as "
    "estimated or calculated (OC, CF, SF).",
    "Tier C pairs computed harmonic frequencies with fundamentals by frequency order, counting "
    "degeneracy; the per-mode tables below let a reader check each pair.",
    "Tier C counts each distinct fundamental once in the scale-factor fit.",
    "Each fitted scale factor, relative factor and tolerance is provisional until the chemist "
    "collaborator reviews it.",
    "CCCBDB geometry comments are classified as equilibrium, vibrationally averaged, "
    "substitution, mass-dependent or not stated; only comments that say re or equilibrium "
    "count as equilibrium structures.",
    "UV-Vis tier A0 and A1 tolerances are those of design 2026-11-28 section 2.8, provisional "
    "until a pilot run and a chemist's review.",
    "UV-Vis tier B counts the triplet states of a molecule as not computed, and not as an "
    "error, when its triplet job stops because the restricted ground state (RHF or RKS) is "
    "unstable toward triplets, for any method; the report lists these molecules by method.",
    "UV-Vis tier B asks for one and a half times as many states of each spin as it pairs with "
    "QUESTDB, plus two, and for more when needed to reach 1.5 eV above the highest QUESTDB "
    "estimate, leaves genuine double excitations unpaired, counts PD states as a kind of their "
    "own, and takes the molecular plane of a nonplanar C2v or D2h molecule as the symmetry "
    "plane with the most non-hydrogen atoms, then the most bonds. Mulliken's report leaves "
    "such molecules to an explicit statement of the axes, so this rule is the workbench's; it "
    "was written after the label probe had shown diazirine and difluorodiazirine, so the probe's "
    "agreement for nonplanar molecules is consistency and not an independent check.",
)


def _f(value, spec: str) -> str:
    return "n/a" if value is None else format(value, spec)


def _verdict(passed) -> str:
    return "pass" if passed else "FAIL"


def _label(plan: dict) -> str:
    return f"{plan['method']}/{plan['basis'] or 'own basis'}"


def _failure_reason(failure) -> str:
    if not failure:
        return ""
    if isinstance(failure, dict):
        return str(failure.get("reason") or failure.get("message") or failure)
    return str(failure)


def _flag_status(record: dict, n: int) -> str:
    if "modes" in record:
        for mode in record["modes"]:
            if mode["n"] == n:
                if mode["included"]:
                    return "compared and in the fit"
                return f"compared and left out of the fit ({mode['exclusion_reason']})"
        return "not among the compared modes"
    if "problems" in record:
        return f"not compared because the job failed: {'; '.join(record['problems'])}"
    if record.get("is_minimum") is False:
        return "not compared because the structure is not a minimum"
    if "frequency_problem" in record:
        return ("not compared because the mode count differs from Shimanouchi's: "
                f"{record['frequency_problem']}")
    return f"not compared (job status {record['status']})"


def _flags(results: dict) -> list[str]:
    """Every chemist-flagged mode whose molecule is in the run, with what happened to it."""
    section = results["tiers"].get("c") or {}
    lines = []
    for m in section.get("methods", []):
        if m.get("run_failed"):
            continue
        for record in m["molecules"]:
            for (molecule, n), flag in sorted(CHEMIST_FLAGS.items()):
                if molecule == record["molecule"]:
                    lines.append(f"- {molecule} mode {n} ({m['method']}): "
                                 f"{_flag_status(record, n)}. {flag}")
    if not lines:
        return []
    return ["## Flags for the chemist", ""] + lines + [""]


def _provisional_settings(results: dict) -> list[str]:
    found = results.get("environment", {}).get("provisional_settings", [])
    if not found:
        return []
    lines = ["Provisional settings the jobs resolved, with their sources:", ""]
    lines += [f"- {p['setting']} = {p['value']} ({', '.join(p['methods'])}): {p['source']}"
              for p in found]
    return lines + [""]


def report_problems(results: dict) -> tuple[list[str], list[str]]:
    """Return (errors, findings) from a results document.

    An error is a tier, section, job or row that could not produce its result: a failed tier,
    ``devices_error``, ``psi4_error``, ``run_failed``, ``load_error``, a failed system, a
    molecule whose job failed, a row with a ``problem``, or tier A1 results scored by an
    earlier rule than tier_gmtkn.A1_SCORING. The validation command exits 3 when there is any.
    A finding is a result that exists and needs review: a structure that is not a minimum, a
    mode count that differs from Shimanouchi's, an incomplete subset, a reaction that a page
    erratum leaves out of tier A1, or a value outside its tolerance. Findings leave the exit
    code at 0.
    """
    errors: list[str] = []
    findings: list[str] = []
    names = {"a0": "Tier A0", "gmtkn": "Tier A1/B", "c": "Tier C", "nmr": "NMR tiers",
             "uv-vis": "UV-Vis", "ts-search": "Transition-state searches"}
    for key, section in results["tiers"].items():
        tier = names.get(key, f"Tier {key}")
        if section.get("failed"):
            errors.append(f"{tier}: {section.get('error')}")
            continue
        if key == "a0":
            if "devices_error" in section:
                errors.append(f"{tier} CPU against GPU: {section['devices_error']}")
            if "psi4_error" in section:
                errors.append(f"{tier} Psi4: {section['psi4_error']}")
            for r in section.get("devices", []):
                where = f"{tier} CPU against GPU {r['molecule']} {r['method']} {r['task']}"
                if "problem" in r:
                    errors.append(f"{where}: {r['problem']}")
                elif not r.get("passed"):
                    findings.append(f"{where}: outside the tolerance")
            for r in section.get("psi4", []):
                if "problem" in r:
                    errors.append(f"{tier} Psi4 {r['case']}: {r['problem']}")
                elif not r.get("passed"):
                    findings.append(f"{tier} Psi4 {r['case']}: outside the tolerance")
        elif key == "gmtkn":
            scored = section.get("a1_scoring", 1)
            if scored != A1_SCORING and any(p.get("published_page") and not p.get("run_failed")
                                            for p in section.get("plans", [])):
                errors.append(f"{tier}: tier A1 was scored by rule {scored}, and the current "
                              f"rule is {A1_SCORING}; write the report with --rescore-a1 to "
                              "score it again from the results' reaction energies")
            for plan in section.get("plans", []):
                where = f"{tier} {_label(plan)}"
                if plan.get("run_failed"):
                    errors.append(f"{where}: {plan.get('error')}")
                for s in plan.get("subsets", []):
                    if s.get("load_error"):
                        errors.append(f"{where}, {s['name']}: could not be loaded: "
                                      f"{s['load_error']}")
                    for f in s.get("failed_systems", []):
                        errors.append(f"{where}, {s['name']}/{f['system']}: {f['failure']}")
                    a1 = s.get("a1")
                    if s.get("incomplete_because"):
                        note = (a1 or {}).get("note") or s.get("note")
                        findings.append(f"{where}, {s['name']}: incomplete "
                                        f"({' and '.join(s['incomplete_because'])}): {note}")
                    if a1 and not a1.get("passed") and "note" not in a1:
                        findings.append(f"{where}, {s['name']}: outside the A1 tolerance")
                    for x in (a1 or {}).get("reactions_excluded", []):
                        findings.append(f"{where}, {s['name']}: reaction {x['index']} is left "
                                        f"out of the A1 comparison. {x['reason']}")
        elif key == "uv-vis":
            _uvvis_problems(tier, section, errors, findings)
        elif key == "c":
            for m in section.get("methods", []):
                where = f"{tier} {m['method']}"
                if m.get("run_failed"):
                    errors.append(f"{where}: {m.get('error')}")
                covered = set()
                for r in m.get("molecules", []):
                    if "problems" in r:
                        covered.add(r["molecule"])
                        detail = _failure_reason(r.get("failure"))
                        errors.append(f"{where}, {r['molecule']}: {'; '.join(r['problems'])}"
                                      + (f" ({detail})" if detail else ""))
                uncovered = [x for x in m.get("failed", []) if x not in covered]
                if uncovered:
                    errors.append(f"{where}, jobs that failed for: {', '.join(uncovered)}")
                if m.get("not_minimum"):
                    findings.append(f"{where}, not a minimum: {', '.join(m['not_minimum'])}")
                if m.get("count_mismatch"):
                    findings.append(f"{where}, mode count differs from Shimanouchi: "
                                    f"{', '.join(m['count_mismatch'])}")
        elif key == "ts-search":
            from .ts_search import problems

            found = problems(section)
            errors += found[0]
            findings += found[1]
        elif key == "nmr":
            for r in (section.get("a0") or {}).get("rows", []):
                where = f"{tier} A0 {r['molecule']} {r['method']}"
                if "problem" in r:
                    errors.append(f"{where}: {r['problem']}")
                elif not r.get("passed"):
                    findings.append(f"{where}: outside the tolerance")
            c = section.get("c")
            if c and c.get("failed"):
                errors.append(f"{tier} C: {c.get('error')}")
            elif c:
                errors += [f"{tier} C {r['level']} {r['nucleus']}: {r['problem']}"
                           for r in c["rows"] if "problem" in r]
                errors += [f"{tier} C {x['compound']} at {x['level']}: {x['reason']}"
                           for x in c["left_out"]]
    return errors, findings


def _uvvis_problems(tier: str, section: dict, errors: list[str], findings: list[str]) -> None:
    """Errors and findings of the UV-Vis tier. A tier A1 or C section without reference data is
    neither: it states that nothing was compared. Tiers B and C have no pass or fail, so only
    their failed jobs and their own failure are errors; a tier C phase with no bright state is a
    finding."""
    for part, name in (("a0", "tier A0"), ("a1", "tier A1")):
        sub = section.get(part) or {}
        if "error" in sub:
            errors.append(f"{tier} {name}: {sub['error']}")
        for r in sub.get("rows", []):
            where = f"{tier} {name} {r['molecule']} {r['method']}" + (
                f" in {r['solvent']}" if r.get("solvent") else "")
            if "problem" in r:
                errors.append(f"{where}: {r['problem']}")
            elif not r.get("passed"):
                findings.append(f"{where}: outside the tolerance")
    c = section.get("c") or {}
    if "error" in c:
        errors.append(f"{tier} tier C: {c['error']}")
    for r in c.get("rows", []):
        where = f"{tier} tier C {r['molecule']}"
        if "problem" in r:
            errors.append(f"{where}: {r['problem']}")
            continue
        for phase in ("gas", "pcm"):
            result = r.get(phase) or {}
            place = "the gas phase" if phase == "gas" else f"{r['solvent']} (IEF-PCM)"
            if "problem" in result:
                errors.append(f"{where} in {place}: {result['problem']}")
            elif "no_bright_state" in result:
                findings.append(f"{where} in {place}: {result['no_bright_state']}")
    b = section.get("b") or {}
    if "error" in b:
        errors.append(f"{tier} tier B: {b['error']}")
    for plan in b.get("plans", []):
        for r in plan["rows"]:
            for problem in r["problems"]:
                errors.append(f"{tier} tier B {r['molecule']} {_b_level(plan)}: {problem}")
    for x in b.get("tda_against_tddft", []):
        findings += [f"{tier} tier B {s['molecule']} {x['method']}/{x['basis']}: the "
                     f"{s['label']} state is at {s['tda_ev']:.3f} eV with TDA, below "
                     f"{s['tddft_ev']:.3f} eV with TDDFT" for s in x.get("below", [])]


def _b_approximation(plan: dict) -> str:
    """The approximation of a tier B plan. A results file from before tier B ran TDA names
    none, and its plans are full TDDFT."""
    hf = plan["method"] == "hf"
    if plan.get("approximation", "tddft") == "tda":
        return "CIS" if hf else "TDA"
    return "TDHF" if hf else "TDDFT"


def _b_level(plan: dict) -> str:
    """A tier B plan as the report names it; only TDA (CIS for Hartree-Fock) is added."""
    tda = plan.get("approximation", "tddft") == "tda"
    return f"{plan['method']}/{plan['basis']}" + (f" {_b_approximation(plan)}" if tda else "")


def _summary(results: dict) -> list[str]:
    errors, findings = report_problems(results)
    lines = ["## Failed sections and findings", ""]
    if errors:
        lines += [f"**{len(errors)} section(s) failed with an error.** The results for these "
                  "are missing or incomplete:", ""]
        lines += [f"- {e}" for e in errors] + [""]
    else:
        lines += ["No section failed with an error.", ""]
    if findings:
        lines += ["Findings for review; they leave the exit code at 0:", ""]
        lines += [f"- {f}" for f in findings] + [""]
    return lines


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
    lines.append(f"- Profile: {results['profile']}.")
    compute = results.get("compute")
    if compute:
        lines.append(f"- Compute window, from the jobs' own times: {compute['started_at']} to "
                     f"{compute['finished_at']}.")
        lines.append(f"- Total job time: {compute['job_seconds']:.0f} s across "
                     f"{compute['jobs']} jobs.")
        if "wall_seconds" in compute:
            lines.append(f"- Wall-clock time from the first job's start to the last job's end: "
                         f"{compute['wall_seconds']:.0f} s.")
    else:
        lines.append("- Compute window and job time: not recorded in these results.")
    sessions = results.get("sessions")
    if sessions:
        lines.append("- Sessions of the suite that wrote these results:")
        lines += [f"  - {s['started_at']} to {s['finished_at']}: {s['jobs_run']} jobs run, "
                  f"{s['jobs_reused']} reused"
                  + (f", {s['parallel']} at a time" if s.get("parallel", 1) > 1 else "") + "."
                  for s in sessions]
    else:
        lines.append(f"- Started {results['started_at']}, finished "
                     f"{results.get('finished_at', 'n/a')}.")
    lines.append(f"- Engine image digest: `{results['image_digest']}`.")
    # Jobs planned and run one by one (validation/batch.py) may run in several environments.
    lines += [f"- Engine `{e['key']}`: {e['where']}." for e in env.get("engines", [])]
    supplied = (results.get("batch") or {}).get("supplied_commit")
    if supplied:
        lines.append(f"- {supplied['jobs']} jobs ran before the runner recorded package "
                     f"commits; their {supplied['package']} commit {supplied['commit']} was "
                     f"supplied by hand from {supplied['source']}.")
    if env.get("workbench_version"):
        lines.append(f"- Workbench version: {env['workbench_version']}.")
    if env.get("engine_versions"):
        versions = ", ".join(f"{k} {v}" for k, v in sorted(env["engine_versions"].items()))
        lines.append(f"- Engine packages: {versions}.")
    lines.append(f"- Compute target: {env['target']}." if env.get("target")
                 else "- Compute target: not recorded in these results.")
    gpus = env.get("gpus") or ([{**env["gpu"], "mode": env.get("gpu_mode")}]
                               if env.get("gpu") else [])
    for gpu in gpus:
        lines.append(f"- GPU: {gpu['name']} (compute capability {gpu['compute_capability']}), "
                     f"launch mode {gpu.get('mode')}.")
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
        lines.append(f"{s['method']} is not compared. The workbench records that it does not "
                     f"run on the GPU in this engine version: {s['reason']}.")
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


_DEVICE_NAMES = {"cpu": "the CPU", "gpu": "the GPU"}


def _device_sentence(tier: str, section: dict) -> list[str]:
    """Which device a UV-Vis tier's jobs ran on, from their provenance (run --uv-vis-device
    moves tiers A1, B and C to the CPU)."""
    used = section.get("devices_used")
    if not used:  # no job ran, or results written before the tiers recorded it
        return []
    names = " and ".join(_DEVICE_NAMES.get(d, d) for d in used)
    return [f"{tier} ran on {names}, as each job's provenance records.", ""]


def _uvvis(section: dict, pilot: dict | None = None) -> list[str]:
    lines = []
    a0 = section.get("a0") or {}
    tol = a0.get("tolerances", {})
    lines += ["## UV-Vis, tier A0: CPU against GPU", "",
              "Tier A0 runs every job on the CPU and on the GPU and compares them. It is the "
              "evidence that a tier run on either device gives the same states.", ""]
    if "tolerance_source" in a0:
        lines += [f"Tolerances ({a0['tolerance_source']}): {tol['energy_ev']:g} eV per state "
                  f"energy and {tol['oscillator_strength']:g} per oscillator strength between "
                  "the CPU and the GPU.", ""]
    if a0.get("states"):
        lines += [f"Each job computes {a0['states']} singlet states by TDDFT in "
                  f"{a0['basis']} (a method that defines its own basis keeps it), in the gas "
                  f"phase and in {a0['solvent']} (IEF-PCM). Geometries are the QUESTDB "
                  "CC3(Full)/aug-cc-pVTZ structures. States are compared in energy order.", ""]
    if "error" in a0:
        lines += [f"The section failed: {a0['error']}", ""]
    elif not a0.get("rows"):
        lines += ["No molecule and method of this profile ran in tier A0.", ""]
    else:
        rows = []
        for r in a0["rows"]:
            phase = r["solvent"] or "gas"
            if "problem" in r:
                rows.append([r["molecule"], r["method"], phase, "n/a", "n/a",
                             f"FAIL ({r['problem']})"])
                continue
            rows.append([r["molecule"], r["method"], phase,
                         _f(r["max_energy_difference_ev"], ".1e"),
                         _f(r["max_oscillator_strength_difference"], ".1e"),
                         _verdict(r["passed"])])
        lines += _table(["Molecule", "Method", "Phase", "Largest energy difference (eV)",
                         "Largest oscillator strength difference", "Result"], rows)
    for s in a0.get("skipped", []):
        lines += [f"{s['method']} in {s['solvent'] or 'the gas phase'} is not compared. The "
                  f"workbench records that it does not run on the GPU in this engine "
                  f"version: {s['reason']}.", ""]
    a1 = section.get("a1") or {}
    lines += ["## UV-Vis, tier A1: published TDDFT excitations", ""]
    lines += _device_sentence("Tier A1", a1)
    if "tolerance_source" in a1:
        tol = a1["tolerances"]
        lines += ["The reference is Sarkar et al., J. Chem. Theory Comput. 2021, 17, 1117-1132: "
                  "TDDFT excitation energies and length-gauge oscillator strengths for "
                  f"B3LYP, PBE0 and CAM-B3LYP in {a1['basis']}, computed with Gaussian 16 at "
                  "the QUESTDB geometries (recorded as provenance only).", "",
                  f"Tolerances ({a1['tolerance_source']}): {tol['energy_ev']:g} eV per state "
                  f"energy and {tol['oscillator_strength']:g} per oscillator strength.", "",
                  a1["matching_note"], "", a1["frozen_core_note"], ""]
    if "error" in a1:
        lines += [f"The section failed: {a1['error']}", ""]
    if a1.get("no_reference_data"):
        lines += [f"Tier A1 ran no jobs because there is {a1['no_reference_data']}.", ""]
        if a1.get("skipped_cases"):
            lines += ["Cases the profile lists and the run skipped for that reason: "
                      f"{', '.join(a1['skipped_cases'])}.", ""]
    elif a1.get("rows"):
        rows = []
        for r in a1["rows"]:
            if "problem" in r:
                rows.append([r["molecule"], r["method"], "n/a", "n/a", f"FAIL ({r['problem']})"])
                continue
            rows.append([r["molecule"], r["method"], _f(r["max_energy_difference_ev"], ".3f"),
                         _f(r["max_oscillator_strength_difference"], ".4f"),
                         _verdict(r["passed"])])
        lines += _table(["Molecule", "Method", "Largest energy difference (eV)",
                         "Largest oscillator strength difference", "Result"], rows)
        for r in a1["rows"]:
            if "states" not in r:
                continue
            lines += [f"### {r['molecule']}, {r['method']}", ""]
            lines += _table(
                ["State", "Reference (eV)", "Workbench (eV)", "Reference f", "Workbench f",
                 "Result"],
                [[f"{x['index']} {x['label']}", f"{x['reference_ev']:.3f}",
                  f"{x['computed_ev']:.3f}", f"{x['reference_oscillator_strength']:.4f}",
                  f"{x['computed_oscillator_strength']:.4f}", _verdict(x["passed"])]
                 for x in r["states"]])
            for x in r["states"]:
                if "tddft_index" in x:
                    lines += [f"{x['label']} is matched to computed {x['irrep']} state "
                              f"{x['tddft_index']}: {x['tddft_index_note']}", ""]
    for s in a1.get("skipped", []):
        lines += [f"{s['method']} for {s['molecule']} is not compared. The workbench records "
                  f"that it does not run on the GPU in this engine version: {s['reason']}.", ""]
    lines += _uvvis_b(section.get("b"), pilot)
    if "c" in section:
        lines += _uvvis_c(section["c"])
    return lines


def _pilot(pilot: dict | None) -> list[str]:
    """The note that marks a pilot run (validation run --uv-vis-b-only), or nothing."""
    if not pilot:
        return []
    names = pilot.get("uv_vis_b", [])
    return [f"**This is a pilot run of tier B for {len(names)} molecules ({', '.join(names)}), "
            "made to time the full run. Its numbers are not the full tier B result and must not "
            "be quoted as the workbench's tier B deviations.**", ""]


def _uvvis_c(c: dict) -> list[str]:
    lines = ["## UV-Vis, tier C: measured band maxima in solution", ""]
    if "error" in c:
        return lines + [f"The section failed: {c['error']}", ""]
    lines += _device_sentence("Tier C", c)
    lines += ["The reference values are the measured band maxima of the experimental set of "
              "Jacquemin et al., J. Chem. Theory Comput. 2009, 5, 2420, each with its primary "
              "reference; the paper's TD-DFT values are not used. The tier reports deviations "
              "and has no pass or fail.", "", f"{c['bright_source']}.", "", c["note"], ""]
    if c.get("no_reference_data"):
        return lines + [f"Tier C ran no jobs because there is {c['no_reference_data']}.", ""]
    rows = []
    for r in c["rows"]:
        if "problem" in r:
            rows.append([r["molecule"], r["solvent"], f"{r['lambda_max_nm']:.1f}",
                         f"{r['measured_ev']:.3f}", "n/a", "n/a", "n/a", "n/a",
                         f"{r['source']}; FAIL ({r['problem']})"])
            continue
        cells, notes = [], []
        for phase in ("gas", "pcm"):
            x = r.get(phase) or {}
            if "deviation_ev" in x:
                cells += [f"{x['computed_ev']:.3f}", f"{x['deviation_ev']:+.3f}"]
            else:
                cells += ["n/a", "n/a"]
                notes.append(("gas phase: " if phase == "gas" else "solvent: ")
                             + (x.get("no_bright_state") or x.get("problem") or "not run"))
        rows.append([r["molecule"], r["solvent"], f"{r['lambda_max_nm']:.1f}",
                     f"{r['measured_ev']:.3f}", *cells, "; ".join([r["source"], *notes])])
    lines += _table(["Molecule", "Solvent", "Measured λmax (nm)", "Measured (eV)",
                     "Gas phase (eV)", "Gas-phase deviation (eV)", "IEF-PCM (eV)",
                     "IEF-PCM deviation (eV)", "Source"], rows)
    stats = []
    for phase, name in (("gas", "Gas phase"), ("pcm", "IEF-PCM, solvent of the measurement")):
        s = c.get(phase) or {}
        if s.get("n"):
            stats.append([name, str(s["n"]), f"{s['msd_ev']:+.3f}", f"{s['mad_ev']:.3f}",
                          f"{s['rmsd_ev']:.3f}", f"{s['max_abs_ev']:.3f}"])
        else:
            stats.append([name, "0", "n/a", "n/a", "n/a", "n/a"])
    return lines + _table(["Phase", "Molecules", "MSD (eV)", "MAD (eV)", "RMSD (eV)",
                           "Largest (eV)"], stats)


def _uvvis_b(b: dict | None, pilot: dict | None = None) -> list[str]:
    lines = ["## UV-Vis, tier B: QUESTDB theoretical best estimates", ""] + _pilot(pilot)
    if b is None:
        return lines + ["No tier B molecule ran in this profile.", ""]
    if "error" in b:
        return lines + [f"The section failed: {b['error']}", ""]
    used = sorted({d for plan in b["plans"] for d in plan.get("devices_used", [])})
    if "device" in b:
        lines += _device_sentence("Tier B", {"devices_used": used or b.get("devices_used", [])})
    lines += ["The reference is QUESTDB's theoretical best estimate in aug-cc-pVTZ (TBE/AVTZ) at "
              "QUESTDB's CC3/aug-cc-pVTZ structures. The tier reports deviations by kind of "
              "state and has no pass or fail.", "", b["matching_note"], "", b["category_note"],
              ""]
    rows = []
    for plan in b["plans"]:
        for category in b["categories"]:
            s = plan["stats"].get(category)
            if s:
                rows.append([plan["method"], plan["basis"], _b_approximation(plan), category,
                             str(s["n"]),
                             f"{s['msd']:+.3f}", f"{s['mad']:.3f}", f"{s['rmsd']:.3f}",
                             f"{s['max_abs']:.3f}"])
    if rows:
        lines += _table(["Method", "Basis", "Approximation", "Kind of state", "States",
                         "MSD (eV)", "MAD (eV)", "RMSD (eV)", "Largest (eV)"], rows)
    for plan in b["plans"]:
        lines += [f"{_b_level(plan)}: {plan['paired']} states paired, of which "
                  f"{plan['unsafe_left_out']} not safe and left out of the statistics; "
                  f"{plan['unmatched']} QUESTDB states unmatched; "
                  f"{plan.get('not_reached', 0)} not reached; {plan['not_paired']} not "
                  f"paired by rule; {plan['failed_molecules']} molecules with a failed job.", ""]
        if plan.get("not_computed_molecules"):
            names = sorted(r["molecule"] for r in plan["rows"] if r.get("not_computed"))
            why = ("the lowest triplet root of the Tamm-Dancoff calculation is below the "
                   "step's limit of 1e-3 hartree"
                   if plan.get("approximation") == "tda" else
                   "the restricted ground state is unstable for triplets with this method")
            lines += [f"{_b_level(plan)}: {plan['not_computed_states']} triplet "
                      f"states not computed, because {why}, which is a result of the method and "
                      f"not of the run: {', '.join(names)}. They are left out of the statistics "
                      "and are not errors.", ""]
    lines += _tda_against_tddft(b.get("tda_against_tddft", []))
    for s in b["skipped"]:
        lines += [f"{s['method']} is not compared. The workbench records that it does not run "
                  f"on the GPU in this engine version: {s['reason']}.", ""]
    reasons: dict[str, list[str]] = {}
    for m in b["left_out_molecules"]:
        reasons.setdefault(m["reason"], []).append(f"{m['molecule']} ({m['group']})")
    for reason, names in reasons.items():
        lines += [f"Left out: {', '.join(names)}. {reason[0].upper()}{reason[1:]}.", ""]
    if b["outside"]:
        names = ", ".join(f"{m['molecule']} ({m['group']})" for m in b["outside"])
        lines += [f"Outside the tier, because their point groups are not abelian and their "
                  f"labels would need correlation tables the tier does not have: {names}.", ""]
    return lines


def _tda_against_tddft(compared: list[dict]) -> list[str]:
    """Each TDA level of tier B beside full TDDFT at the same level (uvvis.compare_tda)."""
    if not compared:
        return []
    lines = ["### TDA against TDDFT at the same level", "", B_TDA_NOTE, "",
             "The table covers the states that both have and that QUESTDB marks as safe. The "
             "shift is TDA minus TDDFT.", ""]
    rows, notes = [], []
    for x in compared:
        level = f"{x['method']}/{x['basis']}"
        if x["tddft_source"] is None:
            notes += [f"{level}: not compared, because neither this run nor the published "
                      "table has TDDFT states at this level.", ""]
            continue
        rows += [[x["method"], x["basis"], kind, str(k["n"]), f"{k['mean_shift']:+.3f}",
                  f"{k['max_shift']:.3f}", f"{k['tda_mad']:.3f}", f"{k['tddft_mad']:.3f}"]
                 for kind, k in x["kinds"].items()]
        notes += [f"{level}: TDDFT states from {x['tddft_source']}. {x['only_tda']} states have "
                  f"a value only with TDA and {x['only_tddft']} only with TDDFT; "
                  f"{len(x['below'])} TDA states are below their TDDFT partner.", ""]
    if rows:
        lines += _table(["Method", "Basis", "Kind of state", "States", "Mean shift (eV)",
                         "Largest shift (eV)", "TDA MAD (eV)", "TDDFT MAD (eV)"], rows)
    return lines + notes


def _uvvis_b_appendix(b: dict) -> list[str]:
    lines = []
    for plan in b.get("plans", []):
        rows = []
        for r in plan["rows"]:
            for s in r["states"]:
                note = (s.get("unmatched") or (f"not reached: {s['not_reached']}"
                                               if "not_reached" in s else "")
                        or ("" if s["safe"] else "not safe"))
                rows.append([r["molecule"], s["label"], s["category"], f"{s['tbe_ev']:.3f}",
                             _f(s.get("computed_ev"), ".3f"), _f(s.get("deviation_ev"), "+.3f"),
                             note])
            for s in r["left_out"]:
                rows.append([r["molecule"], s["label"], "not paired", f"{s['tbe_ev']:.3f}",
                             "n/a", "n/a", s["reason"]])
            for n in r.get("not_computed", []):
                rows.append([r["molecule"], f"{n['states']} {n['spin']} states", "not computed",
                             "n/a", "n/a", "n/a", n["reason"]])
            for problem in r["problems"]:
                rows.append([r["molecule"], "n/a", "n/a", "n/a", "n/a", "n/a", problem])
        lines += [f"### UV-Vis tier B, {_b_level(plan)}", ""]
        lines += _table(["Molecule", "QUESTDB state", "Kind", "TBE/AVTZ (eV)", "Workbench (eV)",
                         "Deviation (eV)", "Note"], rows)
    return lines


def _gmtkn_subsets(section: dict) -> list[str]:
    """The subsets that have sources of their own, with what they hold and how many of their
    reactions the workbench computes."""
    cited = tomllib.loads(SUBSET_REFERENCES_FILE.read_text(encoding="utf-8"))
    found = {s["name"]: s for p in section["plans"] for s in p["subsets"]
             if s["name"] in cited and not s.get("load_error")}
    if not found:
        return []
    rows = []
    for name, s in found.items():
        left_out = s.get("reactions_open_shell", 0)
        rows.append([name, cited[name]["what"],
                     f"{s['reactions_total']} of {s['reactions_total'] + left_out}",
                     cited[name]["level"], cited[name]["reference"]])
    return (["## GMTKN55 subsets", "",
             "The workbench computes closed-shell molecules, so a reaction with an open-shell "
             "system is left out.", ""]
            + _table(["Subset", "What it holds", "Reactions computed", "Reference level",
                      "Source"], rows))


def _gmtkn(section: dict) -> list[str]:
    lines = _gmtkn_subsets(section) + ["## Tier A1: reproduction of published GMTKN55 results", "",
             f"Tolerances ({section['tolerance_source']}): "
             f"{section['a1_reaction_tolerance_kcal']:g} kcal/mol per reaction, and each "
             f"subset's MAD within {section['a1_mad_tolerance_kcal']:g} kcal/mol of the "
             "published MAD.", ""]
    rows, notes = [], []
    for plan in section["plans"]:
        for s in plan["subsets"]:
            a1 = s.get("a1")
            if a1 is None:
                continue
            compared = a1.get("reactions_compared")
            excluded = a1.get("reactions_excluded", [])
            within = ("n/a" if compared is None
                      else f"{a1['reactions_within_tolerance']} of {compared}"
                      + (f" ({len(excluded)} excluded)" if excluded else ""))
            where = f"{_label(plan)}, {s['name']}"
            if a1.get("page_reference_column") == REFERENCE_COLUMN_METHOD_RESULTS:
                notes.append(
                    f"- {where}: the results page's \"Ref.\" column differs from the .res "
                    f"reference values by up to {a1['largest_page_reference_difference']:.3f} "
                    "kcal/mol, and on every row the difference equals the page's deviation to "
                    "within 0.01 kcal/mol. The column therefore holds the "
                    f"{plan['published_column']} results rounded to 0.01 kcal/mol, and the "
                    "suite does not use it.")
            if "mad_note" in a1:
                notes.append(f"- {where}: {s['reactions_open_shell']} of the subset's "
                             f"{s['reactions_open_shell'] + s['reactions_total']} reactions "
                             f"have an open-shell system. {a1['mad_note']}")
            for x in excluded:
                if x["page_deviation"] is None:
                    notes.append(f"- {where}: reaction {x['index']} is left out of tier A1 and "
                                 f"stays in tier B. {x['reason']}")
                    continue
                notes.append(
                    f"- {where}: reaction {x['index']} (page deviation {x['page_deviation']:g} "
                    "kcal/mol) is left out of the per-reaction comparison and stays in tier B "
                    f"and in the MAD. {x['reason']} The erratum is recorded in "
                    f"validation/data/{ERRATA_FILE.name}.")
            rows.append([_label(plan), s["name"], within,
                         _f(a1.get("published_mad"), ".2f"), _f(a1.get("computed_mad"), ".2f"),
                         _f(a1.get("largest_page_reference_difference"), ".3f"),
                         "incomplete" if "note" in a1 else _verdict(a1["passed"])])
    lines += _table(["Method/basis", "Subset", "Reactions within tolerance",
                     "Published MAD (kcal/mol)", "Workbench MAD (kcal/mol)",
                     "Largest page-reference difference (kcal/mol)", "Result"], rows)
    lines += ["The published value of a reaction is the subset's .res reference value plus the "
              "results page's deviation, because the pages measure their deviations from the "
              ".res values, and the workbench MAD is taken against the .res values. The last "
              "numeric column shows how far the page's \"Ref.\" column is from the .res "
              "values.", ""]
    if section.get("a1_rescored"):
        lines += [f"The suite scored tier A1 (rule {section['a1_scoring']}) when it wrote this "
                  "report, from the reaction energies in the results file and the reference "
                  "files in its cache.", ""]
    if notes:
        lines += notes + [""]
    lines += ["## Tier B: method error against GMTKN55 reference values", "",
              "Deviations are the workbench's reaction energy minus the reference, in kcal/mol "
              f"(1 kcal/mol = {KCAL_TO_KJ} kJ/mol). Tier B has no pass or fail threshold.", ""]
    for plan in section["plans"]:
        if plan.get("run_failed"):
            continue
        rows = [_stats_row([s["name"]], s["b_stats"], ".2f") for s in plan["subsets"]]
        rows.append(_stats_row(["all"], plan["pooled_b_stats"], ".2f"))
        lines += [f"### {_label(plan)}", ""]
        lines += _table(["Subset", "n", "MD", "MAD", "RMSD", "Max"], rows)
        mad = plan["pooled_b_stats"]["mad"] if plan["pooled_b_stats"] else None
        lines += [f"Pooled MAD: {_f(mad and mad * KCAL_TO_KJ, '.2f')} kJ/mol.", ""]
        failed = [f"{s['name']}/{f['system']}" for s in plan["subsets"]
                  for f in s["failed_systems"]]
        unloaded = [s["name"] for s in plan["subsets"] if s.get("load_error")]
        if unloaded:
            lines += [f"Subsets that could not be loaded: {', '.join(unloaded)}.", ""]
        if failed:
            lines += [f"Systems without a result: {', '.join(failed)}.", ""]
    return lines


def _c(section: dict) -> list[str]:
    section = dict(section, methods=[m for m in section.get("methods", [])
                                     if not m.get("run_failed")])
    lines = ["## Tier C: comparison with experiment", "",
             "Harmonic frequencies are compared with Shimanouchi's gas-phase fundamentals "
             "(NSRDS-NBS 39); geometries, dipole moments, entropies and IR intensities with "
             "CCCBDB "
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
    lines += _entropies_and_intensities(section["methods"])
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


def _entropies_and_intensities(methods: list[dict]) -> list[str]:
    """Results written before these comparisons were added have neither."""
    lines = []
    if any("entropy_stats" in m for m in methods):
        rows = [_stats_row([m["method"], label], m["entropy_stats"][key], ".2f")
                for m in methods if "entropy_stats" in m
                for key, label in (("all", "all"), ("without_rotors", "no internal rotor"))]
        lines += ["### Entropies at 298.15 K and 1 bar (J/(mol K))", ""]
        lines += _table(["Method", "Molecules", "n", "MD", "MAD", "RMSD", "Max"], rows)
        lines += ["The workbench treats every vibration as a harmonic oscillator and the "
                  "molecule as a rigid rotor, with unscaled frequencies. "
                  f"{', '.join(sorted(INTERNAL_ROTORS))} have a methyl or hydroxyl rotor, which "
                  "that model describes poorly. The workbench's values are at 1 atm and are "
                  "converted to 1 bar here.", ""]
    if any("ir_stats_km_mol" in m for m in methods):
        rows = [_stats_row([m["method"]], m.get("ir_stats_km_mol"), ".1f") for m in methods]
        lines += ["### IR intensities (km/mol)", ""]
        lines += _table(["Method", "n", "MD", "MAD", "RMSD", "Max"], rows)
        lines += ["Each comparison is the summed intensity of a group of fundamentals that lie "
                  f"within {BAND_GROUP_GAP_CM1:g} cm-1 of their neighbour, because calculation "
                  "and experiment can order close bands differently. A group counts when every "
                  "band that symmetry allows has a measured intensity.", ""]
    return lines


def _c_references(method: dict) -> list[str]:
    """Each molecule's dipole moment and geometry values beside their CCCBDB references."""
    lines = []
    dipoles = [[r["molecule"], f"{r['dipole']['reference']:.3f}",
                f"{r['dipole']['computed']:.3f}", f"{r['dipole']['deviation']:.3f}",
                r["dipole"]["reference_source"]]
               for r in method["molecules"] if "dipole" in r]
    if dipoles:
        lines += [f"### Dipole moments by molecule, {method['method']} (debye)", ""]
        lines += _table(["Molecule", "Reference", "Workbench", "Deviation", "Source"], dipoles)
    entropies = [[r["molecule"], f"{r['entropy']['reference']:.2f}",
                  f"{r['entropy']['computed']:.2f}", f"{r['entropy']['deviation']:.2f}",
                  str(r["entropy"]["symmetry_number"]), r["entropy"]["reference_source"]]
                 for r in method["molecules"] if "entropy" in r]
    if entropies:
        lines += [f"### Entropies by molecule, {method['method']} (J/(mol K))", ""]
        lines += _table(["Molecule", "Reference", "Workbench", "Deviation", "Symmetry number",
                         "Source"], entropies)
    bands = [[r["molecule"], ", ".join(b["bands"]), f"{b['reference']:.1f}",
              f"{b['computed']:.1f}", f"{b['deviation']:.1f}", b["reference_source"]]
             for r in method["molecules"] for b in r.get("ir_intensities", [])]
    if bands:
        lines += [f"### IR intensities by band, {method['method']} (km/mol)", ""]
        lines += _table(["Molecule", "Bands (cm-1)", "Reference", "Workbench", "Deviation",
                         "Source"], bands)
    geometry = [[r["molecule"], f"{c['label']} ({c['kind']})", c["structure_type"],
                 f"{c['reference']:.4f}", f"{c['computed']:.4f}", f"{c['deviation']:.4f}",
                 c["reference_source"]]
                for r in method["molecules"] for c in r.get("geometry", [])]
    if geometry:
        lines += [f"### Geometry by molecule, {method['method']} (Å or degrees)", ""]
        lines += _table(["Molecule", "Coordinate", "Structure type", "Reference", "Workbench",
                         "Deviation", "Source"], geometry)
    return lines


def _appendix(tiers: dict) -> list[str]:
    lines = ["## Appendix: every compared value", ""]
    gmtkn = tiers.get("gmtkn")
    if gmtkn:
        for plan in gmtkn.get("plans", []):
            if plan.get("run_failed"):
                continue
            for s in plan["subsets"]:
                rows = [[str(r["index"]), " ".join(r["systems"]), f"{r['reference']:.3f}",
                         _f(r.get("computed"), ".3f"), _f(r.get("deviation"), ".3f"),
                         _f(r.get("published"), ".2f")
                         + (" (excluded from A1)" if "a1_excluded" in r else "")]
                        for r in s["reactions"]]
                lines += [f"### {s['name']}, {_label(plan)}", ""]
                lines += _table(["#", "Systems", "Reference", "Workbench", "Deviation",
                                 "Published"], rows)
    c = tiers.get("c")
    if c:
        for m in c.get("methods", []):
            if m.get("run_failed"):
                continue
            lines += _c_references(m)
            for r in m["molecules"]:
                if "modes" not in r:
                    reason = (r.get("frequency_problem") or r.get("not_minimum_reason")
                              or "; ".join(filter(None, ["; ".join(r.get("problems", [])),
                                                         _failure_reason(r.get("failure"))]))
                              or r["status"])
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
    b = (tiers.get("uv-vis") or {}).get("b")
    if b:
        lines += _uvvis_b_appendix(b)
    return lines


def _provenance_sentence(results: dict) -> str:
    """How the values were computed, from the compute target the jobs' provenance recorded."""
    target = results.get("environment", {}).get("target")
    if target == "local":
        return ("Every workbench value below was computed through the workbench service and "
                "its local executor in the pinned engine image, as each job's provenance "
                "records.")
    if target and set(target.split(", ")) <= {"local", "validation-batch"}:
        return ("Every workbench value below was computed by the workbench's runner, either "
                "through the workbench service and its local executor in the engine image or "
                "one job at a time in the Python environment the run section names, as each "
                "job's provenance records.")
    if target:
        # run --target: the suite refuses any job whose provenance names another image, so a
        # result from a cluster is computed in the same pinned image as a local one.
        targets = target.split(", ")
        named = (f"the compute target {targets[0]}" if len(targets) == 1
                 else "the compute targets " + ", ".join(targets))
        return ("Every workbench value below was computed through the workbench service on "
                f"{named} in the pinned engine image, as each job's provenance records.")
    return ("The results do not record the compute target of their jobs, so this report does "
            "not state how the values were computed.")


def render_report(results: dict) -> str:
    lines = [f"# Validation report ({results['profile']} profile)", ""]
    lines += _pilot(results.get("pilot"))
    lines += _summary(results) + _flags(results)
    lines += [_provenance_sentence(results) + " Reference values come from the sources cited "
              "under Reference data.", "",
              "Provisional choices, for the chemist collaborator's review:", ""]
    lines += [f"- {c}" for c in PROVISIONAL_CHOICES]
    lines += [""] + _provisional_settings(results)
    lines += _environment(results) + _sources(results)
    tiers = {k: v for k, v in results["tiers"].items() if not v.get("failed")}
    if "a0" in tiers:
        lines += _a0(tiers["a0"])
    if "gmtkn" in tiers:
        lines += _gmtkn(tiers["gmtkn"])
    if "c" in tiers:
        lines += _c(tiers["c"])
    if "uv-vis" in tiers:
        lines += _uvvis(tiers["uv-vis"], results.get("pilot"))
    if "nmr" in tiers:
        from .nmr import render_nmr

        lines += render_nmr(tiers["nmr"])
    if "ts-search" in tiers:
        from .ts_search import render

        lines += render(tiers["ts-search"])
    lines += _appendix(tiers)
    return "\n".join(lines).rstrip("\n") + "\n"


def scale_factor_blockers(results: dict) -> list[str]:
    """The reasons the results must not become the app's scale factors; empty when they may."""
    reasons = []
    if results["profile"] not in SCALE_FACTOR_PROFILES:
        reasons.append(f"the {results['profile']} profile is a check of the suite; scale "
                       "factors come only from a workstation or full run")
    errors, _ = report_problems(results)
    if errors:
        reasons.append(f"{len(errors)} section(s) failed with an error")
    tier_c = results["tiers"].get("c")
    if not tier_c or tier_c.get("failed"):
        reasons.append("the results have no tier C section")
    return reasons


def scale_factor_document(results: dict, report_path: str) -> dict:
    tier_c = results["tiers"].get("c")
    if not tier_c or tier_c.get("failed"):
        raise ValueError("the results have no tier C section to take scale factors from")
    factors = [{"method": m["method"], "basis": m["basis"], "factor": m["fit"]["factor"],
                "relative_factor": m["fit"]["relative_factor"],
                "n_fundamentals": m["fit"]["n"],
                "rms_residual_cm1": m["fit"]["rms_residual_cm1"]}
               for m in tier_c["methods"] if m.get("fit")]
    return {"schema": SCALE_FACTORS_SCHEMA, "report": report_path,
            "image_digest": results["image_digest"],
            "workbench_version": results.get("environment", {}).get("workbench_version"),
            "profile": results["profile"], "provisional": True, "factors": factors}


def write_report(results: dict, evidence_root: Path) -> Path:
    """Write report.md and results.json into docs/evidence/<date>-validation-<profile>/."""
    folder = Path(evidence_root) / f"{results['started_at'][:10]}-validation-{results['profile']}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "report.md").write_text(render_report(results), encoding="utf-8")
    (folder / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False),
                                         encoding="utf-8")
    return folder
