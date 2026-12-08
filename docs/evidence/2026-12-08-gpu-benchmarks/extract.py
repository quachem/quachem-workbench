"""Build gpu-benchmarks.json and jobs.csv from the files in this folder.

Job time is finished_at minus started_at in each result's provenance. The RTX 3070 times come
from rtx3070/pilot-pyridine.json, which was computed the same way. Usage: python extract.py
"""
import csv
import json
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent

# Bundle directory, job label and whether it counts towards the timed total. Bundle 15 runs first
# in a fresh container and fills the CuPy kernel cache, so it is a warm-up and is not counted.
# Bundle 18 is the tier A0 CPU job.
JOBS = [
    ("15", "pyridine hf def2-tzvp triplet", "warm-up"),
    ("12", "pyridine wb97x-3c own basis singlet", "timed"),
    ("05", "pyridine pbe0 def2-tzvp triplet", "timed"),
    ("02", "pyridine cam-b3lyp def2-tzvpd singlet", "timed"),
    ("14", "pyridine hf def2-tzvp singlet", "timed"),
    ("04", "pyridine pbe0 def2-tzvp singlet", "timed"),
    ("00", "pyridine cam-b3lyp def2-tzvp singlet", "timed"),
    ("18", "pyridine cam-b3lyp gas cpu", "cpu"),
]

MACHINES = {
    "rtx3070": {
        "label": "RTX 3070 (the developer's workstation)",
        "gpu": "NVIDIA GeForce RTX 3070, 8 GB",
        "cpu": "AMD Ryzen 5 3600, 6 cores, 12 threads",
        "where": "local, Docker Desktop on Windows 11",
        "date": "2026-12-03",
        "price_usd_per_hour": None,
        "image_digest": "sha256:8d18c527d1ffb2bf6e953acdce2294ae41722854e106b591d5dcff50a7e3befb",
    },
    "a100": {
        "label": "A100 SXM4 40 GB (rented)",
        "gpu": "NVIDIA A100-SXM4-40GB",
        "cpu": "30 vCPUs, 200 GiB memory",
        "where": "Lambda Cloud instance type gpu_1x_a100_sxm4",
        "date": "2026-12-04",
        "price_usd_per_hour": 1.99,
        "image_digest": "sha256:1b1ab36f63fa462d221d043df6cb87ac4ac80870158e37289288c00cae23a010",
    },
    "h100": {
        "label": "H100 SXM 80 GB (rented)",
        "gpu": "NVIDIA H100 80GB HBM3",
        "cpu": "26 vCPUs, Intel Xeon Platinum 8480+ (h100/host.txt)",
        "where": "Lambda Cloud instance type gpu_1x_h100_sxm5",
        "date": "2026-12-08",
        "price_usd_per_hour": 4.89,
        "image_digest": "sha256:1b1ab36f63fa462d221d043df6cb87ac4ac80870158e37289288c00cae23a010",
    },
}

RUNS = [
    {
        "run": "a100",
        "launch_request_utc": "2026-12-04T06:21:44Z",
        "jobs_utc": "06:30:49 to 06:40:10",
        "terminate_request_utc": "2026-12-04T06:40:16Z",
        "cost_usd": 0.66,
        "cost_basis": "20 minutes from the launch request to the terminated status, at $1.99 per hour",
        "data": True,
    },
    {
        "run": "h100-first-attempt",
        "launch_request_utc": "2026-12-04T17:46:22Z",
        "terminate_request_utc": "2026-12-04T18:26:31Z",
        "cost_usd": 2.54,
        "cost_basis": "about 40 minutes from the launch request to the terminate request",
        "data": False,
        "note": (
            "No data. A bug in the local driver script stopped the run: the SSH host-key check "
            "failed, the script did not check for the failure, and it waited until its time "
            "limit before it terminated the instance. The fixed driver (driver_common.sh in "
            "scripts/benchmarks/cloud-gpu) uses a fresh known-hosts file for each run and "
            "terminates the instance as soon as any setup step fails."
        ),
    },
    {
        "run": "h100",
        "launch_request_utc": "2026-12-08T18:08:07Z",
        "jobs_utc": "18:21:02 to 18:28:41",
        "cost_usd": 1.70,
        "cost_basis": "from the launch request at 18:08 UTC to termination after the last job at 18:28, at $4.89 per hour",
        "data": True,
    },
]


