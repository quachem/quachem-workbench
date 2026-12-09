"""Summarise one parallel_on_instance.sh log directory: makespan, jobs per hour, failures, peak GPU
memory and mean utilisation. Prints one key=value line, used on the instance to decide whether
to try a larger N, and locally afterwards. Usage: python3 summarise.py <logdir>"""
import sys
from datetime import datetime
from pathlib import Path

L = Path(sys.argv[1])


def ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")


starts, ends, fails = {}, {}, []
for line in (L / "times.txt").read_text().splitlines():
    p = line.split()
    if len(p) >= 3 and p[1] == "start":
        starts[p[2]] = ts(p[0])
    elif len(p) >= 5 and p[1] == "end":
        ends[p[2]] = ts(p[0])
        if p[4] != "0":
            fails.append(f"{p[2]}:{p[4]}")
done = [n for n in ends if n in starts]
span = (max(ends[n] for n in done) - min(starts[n] for n in done)).total_seconds() if done else 0
mem, util, total = [], [], 0
for line in (L / "gpu.csv").read_text().splitlines() if (L / "gpu.csv").exists() else []:
    p = [x.strip() for x in line.split(",")]
    try:
        mem.append(int(p[1]))
        total = int(p[2])
        util.append(int(p[3]))
    except (IndexError, ValueError):
        pass
ok = len(done) - len(fails)
mean_job = sum((ends[n] - starts[n]).total_seconds() for n in done) / max(len(done), 1)
print(f"jobs={len(done)} ok={ok} failed={','.join(fails) or 'none'} makespan_s={span:.0f} "
      f"jobs_per_hour={3600 * ok / span if span else 0:.1f} "
      f"mean_job_s={mean_job:.0f} "
      f"peak_mem_mib={max(mem, default=0)} total_mem_mib={total} "
      f"mean_util_pct={sum(util) / max(len(util), 1):.0f}")
