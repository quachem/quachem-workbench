"""Spec section 7: credentials and prompt answers never reach a log, an event or an error."""

import logging
import threading
import time

import asyncssh
from remote_fakes import DUO_PROMPT, PASSCODE, PASSWORD

from qchem_workbench.remote.auth import AuthBroker
from qchem_workbench.remote.hostkeys import HostKeys
from qchem_workbench.remote.loop import LoopThread
from qchem_workbench.remote.session import Endpoint, SshSession

WRONG_PASSWORD = "wrong-secret-91ab"
PASSPHRASE = "pass-secret-3e7f"
WRONG_PASSPHRASE = "pass-wrong-c210"
SECRETS = (PASSWORD, WRONG_PASSWORD, PASSPHRASE, WRONG_PASSPHRASE)


def _answer(broker, answers, seen, stop):
    while not stop.is_set():
        for prompt in broker.pending():
            seen.append(repr(prompt))
            if prompt.kind == "host_key":
                broker.answer_host_key(prompt.prompt_id, True)
            else:
                broker.respond(prompt.prompt_id, [answers[f.text] for f in prompt.fields])
        time.sleep(0.01)


def test_no_password_passphrase_or_prompt_answer_reaches_a_log_an_event_or_an_error(
        tmp_path, cluster, caplog):
    caplog.set_level(logging.DEBUG)  # every logger, asyncssh's included
    key = asyncssh.generate_private_key("ssh-ed25519")
    key.write_private_key(tmp_path / "id_ed25519", passphrase=PASSPHRASE, rounds=16,
                          ignore_few_rounds=True)
    cluster.interactive_keys.append(key.convert_to_public())
    loop = LoopThread("test-session")
    broker = AuthBroker()
    keys = HostKeys(tmp_path / "known_hosts")
    heard, prompts, states = [], [], []
    broker.listeners.append(lambda target: heard.append(target))

    def login(answers, **endpoint):
        session = SshSession(
            "hpc", "interactive",
            Endpoint(host="127.0.0.1", port=cluster.port, username=cluster.user,
                     use_agent=False, use_ssh_config=False, load_default_keys=False,
                     **endpoint),
            broker, keys, on_change=lambda: states.append((session.state, session.last_error)))
        stop = threading.Event()
        thread = threading.Thread(target=_answer, args=(broker, answers, prompts, stop),
                                  daemon=True)
        thread.start()
        try:
            loop.run(session.open("interface"), 20)
        finally:
            stop.set()
            thread.join()
        outcome = (session.state, session.last_error)
        loop.run(session.close(), 10)
        return outcome

    try:
        assert login({"Password: ": PASSWORD, DUO_PROMPT: PASSCODE})[0] == "open"
        assert login({"Password: ": WRONG_PASSWORD, DUO_PROMPT: PASSCODE})[0] == "closed"
        cluster.allow_interactive_key_login = True
        key_file = str(tmp_path / "id_ed25519")
        assert login({"Passphrase for id_ed25519": WRONG_PASSPHRASE},
                     identity_file=key_file)[0] == "closed"
        assert login({"Passphrase for id_ed25519": PASSPHRASE},
                     identity_file=key_file)[0] == "open"
    finally:
        loop.stop()
    recorded = "\n".join([caplog.text, *heard, *prompts, *map(repr, states)])
    assert prompts and states and heard
    for secret in SECRETS:
        assert secret not in recorded


def test_no_prompt_answer_sent_through_the_api_reaches_a_log_an_event_a_response_or_a_file(
        api_remote, caplog):
    """The API path (Plan 3, Task 13): answers sent to POST /auth/prompts/{id}/answer, good,
    wrong, refused for their count and refused for their length, appear in no log line, no
    published event, no response body and no file in the data folder, the change log
    included."""
    from conftest import hpc_body

    caplog.set_level(logging.DEBUG)
    env, cluster = api_remote
    browser = env.browser()
    overlong = "overlong-secret-" + "z" * 1020
    secrets = (PASSWORD, WRONG_PASSWORD, overlong)
    texts = []

    def target():
        r = browser.get("/api/v1/targets")
        texts.append(r.text)
        return next(t for t in r.json() if t["name"] == "hpc")

    def answer_all(answers, done):
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            r = browser.get("/api/v1/auth/prompts")
            texts.append(r.text)
            for prompt in r.json():
                body = ({"accept_host_key": True} if prompt["kind"] == "host_key" else
                        {"responses": [answers[f["text"]] for f in prompt["fields"]]})
                r = browser.post(f"/api/v1/auth/prompts/{prompt['prompt_id']}/answer",
                                 json=body)
                texts.append(r.text)
            if done(target()["connection"]):
                return
            time.sleep(0.02)
        raise AssertionError("the login did not end as expected")

    texts.append(env.client.post("/api/v1/targets", json=hpc_body(cluster),
                                 headers=env.auth()).text)
    texts.append(env.client.post("/api/v1/targets/hpc/connect", headers=env.auth()).text)
    answer_all({"Password: ": WRONG_PASSWORD, DUO_PROMPT: PASSCODE},
               lambda c: c["summary"] == "disconnected" and c["last_error"])
    texts.append(env.client.post("/api/v1/targets/hpc/connect", headers=env.auth()).text)
    deadline = time.monotonic() + 20
    while not (prompts := browser.get("/api/v1/auth/prompts").json()):
        assert time.monotonic() < deadline
        time.sleep(0.02)
    for body in ({"responses": [PASSWORD, PASSWORD]}, {"responses": [overlong]}):
        r = browser.post(f"/api/v1/auth/prompts/{prompts[0]['prompt_id']}/answer", json=body)
        assert r.status_code == 422
        texts.append(r.text)
    answer_all({"Password: ": PASSWORD, DUO_PROMPT: PASSCODE},
               lambda c: c["summary"] == "connected")
    stored = [p.read_bytes().decode("utf-8", errors="replace")
              for p in env.ctx.home.root.rglob("*") if p.is_file()]
    recorded = "\n".join([caplog.text, repr(env.published), *texts, *stored])
    assert env.ctx.home.changes.is_file() and env.published and caplog.text
    for secret in secrets:
        assert secret not in recorded
