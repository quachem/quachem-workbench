"""The report of the crystal tiers, from the result files of the cases that have run."""

import json
from pathlib import Path

from .cases import read_case_result
from .suite import TIERS, select

RESULTS_SCHEMA = "qcw.validation-crystals.v1"


def collect(folder: Path, cache: Path | None = None, profile: str = "full") -> dict:
    """Score every tier from the files in `folder` that belong to the profile's cases."""
    cases = select((), cache, profile)
    values: dict[str, dict] = {}
    failed, waiting, runs = [], [], []
    for case in cases:
        found = read_case_result(case, folder)
        if found is None:
            waiting.append(case.id)
        elif found["status"] != "completed":
            failed.append({"case": case.id, "problem": found.get("problem", "no reason given")})
        else:
            values[case.id] = found["values"]
            runs.append({"case": case.id, "seconds": found["seconds"], **found["environment"]})
    return {"schema": RESULTS_SCHEMA, "profile": profile, "completed": len(values),
            "failed": failed, "not_run": waiting, "runs": runs,
            "x23_fetched": any(c.id.startswith("c-x23") for c in cases),
            "tiers": {name: tier.section(values) for name, tier in TIERS.items()}}


def _runs(results: dict) -> list[str]:
    kinds = sorted({(r["device"], r.get("gpu") or f"{r['threads']} threads",
                     r["workbench_version"],
                     ", ".join(f"{k} {v}" for k, v in sorted(r["engine_versions"].items())))
                    for r in results["runs"]})
    lines = [f"- {device.upper()} ({where}), workbench {workbench}: {engine}."
             for device, where, workbench, engine in kinds]
    hours = sum(r["seconds"] for r in results["runs"]) / 3600
    return lines + ([f"- Total time of the completed cases: {hours:.1f} h."] if lines else [])


def render(results: dict) -> str:
    total = results["completed"] + len(results["failed"]) + len(results["not_run"])
    lines = ["# Validation of periodic DFT", "",
             "Every tolerance and default setting is provisional until a chemist's review.", "",
             f"{results['completed']} of {total} cases of the {results['profile']} profile have "
             "completed, "
             f"{len(results['failed'])} failed and {len(results['not_run'])} have not run."
             + ("" if results["x23_fetched"] else " The count leaves out the X23 crystals, whose "
                "structures have not been downloaded."), ""]
    lines += [*_runs(results), ""]
    if results["failed"]:
        lines += ["## Failed cases", ""]
        lines += [f"- {f['case']}: {f['problem']}" for f in results["failed"]] + [""]
    for name, tier in TIERS.items():
        lines += tier.render(results["tiers"][name])
    return "\n".join(lines).rstrip() + "\n"


def write_report(folder: Path, out: Path, cache: Path | None = None,
                 profile: str = "full") -> Path:
    results = collect(folder, cache, profile)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False) + "\n",
                                      encoding="utf-8", newline="\n")
    path = out / "report.md"
    path.write_text(render(results), encoding="utf-8", newline="\n")
    return path
