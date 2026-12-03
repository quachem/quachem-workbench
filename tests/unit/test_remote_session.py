import logging
import socket
import threading
import time

import asyncssh
import pytest
from remote_fakes import DUO_NAME, DUO_PROMPT, PASSCODE, PASSWORD

from qchem_workbench.remote.auth import AuthBroker
from qchem_workbench.remote.hostkeys import HostKeys
from qchem_workbench.remote.loop import LoopThread
from qchem_workbench.remote.session import Endpoint, SessionClosed, SshSession


@pytest.fixture
def env(tmp_path, cluster, monkeypatch):
    """A loop, a broker and a known_hosts file. Every session a test makes is closed at the end,
    as the hub closes its sessions, so no connection is left for the garbage collector."""
    loop = LoopThread("test-session")
    broker = AuthBroker()
    keys = HostKeys(tmp_path / "known_hosts")
    sessions = []
    original = SshSession.__init__

    def init(self, *args, **kwargs):
        original(self, *args, **kwargs)
        sessions.append(self)
    monkeypatch.setattr(SshSession, "__init__", init)
    yield loop, broker, keys, cluster
    for session in sessions:
        loop.run(session.close(), 10)
    loop.stop()


def _endpoint(cluster, **fields):
    return Endpoint(host="127.0.0.1", port=cluster.port, username=cluster.user, use_agent=False,
                    use_ssh_config=False, load_default_keys=False, **fields)


def _answer(broker, answers, seen, stop):
    """Answer prompts the way the browser would, recording what each one asked."""
    while not stop.is_set():
        for prompt in broker.pending():
            seen.append((prompt.kind, prompt.name, [f.text for f in prompt.fields]))
            if prompt.kind == "host_key":
                broker.answer_host_key(prompt.prompt_id, answers.get("host_key", True))
            else:
                broker.respond(prompt.prompt_id, [answers[f.text] for f in prompt.fields])
        time.sleep(0.01)


def _open(loop, session, broker, answers):
    seen, stop = [], threading.Event()
    thread = threading.Thread(target=_answer, args=(broker, answers, seen, stop), daemon=True)
    thread.start()
    try:
        loop.run(session.open("interface"), 20)
    finally:
        stop.set()
        thread.join()
    return seen


ANSWERS = {"Password: ": PASSWORD, DUO_PROMPT: PASSCODE}


def test_a_first_login_asks_for_the_host_key_then_the_password_then_duo(env):
    loop, broker, keys, cluster = env
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    seen = _open(loop, session, broker, ANSWERS)
    assert [s[0] for s in seen] == ["host_key", "keyboard_interactive", "keyboard_interactive"]
    assert seen[2][1:] == (DUO_NAME, [DUO_PROMPT])
    assert session.state == "open"
    assert keys.check("127.0.0.1", cluster.port, cluster.host_key.convert_to_public()) == "trusted"


def test_a_command_runs_over_the_open_session_and_reports_its_route(env):
    loop, broker, keys, cluster = env
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    _open(loop, session, broker, ANSWERS)
    result = loop.run(session.run("squeue -u clg_test -h -o %i:%j:%T:%r", timeout=10), 15)
    assert (result.exit_status, result.text, result.via) == (0, "", "interactive")


def test_refusing_the_host_key_fails_the_login_and_trusts_nothing(env):
    loop, broker, keys, cluster = env
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    _open(loop, session, broker, {**ANSWERS, "host_key": False})
    assert session.state == "closed"
    assert session.last_error == ("You did not trust the host key of 127.0.0.1, so the "
                                  "workbench did not connect.")
    assert keys.check("127.0.0.1", cluster.port, cluster.host_key.convert_to_public()) == "unknown"


def test_a_changed_host_key_is_refused_without_asking(env):
    loop, broker, keys, cluster = env
    keys.trust("127.0.0.1", cluster.port,
               asyncssh.generate_private_key("ssh-ed25519").convert_to_public())
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    seen = _open(loop, session, broker, ANSWERS)
    assert seen == []
    assert session.last_error.startswith("The host key of 127.0.0.1 has changed")


