#!/usr/bin/env bash
# Time and memory of the UV-Vis step for pyrrole (10 atoms), 4-(dimethylamino)benzonitrile
# (21 atoms) and coumarin 1 (34 atoms): the default step (CAM-B3LYP/def2-TZVP, 10 singlets) on
# the local GPU and on the CPU, in the gas phase and in ethanol, at r2SCAN-3c structures.
# Never on a rented GPU.
#
# Each molecule is built from SMILES and optimised once (qcw run, task opt, local target; the
# GPU cannot run r2SCAN-3c in the pinned engine, so the optimisation runs on the CPU). Each
# phase and device then runs a single-point job with the UV-Vis step at that structure. The
# job's own ground state is a Hartree-Fock/def2-SVP single point, as in the validation suite,
# because the step runs its own SCF; its time is reported apart from the step's.
#
# Times: the total comes from the result's provenance (started_at, finished_at). The step's
# SCF and the excitations are split by a watcher that polls the job's progress file and engine
# log every 0.25 s on the host clock: the step starts when the progress file names the
# excited_states stage, its SCF ends at the second "converged SCF energy" line of the engine
# log (the first is the ground state), and the excitations end when the result is written.
# Peak GPU memory is the highest value of nvidia-smi's memory.used sampled every 500 ms during
# a GPU job, with the value sampled before the run as the baseline.
#
# The data folder is $UVVIS_BENCH_HOME (default: a folder in the system temp directory); the
# script never uses the default folder of the workbench. The service started here is stopped at
# the end; a service already running in that folder is used and left running.
#
# A run that stops can be started again: a finished optimisation and a finished job are not
# repeated. UVVIS_BENCH_SKIP names jobs to leave out (for example "coumarin1-cpu-ethanol", the
# tags printed as "== <molecule>-<device>-<phase>"), and UVVIS_BENCH_SKIP_REASON is recorded
# with each one in results.json.
#
# Usage: bash scripts/uvvis-benchmark.sh   (results: $UVVIS_BENCH_HOME/results.json)
set -euo pipefail
cd "$(dirname "$0")/.."
home="${UVVIS_BENCH_HOME:-${TMPDIR:-${TEMP:-/tmp}}/qcw-uvvis-benchmark}"
mkdir -p "$home"
home="$(cd "$home" && pwd)"
if [ -n "${QCW:-}" ]; then qcw="$QCW"
elif [ -x .venv/Scripts/qcw.exe ]; then qcw=.venv/Scripts/qcw.exe
elif [ -x .venv/bin/qcw ]; then qcw=.venv/bin/qcw
else qcw=qcw; fi
if [ -n "${PY:-}" ]; then py="$PY"
elif [ -x .venv/Scripts/python.exe ]; then py=.venv/Scripts/python.exe
elif [ -x .venv/bin/python ]; then py=.venv/bin/python
else py=python3; fi
native() { if command -v cygpath >/dev/null; then cygpath -m "$1"; else echo "$1"; fi; }
export QCW_HOME="$(command -v cygpath >/dev/null && cygpath -w "$home" || echo "$home")"
export QCW_ACTOR=uvvis-benchmark QCW_NO_INPUT=1 PYTHONUTF8=1
image="${QCW_ENGINE_IMAGE:-qcw-engine:0.4.0}"
project="$home/project"
work="$home/work"
mkdir -p "$work"
nproc_n="$(nproc 2>/dev/null || echo "${NUMBER_OF_PROCESSORS:-1}")"

molecules=(
  "pyrrole|c1cc[nH]c1|10"
  "dmabn|CN(C)c1ccc(C#N)cc1|21"
  "coumarin1|CCN(CC)c1ccc2c(C)cc(=O)oc2c1|34"
)

started=0
if "$qcw" service status --json | "$py" -I -c 'import json,sys; sys.exit(0 if json.load(sys.stdin)["running"] else 1)'; then
  echo "using the workbench service already running in $home"
else
  "$qcw" service start --json >/dev/null; started=1
fi
smi_pid=""
cleanup() {
  [ -n "$smi_pid" ] && kill "$smi_pid" 2>/dev/null || true
  [ "$started" = 1 ] && "$qcw" service stop --json >/dev/null 2>&1 || true
}
trap cleanup EXIT
"$qcw" settings set --engine-image "$image" --desktop off --json >/dev/null

