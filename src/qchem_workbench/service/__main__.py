"""python -m qchem_workbench.service run [--home DIR] [--demo]: run the workbench service in the
foreground. Autostart and `qcw service start` run this command."""

import argparse
import sys
from pathlib import Path

from .home import resolve_home
from .host import EXIT_ALREADY_RUNNING, run_service


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m qchem_workbench.service")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="run the service in the foreground")
    run.add_argument("--home", type=Path, default=None,
                     help="the workbench's data folder (default: QCW_HOME or the system's)")
    run.add_argument("--if-not-running", action="store_true",
                     help="exit 0, not 3, when another service already holds the data folder "
                          "(autostart uses this)")
    run.add_argument("--demo", action="store_true",
                     help="also offer the stub demonstration target, which writes labelled "
                          "stand-in results without running a calculation, for this run only")
    args = parser.parse_args(argv)
    code = run_service(resolve_home(args.home), demo=args.demo)
    if code == EXIT_ALREADY_RUNNING and args.if_not_running:
        return 0
    return code


if __name__ == "__main__":
    sys.exit(main())
