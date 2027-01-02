"""Command line of the validation suite: python -m qchem_workbench.validation <command>.

Commands:
  fetch              download and verify the reference files a profile needs
  check-shimanouchi  check the Shimanouchi transcription against the PDF's text layer
  check-delta50      check the DELTA50 transcription against the supporting information's
                     spreadsheet
  run                run a profile's jobs through the workbench service and write
                     results-<profile>.json; --parallel N runs N jobs at once
  (run --target NAME sends the jobs to a target configured in --service-home, such as a Slurm
   cluster, and --devices cpu runs only the CPU jobs, leaving the others for a later run)
  (fetch, run, plan and gather take --uv-vis-b-only IDS: only UV-Vis tier B, for those molecules,
   to time a pilot, and --uv-vis-a-only: only UV-Vis tiers A0 and A1, with the profile's molecules
   and methods)
  plan               write the jobs a profile still needs into a runs folder, with to-do lists
                     of CPU and GPU jobs (validation/batch.py)
  run-jobs           run planned jobs in this Python environment, or through a workbench
                     service with --engine service; one job or a Slurm array task's share
  gather             build results-<profile>.json from the planned jobs' outcomes
  report             write the report and results into docs/evidence/<date>-validation-<profile>/;
                     --rescore-a1 scores tier A1 again with the current rule from the results'
                     reaction energies and the reference files in --cache. Results with TDA
                     levels in UV-Vis tier B are compared with full TDDFT at the same level, from
                     the same results or from --tddft-states

Exit codes, following qcw's (0 done, 1 internal error, 2 input error, 3 a job failed, 4 engine
unavailable or the workbench service could not be used):
  0  the command finished and no section failed with an error. A result outside its tolerance,
     a structure that is not a minimum and a mode count that differs from Shimanouchi's are
     findings in the report and leave the code at 0.
  1  check-shimanouchi or check-delta50 found transcription problems, or the suite hit an
     unexpected internal error, which is printed with its traceback.
  2  a known input problem: a results file that cannot be read, a profile that names unknown
     molecules or cases, a checksum or download error, a job that could not run (including one
     that ran on another image than the pinned one), or
     --scale-factors or --nmr-regressions on results that may not become the app's factors or
     regressions (a profile other than workstation or full, or a tier C or NMR tier C section
     that is missing).
  3  run or report found a section that failed with an error: a tier that did not run, an error
     in the CPU against GPU or Psi4 comparison, a method or plan that did not run, a subset that
     could not be loaded, a system or molecule whose job failed, a row with a problem, or tier
     A1 results scored by an earlier rule (report them with --rescore-a1). The
     results and the report are still written, and the report lists each failure first.
     --scale-factors and --nmr-regressions write nothing in that case.
  4  the engine image is unavailable, or the workbench service could not be started or
     configured.
"""

import argparse
import json
import sys
import traceback
from dataclasses import replace
from pathlib import Path

from .. import DEFAULT_IMAGE
from ..executors.base import EngineUnavailable
from .fetch import ChecksumMismatch, Fetcher, FetchError
from .jobs import JobRunError, QcwRunner
from .profiles import PROFILES
from .report import (
    ResultsError,
    read_results,
    report_problems,
    scale_factor_blockers,
    scale_factor_document,
    write_report,
)
from .service import ServiceError, ServiceSession
from .shimanouchi import (
    FUNDAMENTALS_FILE,
    HEAVIER_FILE,
    check_transcription,
    load_fundamentals,
    pdf_page_text,
)
from .sources import load_sources, update_cccbdb_lock
from .suite import (
    TIERS,
    ProfileError,
    fetch_profile,
    rescore_results,
    run_profile,
    write_results,
)

DEFAULT_CACHE = Path("validation-cache")
DEFAULT_RUNS = Path("validation-runs")
# The full-TDDFT states of the published UV-Vis report, which a report on TDA compares with.
TDDFT_STATES = Path("docs/evidence/2026-12-31-uv-vis-validation/tier-b-states.csv")
REGRESSIONS_FILE = Path(__file__).parents[1] / "core" / "data" / "nmr_regressions.json"
SCALE_FACTORS_FILE = Path(__file__).parents[1] / "core" / "data" / "frequency_scale_factors.json"


