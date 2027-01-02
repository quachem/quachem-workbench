"""Command line of the crystal tiers: python -m qchem_workbench.validation.crystals <command>.

Commands:
  fetch --cache DIR             download the structures of the X23 crystals, checked by checksum
  list [NAME ...]               print the cases, one per line
  estimate [NAME ...]           print each case's size, memory and rough time, without an engine
  plan [NAME ...] --results DIR write DIR/todo-cpu.txt and DIR/todo-gpu.txt, the cases that have no
                                completed result, and print what they cost
  run NAME ... --results DIR    run cases one after the other; each writes its own file
  run --list FILE --results DIR run the cases of a list; --index N takes one line of it, for a
                                Slurm array task, and --per-task M takes M lines
  report --results DIR          write report.md and results.json from the files in DIR

A NAME is a case's id, or a group of cases with a trailing slash, such as a1/MgO/. The X23 cases
exist only with --cache, the folder that fetch filled. fetch needs the workbench's own packages;
copy its folder to the computer that runs the cases. --profile small on list, estimate, plan and
report takes a few light crystals and no case that needs a GPU; the default is every case.

`run` needs the CPU engine (PySCF, pyscf-dispersion, ASE and spglib), and with --device gpu, or for
a case whose id ends in /gpu, GPU4PySCF. The other commands need no engine. No command needs Docker
or the workbench service: a checkout with PYTHONPATH=src and the engine's packages is enough. `run`
skips a case whose file already holds a completed result, and runs a failed one again. A relaxation
that was stopped goes on from its last structure.

Exit codes: 0 done, 2 an unknown case or a failed download, 3 a case failed.
"""

import argparse
import json
import sys
from pathlib import Path

from ...core.periodic_cost import ESTIMATE_THREADS
from ..batch import TODO_FILES, todo_keys
from ..fetch import ChecksumMismatch, Fetcher, FetchError
from .cases import Case, estimate, read_case_result
from .suite import PROFILES, matches, select


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m qchem_workbench.validation.crystals")
    sub = parser.add_subparsers(dest="command", required=True)
    cache = argparse.ArgumentParser(add_help=False)
    cache.add_argument("--cache", type=Path, default=None,
                       help="folder of the downloaded X23 structures")
    results = argparse.ArgumentParser(add_help=False)
    results.add_argument("--results", type=Path, required=True)
    profile = argparse.ArgumentParser(add_help=False)
    profile.add_argument("--profile", choices=tuple(PROFILES), default="full")
    fetch = sub.add_parser("fetch", help="download the X23 structures")
    fetch.add_argument("--cache", type=Path, required=True)
    for name, text in (("list", "print the ids of the cases"),
                       ("estimate", "print the size, memory and rough time of each case")):
        sub.add_parser(name, help=text, parents=[cache, profile]).add_argument("name", nargs="*")
    sub.add_parser("plan", help="list the cases still to run and their cost",
                   parents=[cache, profile, results]).add_argument("name", nargs="*")
    run = sub.add_parser("run", help="run cases, each with its own result file",
                         parents=[cache, results])
    run.add_argument("name", nargs="*")
    run.add_argument("--list", type=Path, default=None, help="a list that plan wrote")
    run.add_argument("--index", type=int, default=None,
                     help="the part of the list to run, from 0, such as $SLURM_ARRAY_TASK_ID")
    run.add_argument("--per-task", type=int, default=1, help="the lines in each part (default: 1)")
    run.add_argument("--device", choices=("cpu", "gpu"), default="cpu")
    report = sub.add_parser("report", help="write the report of the finished cases",
                            parents=[cache, profile, results])
    report.add_argument("--out", type=Path, default=None,
                        help="folder of report.md and results.json (default: --results)")
    return parser


def needs_gpu(case: Case) -> bool:
    return case.device == "gpu"


def _plan(args) -> int:
    """Each tier's jobs and cost. The tier is the first part of a case's id."""
    args.results.mkdir(parents=True, exist_ok=True)
    todo: dict[str, list[Case]] = {"cpu": [], "gpu": []}
    done = 0
    for case in select(args.name, args.cache, args.profile):
        found = read_case_result(case, args.results)
        if found is not None and found["status"] == "completed":
            done += 1
        else:
            todo["gpu" if needs_gpu(case) else "cpu"].append(case)
    for device, cases in todo.items():
        path = args.results / TODO_FILES[device]
        path.write_text("".join(f"{case.id}\n" for case in cases), encoding="utf-8",
                        newline="\n")
        print(f"{path}: {len(cases)} cases")
    print(f"already completed: {done}")
    tiers: dict[str, list[dict]] = {}
    for case in todo["cpu"]:
        tiers.setdefault(case.tier, []).append(estimate(case))
    for tier, rows in tiers.items():
        timed = [r for r in rows if r["core_hours"] is not None]
        longest = max((r["hours_on_8_threads"] for r in timed), default=0)
        text = (f"{tier}: {len(rows)} CPU cases, {sum(r['core_hours'] for r in timed):.0f} "
                f"core-hours, the longest {longest} h on {ESTIMATE_THREADS} threads, up to "
                f"{max(r['memory_gb'] for r in rows)} GB")
        if len(timed) < len(rows):
            text += f"; {len(rows) - len(timed)} hybrid cases have no estimated time"
        print(text)
    return 0


def _run(args) -> int:
    if bool(args.name) == (args.list is not None):
        print("error: name cases or give --list, one of the two", file=sys.stderr)
        return 2
    if args.index is not None and (args.list is None or args.index < 0) or args.per_task < 1:
        print("error: --index needs --list and counts from 0, and --per-task from 1",
              file=sys.stderr)
        return 2
    if args.list is not None:
        args.name = todo_keys(args.results, args.list, args.index, args.per_task)
        if not args.name:
            print(f"error: {args.list} has no line for this task", file=sys.stderr)
            return 2
    cases = select(args.name, args.cache)
    unknown = [name for name in args.name if not any(matches(c, name) for c in cases)]
    if unknown:
        print(f"error: no such case: {', '.join(unknown)}; `list` prints them", file=sys.stderr)
        return 2
    from .compute import run_case

    failed = False
    for case in cases:
        earlier = read_case_result(case, args.results)
        if earlier is not None and earlier["status"] == "completed":
            print(f"{case.id}: already completed")
            continue
        found = run_case(case.on(args.device), args.results)
        print(f"{case.id}: {found['status']} in {found['seconds']} s"
              + (f": {found['problem']}" if "problem" in found else ""), flush=True)
        failed = failed or found["status"] != "completed"
    return 3 if failed else 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "fetch":
        from .tier_c import save_structures, structure_sources

        fetcher = Fetcher(args.cache)
        try:
            for source in structure_sources():
                fetcher.file(source)
        except (ChecksumMismatch, FetchError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        save_structures(args.cache)
        print(f"the X23 structures are in {args.cache}")
    elif args.command == "list":
        for case in select(args.name, args.cache, args.profile):
            print(case.id)
    elif args.command == "estimate":
        for case in select(args.name, args.cache, args.profile):
            print(json.dumps(estimate(case)))
    elif args.command == "plan":
        return _plan(args)
    elif args.command == "report":
        from .report import write_report

        path = write_report(args.results, args.out or args.results, args.cache, args.profile)
        print(f"wrote {path}")
    else:
        return _run(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
