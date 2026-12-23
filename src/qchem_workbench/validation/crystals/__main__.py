"""Command line of the crystal tiers: python -m qchem_workbench.validation.crystals <command>.

Commands:
  list [PREFIX ...]             print the cases whose id starts with a prefix, one per line
  estimate PREFIX ...           print each case's size and a rough SCF time, without an SCF
  run CASE ... --results DIR    run the cases one after the other; each writes its own file
  report --results DIR          write report.md and results.json from the files in DIR

`run` needs the CPU engine (PySCF, pyscf-dispersion, ASE and spglib), and a case whose id ends in
/gpu needs GPU4PySCF. The other commands need no engine. No command needs Docker or the workbench
service: a checkout with PYTHONPATH=src and the engine's packages is enough. `run` skips a case
whose file already holds a completed result, and runs a failed one again.

Exit codes: 0 done, 2 an unknown case or an unreadable file, 3 a case failed.
"""

import argparse
import json
import sys
from pathlib import Path

from .cases import estimate, read_case_result
from .suite import all_cases, select


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m qchem_workbench.validation.crystals")
    sub = parser.add_subparsers(dest="command", required=True)
    listing = sub.add_parser("list", help="print the ids of the cases")
    listing.add_argument("prefix", nargs="*")
    sizes = sub.add_parser("estimate", help="print the size of each case and a rough SCF time")
    sizes.add_argument("prefix", nargs="+")
    run = sub.add_parser("run", help="run cases, each with its own result file")
    run.add_argument("case", nargs="+")
    run.add_argument("--results", type=Path, required=True)
    report = sub.add_parser("report", help="write the report of the finished cases")
    report.add_argument("--results", type=Path, required=True)
    report.add_argument("--out", type=Path, default=None,
                        help="folder of report.md and results.json (default: --results)")
    args = parser.parse_args(argv)

    if args.command == "list":
        for case in select(args.prefix):
            print(case.id)
        return 0
    if args.command == "estimate":
        for case in select(args.prefix):
            print(json.dumps(estimate(case)))
        return 0
    if args.command == "report":
        from .report import write_report

        print(f"wrote {write_report(args.results, args.out or args.results)}")
        return 0
    by_id = {case.id: case for case in all_cases()}
    unknown = [name for name in args.case if name not in by_id]
    if unknown:
        print(f"error: no such case: {', '.join(unknown)}; `list` prints them", file=sys.stderr)
        return 2
    from .compute import run_case

    failed = []
    for name in args.case:
        earlier = read_case_result(by_id[name], args.results)
        if earlier is not None and earlier["status"] == "completed":
            print(f"{name}: already completed")
            continue
        found = run_case(by_id[name], args.results)
        print(f"{name}: {found['status']} in {found['seconds']} s"
              + (f": {found['problem']}" if "problem" in found else ""), flush=True)
        if found["status"] != "completed":
            failed.append(name)
    return 3 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
