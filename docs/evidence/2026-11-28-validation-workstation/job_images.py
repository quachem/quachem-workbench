"""List every job a validation runs folder uses, with the engine image digest from the job's own
provenance. Usage: python -I job_images.py <runs folder> <output tsv>"""

import json
import sys
import tomllib
from collections import Counter
from pathlib import Path

runs = Path(sys.argv[1])
rows = []
for tier in ("a0", "gmtkn", "c"):
    if not (runs / tier).is_dir():
        continue
    for folder in sorted((runs / tier).iterdir()):
        doc_path = folder / "qcw-run.json"
        if not doc_path.is_file():
            continue
        spec = tomllib.loads((folder / "input.toml").read_text(encoding="utf-8"))
        calc = spec.get("calculation", {})
        name = spec.get("molecule", [{}])[0].get("name", "")
        job = json.loads(doc_path.read_text(encoding="utf-8"))["jobs"][0]
        result = runs / job["directory"] / "output" / "result.json"
        if result.is_file():
            prov = json.loads(result.read_text(encoding="utf-8"))["provenance"]
            digest = prov["image"]["digest"]
            started, finished = prov["started_at"], prov["finished_at"]
        else:
            digest = started = finished = "no result"
        rows.append([tier, folder.name, name, calc.get("method", ""), calc.get("basis", ""),
                     calc.get("task", ""), calc.get("device", ""), job["status"], digest,
                     started, finished])

out = Path(sys.argv[2])
header = ["tier", "job_key", "label", "method", "basis", "task", "device", "status",
          "image_digest", "started_at", "finished_at"]
out.write_text("\t".join(header) + "\n" + "".join("\t".join(r) + "\n" for r in rows),
               encoding="utf-8", newline="\n")
print(len(rows), "jobs")
for (tier, digest, status), n in sorted(Counter((r[0], r[8], r[7]) for r in rows).items()):
    print(tier, digest, status, n)
