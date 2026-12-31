"""Command line of the crystal tiers: python -m qchem_workbench.validation.crystals <command>.

Commands:
  fetch --cache DIR             download the structures of the X23 crystals, checked by checksum
  list [NAME ...]               print the cases, one per line
  estimate [NAME ...]           print each case's size and a rough SCF time, without an engine
  run NAME ... --results DIR    run cases one after the other; each writes its own file
  report --results DIR          write report.md and results.json from the files in DIR

A NAME is a case's id, or a group of cases with a trailing slash, such as a1/MgO/. The X23 cases
exist only with --cache, the folder that fetch filled.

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

from ..fetch import ChecksumMismatch, Fetcher, FetchError
from .cases import estimate, read_case_result
from .suite import matches, select


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m qchem_workbench.validation.crystals")
    sub = parser.add_subparsers(dest="command", required=True)
    cache = argparse.ArgumentParser(add_help=False)
    cache.add_argument("--cache", type=Path, default=None,
                       help="folder of the downloaded X23 structures")
    results = argparse.ArgumentParser(add_help=False)
    results.add_argument("--results", type=Path, required=True)
    fetch = sub.add_parser("fetch", help="download the X23 structures")
    fetch.add_argument("--cache", type=Path, required=True)
    for name, text in (("list", "print the ids of the cases"),
                       ("estimate", "print the size of each case and a rough SCF time")):
        sub.add_parser(name, help=text, parents=[cache]).add_argument("name", nargs="*")
    run = sub.add_parser("run", help="run cases, each with its own result file",
                         parents=[cache, results])
    run.add_argument("name", nargs="+")
    run.add_argument("--device", choices=("cpu", "gpu"), default="cpu")
    report = sub.add_parser("report", help="write the report of the finished cases",
                            parents=[cache, results])
    report.add_argument("--out", type=Path, default=None,
                        help="folder of report.md and results.json (default: --results)")
    return parser


def _run(args) -> int:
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
        from .tier_c import structure_sources

        fetcher = Fetcher(args.cache)
        try:
            for source in structure_sources():
                fetcher.file(source)
        except (ChecksumMismatch, FetchError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(f"the X23 structures are in {args.cache}")
    elif args.command == "list":
        for case in select(args.name, args.cache):
            print(case.id)
    elif args.command == "estimate":
        for case in select(args.name, args.cache):
            print(json.dumps(estimate(case)))
    elif args.command == "report":
        from .report import write_report

        print(f"wrote {write_report(args.results, args.out or args.results, args.cache)}")
    else:
        return _run(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
