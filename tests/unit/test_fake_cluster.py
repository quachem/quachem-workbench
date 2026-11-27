import asyncio

import asyncssh
from remote_fakes import DUO_NAME, PASSCODE, PASSWORD, REMOTE_ROOT


async def _login(cluster, answers):
    seen = []

    class Client(asyncssh.SSHClient):
        def kbdint_auth_requested(self):
            return ""

        def kbdint_challenge_received(self, name, instructions, lang, prompts):
            seen.append(name)
            return [answers[p] for p, _ in prompts] if prompts else []

    conn, _ = await asyncssh.create_connection(
        Client, "127.0.0.1", cluster.port, username=cluster.user,
        known_hosts=([cluster.host_key.convert_to_public()], [], []), client_keys=None,
        agent_path=None, config=None, preferred_auth="keyboard-interactive")
    return conn, seen


def test_the_fake_asks_for_a_password_and_then_a_duo_passcode(cluster):
    async def go():
        conn, seen = await _login(cluster, {"Password: ": PASSWORD,
                                            "Passcode or option (1-1): ": PASSCODE})
        conn.close()
        await conn.wait_closed()
        return seen
    assert asyncio.run(go()) == ["", DUO_NAME]
    assert cluster.logins == ["interactive"]


def test_a_submitted_job_is_listed_as_pending_until_it_finishes(cluster):
    job_dir = f"{REMOTE_ROOT}/jobs/0f8fad5b-d9cb-469f-a165-70867728950e"
    cluster.path(job_dir).mkdir(parents=True)
    (cluster.path(job_dir) / "job.sh").write_text(
        "#!/bin/bash\n#SBATCH --job-name=qcw-0f8fad5b-d9cb-469f-a165-70867728950e\n",
        encoding="utf-8")

    async def go():
        conn, _ = await _login(cluster, {"Password: ": PASSWORD,
                                         "Passcode or option (1-1): ": PASSCODE})
        submitted = await conn.run(f"sbatch --parsable {job_dir}/job.sh")
        listed = await conn.run("squeue -u clg_test -h -o %i:%j:%T:%r")
        conn.close()
        await conn.wait_closed()
        return submitted.stdout, listed.stdout
    out, listed = asyncio.run(go())
    assert out == "4242\n"
    assert listed == "4242:qcw-0f8fad5b-d9cb-469f-a165-70867728950e:PENDING:Priority\n"


def test_a_command_the_fake_does_not_know_exits_with_127(cluster):
    async def go():
        conn, _ = await _login(cluster, {"Password: ": PASSWORD,
                                         "Passcode or option (1-1): ": PASSCODE})
        result = await conn.run("rm -rf /")
        conn.close()
        await conn.wait_closed()
        return result.exit_status
    assert asyncio.run(go()) == 127


def test_a_stopped_fake_leaves_no_thread_and_no_open_port(cluster):
    import socket
    import threading

    port = cluster.port
    cluster.stop()
    assert not [t for t in threading.enumerate() if t.name == "fake-cluster"]
    with socket.socket() as probe:
        assert probe.connect_ex(("127.0.0.1", port)) != 0


def test_dropping_the_connections_closes_a_login_that_is_open(cluster):
    async def go():
        conn, _ = await _login(cluster, {"Password: ": PASSWORD,
                                         "Passcode or option (1-1): ": PASSCODE})
        await asyncio.get_running_loop().run_in_executor(None, cluster.drop_connections)
        await conn.wait_closed()
        return conn.is_closed() if hasattr(conn, "is_closed") else True
    assert asyncio.run(go())
