"""A cluster's sign-in (CILogon device flow, then a Slurm-scheduled login pod), read from its
recorded output (docs/evidence/cluster-login-no-capacity-2026-11-26.txt)."""

import pytest
from remote_fakes import DEVICE_INSTRUCTIONS, HPC_LOGIN, NO_CAPACITY, POD_WAITING

from qchem_workbench.remote.loginflow import LoginPod, device_login_url, login_pod_state


def test_the_device_url_is_read_from_the_recorded_sign_in_text():
    assert device_login_url(DEVICE_INSTRUCTIONS) == (
        "https://cilogon.org/device/?user_code=AAA-BBB-CCC")


def test_the_recorded_output_ends_with_a_login_pod_that_could_not_start():
    assert login_pod_state(HPC_LOGIN) == LoginPod("unavailable", "login", "Resources")
    assert login_pod_state(NO_CAPACITY) == LoginPod("unavailable", "login", "Resources")


def test_the_recorded_wait_for_capacity_is_a_waiting_login_pod():
    assert login_pod_state(POD_WAITING) == LoginPod("waiting", "login", "Resources")
    assert login_pod_state(DEVICE_INSTRUCTIONS) is None


def test_unable_to_start_a_login_pod_alone_is_unavailable():
    assert login_pod_state("Unable to start login pod (login-USER_ID). Check cluster capacity "
                           "or contact support.") == LoginPod("unavailable", None, None)


def test_the_messages_say_what_happens_next_and_never_blame_the_credentials():
    pod = login_pod_state(NO_CAPACITY)
    assert pod.message("hpc.example.org") == (
        "Your sign-in to hpc.example.org worked, but there is no login pod capacity now: no "
        "capacity is available in Slurm partition 'login' (Slurm reason: Resources). This is "
        "not a problem with your password or code. Connect again in a few minutes.")
    assert login_pod_state(POD_WAITING).message("hpc.example.org") == (
        "Signed in. hpc.example.org is waiting for login pod capacity in Slurm partition "
        "'login' (Slurm reason: Resources). The login goes on by itself once Slurm starts the "
        "pod, which can take minutes; jobs already on the cluster keep running.")


@pytest.mark.parametrize(("text", "url"), [
    ("Open https://test.cilogon.org/device/?user_code=X1-Y2 now",
     "https://test.cilogon.org/device/?user_code=X1-Y2"),
    ("https://CILogon.org/device/?user_code=AAA-BBB-CCC.", "https://cilogon.org/device/?user_code=AAA-BBB-CCC"),
    ("first http://cilogon.org/x then https://cilogon.org/device/",
     "https://cilogon.org/device/"),
])
def test_an_https_url_on_cilogon_org_is_taken_from_the_prompt(text, url):
    assert device_login_url(text) == url


@pytest.mark.parametrize("text", [
    "http://cilogon.org/device/?user_code=AAA",
    "https://cilogon.org.evil.example/device/",
    "https://evil.example/?next=https://cilogon.org/",
    "https://user@cilogon.org/device/",
    "https://cilogon.org:8443/device/",
    "https://cilogon.org/device/#frag",
    "https://cilogon.org/device/?user_code=<script>",
    "javascript:alert(1)//https://cilogon.org/",
    "https://notcilogon.org/device/",
    "Password: ",
])
def test_any_other_url_or_text_in_a_prompt_never_becomes_a_link(text):
    assert device_login_url(text) is None


# A cluster's output as recorded on 2026-11-27
# (docs/evidence/2026-11-27-university-cluster-slurm-output), with the device code left out:
# the login was queued, then cancelled for want of capacity.
HPC_QUEUED_THEN_CANCELLED = """\
Waiting for user authentication...

Authentication successful.

Waiting for login pod capacity in partition 'login' (Slurm reason: Resources)...
ERROR: No capacity currently available in Slurm partition 'login' to start login-clg_user (Resources).
salloc: Pending job allocation 2755
salloc: job 2755 queued and waiting for resources
salloc: Job has been cancelled
salloc: Job allocation 2755 has been revoked.
salloc: error: Job submit/allocate failed: Job/step already completing or completed
Unable to start login pod (login-clg_user). Check cluster capacity or contact support.
"""  # noqa: E501


def test_a_login_that_was_queued_then_cancelled_for_capacity_is_a_busy_cluster():
    assert login_pod_state(HPC_QUEUED_THEN_CANCELLED) == LoginPod(
        "unavailable", "login", "Resources")


def test_a_cancelled_queued_login_is_reported_as_no_capacity_and_not_as_a_refused_login():
    message = login_pod_state(HPC_QUEUED_THEN_CANCELLED).message("hpc.example.org")
    assert message == (
        "Your sign-in to hpc.example.org worked, but there is no login pod capacity now: no "
        "capacity is available in Slurm partition 'login' (Slurm reason: Resources). This is "
        "not a problem with your password or code. Connect again in a few minutes.")