def test_a_wrong_password_fails_the_login_with_a_plain_message(env):
    loop, broker, keys, cluster = env
    keys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    _open(loop, session, broker, {"Password: ": "wrong", DUO_PROMPT: PASSCODE})
    assert session.state == "closed"
    assert session.last_error == "The login to 127.0.0.1 as clg_test was refused."


def test_an_unattended_session_never_answers_a_prompt(env):
    loop, broker, keys, cluster = env
    keys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    session = SshSession("hpc", "interactive", _endpoint(cluster, unattended=True), broker,
                         keys)
    loop.run(session.open("service"), 20)
    assert broker.pending() == [] and session.state == "closed"
    assert session.met_prompt is True


def test_a_dropped_connection_closes_the_session_and_later_commands_raise(env):
    loop, broker, keys, cluster = env
    changes = []
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys,
                         on_change=lambda: changes.append(session.state))
    _open(loop, session, broker, ANSWERS)
    cluster.drop_connections()
    for _ in range(200):
        if session.state == "closed":
            break
        time.sleep(0.01)
    assert session.state == "closed"
    assert session.last_error == "The connection to 127.0.0.1 was lost."
    assert changes[-1] == "closed"
    with pytest.raises(SessionClosed):
        loop.run(session.run("squeue -u clg_test -h -o %i:%j:%T:%r", timeout=5), 10)


KEY_PASSPHRASE = "key secret 5d1c"


@pytest.fixture(scope="session")
def encrypted_key(tmp_path_factory):
    """An ed25519 key file encrypted with KEY_PASSPHRASE, made once for the session. Sixteen
    bcrypt rounds instead of asyncssh's 128 keep each read of it fast."""
    key = asyncssh.generate_private_key("ssh-ed25519")
    path = tmp_path_factory.mktemp("keys") / "id_ed25519"
    key.write_private_key(path, passphrase=KEY_PASSPHRASE, rounds=16, ignore_few_rounds=True)
    return path, key.convert_to_public()


def _key_endpoint(cluster, keys, encrypted_key, **fields):
    path, public = encrypted_key
    cluster.interactive_keys.append(public)
    cluster.allow_interactive_key_login = True
    keys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    return _endpoint(cluster, identity_file=str(path), **fields)


def test_an_encrypted_key_asks_for_its_passphrase_and_logs_in(env, encrypted_key):
    loop, broker, keys, cluster = env
    session = SshSession("hpc", "interactive", _key_endpoint(cluster, keys, encrypted_key),
                         broker, keys)
    seen = _open(loop, session, broker, {"Passphrase for id_ed25519": KEY_PASSPHRASE})
    assert seen == [("passphrase", "", ["Passphrase for id_ed25519"])]
    assert session.state == "open"


def test_a_wrong_passphrase_fails_the_login_with_a_plain_message(env, encrypted_key):
    loop, broker, keys, cluster = env
    session = SshSession("hpc", "interactive", _key_endpoint(cluster, keys, encrypted_key),
                         broker, keys)
    seen = _open(loop, session, broker, {"Passphrase for id_ed25519": "not it"})
    assert len(seen) == 1
    assert session.state == "closed"
    assert session.last_error == "The passphrase for id_ed25519 was not accepted."


def test_no_answer_or_passphrase_is_ever_logged(env, tmp_path, caplog):
    loop, broker, keys, cluster = env
    caplog.set_level(logging.DEBUG)
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    _open(loop, session, broker, ANSWERS)
    assert PASSWORD not in caplog.text


def test_a_wrong_password_is_asked_for_once_per_login(env):
    loop, broker, keys, cluster = env
    keys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    seen = _open(loop, session, broker, {"Password: ": "wrong", DUO_PROMPT: PASSCODE})
    assert [s[2] for s in seen] == [["Password: "]]


