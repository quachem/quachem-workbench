"""Compare the states of saved UV-Vis validation jobs from different engines, job by job.

    python compare-saved-jobs.py old-gpu=FOLDER fixed=FOLDER cluster=FOLDER > saved-jobs.txt

Each FOLDER is a runs folder of `python -m qchem_workbench.validation run`. The script reads the
saved results and runs no calculation. Two jobs are compared when their name (without the
device), method, basis, solvent, spin, approximation and structure are the same. A state of the
second job is missing from the first when it lies below both jobs' last states and the first has
no unused state within 2e-3 eV of it. Only completed jobs count.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

MATCH_EV = 2e-3
OLD, FIXED_LOCAL, FIXED_CLUSTER = "1b1ab36f", "b664a982", "68463596"  # image digests


def jobs(folder: Path):
    for path in sorted(folder.glob("uv-vis/*/qcw-run.json")):
        job = json.loads(path.read_text(encoding="utf-8"))["jobs"][0]
        output = folder / job["directory"] / "output" / "result.json"
        if job["status"] != "completed" or not output.is_file():
            continue
        result = json.loads(output.read_text(encoding="utf-8"))
        block, settings = result["excited_states"], result["provenance"]["settings_uv_vis"]
        if block is None:
            continue
        name = job["molecule"].removesuffix(" cpu").removesuffix(" gpu")
        key = (name, block["molecule_hash"], *(settings[k]["value"] for k in (
            "method", "basis", "solvent", "spin", "approximation")))
        image = result["provenance"]["image"]["digest"].removeprefix("sha256:")[:8]
        yield key, (image, block["device"]), block


def missing(first: dict, second: dict) -> list[tuple[float, float]]:
    unused = [s["energy_ev"] for s in first["states"]]
    top = min(unused[-1], second["states"][-1]["energy_ev"]) - MATCH_EV
    lost = []
    for state in second["states"]:
        energy = state["energy_ev"]
        if energy >= top:
            break
        near = [e for e in unused if abs(e - energy) < MATCH_EV]
        if near:
            unused.remove(min(near, key=lambda e: abs(e - energy)))
        else:
            lost.append((round(energy, 3), round(state["oscillator_strength"], 3)))
    return lost


def main() -> None:
    saved = defaultdict(dict)
    for argument in sys.argv[1:]:
        for key, engine, block in jobs(Path(argument.partition("=")[2])):
            saved[key][engine] = block
    for title, one, other in (
        ("Pre-fix GPU against pre-fix CPU", (OLD, "gpu"), (OLD, "cpu")),
        ("Pre-fix GPU against fixed GPU", (OLD, "gpu"), (FIXED_LOCAL, "gpu")),
        ("Fixed GPU against fixed CPU", (FIXED_LOCAL, "gpu"), (FIXED_CLUSTER, "cpu")),
        ("Pre-fix CPU against fixed CPU", (OLD, "cpu"), (FIXED_CLUSTER, "cpu")),
    ):
        both = {k: (v[one], v[other]) for k, v in saved.items() if one in v and other in v}
        molecules = {k[0].split()[0] for k in both}
        roots = max((a["states_computed"] for a, _ in both.values()), default=0)
        largest = max((abs(x["energy_ev"] - y["energy_ev"]) for a, b in both.values()
                       if not missing(a, b)
                       for x, y in zip(a["states"], b["states"], strict=False)), default=0)
        print(f"{title}: {len(both)} jobs, {len(molecules)} molecules, at most {roots} states "
              f"computed; largest energy difference where none is missing {largest:.1e} eV")
        for key, (a, b) in sorted(both.items(), key=lambda item: item[0][0]):
            if lost := missing(a, b):
                print(f"  {key[0]}: missing " + ", ".join(f"{e} eV (f={f})" for e, f in lost))


main()
