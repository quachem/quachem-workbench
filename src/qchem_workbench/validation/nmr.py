"""NMR validation tiers. Tier A0 compares GIAO shieldings on the GPU with the CPU for each
method enabled on the GPU. Tiers A1 and B (Teale et al. 2013) wait for the paper's full text
(docs/decisions.md, "NMR references and their programs"); tier C (DELTA50) is in delta50.py."""

import tomllib
from collections.abc import Callable
from dataclasses import dataclass

from ..core.methods import NMR_METHODS
from .jobs import JobOutcome, JobSpec, job_problems
from .sources import DATA_DIR

NMR_A0_FILE = DATA_DIR / "nmr_a0.toml"
NMR_A0_TOLERANCE_PPM = 1e-3
NMR_A0_BASIS = "pcsseg-1"
TOLERANCE_SOURCE = ("NMR plan, Global Constraints (provisional; the probe of 2026-11-27 found "
                    "2.2e-4 ppm or less)")


@dataclass(frozen=True)
class NmrA0Molecule:
    id: str
    smiles: str


def load_nmr_a0(path=NMR_A0_FILE) -> list[NmrA0Molecule]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return [NmrA0Molecule(m["id"], m["smiles"]) for m in data["molecule"]]


def shielding_difference(cpu, gpu) -> float:
    """The largest difference of any atom's isotropic shielding between two NMR blocks."""
    if len(cpu.atoms) != len(gpu.atoms):
        raise ValueError(f"{len(cpu.atoms)} atoms on the cpu, {len(gpu.atoms)} atoms on the gpu")
    return max(abs(a.isotropic_ppm - b.isotropic_ppm)
               for a, b in zip(cpu.atoms, gpu.atoms, strict=True))


def run_nmr_a0(run: Callable[[JobSpec], JobOutcome], molecules: list[NmrA0Molecule],
               methods: tuple[str, ...]) -> dict:
    """A single point with the NMR step in pcSseg-1 on the CPU and on the GPU for each method,
    and the largest isotropic difference, passing at NMR_A0_TOLERANCE_PPM. A method that does
    not run on the GPU is listed with the reason."""
    rows, skipped = [], []
    for method in methods:
        m = NMR_METHODS[method]
        if not (m.gpu_supported and m.gpu_enabled):
            skipped.append({"method": method, "reason": m.gpu_source})
            continue
        for molecule in molecules:
            outcomes = {device: run(JobSpec.make(
                "nmr", f"{molecule.id} {method} {device}", molecule.smiles,
                nmr={"method": method, "basis": NMR_A0_BASIS}, task="single-point",
                method="hf", basis=NMR_A0_BASIS, device=device))
                for device in ("cpu", "gpu")}
            row: dict = {"molecule": molecule.id, "method": method, "basis": NMR_A0_BASIS}
            problems = job_problems(outcomes)
            blocks = {d: o.result.nmr for d, o in outcomes.items() if o.result is not None}
            if not problems and any(b is None for b in blocks.values()):
                problems = ["a result has no NMR shieldings"]
            if not problems:
                device = blocks["gpu"].device
                if device != "gpu":
                    problems = [f"the NMR step of the gpu job ran on the {device}"]
            if not problems:
                try:
                    diff = shielding_difference(blocks["cpu"], blocks["gpu"])
                except ValueError as error:
                    problems = [str(error)]
                else:
                    row.update(max_difference_ppm=diff, passed=diff <= NMR_A0_TOLERANCE_PPM)
            if problems:
                row.update(passed=False, problem="; ".join(problems))
            rows.append(row)
    return {"tolerance_ppm": NMR_A0_TOLERANCE_PPM, "tolerance_source": TOLERANCE_SOURCE,
            "rows": rows, "skipped_methods": skipped}


def render_nmr(section: dict) -> list[str]:
    """The report section of the NMR tiers."""
    a0 = section.get("a0")
    lines = ["## NMR, tier A0: GPU against CPU", ""]
    if a0 is None:
        return lines + ["Tier A0 did not run.", ""]
    lines += [f"Tolerance ({a0['tolerance_source']}): {a0['tolerance_ppm']:g} ppm in the "
              "isotropic shielding of every atom.", "",
              "| Molecule | Method/basis | Largest difference (ppm) | Result |",
              "|---|---|---|---|"]
    for r in a0["rows"]:
        result = ("PASS" if r["passed"] else "FAIL") if "problem" not in r else (
            f"FAIL ({r['problem']})")
        diff = f"{r['max_difference_ppm']:.1e}" if "max_difference_ppm" in r else "n/a"
        lines.append(f"| {r['molecule']} | {r['method']}/{r['basis']} | {diff} | {result} |")
    lines.append("")
    for s in a0["skipped_methods"]:
        lines += [f"{s['method']} is not compared, because it runs on the CPU only: "
                  f"{s['reason']}.", ""]
    lines += ["Tiers A1 and B against Teale et al. 2013 are not run yet "
              "(docs/decisions.md, \"NMR references and their programs\").", ""]
    if "c" in section:
        from .delta50 import render_nmr_c

        lines += render_nmr_c(section["c"])
    return lines
