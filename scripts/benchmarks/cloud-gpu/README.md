# Cloud GPU benchmark scripts

These scripts rent one GPU instance from Lambda Cloud, run workbench job bundles on it with the same `docker run` command the local executor uses, fetch the logs and results, and terminate the instance. They produced the measurements in [docs/evidence/2026-12-08-gpu-benchmarks](../../../docs/evidence/2026-12-08-gpu-benchmarks/README.md).

## Safety design

A rented GPU costs money for every minute it runs, so three independent stops end each run, and each run has a hard cap in seconds from the launch request.

1. The driver (`run_serial.sh` or `run_benchmark.sh`) terminates the instance when the jobs finish. It also terminates the instance at once when any setup step fails: the instance never becomes active, SSH never answers, the termination key cannot be placed, the timer cannot be set, the image upload fails or the image is missing afterwards. Ctrl+C terminates it too.
2. `watchdog.sh` runs beside the driver and terminates the instance at the cap, whatever the driver does.
3. `setup.sh` installs a systemd timer on the instance that runs `selfterm.sh` one minute before the cap. It terminates the instance through the API even if the local computer sleeps or loses its connection. The API key for it is sent over SSH standard input into a root-only file and is never written to the command line.

The driver uses a fresh known-hosts file for each run. Cloud providers reuse addresses, and a stale entry in `~/.ssh/known_hosts` makes the host-key check fail. That check failed on the first H100 attempt with an earlier driver that did not test for failures, so the instance waited idle until its time limit.

`run_benchmark.sh` fetches the logs when the packing phase ends and every 5 minutes after that, writing each fetch to a temporary file first, so a cut at the cap keeps the data gathered so far.

## Files

| File | Runs on | Purpose |
|---|---|---|
| `lam.py` | local | Lambda API helper: instance types, launch, status, terminate, and placing the key for the timer. It never prints the key. |
| `driver_common.sh` | local | Shared setup for both drivers, with the fail-fast checks. |
| `run_serial.sh` | local | Driver for the serial run: one job at a time. |
| `run_benchmark.sh` | local | Driver for the packing and large-molecule run. |
| `watchdog.sh` | local | The independent cap. |
| `launch_when_free.sh` | local | Waits up to 6 hours for a free H100, then launches it and starts the watchdog and `run_benchmark.sh`. |
| `setup.sh`, `selfterm.sh` | instance | The on-machine self-terminate timer. |
| `serial_on_instance.sh` | instance | Runs bundles one at a time with every CPU thread. |
| `parallel_on_instance.sh` | instance | Runs bundles N at a time on one GPU and samples GPU memory and utilisation every 3 s. |
| `bench_on_instance.sh` | instance | Warm-up, packing at each N in `N_LIST`, then each large bundle in `LARGE` with a time limit. |
| `summarise.py` | both | Makespan, jobs per hour, failures, peak GPU memory and mean utilisation of one log folder. |
| `make_bundles.py` | local | Builds the pyridine UV-Vis bundles from the validation suite's own job definitions. It needs the UV-Vis validation code. |
| `make_big_bundles.py` | engine image | Builds the large-molecule bundles (52 to 304 atoms) with the workbench's parser, resolver and bundle writer. |
| `stub_test.sh`, `stubs/` | local | Runs the on-instance scripts with stub `docker`, `nvidia-smi` and `python3` commands, so you can check changes without renting a GPU. |

## Rerunning

You need a Lambda Cloud account, an API key saved in `~/.config/qcw/lambda-api-key` (or the file named by `QCW_LAMBDA_KEY_FILE`), an SSH key at `~/.ssh/id_ed25519_qcw_cloud` (or `QCW_SSH_KEY`), Git Bash or Linux, Python 3, Docker and `zstd`.

1. Register the SSH key once with `python lam.py addkey`.
2. Make a work folder. Save the engine image into it with `docker save qcw-engine:0.4.0 | zstd -T0 > engine.tar.zst` and note its digest with `docker image inspect --format '{{.Id}}' qcw-engine:0.4.0`. Set `QCW_IMAGE_DIGEST` to that digest if it differs from the benchmarked image.
3. Build the bundles into `bundles/` in the work folder with `make_bundles.py` and, for the large molecules, `make_big_bundles.py` inside the engine image.
4. Check prices and capacity with `python lam.py types`, then launch and start both stops from the work folder. Choose the cap from the price: a 2820 s cap at $4.89 per hour costs at most $3.83.

```
python lam.py launch <region> gpu_1x_h100_sxm5 qcw-bench     # note the instance id and the launch time
bash watchdog.sh <id> <launch-iso> 2820 > watchdog.log 2>&1 &
bash run_serial.sh <id> <launch-iso> 2820 serial               # six timed jobs, warm-up and tier A0
N_LIST="4 8 12" LARGE="L168" bash run_benchmark.sh <id> <launch-iso> 2820 bench 900
```

Run either driver, not both. `launch_when_free.sh` does step 4 for `run_benchmark.sh` when no H100 is free yet. Afterwards, run `python lam.py list` to confirm that no instance is left running.

The job time of each job is `finished_at` minus `started_at` in its result's provenance. The first job in a fresh container fills the CuPy kernel cache and runs slower, so the drivers run bundle 15 first as a warm-up and leave it out of the totals.

The packing and valinomycin run of 2026-12-08 used `launch_when_free.sh` with its defaults (a 2820 s cap and a 900 s limit for the large job) and `bench_on_instance.sh` with its defaults (`N_LIST=8`, `LARGE=L168`). In the copies that ran, those two values were written into the script, and the scripts had working names (`run3.sh`, `run_bench.sh`, `run_parallel.sh`, `run2.sh`, `run_jobs.sh`); the logic is otherwise the same.
