"""Runs inside the engine container and prints one line per isolation check (plan Task 1)."""
import os, socket, subprocess, sys
from pathlib import Path

def check(name, fn):
    try:
        print(f"{name}: {fn()}")
    except Exception as exc:
        print(f"{name}: {type(exc).__name__}: {exc}")

check("bundle.json writable", lambda: Path("/bundle/bundle.json").open("a").close() or "yes")
check("output writable", lambda: Path("/bundle/output/x").write_text("x") and "yes")
check("network", lambda: socket.create_connection(("1.1.1.1", 53), timeout=3) and "open")
check("/tmp writable", lambda: Path("/tmp/x").write_text("x") and "yes")
check("image writable", lambda: Path("/opt/venv/x").write_text("x") and "yes")
from pyscf import lib
check("PYSCF_MAX_MEMORY", lambda: lib.param.MAX_MEMORY)
check("child sees env", lambda: subprocess.run([sys.executable, "-c",
      "import os;print(os.environ['PYSCF_MAX_MEMORY'])"], capture_output=True, text=True).stdout.strip())
check("HOME", lambda: os.environ.get("HOME"))
check("CUPY_CACHE_DIR", lambda: os.environ.get("CUPY_CACHE_DIR"))
check("/cache exists", lambda: Path("/cache").exists())