def seconds(p):
    t = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
    return round((t(p["finished_at"]) - t(p["started_at"])).total_seconds(), 1)


def cloud_job(run, bundle):
    r = json.loads((HERE / run / "results" / bundle / "result.json").read_text(encoding="utf-8"))
    p = r["provenance"]
    es = r.get("excited_states") or {}
    return {
        "status": r["status"],
        "failure_reason": (r.get("failure") or {}).get("reason"),
        "device": p["device"],
        "started_at": p["started_at"],
        "finished_at": p["finished_at"],
        "wall_s": seconds(p),
        "states_computed": es.get("states_computed"),
        "image_digest": p["image"]["digest"],
        "gpu_name": (p.get("gpu") or {}).get("name"),
    }


pilot = json.loads((HERE / "rtx3070" / "pilot-pyridine.json").read_text(encoding="utf-8"))
pilot_by_job = {e["job"]: e for e in pilot["jobs"]}

jobs = []
for bundle, label, kind in JOBS:
    row = {"bundle": bundle, "job": label, "kind": kind}
    p = pilot_by_job.get(label)
    row["rtx3070_wall_s"] = p["wall_s"] if p else None
    for run in ("a100", "h100"):
        c = cloud_job(run, bundle)
        row[f"{run}_wall_s"] = c["wall_s"]
        row[f"{run}_status"] = c["status"]
        row[f"{run}_started_at"] = c["started_at"]
        row[f"{run}_finished_at"] = c["finished_at"]
        row[f"{run}_states_computed"] = c["states_computed"]
    jobs.append(row)

timed = [j for j in jobs if j["kind"] == "timed"]
tot = {m: round(sum(j[f"{m}_wall_s"] for j in timed), 1) for m in ("rtx3070", "a100", "h100")}
cost = {m: round(tot[m] / 3600 * MACHINES[m]["price_usd_per_hour"], 3) for m in ("a100", "h100")}
summary = {
    "timed_gpu_jobs": len(timed),
    "total_s": tot,
    "speedup_vs_rtx3070": {m: round(tot["rtx3070"] / tot[m], 2) for m in ("a100", "h100")},
    "h100_vs_a100": round(tot["a100"] / tot["h100"], 2),
    "compute_cost_of_timed_jobs_usd": cost,
    "cpu_job_s": {m: next(j for j in jobs if j["kind"] == "cpu")[f"{m}_wall_s"] for m in ("a100", "h100")},
}

out = {
    "what": (
        "Six pyridine UV-Vis tier B jobs (validation workstation profile) and one tier A0 CPU job, "
        "run one at a time on an RTX 3070, a rented A100 SXM4 40 GB and a rented H100 SXM 80 GB"
    ),
    "job_time": "finished_at minus started_at in each result's provenance",
    "machines": MACHINES,
    "runs": RUNS,
    "jobs": jobs,
    "summary": summary,
    "pending": {
        "packing_n8": {
            "status": "pending",
            "source": "bench/logs/p1-n8/ and bench/logs/n8/ from scripts/benchmarks/cloud-gpu/run_benchmark.sh",
        },
        "valinomycin_168_atoms": {
            "status": "pending",
            "source": "bench/logs/p2-L168/ and bench/logs/large/L168/ from scripts/benchmarks/cloud-gpu/run_benchmark.sh",
        },
    },
}
with open(HERE / "gpu-benchmarks.json", "w", newline="\n", encoding="utf-8") as f:
    f.write(json.dumps(out, indent=1, ensure_ascii=False) + "\n")

cols = ["bundle", "job", "kind", "rtx3070_wall_s", "a100_wall_s", "h100_wall_s",
        "a100_states_computed", "h100_states_computed", "a100_status", "h100_status"]
with open(HERE / "jobs.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    w.writerows(jobs)
print(json.dumps(summary, indent=1))
for j in jobs:
    print(j["bundle"], j["job"], j["kind"], j["rtx3070_wall_s"], j["a100_wall_s"], j["h100_wall_s"],
          j["a100_states_computed"], j["h100_states_computed"], j["a100_status"], j["h100_status"])