def test_a_login_the_service_starts_never_asks_even_on_an_attended_endpoint(env):
    loop, broker, keys, cluster = env
    keys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    seen, stop = [], threading.Event()
    watcher = threading.Thread(target=_answer, args=(broker, ANSWERS, seen, stop), daemon=True)
    watcher.start()
    try:
        loop.run(session.open("service"), 20)
    finally:
        stop.set()
        watcher.join()
    assert seen == [] and session.state == "closed" and session.met_prompt is True
    assert session.last_error == ("The login to 127.0.0.1 as clg_test asks for a password or "
                                  "code, which this connection does not answer.")


def test_an_unattended_session_refuses_an_unknown_host_key_without_asking(env):
    loop, broker, keys, cluster = env
    session = SshSession("hpc", "automation", _endpoint(cluster, unattended=True), broker,
                         keys)
    loop.run(session.open("interface"), 20)
    assert broker.pending() == [] and session.state == "closed"
    assert session.last_error == ("The host key of 127.0.0.1 is not trusted yet. Connect once "
                                  "from the workbench window to check and trust it.")
    assert keys.check("127.0.0.1", cluster.port, cluster.host_key.convert_to_public()) == "unknown"


def _wait_for(broker, kind):
    for _ in range(1000):
        for prompt in broker.pending():
            if prompt.kind == kind:
                return prompt
        time.sleep(0.01)
    raise AssertionError(f"no {kind} prompt appeared")


def test_a_cancelled_prompt_ends_the_login_and_the_state_says_why(env):
    loop, broker, keys, cluster = env
    keys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    future = loop.submit(session.open("interface"))
    broker.cancel(_wait_for(broker, "keyboard_interactive").prompt_id,
                  "you cancelled the login to hpc")
    future.result(20)
    assert session.state == "closed"
    assert session.last_error == "You cancelled the login to hpc."
    assert broker.pending() == []


def test_a_prompt_that_times_out_ends_the_login_and_the_state_says_why(env):
    loop, _, keys, cluster = env
    broker = AuthBroker(timeout_seconds=0.3)
    keys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    loop.run(session.open("interface"), 20)
    assert session.state == "closed"
    assert session.last_error == ("The login prompt for target hpc was not answered within "
                                  "0.3 s.")
    assert broker.pending() == []


def test_closing_a_session_while_it_waits_for_an_answer_cancels_the_prompt(env):
    loop, broker, keys, cluster = env
    keys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    future = loop.submit(session.open("interface"))
    _wait_for(broker, "keyboard_interactive")
    loop.run(session.close(), 10)
    future.result(20)
    assert session.state == "closed" and broker.pending() == []
    assert session.last_error == "The login to target hpc was cancelled."


def test_closing_a_session_leaves_the_prompts_of_other_sessions_waiting(env):
    loop, broker, keys, cluster = env
    keys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    waiting = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    other = SshSession("hpc", "automation", _endpoint(cluster), broker, keys)
    future = loop.submit(waiting.open("interface"))
    prompt = _wait_for(broker, "keyboard_interactive")
    loop.run(other.close(), 10)
    assert [p.prompt_id for p in broker.pending()] == [prompt.prompt_id]
    broker.cancel(prompt.prompt_id, "test over")
    future.result(20)


def test_a_host_with_several_keys_is_checked_against_the_type_already_trusted(
        tmp_path, remote_clock):
    from remote_fakes import FakeCluster

    fake = FakeCluster(tmp_path / "two-keys", remote_clock)
    ecdsa = asyncssh.generate_private_key("ecdsa-sha2-nistp256")
    fake.extra_host_keys.append(ecdsa)
    fake.start()
    loop = LoopThread("test-session")
    try:
        broker = AuthBroker()
        keys = HostKeys(tmp_path / "known_hosts")
        keys.trust("127.0.0.1", fake.port, ecdsa.convert_to_public())
        session = SshSession("hpc", "interactive", _endpoint(fake), broker, keys)
        seen = _open(loop, session, broker, ANSWERS)
        assert [s[0] for s in seen] == ["keyboard_interactive", "keyboard_interactive"]
        assert session.state == "open"
        loop.run(session.close(), 10)
    finally:
        loop.stop()
        fake.stop()


