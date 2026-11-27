"""Water RKS on the GPU in normal launch mode for several functionals, against the CPU.

Run in the engine-test image with CUDA_LAUNCH_BLOCKING unset. Each functional runs in its own
child process, so a segfault in one is recorded as its exit status and the others still run.
"""
import json
import os
import subprocess
import sys

WATER = "O 0 0 0.1173; H 0 0.7572 -0.4692; H 0 -0.7572 -0.4692"
FUNCTIONALS = ["lda,vwn", "pbe", "b3lyp", "pbe0", "r2scan", "wb97x-v"]

CHILD = r'''
import faulthandler, json, sys
faulthandler.enable()
from pyscf import gto, dft
import cupy
mol = gto.M(atom=sys.argv[1], basis="def2-svp", verbose=0)
xc = sys.argv[2]
cpu = dft.RKS(mol, xc=xc); cpu.conv_tol = 1e-10
e_cpu = cpu.kernel()
gpu = dft.RKS(mol, xc=xc); gpu.conv_tol = 1e-10
gpu = gpu.to_gpu()
e_gpu = float(gpu.kernel())
print(json.dumps({"xc": xc, "e_cpu": e_cpu, "e_gpu": e_gpu, "delta": abs(e_gpu - e_cpu)}))
'''

if __name__ == "__main__":
    assert "CUDA_LAUNCH_BLOCKING" not in os.environ, "run in normal launch mode"
    import importlib.metadata as md
    out = {"libxc_wheel": md.version("gpu4pyscf-libxc-cuda12x"), "runs": []}
    for xc in FUNCTIONALS:
        p = subprocess.run([sys.executable, "-c", CHILD, WATER, xc], capture_output=True,
                           text=True, timeout=900)
        row = {"xc": xc, "returncode": p.returncode}
        if p.returncode == 0:
            row.update(json.loads(p.stdout.strip().splitlines()[-1]))
        else:
            row["stderr_head"] = [l for l in p.stderr.strip().splitlines()
                                 if not l.startswith("Extension modules")][:12]
        out["runs"].append(row)
        print(json.dumps(row), flush=True)
    json.dump(out, open(sys.argv[1], "w"), indent=1)
