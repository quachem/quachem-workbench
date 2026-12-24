"""Settle the version that .github/workflows/pypi.yml builds, and print it as version=X.

For a release tag, the tag (GITHUB_REF_NAME) must be v followed by the package's version. For a
trial, TRIAL holds the run number N, and the version in this checkout becomes X.Y.Z.devN.
"""

import os
import re
import sys
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "src" / "qchem_workbench" / "__init__.py"
VERSION = re.compile(r'^__version__ = "([^"]+)"$', re.MULTILINE)


def package_version(source: str, trial: str, ref_name: str) -> str:
    version = VERSION.search(source)[1]
    if trial:
        return f"{version}.dev{int(trial)}"
    if ref_name != f"v{version}":
        raise SystemExit(f"the tag {ref_name} does not name the package's version, {version}")
    return version


if __name__ == "__main__":
    text = MODULE.read_text(encoding="utf-8")
    found = package_version(text, os.environ.get("TRIAL", ""), os.environ["GITHUB_REF_NAME"])
    MODULE.write_text(VERSION.sub(f'__version__ = "{found}"', text), encoding="utf-8")
    sys.stdout.write(f"version={found}\n")