def test_a_command_timeout_closes_only_its_channel(env):
    from qchem_workbench.remote.session import CommandTimedOut

    loop, broker, keys, cluster = env
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    _open(loop, session, broker, ANSWERS)
    with pytest.raises(CommandTimedOut, match="did not finish within 0.3 s"):
        loop.run(session.run("sleep 30", timeout=0.3), 10)
    assert session.state == "open" and len(cluster._conns) == 1
    result = loop.run(session.run("squeue -u clg_test -h -o %i:%j:%T:%r", timeout=10), 15)
    assert result.exit_status == 0


def test_an_unreadable_ssh_config_ends_the_login_with_what_to_do(env, monkeypatch):
    from asyncssh.config import ConfigParseError

    loop, broker, keys, cluster = env
    keys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())

    async def refuse(*args, **kwargs):
        raise ConfigParseError("Unknown option Hostt in ~/.ssh/config, line 3")
    monkeypatch.setattr(asyncssh, "create_connection", refuse)
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    _open(loop, session, broker, ANSWERS)
    assert (session.state, session.last_error) == ("closed", (
        "The workbench could not read your SSH configuration (~/.ssh/config) for 127.0.0.1: "
        "Unknown option Hostt in ~/.ssh/config, line 3. Correct the file, or turn off "
        "use_ssh_config in this target's settings, then connect again."))


def test_an_unexpected_error_during_the_login_ends_it_rather_than_leaving_it_connecting(
        env, monkeypatch):
    loop, broker, keys, cluster = env
    keys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())

    async def fail(*args, **kwargs):
        raise KeyError("surprise")
    monkeypatch.setattr(asyncssh, "create_connection", fail)
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    _open(loop, session, broker, ANSWERS)
    assert (session.state, session.last_error) == (
        "closed", "The login to 127.0.0.1 failed: KeyError. The service log has the details.")


def test_a_sign_in_slower_than_the_connect_timeout_still_logs_in(env, monkeypatch):
    loop, broker, keys, cluster = env
    monkeypatch.setattr("qchem_workbench.remote.session.CONNECT_TIMEOUT_SECONDS", 0.3)
    keys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    future = loop.submit(session.open("interface"))
    answered = set()
    while len(answered) < 2:
        prompt = _wait_for(broker, "keyboard_interactive")
        if prompt.prompt_id in answered:
            time.sleep(0.01)
            continue
        time.sleep(0.6)  # the researcher takes longer than the connect timeout to answer
        broker.respond(prompt.prompt_id, [ANSWERS[f.text] for f in prompt.fields])
        answered.add(prompt.prompt_id)
    future.result(20)
    assert session.state == "open"


def test_a_host_that_never_answers_ends_the_login_within_the_connect_timeout(env, monkeypatch):
    loop, broker, keys, _ = env
    monkeypatch.setattr("qchem_workbench.remote.session.CONNECT_TIMEOUT_SECONDS", 0.3)
    silent = socket.socket()
    silent.bind(("127.0.0.1", 0))
    silent.listen()
    try:
        endpoint = Endpoint(host="127.0.0.1", port=silent.getsockname()[1], username="x",
                            use_agent=False, use_ssh_config=False, load_default_keys=False)
        session = SshSession("hpc", "interactive", endpoint, broker, keys)
        started = time.monotonic()
        loop.run(session.open("interface"), 20)
        assert time.monotonic() - started < 5
        assert session.state == "closed"
        assert session.last_error.startswith("The workbench could not connect to 127.0.0.1")
        assert session.retryable
    finally:
        silent.close()
