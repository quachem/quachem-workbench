"""A Slurm target reached through a real Open OnDemand website (container/portal-test) in front
of the containerised Slurm test cluster. Skipped unless both are up: start the cluster with
scripts/slurm-test-cluster.sh up, then the portal with scripts/portal-test.sh up [version]. The
tests sign in with the portal's built-in test account in a hidden browser."""

import os
import urllib.request
import uuid
from datetime import UTC, datetime

import pytest

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import read_result
from qchem_workbench.executors.base import ExecutionState
from qchem_workbench.executors.slurm import SlurmExecutor
from qchem_workbench.jobs.targets import RemoteConfig, SlurmConfig, TargetConfig
from qchem_workbench.remote import hub as hub_module
from qchem_workbench.remote.portal_browser import PortalBrowser
from qchem_workbench.remote.portal_session import PortalSession

from .conftest import TARGET, World, cluster_available

# conftest.py gives every test an empty home folder, with which Chrome does not start on Windows.
# The browser's profile is a temporary folder of its own, so nothing is written to the real one.
HOME = {name: os.environ[name] for name in ("HOME", "USERPROFILE") if name in os.environ}
URL = os.environ.get("QCW_PORTAL_TEST_URL", "http://localhost:8080")


def _portal_answers() -> bool:
    # The portal sends only a browser, which accepts HTML, to its sign-in page.
    asked = urllib.request.Request(URL, headers={"Accept": "text/html"})
    try:
        with urllib.request.urlopen(asked, timeout=3) as page:
            return b"Open OnDemand" in page.read()
    except OSError:
        return False


pytestmark = [
    pytest.mark.slurm_cluster,
    pytest.mark.skipif(not (cluster_available() and _portal_answers()),
                       reason="no test portal (scripts/portal-test.sh up)"),
]


async def _sign_in(page) -> None:
    await page.locator("input[name=login]").fill("ood@localhost")
    await page.locator("input[type=password]").fill("password")
    await page.locator("button[type=submit]").click()


@pytest.fixture
def portal_world(cluster_info, hub, clock, remote_root, tmp_path, monkeypatch):
    def session(name, endpoint, url, *, own_description, on_change, clock):
        return PortalSession(name, endpoint, url, on_change=on_change, clock=clock, fill=_sign_in,
                             browser=PortalBrowser(url, headless_sign_in=True))
    monkeypatch.setattr(hub_module, "PortalSession", session)
    for variable, value in HOME.items():
        monkeypatch.setenv(variable, value)
    hub.set_config(TargetConfig(
        name=TARGET, kind="slurm", cpus_per_job=1, max_concurrent=4, engine="stub",
        remote=RemoteConfig(connection="portal", portal_url=URL, host="localhost",
                            username=cluster_info.username, remote_root=remote_root,
                            slurm=SlurmConfig(partition=cluster_info.partition,
                                              time_limit="00:05:00", mem_per_job="500M"))))
    hub.connect(TARGET, requested_by="interface")
    shot = hub.wait_until_settled(TARGET, 60)
    assert shot.interactive == "open", shot.last_error
    bundles = tmp_path / "bundles"
    executor = SlurmExecutor(TARGET, hub, lambda job_id: bundles / job_id, clock=clock)
    return World(cluster_info, hub, None, clock, remote_root, bundles, executor)


def test_a_job_is_submitted_followed_and_copied_back_through_the_portal(portal_world):
    world = portal_world
    job_id = str(uuid.uuid4())
    JobBundle(job_id=job_id, created_at=datetime.now(UTC),
              molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74", name="hydrogen"),
              calculation=resolve(CalculationRequest(task=Task.SINGLE_POINT, method="hf",
                                                     basis="sto-3g", device="cpu")),
              image=world.executor.image_reference(),
              target=TARGET).write(world.bundles / job_id)
    submission = world.executor.submit(world.bundles / job_id)
    assert world.poll_until(submission, ExecutionState.COMPLETED) == ExecutionState.COMPLETED
    world.executor.stage_out(submission, world.bundles / job_id)
    assert read_result(world.bundles / job_id / OUTPUT_DIR / RESULT_FILE).status == "completed"


def test_a_job_is_cancelled_through_the_portal(portal_world):
    world = portal_world
    result = world.hub.run(TARGET, ["sbatch", "--parsable"], agent=False,
                           input=b"#!/bin/bash\n#SBATCH --mem=100M\nsleep 300\n")
    slurm_id = result.text.strip()
    world.hub.run(TARGET, ["scancel", slurm_id], agent=False)
    assert "CANCELLED" in world.shell(f"sleep 3; sacct -X -n -P -o State -j {slurm_id}")


def test_a_long_command_reaches_the_cluster_whole(portal_world):
    command = "printf %s '" + "x" * 50_000 + "' | wc -c"
    assert portal_world.hub.run(TARGET, command, agent=False).text.strip() == "50000"
