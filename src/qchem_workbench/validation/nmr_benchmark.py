"""Time and memory of the NMR step for 10-, 20- and 31-atom molecules (NMR plan, Task 26).

The jobs run one by one like the validation suite's (validation/batch.py): ``plan`` writes them
into a runs folder, ``python -m qchem_workbench.validation run-jobs`` runs them (CPU jobs on a
cluster, GPU jobs through the engine image), and ``summarise`` writes results.json and a table.
Each molecule starts from its lowest force-field conformer and is optimised with r2SCAN-3c; the
NMR single points then run at that structure, at each level on each device.

    python -m qchem_workbench.validation.nmr_benchmark plan --runs RUNS
    (run the jobs of RUNS/todo-cpu.txt and RUNS/todo-gpu.txt; plan again after the
    optimisations to add the single points)
    python -m qchem_workbench.validation.nmr_benchmark summarise --runs RUNS --out FOLDER
"""

import argparse
import json
import sys
import time
from pathlib import Path

from .batch import JOBS_DIR, PLAN_FILE, TODO_FILES, BatchRunner, spec_device, write_job
from .jobs import JobSpec, _write_atomically

TIER = "nmr-benchmark"
GEOMETRY_METHOD = "r2scan-3c"
MOLECULES = {"acetone": "CC(C)=O", "2-methylcyclohexanone": "CC1CCCCC1=O",
             "menthol": "CC(C)[C@@H]1CC[C@@H](C)C[C@H]1O"}
# (NMR method, basis, device). B3LYP runs on both devices; CAM-B3LYP on the CPU only.
LEVELS = (("b3lyp", "pcsseg-2", "gpu"), ("b3lyp", "pcsseg-1", "gpu"),
          ("b3lyp", "pcsseg-2", "cpu"), ("b3lyp", "pcsseg-1", "cpu"),
          ("cam-b3lyp", "pcsseg-2", "cpu"))


def _opt(name: str) -> JobSpec:
    from .delta50 import starting_structure

    return JobSpec.make(TIER, f"{name} {GEOMETRY_METHOD} opt",
                        starting_structure(MOLECULES[name], name), task="opt",
                        method=GEOMETRY_METHOD, device="cpu")


def _nmr(name: str, structure, method: str, basis: str, device: str) -> JobSpec:
    return JobSpec.make(TIER, f"{name} {method}/{basis} {device}", structure,
                        nmr={"method": method, "basis": basis}, task="single-point",
                        method=GEOMETRY_METHOD, device=device)


def _specs(runner: BatchRunner) -> list[tuple[str, JobSpec, object]]:
    """Every benchmark job whose input is known: the optimisations, and the single points of
    each optimisation that has finished. Returns (molecule, spec, outcome)."""
    out = []
    for name in MOLECULES:
        spec = _opt(name)
        outcome = runner.run(spec)
        out.append((name, spec, outcome))
        if outcome.status == "completed" and outcome.result is not None:
            structure = outcome.result.final_molecule
            for method, basis, device in LEVELS:
                nmr = _nmr(name, structure, method, basis, device)
                out.append((name, nmr, runner.run(nmr)))
    return out


def plan(runs: Path) -> dict:
    runner = BatchRunner(runs)
    _specs(runner)
    todo = {"cpu": [], "gpu": []}
    for spec in runner.missing:
        write_job(runner.folder(spec), spec, runner.key(spec))
        todo[spec_device(spec)].append(runner.key(spec))
    for device, name in TODO_FILES.items():
        (runner.runs_dir / name).write_text("".join(f"{k}\n" for k in todo[device]),
                                            encoding="utf-8")
    document = {"schema": "qcw.nmr-benchmark-plan.v1", "workbench_version": runner.key_version,
                "done": runner.jobs_reused,
                "to_do": [{"key": runner.key(s), "label": s.label, "device": spec_device(s)}
                          for s in runner.missing]}
    _write_atomically(runner.runs_dir / PLAN_FILE, json.dumps(document, indent=2))
    return document


def _basis_functions(molecule, basis: str) -> int | None:
    """The number of basis functions, from PySCF when it is installed here."""
    try:
        from ..runner.engine import _mole  # builds the molecule as the engine does
    except ImportError:
        return None
    return int(_mole(molecule, basis).nao_nr())


