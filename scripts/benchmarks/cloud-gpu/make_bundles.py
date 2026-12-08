"""Build the job bundles the validation suite makes for pyridine UV-Vis tier B (workstation
profile) and the pyridine tier A0 jobs, without running them. Each bundle is the folder the
workbench's executors hand to the engine image.

Run with the workbench installed (the uv-vis validation code):
  python make_bundles.py <validation-cache-dir> <out-dir> <image-digest>
Writes <out-dir>/<NN>/ per job and <out-dir>/manifest.json (folder, job label, device).
The benchmarks use 15 (warm-up), 12 05 02 14 04 00 (timed) and 18 (tier A0 on the CPU).
"""
import json
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

from qchem_workbench.validation.uvvis import (
    load_a0_entries,
    load_b_data,
    read_quest_molecules,
    read_xyz,
    run_uvvis_a0,
    run_uvvis_b,
)

from qchem_workbench.chem.materialise import build_molecules
from qchem_workbench.core.bundle import EngineImage, JobBundle
from qchem_workbench.core.calculation import resolve
from qchem_workbench.core.inputfile import parse_job_input
from qchem_workbench.validation import suite
from qchem_workbench.validation.fetch import Fetcher
from qchem_workbench.validation.jobs import JobOutcome
from qchem_workbench.validation.profiles import PROFILES
from qchem_workbench.validation.sources import load_sources

cache, out, digest = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
specs = []


def capture(spec):
    """Stands in for the suite's job runner: records each job spec and runs nothing."""
    specs.append(spec)
    return JobOutcome(spec=spec, status="failed", directory=Path("."), result=None,
                      failure={"reason": "not run"})


profile = PROFILES["workstation"]
fetcher = Fetcher(cache)
sources = load_sources()
data = load_b_data()
entries = [e for e in data.entries if e.id == "pyridine"]
methods, bases = suite._uvvis_b_plan(profile)
run_uvvis_b(capture, read_quest_molecules(entries, sources, fetcher.file), methods, bases, data)
nb = len(specs)
a0 = [e for e in load_a0_entries() if e.id == "pyridine"]
if a0:
    run_uvvis_a0(capture, read_xyz(a0, sources, fetcher.file), ["cam-b3lyp"])
print("tier B specs", nb, "A0 specs", len(specs) - nb, file=sys.stderr)

image = EngineImage(reference="qcw-engine:0.4.0", digest=digest)
manifest = []
for i, spec in enumerate(specs):
    job = parse_job_input(spec.input_toml(), Path("the job input"), files={})
    calc = resolve(job.calculation)
    (mol,) = build_molecules(job)
    b = JobBundle(job_id=str(uuid.uuid4()), created_at=datetime.now(UTC), molecule=mol,
                  calculation=calc, image=image, actor="validation")
    name = f"{i:02d}"
    b.write(out / name)
    manifest.append({"dir": name, "label": spec.label, "device": calc.value("device")})
(out / "manifest.json").write_text(json.dumps(manifest, indent=1))
for m in manifest:
    print(m["dir"], m["label"], m["device"])
