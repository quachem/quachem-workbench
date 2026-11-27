"""Record real Slurm output from the containerised Slurm test cluster, for the parsing fixtures in
tests/unit/test_slurm_parsing.py.

Usage, with the cluster up (bash scripts/slurm-test-cluster.sh up):
    python -m uv run --extra app python scripts/slurm-test-cluster-record.py > out.txt

It submits six small jobs as the test user (one held with --begin, two that sleep, one that
exits 0, one that exits 3, one stopped at --time=1), cancels one of the sleeping jobs, waits
100 seconds for the time limit, and prints each command with its exit status, standard output
and standard error. The test user's name is replaced with USER_ID and its numeric ID with 1000,
as in the fixtures. It cancels its remaining jobs before it ends.
"""

import asyncio
import json
import sys
from pathlib import Path

import asyncssh

STATE = Path(__file__).parents[1] / "container" / "slurm-test" / ".state"
NAME = "qcw-0f8fad5b-d9cb-469f-a165-70867728950e"
SQUEUE = "squeue -u {user} -h -o %i:%j:%T:%r"
SACCT = "sacct -X -n -P -o JobID,JobName,State,ExitCode,Reason -j"


def placeholders(text: str, user: str, uid: str) -> str:
    return text.replace(user, "USER_ID").replace(f"({uid})", "(1000)").replace(
        f"by {uid}", "by 1000")


async def record(info: dict) -> None:
    host_key = asyncssh.import_public_key(info["host_key"])
    async with asyncssh.connect(info["host"], info["port"], username=info["username"],
                                client_keys=[str(STATE / info["identity_file"])],
                                known_hosts=([host_key], [], []), agent_path=None,
                                config=[]) as conn:
        user = info["username"]
        uid = (await conn.run("id -u", check=True)).stdout.strip()

        async def run(command: str) -> str:
            result = await conn.run(command)
            text = (f"$ {command}\n[exit {result.exit_status}]\n--stdout--\n{result.stdout}"
                    f"--stderr--\n{result.stderr}")
            print(placeholders(text, user, uid))
            return str(result.stdout).strip()

        submit = f"sbatch --parsable -J {NAME} -o /dev/null"
        held = await run(f"{submit} --begin=now+3600 --wrap true")
        running = await run(f"{submit} --wrap 'sleep 200'")
        done = await run(f"{submit} --wrap true")
        failed = await run(f"{submit} --wrap 'exit 3'")
        cancelled = await run(f"{submit} --wrap 'sleep 200'")
        timeout = await run(f"{submit} --time=1 --wrap 'sleep 300'")
        await asyncio.sleep(10)
        await run(SQUEUE.format(user=user))
        await run(f"scancel {cancelled}")
        await run(f"scontrol -o show job {held}")
        await asyncio.sleep(100)
        await run(f"{SACCT} {','.join([held, running, done, failed, cancelled, timeout])}")
        await run(f"sacct -n -P -o JobID,JobName,State,ExitCode,Reason -j {done}")
        await run("scontrol -o show job 999999999")
        await run(f"scancel {done}")
        await run(f"{SACCT} 999999999")
        await run(f"scancel {held} {running}")


def main() -> None:
    info = json.loads((STATE / "cluster.json").read_text(encoding="utf-8"))
    print("# Recorded from the containerised Slurm test cluster by "
          "scripts/slurm-test-cluster-record.py; the test user is replaced with USER_ID and its "
          "numeric ID with 1000.")
    sys.stdout.flush()
    asyncio.run(record(info))


if __name__ == "__main__":
    main()