def _nmr_seconds(folder: Path, result) -> float | None:
    """Seconds from the NMR step's progress record to the end of the job: the step's own SCF and
    the shielding calculation together (the runner does not record the split)."""
    from ..core.progress import read_progress_file

    progress = folder / "bundle" / "output" / "progress.jsonl"
    if not progress.is_file():
        return None
    records = [r for r in read_progress_file(progress, 0)[0] if r.stage == "nmr"]
    if not records:
        return None
    return (result.provenance.finished_at - records[0].at).total_seconds()


def conformer_search_seconds() -> dict:
    """The time and the conformer count of the workbench's conformer search for menthol."""
    from ..chem.conformers import search_conformers
    from ..chem.smiles import molecule_from_smiles

    start = time.perf_counter()
    search = search_conformers(molecule_from_smiles(MOLECULES["menthol"], name="menthol"))
    return {"seconds": time.perf_counter() - start, "conformers": len(search.conformers),
            "embedded": search.embedded, "rdkit_version": search.rdkit_version}


def summarise(runs: Path) -> dict:
    runner = BatchRunner(runs)
    rows = []
    for name, spec, outcome in _specs(runner):
        row = {"molecule": name, "label": spec.label, "status": outcome.status}
        result = outcome.result
        if result is None:
            row["failure"] = outcome.failure
            rows.append(row)
            continue
        p = result.provenance
        row.update(atoms=len(result.final_molecule.elements), device=p.device,
                   job_seconds=(p.finished_at - p.started_at).total_seconds())
        if result.nmr is not None:
            row.update(nmr_device=result.nmr.device,
                       nmr_seconds=_nmr_seconds(runner.folder(spec), result),
                       basis_functions=_basis_functions(result.final_molecule, result.nmr.basis))
        if p.gpu_memory is not None:
            row["gpu_pool_peak_bytes"] = p.gpu_memory.largest_pool_bytes
        if p.gpu is not None:
            row["gpu"] = p.gpu.name
        rows.append(row)
    return {"schema": "qcw.nmr-benchmark.v1", "engines": runner.environment.get("engines", []),
            "rows": rows}


def table(summary: dict) -> str:
    lines = ["| Job | Atoms | Basis functions | NMR step (s) | Whole job (s) | "
             "GPU pool peak (GB) |",
             "|---|---|---|---|---|---|"]
    for r in summary["rows"]:
        if r["status"] != "completed":
            lines.append(f"| {r['label']} | | | {r['status']} | | |")
            continue
        peak = r.get("gpu_pool_peak_bytes")
        lines.append(f"| {r['label']} | {r['atoms']} | {r.get('basis_functions') or 'n/a'} | "
                     f"{_f(r.get('nmr_seconds'))} | {_f(r['job_seconds'])} | "
                     f"{'n/a' if peak is None else f'{peak / 1e9:.2f}'} |")
    return "\n".join(lines) + "\n"


def _f(value) -> str:
    return "n/a" if value is None else f"{value:.0f}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m qchem_workbench.validation.nmr_benchmark")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan", help="write the benchmark jobs still to run into --runs")
    p.add_argument("--runs", type=Path, required=True)
    s = sub.add_parser("summarise", help="write results.json and table.md into --out")
    s.add_argument("--runs", type=Path, required=True)
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--conformer-search", action="store_true",
                   help="also time the conformer search for menthol here")
    args = parser.parse_args(argv)
    if args.command == "plan":
        document = plan(args.runs)
        devices = [j["device"] for j in document["to_do"]]
        print(f"{document['done']} jobs have outcomes; {devices.count('cpu')} CPU and "
              f"{devices.count('gpu')} GPU jobs to run ({args.runs / JOBS_DIR})")
        return 0
    summary = summarise(args.runs)
    if args.conformer_search:
        summary["conformer_search"] = conformer_search_seconds()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "results.json").write_text(json.dumps(summary, indent=2, default=str),
                                           encoding="utf-8")
    (args.out / "table.md").write_text(table(summary), encoding="utf-8")
    print(f"wrote {args.out / 'results.json'} and {args.out / 'table.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
