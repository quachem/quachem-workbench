"""Build the large-molecule single-point bundles for the H100 size series, with the workbench's
own job input parser, resolver and bundle writer (the same path make_bundles.py uses).
Run inside the engine image: python make_big_bundles.py <geom-dir> <out-dir> <digest>

Geometries (see README.md for sources; place the files in <geom-dir>):
  052_Cetirizine, 095_Azadirachtin, 168_Valinomycin: GPU4PySCF benchmark set,
    github.com/pyscf/gpu4pyscf benchmarks/molecules/organic at commit 6f021080 (Apache-2.0).
  Trp-cage TC5b: PDB 1L2Y model 1 (Neidigh, Fesinmeyer and Andersen, Nat. Struct. Biol. 2002,
    9, 425), all 304 atoms with the deposited hydrogens; charge +1 (NH3+ terminus, Lys, Arg;
    Asp and the C terminus as carboxylates).
r2SCAN-3c runs only on the CPU in engine 0.4.0 (GPU4PySCF 1.9.2 supports only wB97X-3c among
the 3c methods), so the GPU size series uses wB97X-3c, the workbench's GPU composite method.
"""
import json
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

from qchem_workbench.chem.materialise import build_molecules
from qchem_workbench.core.bundle import EngineImage, JobBundle
from qchem_workbench.core.calculation import resolve
from qchem_workbench.core.inputfile import parse_job_input

geom, out, digest = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]


def xyz_body(name):
    lines = (geom / name).read_text().splitlines()
    n = int(lines[0].split()[0])
    atoms = [ln.split()[:4] for ln in lines[2:] if ln.strip()]
    assert len(atoms) == n, (name, n, len(atoms))
    return f"{n}\n{name}\n" + "\n".join(f"{a[0]} {a[1]} {a[2]} {a[3]}" for a in atoms)


def pdb_model1(name):
    atoms = []
    for line in (geom / name).read_text().splitlines():
        if line.startswith("ENDMDL"):
            break
        if line.startswith(("ATOM", "HETATM")):
            el = line[76:78].strip() or line[12:16].strip()[0]
            atoms.append((el.capitalize(), line[30:38], line[38:46], line[46:54]))
    return f"{len(atoms)}\n{name} model 1\n" + "\n".join(
        f"{e} {x.strip()} {y.strip()} {z.strip()}" for e, x, y, z in atoms)


# (dir, label, xyz text, charge, method, basis or None)
JOBS = [
    ("L052", "cetirizine 52 atoms wb97x-3c", xyz_body("052_Cetirizine.xyz"), 0, "wb97x-3c", None),
    ("L095", "azadirachtin 95 atoms wb97x-3c", xyz_body("095_Azadirachtin.xyz"), 0,
     "wb97x-3c", None),
    ("L168", "valinomycin 168 atoms wb97x-3c", xyz_body("168_Valinomycin.xyz"), 0,
     "wb97x-3c", None),
    ("L095T", "azadirachtin 95 atoms b3lyp-d3bj def2-tzvp", xyz_body("095_Azadirachtin.xyz"), 0,
     "b3lyp-d3bj", "def2-tzvp"),
    ("L304", "trp-cage 1L2Y 304 atoms wb97x-3c", pdb_model1("1L2Y.pdb"), 1, "wb97x-3c", None),
]

image = EngineImage(reference="qcw-engine:0.4.0", digest=digest)
manifest = []
for name, label, xyz, charge, method, basis in JOBS:
    calc_lines = ['task = "single-point"', f'method = "{method}"', 'device = "gpu"']
    if basis:
        calc_lines.append(f'basis = "{basis}"')
    toml = ("[calculation]\n" + "\n".join(calc_lines) + "\n\n[[molecule]]\n"
            f'name = "{label}"\ncharge = {charge}\nmultiplicity = 1\nxyz = """\n{xyz}\n"""\n')
    job = parse_job_input(toml, Path("the job input"), files={})
    calc = resolve(job.calculation)
    (mol,) = build_molecules(job)
    b = JobBundle(job_id=str(uuid.uuid4()), created_at=datetime.now(UTC), molecule=mol,
                  calculation=calc, image=image, actor="validation")
    b.write(out / name)
    manifest.append({"dir": name, "label": label, "atoms": len(mol.elements), "charge": charge,
                     "method": calc.value("method"), "basis": calc.value("basis"),
                     "density_fitting": calc.value("density_fitting"),
                     "device": calc.value("device")})
(out / "manifest-large.json").write_text(json.dumps(manifest, indent=1))
for m in manifest:
    print(m)
