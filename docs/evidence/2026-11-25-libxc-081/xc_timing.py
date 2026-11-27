"""Time GPU functional evaluation alone: XCfun.compute on 2,000,000 points, 50 calls per
functional after 5 warm-up calls, with a device synchronisation around the timed loop.

Run in an engine-test image: python xc_timing.py <out.json> <label>
LDA_X and LDA_C_VWN are the path that worked before under CUDA_LAUNCH_BLOCKING=1; GGA_X_B88 and
MGGA_X_R2SCAN are included for comparison. The density is synthetic and smooth, the same for
every run (seeded).
"""
import json
import os
import sys
import time

import cupy
import numpy as np

from gpu4pyscf.dft import libxc

N = 2_000_000
CALLS = 50
rng = np.random.default_rng(7)
rho = cupy.asarray(rng.uniform(1e-3, 2.0, N))
sigma = cupy.asarray(rng.uniform(1e-4, 1.0, N))
tau = cupy.asarray(rng.uniform(1e-3, 2.0, N))

rows = []
for name, inp in (("LDA_X", {"rho": rho}), ("LDA_C_VWN", {"rho": rho}),
                  ("GGA_X_B88", {"rho": rho, "sigma": sigma}),
                  ("MGGA_X_R2SCAN", {"rho": rho, "sigma": sigma, "tau": tau})):
    fun = libxc.XCfun(name, "unpolarized")
    for _ in range(5):
        fun.compute(inp, do_exc=True, do_vxc=True)
    cupy.cuda.Device().synchronize()
    start = time.perf_counter()
    for _ in range(CALLS):
        fun.compute(inp, do_exc=True, do_vxc=True)
    cupy.cuda.Device().synchronize()
    ms = (time.perf_counter() - start) / CALLS * 1000
    zk = float(fun.compute(inp, do_exc=True, do_vxc=True)["zk"].sum())
    row = {"xc": name, "ms_per_call": round(ms, 3), "sum_zk": zk}
    rows.append(row)
    print(json.dumps(row), flush=True)

json.dump({"label": sys.argv[2], "points": N, "calls": CALLS,
           "cuda_launch_blocking": os.environ.get("CUDA_LAUNCH_BLOCKING"),
           "libxc_version": libxc.__version__, "rows": rows}, open(sys.argv[1], "w"), indent=1)
