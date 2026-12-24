"""Which GPU models in Slurm's GRES names GPU4PySCF can use.

Slurm names a GPU by a type that the site chose, such as "a100", "gtx1080" or
"nvidia_h100_80gb_hbm3_1g.10gb". The table gives each NVIDIA model's compute capability from
https://developer.nvidia.com/cuda-gpus and https://developer.nvidia.com/cuda-legacy-gpus (read
2026-12-24). GPU4PySCF's published wheels need 7.0 or later (core/gpu.py, which names the
source). A name the table does not hold is unknown, never supported.
"""

import re
from dataclasses import dataclass
from typing import Literal

from ..core.gpu import MIN_COMPUTE_CAPABILITY

# (pattern in the lower-case name without separators, model, compute capability). The first
# match wins, so a longer name comes before one it contains.
_MODELS: tuple[tuple[str, str, tuple[int, int]], ...] = (
    (r"gh200", "GH200", (9, 0)), (r"gb200", "GB200", (10, 0)), (r"b200", "B200", (10, 0)),
    (r"h100", "H100", (9, 0)), (r"h200", "H200", (9, 0)),
    (r"rtxa[456]000", "RTX A series", (8, 6)),
    (r"rtx6000ada", "RTX 6000 Ada", (8, 9)), (r"l40s?(?!\d)", "L40", (8, 9)),
    (r"(?<!\d)l4(?!\d)", "L4", (8, 9)), (r"rtx40\d0", "GeForce RTX 40 series", (8, 9)),
    (r"rtx50\d0", "GeForce RTX 50 series", (12, 0)),
    (r"rtx30\d0", "GeForce RTX 30 series", (8, 6)),
    (r"rtx20\d0", "GeForce RTX 20 series", (7, 5)),
    (r"rtx[68]000", "Quadro RTX", (7, 5)),
    (r"a100", "A100", (8, 0)), (r"(?<!\d)a30(?!\d)", "A30", (8, 0)),
    (r"a40(?!\d)", "A40", (8, 6)), (r"a10(?:g|(?!\d))", "A10", (8, 6)),
    (r"a16(?!\d)", "A16", (8, 6)),
    (r"titanv(?!\w)|gv100", "Volta", (7, 0)), (r"v100", "V100", (7, 0)),
    (r"(?<![a-z])t4(?!\d)|teslat4", "T4", (7, 5)),
    (r"gtx10\d0", "GeForce GTX 10 series", (6, 1)), (r"titanxp?(?!\w)", "TITAN X", (6, 1)),
    (r"p6000", "Quadro P6000", (6, 1)),
    (r"p100", "P100", (6, 0)), (r"p40(?!\d)", "P40", (6, 1)), (r"p4(?!\d)", "P4", (6, 1)),
    (r"m[46]0(?!\d)", "Maxwell", (5, 2)),
    (r"k80", "K80", (3, 7)), (r"k[24]0(?!\d)", "Kepler", (3, 5)),
)
_AMD = re.compile(r"(?<![a-z])mi\d{2,3}|radeon|instinct")


@dataclass(frozen=True)
class GpuSupport:
    state: Literal["supported", "too_old", "not_nvidia", "unknown"]
    model: str | None = None
    compute_capability: tuple[int, int] | None = None


def gpu_support(name: str | None) -> GpuSupport:
    """What the GRES type or nvidia-smi name says about the GPU."""
    if not name:
        return GpuSupport("unknown")
    lower = name.lower()
    # A MIG slice ends in "_1g.10gb"; its card decides, so the slice's part is removed.
    text = re.sub(r"[\s_.-]", "", re.sub(r"[_ -]?\d+g[._]\d+gb$", "", lower))
    if _AMD.search(lower):
        return GpuSupport("not_nvidia")
    for pattern, model, capability in _MODELS:
        if re.search(pattern, text):
            state = "supported" if capability >= MIN_COMPUTE_CAPABILITY else "too_old"
            return GpuSupport(state, model, capability)
    return GpuSupport("unknown")
