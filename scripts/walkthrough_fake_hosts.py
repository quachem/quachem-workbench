"""Three fake remote hosts for walkthrough 13 (docs/walkthroughs/13-remote-targets.md).

Run from the repository root: uv run --extra app python scripts/walkthrough_fake_hosts.py FOLDER

The hosts are the asyncssh fakes of tests/remote_fakes.py, on loopback addresses with port 22
because the targets form has no port field: 127.0.0.2 is a workstation (password login),
127.0.0.3 a Slurm cluster (password, then a Duo passcode) and 127.0.0.4 a Slurm cluster with
a CILogon device-code sign-in and a login pod. Nothing runs a job by itself. You control the
hosts by appending lines to FOLDER/ctl.txt:

  start HOST             start the pending jobs of HOST (ws, hpc or cilogon)
  progress HOST STAGE N  append a progress record to the running jobs of HOST
  finish HOST            end the jobs of HOST and write the stand-in result
  pod HOST wait|true|false   the login pod of the cilogon host: waiting, started or no capacity
  addkey HOST KEYFILE    accept the automation key the targets screen created
  oldguard HOST          make the automation guard refuse the progress read, as version 1 does
  quit                   stop the hosts
"""
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
import asyncssh
import remote_fakes as rf
from remote_fakes import FakeCluster

from qchem_workbench.core.progress import ProgressRecord

base = Path(sys.argv[1])
ctl = base / "ctl.txt"
ctl.touch()


def clock():
    return datetime.now(UTC)


class Fake(FakeCluster):
    def start_at(self, host):
        async def start():
            self._server = await asyncssh.create_server(
                lambda: rf._Server(self), host, 22,
                server_host_keys=[self.host_key, *self.extra_host_keys],
                process_factory=self._process, encoding=None, window=rf.FAKE_WINDOW_BYTES)
            return 22
        self.port = self._loop.run(start(), 10)

hosts = {
  "ws": Fake(base / "ws", clock, user="alex", kind="ssh", duo=False),
  "hpc": Fake(base / "hpc", clock, user="clg_test"),
  "cilogon": Fake(base / "cilogon", clock, user="clg_test"),
}
hosts["cilogon"].login_flow = "cilogon"
for h, ip in zip(hosts.values(), ("127.0.0.2", "127.0.0.3", "127.0.0.4"), strict=True):
    h.start_at(ip)
print("ready", flush=True)

def progress(h, stage, step=None):
    for j in h.jobs.values():
        folder = h.path(j.folder) / "output"
        folder.mkdir(parents=True, exist_ok=True)
        rec = ProgressRecord(at=clock(), stage=stage, step=step)
        with open(folder / "progress.jsonl", "ab") as fh:
            fh.write((rec.model_dump_json() + "\n").encode())

old = {}
seen = 0
try:
    while True:
        lines = ctl.read_text().splitlines()
        for line in lines[seen:]:
            a = line.split()
            seen += 1
            if not a:
                continue
            h = hosts.get(a[1]) if len(a) > 1 else None
            if a[0] == "quit":
                raise KeyboardInterrupt
            if a[0] == "start":
                for s, j in list(h.jobs.items()):
                    if j.state == "PENDING":
                        h.start_job(s)
            elif a[0] == "finish":
                for s, j in list(h.jobs.items()):
                    if j.state in ("PENDING", "RUNNING"):
                        h.finish(s)
            elif a[0] == "progress":
                progress(h, a[2], int(a[3]) if len(a) > 3 else None)
            elif a[0] == "pod":
                h.pod_capacity = {"true": True, "false": False, "wait": None}[a[2]]
            elif a[0] == "addkey":
                h.automation_keys.append(asyncssh.read_private_key(a[2]).convert_to_public())
            elif a[0] == "oldguard":
                allows = h.guard_allows
                h.guard_allows = lambda c, allows=allows: not c.startswith("tail ") and allows(c)
            print("did", line, flush=True)
        time.sleep(0.3)
except KeyboardInterrupt:
    pass
finally:
    for h in hosts.values():
        h.stop()
