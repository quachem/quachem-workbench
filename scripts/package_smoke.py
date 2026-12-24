"""Check an installed copy of the package: its version, the bundled interface and one job.

    python scripts/package_smoke.py QCW VERSION

QCW is the path of the installed qcw command and VERSION the version it must report. The check
starts the service with the stub demonstration target in a temporary data folder, so it needs
neither Docker nor a source checkout, and stops the service at the end. The PyPI workflow
(.github/workflows/pypi.yml) runs it on each package before publishing. It uses only the standard
library, so any Python can run it.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "water-opt-freq.toml"


def main(qcw: str, version: str) -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        env = {k: v for k, v in os.environ.items() if k != "QCW_WEB_DIR"}
        env |= {"QCW_HOME": str(Path(folder) / "home"), "QCW_NO_INPUT": "1",
                "HOME": folder, "USERPROFILE": folder}

        def run(*args: str) -> str:
            done = subprocess.run([qcw, *args], env=env, cwd=folder, capture_output=True,
                                  text=True, encoding="utf-8", timeout=180)
            if done.returncode != 0:
                sys.exit(f"qcw {' '.join(args)} exited {done.returncode}\n"
                         f"{done.stdout}\n{done.stderr}")
            return done.stdout

        found = run("--version").strip()
        if found != version:
            sys.exit(f"qcw --version printed {found}, not {version}")
        run("service", "start", "--demo")
        try:
            url = json.loads(run("service", "status", "--json"))["service"]["url"].rstrip("/")
            page = urllib.request.urlopen(f"{url}/", timeout=30).read().decode()
            script = re.search(r'src="\./(assets/main-[^"]+\.js)"', page)
            if script is None:
                sys.exit(f"the page at {url}/ is not the built interface:\n{page[:500]}")
            size = len(urllib.request.urlopen(f"{url}/{script[1]}", timeout=30).read())
            result = json.loads(run("run", str(EXAMPLE), "--target", "stub", "--json"))
        finally:
            run("service", "stop")
    print(f"quachem {found}: the interface loads ({size} bytes of {script[1]}) and a "
          f"demonstration job ran ({result['schema']})")


if __name__ == "__main__":
    main(*sys.argv[1:])