cat > "$work/watch.py" <<'PYEOF'
"""Poll a new job's progress file and engine log; write the host-clock times as JSON."""
import json, sys, time
from pathlib import Path

jobs, out, stop = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
known = {p.name for p in jobs.iterdir()} if jobs.is_dir() else set()
times: dict = {}
job = None
while not stop.exists():
    now = time.time()
    if job is None:
        # The service stages a new job in a folder whose name starts with a dot and renames it.
        new = [p for p in jobs.iterdir()
               if p.name not in known and not p.name.startswith(".")] if jobs.is_dir() else []
        if new:
            job = new[0] / "bundle" / "output"
            times["job_seen"] = now
    else:
        progress, log = job / "progress.jsonl", job / "engine.log"
        if progress.exists():
            for line in progress.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    stage = json.loads(line)["stage"]
                except ValueError:
                    continue
                times.setdefault("stage_" + stage, now)
        if log.exists() and "step_scf_done" not in times:
            if log.read_text(encoding="utf-8", errors="replace").count("converged SCF energy") >= 2:
                times["step_scf_done"] = now
        if (job / "result.json").exists():
            times.setdefault("result_seen", now)
    time.sleep(0.25)
times["job_dir"] = str(job.parent.parent) if job else None
out.write_text(json.dumps(times), encoding="utf-8")
PYEOF

cat > "$work/record.py" <<'PYEOF'
"""Append one row of results from a finished job's run document and the watcher's times."""
import json, sys
from datetime import datetime
from pathlib import Path

doc, watch, smi, row_file, molecule, atoms, device, phase = sys.argv[1:9]
job = json.loads(Path(doc).read_text(encoding="utf-8"))["jobs"][0]
w = json.loads(Path(watch).read_text(encoding="utf-8"))
row = {"molecule": molecule, "atoms": int(atoms), "device_requested": device, "phase": phase,
       "status": job["status"], "device": job["device"]}
if job["status"] != "completed":
    row["failure"] = job["failure"]
else:
    result = json.loads((Path(job["directory"]) / "output" / "result.json").read_text("utf-8"))
    prov = result["provenance"]
    stamp = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
    row["total_s"] = (stamp(prov["finished_at"]) - stamp(prov["started_at"])).total_seconds()
    stage = lambda k: w.get("stage_" + k)
    if stage("scf") and stage("excited_states"):
        row["ground_hf_s"] = round(stage("excited_states") - stage("scf"), 1)
    if stage("excited_states") and w.get("step_scf_done"):
        row["step_scf_s"] = round(w["step_scf_done"] - stage("excited_states"), 1)
        row["excitation_s"] = round(w["result_seen"] - w["step_scf_done"], 1)
    block = result["excited_states"]
    row["states_computed"] = block["states_computed"]
    row["states_reported"] = len(block["states"])
    row["device_reason"] = block["device_reason"]
    row["gpu"] = block.get("gpu")
    row["gpu_mode"] = block.get("gpu_mode")
values = [int(v) for v in Path(smi).read_text().split() if v.isdigit()] if Path(smi).exists() else []
if values:
    row["gpu_memory_peak_mib"] = max(values)
    row["gpu_memory_baseline_mib"] = values[0]
with open(row_file, "a", encoding="utf-8") as fh:
    fh.write(json.dumps(row) + "\n")
print(json.dumps(row))
PYEOF

rows="$work/rows.jsonl"
[ -f "$rows" ] || : > "$rows"
[ -f "$work/opt-times.jsonl" ] || : > "$work/opt-times.jsonl"
for entry in "${molecules[@]}"; do
  IFS='|' read -r name smiles atoms <<< "$entry"
  echo "== $name ($atoms atoms): r2SCAN-3c optimisation"
  if [ ! -f "$work/$name-sp.toml.xyz" ]; then
  cat > "$work/$name-opt.toml" <<EOF
[calculation]
task = "opt"
[[molecule]]
name = "$name"
smiles = "$smiles"
EOF
  opt_start=$(date +%s)
  "$qcw" run "$work/$name-opt.toml" --out "$project" --device cpu --json > "$work/$name-opt.json" || true
  opt_s=$(( $(date +%s) - opt_start ))
  "$py" -I - "$(native "$work/$name-opt.json")" "$(native "$work/$name-sp.toml")" "$name" "$opt_s" "$work/opt-times.jsonl" <<'PYEOF'