def _tiers(text: str) -> tuple[str, ...]:
    tiers = tuple(t.strip() for t in text.split(",") if t.strip())
    unknown = [t for t in tiers if t not in TIERS]
    if unknown:
        raise argparse.ArgumentTypeError(f"unknown tiers {unknown}; choose from {TIERS}")
    return tiers


# The most jobs run --parallel runs at once on this computer, and the most it submits at once to
# a target named with --target, whose own limit on jobs at once decides how many of them run.
MAX_LOCAL_PARALLEL = 16
MAX_TARGET_PARALLEL = 64
DEVICES = ("cpu", "gpu")


def _positive(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        value = 0
    if not 1 <= value <= MAX_TARGET_PARALLEL:
        raise argparse.ArgumentTypeError(
            f"give a whole number from 1 to {MAX_TARGET_PARALLEL}, not {text!r}")
    return value


def _reasons(text: str) -> frozenset[str]:
    reasons = frozenset(r.strip() for r in text.split(",") if r.strip())
    if not reasons:
        raise argparse.ArgumentTypeError("name at least one failure reason")
    return reasons


def _devices(text: str) -> frozenset[str]:
    devices = frozenset(d.strip() for d in text.split(",") if d.strip())
    unknown = sorted(devices - set(DEVICES))
    if not devices or unknown:
        raise argparse.ArgumentTypeError(f"name devices from {DEVICES}, not {text!r}")
    return devices


def _molecule_ids(text: str) -> tuple[str, ...]:
    ids = tuple(i.strip() for i in text.split(",") if i.strip())
    if not ids:
        raise argparse.ArgumentTypeError("name at least one molecule id")
    return ids


UV_VIS_TIERS = ("a0", "a1", "b", "c")
# The profile fields that hold each UV-Vis tier's molecules or cases; () runs none.
_UV_VIS_FIELDS = {"a0": ("uv_vis_a0_molecules", "uv_vis_a0_methods"), "a1": ("uv_vis_a1_cases",),
                  "b": ("uv_vis_b",), "c": ("uv_vis_c",)}


def _uv_vis_tiers(text: str) -> tuple[str, ...]:
    tiers = tuple(t.strip() for t in text.split(",") if t.strip())
    unknown = [t for t in tiers if t not in UV_VIS_TIERS]
    if not tiers or unknown:
        raise argparse.ArgumentTypeError(f"name UV-Vis tiers from {UV_VIS_TIERS}, not {text!r}")
    return tiers


def _selected_profile(args: argparse.Namespace):
    """The named profile, or with --uv-vis-b-only the profile's UV-Vis tier B restricted to
    those molecules (its methods and bases unchanged) and its other UV-Vis tiers emptied, under
    the name ``<profile>-b-only`` and marked as a pilot, so a timing run never passes for a full
    profile. --uv-vis-tiers keeps only the named UV-Vis tiers (``<profile>-a1-b``), and
    --uv-vis-c-molecules restricts tier C to the named molecules (``<profile>-c-subset``)."""
    profile = PROFILES[args.profile]
    tiers = getattr(args, "uv_vis_tiers", None)
    c_molecules = getattr(args, "uv_vis_c_molecules", None)
    if tiers or c_molecules:
        kept = tiers or UV_VIS_TIERS
        emptied = {f: () for t in UV_VIS_TIERS if t not in kept for f in _UV_VIS_FIELDS[t]}
        name = (f"{profile.name}-c-subset" if c_molecules
                else f"{profile.name}-{'-'.join(kept)}")
        if c_molecules:
            emptied["uv_vis_c"] = c_molecules
        return replace(profile, name=name, **emptied)
    if getattr(args, "uv_vis_a_only", False):
        return replace(profile, name=f"{profile.name}-a-only", uv_vis_b=(), uv_vis_c=())
    if args.uv_vis_b_only is None:
        return profile
    return replace(profile, name=f"{profile.name}-b-only", uv_vis_b=args.uv_vis_b_only,
                   uv_vis_a0_molecules=(), uv_vis_a0_methods=(), uv_vis_a1_cases=(),
                   uv_vis_c=(), pilot=True)


def _add_b_only(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--uv-vis-b-only", type=_molecule_ids, default=None, metavar="IDS",
                        help="comma-separated tier B molecule ids (data/uvvis_quest.toml): run "
                             "only UV-Vis tier B for them, with the profile's methods and "
                             "bases, for example to time a pilot subset")
    parser.add_argument("--uv-vis-tiers", type=_uv_vis_tiers, default=None, metavar="LIST",
                        help="run only these UV-Vis tiers (a0, a1, b, c; with --tiers uv-vis), "
                             "with the profile's molecules and methods; the results are named "
                             "<profile>-<tiers>")
    parser.add_argument("--uv-vis-c-molecules", type=_molecule_ids, default=None, metavar="IDS",
                        help="comma-separated tier C molecule ids (data/uvvis_experiment.toml): "
                             "run tier C only for them, for example to check a sample on a new "
                             "engine image; the results are named <profile>-c-subset")
    parser.add_argument("--uv-vis-a-only", action="store_true",
                        help="run only UV-Vis tiers A0 and A1 (with --tiers uv-vis), leaving out "
                             "tiers B and C; the results are named <profile>-a-only")


def _add_uv_vis_device(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--uv-vis-device", choices=DEVICES, default=None,
                        help="run UV-Vis tiers A1, B and C on this device instead of their "
                        "default (the GPU for A1 and B, the target's default for C), for "
                        "example cpu on a cluster without a supported GPU. Tier A0 still "
                        "runs every job on both devices and is the evidence that they agree; "
                        "each section and the report record the device its jobs ran on")


def _exit_for(results: dict) -> int:
    """3 when any section failed with an error, after listing each on standard error."""
    errors, _ = report_problems(results)
    if not errors:
        return 0
    print(f"error: {len(errors)} section(s) failed with an error:", file=sys.stderr)
    for error in errors:
        print(f"  {error}", file=sys.stderr)
    return 3


def _compare_tda(results: dict, states: Path | None) -> None:
    """Add the comparison of TDA with full TDDFT to the results' UV-Vis tier B section, when it
    has TDA levels."""
    from .uvvis import compare_tda, read_tddft_states

    section = (results["tiers"].get("uv-vis") or {}).get("b") or {}
    if not any(p.get("approximation") == "tda" for p in section.get("plans", [])):
        return
    path = states or TDDFT_STATES
    try:
        published = read_tddft_states(path) if states or path.is_file() else {}
    except (OSError, KeyError, ValueError) as exc:
        raise ResultsError(f"cannot read the TDDFT states in {path}: {exc!r}") from exc
    section["tda_against_tddft"] = compare_tda(section, published, path.as_posix())


def _batch(args) -> int:
    """The plan, run-jobs and gather commands (validation/batch.py)."""
    from . import batch

    if args.command == "plan":
        document = batch.plan(_selected_profile(args), Fetcher(args.cache), args.tiers, args.runs,
                              uv_vis_device=args.uv_vis_device)
        devices = [j["device"] for j in document["to_do"]]
        print(f"{document['done']} jobs have outcomes; {devices.count('cpu')} CPU jobs are "
              f"listed in {args.runs / batch.TODO_FILES['cpu']} and {devices.count('gpu')} GPU "
              f"jobs in {args.runs / batch.TODO_FILES['gpu']}")
        return 0
    if args.command == "run-jobs":
        keys = list(args.keys)
        if args.list is not None:
            keys += batch.todo_keys(args.runs, args.list, args.index, args.per_task)
        if args.engine == "service":
            try:
                with batch.ServiceEngine(args.runs, args.image) as engine:
                    failed = batch.run_jobs(args.runs, keys, engine, args.retry_failed)
            except (EngineUnavailable, ServiceError) as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 4
        else:
            failed = batch.run_jobs(args.runs, keys, None, args.retry_failed)
        return 3 if failed else 0
    supplied = None
    given = (args.supplied_commit, args.supplied_environment, args.supplied_source)
    if any(given):
        if not all(given) or "=" not in args.supplied_commit:
            print("error: --supplied-commit PACKAGE=COMMIT, --supplied-environment and "
                  "--supplied-source go together", file=sys.stderr)
            return 2
        package, _, commit = args.supplied_commit.partition("=")
        try:
            supplied = batch.SuppliedCommit(package, commit, args.supplied_environment,
                                            args.supplied_source)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    results = batch.gather(_selected_profile(args), Fetcher(args.cache), args.tiers, args.runs,
                           supplied, uv_vis_device=args.uv_vis_device)
    print(f"wrote {write_results(results, args.runs)}; {results['batch']['jobs_not_run']} "
          "jobs have no outcome yet")
    if "rdkit_warning" in results["batch"]:
        print(f"warning: {results['batch']['rdkit_warning']}", file=sys.stderr)
    return _exit_for(results)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m qchem_workbench.validation")
    sub = parser.add_subparsers(dest="command", required=True)
    fetch = sub.add_parser("fetch", help="download and verify a profile's reference files")
    fetch.add_argument("--profile", choices=sorted(PROFILES), required=True)
    fetch.add_argument("--tiers", type=_tiers, default=TIERS)
    fetch.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    _add_b_only(fetch)
    fetch.add_argument("--update-cccbdb-lock", action="store_true",
                       help="record new checksums for the CCCBDB records instead of checking")
    check = sub.add_parser("check-shimanouchi", help="check the transcription against the PDF")
    check.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    check50 = sub.add_parser("check-delta50", help="check the DELTA50 transcription")
    check50.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    run = sub.add_parser("run", help="run a profile through a workbench service of its own")
    run.add_argument("--profile", choices=sorted(PROFILES), required=True)
    run.add_argument("--tiers", type=_tiers, default=TIERS)
    run.add_argument("--image", default=DEFAULT_IMAGE)
    run.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    run.add_argument("--runs", type=Path, default=DEFAULT_RUNS)
    _add_b_only(run)
    run.add_argument("--retry-failed", nargs="?", const=True, default=False,
                     type=_reasons, metavar="REASONS",
                     help="run again the jobs an earlier session saved as failed (by default "
                          "a saved failed job is reused, as a finished one is); with "
                          "comma-separated failure reasons, only the jobs that failed for "
                          "them, for example scheduler_time_limit")
    run.add_argument("--parallel", type=_positive, default=1, metavar="N",
                     help="run N jobs at once on this computer (default 1, one at a time, at "
                          f"most {MAX_LOCAL_PARALLEL}). The "
                          "service runs N jobs at once with N jobs per GPU and gives each job "
                          "the CPU threads divided by N; the results are the same as with 1. "
                          "With --target, submit N jobs at once to that target (at most "
                          f"{MAX_TARGET_PARALLEL}); the target's own limit on jobs at once "
                          "decides how many of them run, and the rest wait in its queue")
    _add_uv_vis_device(run)
    run.add_argument("--target", default="local", metavar="NAME",
                     help="send the jobs to this target, already configured in the service's "
                          "data folder (--service-home), for example a Slurm cluster. Its own "
                          "limits, polling and approval rules apply, and the session changes "
                          "nothing about it; a job that needs approval there is cancelled and "
                          "stops the run, so turn approval off for it first (default: local)")
    run.add_argument("--devices", type=_devices, default=None, metavar="LIST",
                     help="run only the jobs that ask for these devices (cpu, gpu, or both), "
                          "for example --devices cpu on a target without a GPU. The other jobs "
                          "are left for a later run in the same --runs folder, which reuses "
                          "these; until then they read as failed and the results list them "
                          "under not_run")
    run.add_argument("--service-home", type=Path, default=None,
                     help="data folder of the workbench service the jobs run through (default: "
                          "service-home inside --runs); a service already running there is used "
                          "and left running")
    plan = sub.add_parser("plan", help="write the jobs a profile still needs into --runs")
    plan.add_argument("--profile", choices=sorted(PROFILES), required=True)
    plan.add_argument("--tiers", type=_tiers, default=TIERS)
    plan.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    plan.add_argument("--runs", type=Path, required=True)
    _add_b_only(plan)
    _add_uv_vis_device(plan)
    run_jobs = sub.add_parser("run-jobs", help="run planned jobs from a to-do list or by key")
    run_jobs.add_argument("--runs", type=Path, required=True)
    run_jobs.add_argument("keys", nargs="*", help="job keys (default: every line of --list)")
    run_jobs.add_argument("--list", type=Path, default=None,
                          help="a to-do list written by plan, such as <runs>/todo-cpu.txt")
    run_jobs.add_argument("--index", type=int, default=None,
                          help="run only lines index*per-task to (index+1)*per-task-1 of "
                               "--list (for a Slurm array: $SLURM_ARRAY_TASK_ID)")
    run_jobs.add_argument("--per-task", type=int, default=1)
    run_jobs.add_argument("--engine", choices=("host", "service"), default="host",
                          help="host: this Python environment; service: a workbench service "
                               "with the engine image (--image), for jobs on the local GPU")
    run_jobs.add_argument("--image", default=DEFAULT_IMAGE)
    run_jobs.add_argument("--retry-failed", action="store_true")
    gather = sub.add_parser("gather", help="build the results file from the planned jobs")
    gather.add_argument("--profile", choices=sorted(PROFILES), required=True)
    gather.add_argument("--tiers", type=_tiers, default=TIERS)
    gather.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    gather.add_argument("--runs", type=Path, required=True)
    _add_b_only(gather)
    _add_uv_vis_device(gather)
    gather.add_argument("--supplied-commit", metavar="PACKAGE=COMMIT", default=None,
                        help="a package commit for results that record none, read by hand from "
                             "the environment that ran them (with --supplied-environment and "
                             "--supplied-source)")
    gather.add_argument("--supplied-environment", default=None,
                        help="the environment path the supplied commit applies to, as the "
                             "results' provenance records it")
    gather.add_argument("--supplied-source", default=None,
                        help="where the supplied commit was read, for example the environment's "
                             "direct_url.json and the date")
    report = sub.add_parser("report", help="write the report into docs/evidence")
    report.add_argument("--results", type=Path, required=True)
    report.add_argument("--evidence", type=Path, default=Path("docs/evidence"))
    report.add_argument("--tddft-states", type=Path, default=None, metavar="CSV",
                        help="the published full-TDDFT states to compare the TDA levels of "
                             "UV-Vis tier B with, where the results have none of their own "
                             f"(default: {TDDFT_STATES.as_posix()}, when it exists)")
    report.add_argument("--scale-factors", action="store_true",
                        help="also write the fitted factors to core/data for the app to use")
    report.add_argument("--nmr-regressions", action="store_true",
                        help="also write the NMR regressions fitted in tier C to core/data for "
                             "the app to use")
    report.add_argument("--rescore-a1", action="store_true",
                        help="score tier A1 again with the current rule, from the results' "
                             "reaction energies and the reference files in --cache")
    report.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    args = parser.parse_args(argv)

    try:
        if args.command == "fetch":
            fetcher = Fetcher(args.cache)
            checksums = fetch_profile(_selected_profile(args), fetcher, args.tiers,
                                      args.update_cccbdb_lock)
            if checksums is not None:
                update_cccbdb_lock(checksums)
                print(f"recorded {len(checksums)} CCCBDB checksums in data/cccbdb.lock.toml")
            print(f"all reference files for the {args.profile} profile are in {args.cache}")
        elif args.command == "check-shimanouchi":
            pdf = Fetcher(args.cache).file(load_sources()["shimanouchi/nbsnsrds39.pdf"])
            problems = check_transcription(
                [m for f in (FUNDAMENTALS_FILE, HEAVIER_FILE) for m in load_fundamentals(f)],
                pdf_page_text(pdf))
            for problem in problems:
                print(problem)
            if problems:
                return 1
            print("every transcribed value appears on its PDF page")
        elif args.command == "check-delta50":
            from .delta50 import SI_ZIP_KEY, check_delta50, load_delta50

            problems = check_delta50(load_delta50(),
                                     Fetcher(args.cache).file(load_sources()[SI_ZIP_KEY]))
            for problem in problems:
                print(problem)
            if problems:
                return 1
            print("every transcribed DELTA50 value and group size matches the spreadsheet")
        elif args.command == "run":
            from ..executors.local import LocalDockerExecutor

            if args.target == "local" and args.parallel > MAX_LOCAL_PARALLEL:
                print(f"error: --parallel above {MAX_LOCAL_PARALLEL} needs --target: this "
                      "computer runs at most that many jobs at once", file=sys.stderr)
                return 2

            try:
                digest = LocalDockerExecutor(args.image).image_reference().digest
            except EngineUnavailable as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 4
            home = args.service_home or args.runs / "service-home"
            try:
                with ServiceSession(home, args.image, parallel=args.parallel,
                                    target=args.target) as session:
                    runner = QcwRunner(args.runs, args.image, digest, env=session.env,
                                       retry_failed=args.retry_failed, target=args.target,
                                       devices=args.devices)
                    results = run_profile(_selected_profile(args), Fetcher(args.cache), runner,
                                          args.tiers, parallel=args.parallel,
                                          uv_vis_device=args.uv_vis_device)
            except ServiceError as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 4
            print(f"wrote {write_results(results, args.runs)}")
            if results.get("not_run"):
                print(f"{len(results['not_run'])} jobs for other devices than "
                      f"{', '.join(sorted(args.devices))} were left for another run in "
                      f"{args.runs}; until it runs them their sections read as failed",
                      file=sys.stderr)
            return _exit_for(results)
        elif args.command in ("plan", "run-jobs", "gather"):
            return _batch(args)
        elif args.command == "report":
            results = read_results(args.results)
            if args.rescore_a1:
                results = rescore_results(results, Fetcher(args.cache))
            _compare_tda(results, args.tddft_states)
            folder = write_report(results, args.evidence)
            print(f"wrote {folder / 'report.md'} and {folder / 'results.json'}")
            blockers = scale_factor_blockers(results) if args.scale_factors else []
            if args.scale_factors and not blockers:
                document = scale_factor_document(results, (folder / "report.md").as_posix())
                SCALE_FACTORS_FILE.parent.mkdir(parents=True, exist_ok=True)
                SCALE_FACTORS_FILE.write_text(json.dumps(document, indent=2) + "\n",
                                              encoding="utf-8")
                print(f"wrote {SCALE_FACTORS_FILE}")
            code = _exit_for(results)
            if args.nmr_regressions:
                from .delta50 import regression_blockers, regression_document

                nmr_blockers = regression_blockers(results)
                if nmr_blockers:
                    print("error: not writing the NMR regressions: " + "; ".join(nmr_blockers),
                          file=sys.stderr)
                    return code or 2
                REGRESSIONS_FILE.write_text(json.dumps(regression_document(
                    results, (folder / "report.md").as_posix()), indent=2) + "\n",
                    encoding="utf-8")
                print(f"wrote {REGRESSIONS_FILE}")
            if blockers:
                print("error: not writing the scale factors: " + "; ".join(blockers),
                      file=sys.stderr)
                return code or 2
            return code
    except (ChecksumMismatch, FetchError, JobRunError, ProfileError, ResultsError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception:
        print("error: internal error", file=sys.stderr)
        traceback.print_exc()
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