import json, sys
from pathlib import Path
doc, toml, name, opt_s, times = sys.argv[1:6]
job = json.loads(Path(doc).read_text(encoding="utf-8"))["jobs"][0]
if job["status"] != "completed":
    sys.exit(f"the optimisation of {name} did not complete: {job['failure']}")
result = json.loads((Path(job["directory"]) / "output" / "result.json").read_text("utf-8"))
if not result["optimisation_converged"]:
    sys.exit(f"the optimisation of {name} did not converge")
mol = result["final_molecule"]
lines = [f"{e} {x:.8f} {y:.8f} {z:.8f}" for e, (x, y, z) in zip(mol["elements"], mol["coordinates_angstrom"])]
Path(toml + ".xyz").write_text(f"{len(lines)}\n{name}\n" + "\n".join(lines) + "\n", encoding="utf-8")
with open(times, "a", encoding="utf-8") as fh:
    fh.write(json.dumps({"molecule": name, "atoms": len(lines), "opt_wall_s": float(opt_s),
                         "opt_steps": result["optimisation_steps"], "energy_hartree": result["energy_hartree"],
                         "device": job["device"]}) + "\n")
PYEOF
  fi
  for phase in gas ethanol; do
    {
      echo "[calculation]"; echo 'task = "single-point"'; echo 'method = "hf"'; echo 'basis = "def2-svp"'
      echo "[calculation.uv_vis]"
      [ "$phase" = ethanol ] && echo 'solvent = "ethanol"'
      echo "[[molecule]]"; echo "name = \"$name\""; echo 'xyz = """'; cat "$work/$name-sp.toml.xyz"; echo '"""'
    } > "$work/$name-$phase.toml"
  done
  for device in gpu cpu; do
    for phase in gas ethanol; do
      tag="$name-$device-$phase"
      if grep -q "\"molecule\": \"$name\".*\"device_requested\": \"$device\", \"phase\": \"$phase\"" "$rows"; then
        echo "== $tag: already done"; continue
      fi
      case " ${UVVIS_BENCH_SKIP:-} " in *" $tag "*)
        echo "== $tag: skipped"
        printf '{"molecule": "%s", "atoms": %s, "device_requested": "%s", "phase": "%s", "status": "not run", "reason": "%s"}
'           "$name" "$atoms" "$device" "$phase" "${UVVIS_BENCH_SKIP_REASON:-skipped}" >> "$rows"
        continue;;
      esac
      echo "== $tag"
      rm -f "$work/$tag.stop"
      "$py" -I "$work/watch.py" "$(native "$project/jobs")" "$(native "$work/$tag.watch.json")" "$(native "$work/$tag.stop")" &
      watch_pid=$!
      : > "$work/$tag.smi"
      if [ "$device" = gpu ]; then
        nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits -lms 500 > "$work/$tag.smi" &
        smi_pid=$!
        sleep 1.5
      fi
      "$qcw" run "$work/$name-$phase.toml" --out "$project" --device "$device" --json > "$work/$tag.json" || true
      touch "$work/$tag.stop"; wait "$watch_pid"
      if [ -n "$smi_pid" ]; then kill "$smi_pid" 2>/dev/null || true; wait "$smi_pid" 2>/dev/null || true; smi_pid=""; fi
      "$py" -I "$work/record.py" "$(native "$work/$tag.json")" "$(native "$work/$tag.watch.json")" \
        "$(native "$work/$tag.smi")" "$(native "$rows")" "$name" "$atoms" "$device" "$phase"
    done
  done
done

"$py" -I - "$(native "$rows")" "$(native "$work/opt-times.jsonl")" "$(native "$home/results.json")" "$image" "$nproc_n" <<'PYEOF'
import json, subprocess, sys
from pathlib import Path
rows_file, opt_file, out, image, threads = sys.argv[1:6]
rows = [json.loads(l) for l in Path(rows_file).read_text().splitlines() if l]
opt = [json.loads(l) for l in Path(opt_file).read_text().splitlines() if l]
def run(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout.strip()
    except Exception:
        return None
gpu = run("nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader")
image_id = run("docker", "image", "inspect", "--format", "{{.Id}}", image)
Path(out).write_text(json.dumps({
    "image": image, "image_id": image_id, "gpu": gpu, "host_threads": int(threads),
    "optimisations": opt, "runs": rows}, indent=2) + "\n", encoding="utf-8")
print(f"wrote {out}")
PYEOF
