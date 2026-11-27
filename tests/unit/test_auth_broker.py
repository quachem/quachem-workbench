import threading
import time
from datetime import UTC, datetime, timedelta

import pytest

from qchem_workbench.remote.auth import AuthBroker, AuthCancelled, PromptField
from qchem_workbench.remote.loop import LoopThread

NOW = datetime(2026, 11, 25, 3, 0, tzinfo=UTC)


@pytest.fixture
def loop():
    thread = LoopThread("test-auth")
    yield thread
    thread.stop()


def _ask(loop, broker, **fields):
    return loop.submit(broker.ask("hpc", "keyboard_interactive", requested_by="interface",
                                  name="Duo two-factor login",
                                  fields=(PromptField("Passcode or option (1-1): ", True),),
                                  **fields))


def _wait_for_prompt(broker):
    for _ in range(200):
        if broker.pending():
            return broker.pending()[0]
        time.sleep(0.01)
    raise AssertionError("no prompt appeared")


def test_a_prompt_waits_for_the_answer_from_another_thread(loop):
    broker = AuthBroker(clock=lambda: NOW)
    future = _ask(loop, broker)
    prompt = _wait_for_prompt(broker)
    assert (prompt.target, prompt.kind, prompt.name, prompt.requested_by) == (
        "hpc", "keyboard_interactive", "Duo two-factor login", "interface")
    assert prompt.expires_at == NOW + timedelta(seconds=300)
    threading.Thread(target=broker.respond, args=(prompt.prompt_id, ["1"])).start()
    assert future.result(5) == ["1"]
    assert broker.pending() == []


def test_an_answer_with_the_wrong_number_of_fields_is_refused(loop):
    broker = AuthBroker()
    _ask(loop, broker)
    prompt = _wait_for_prompt(broker)
    with pytest.raises(ValueError, match="1 answer"):
        broker.respond(prompt.prompt_id, ["1", "2"])
    broker.cancel(prompt.prompt_id, "test over")


def test_a_cancelled_prompt_raises_auth_cancelled_with_the_reason(loop):
    broker = AuthBroker()
    future = _ask(loop, broker)
    prompt = _wait_for_prompt(broker)
    broker.cancel(prompt.prompt_id, "you cancelled the login to hpc")
    with pytest.raises(AuthCancelled, match="you cancelled the login to hpc"):
        future.result(5)


def test_an_unanswered_prompt_expires_after_its_timeout(loop):
    broker = AuthBroker(timeout_seconds=0.2)
    future = _ask(loop, broker)
    with pytest.raises(AuthCancelled, match="was not answered within 0.2 s"):
        future.result(5)
    assert broker.pending() == []


def test_listeners_hear_the_target_when_a_prompt_appears_and_when_it_closes(loop):
    broker = AuthBroker()
    heard = []
    broker.listeners.append(heard.append)
    future = _ask(loop, broker)
    prompt = _wait_for_prompt(broker)
    broker.respond(prompt.prompt_id, ["1"])
    future.result(5)
    assert heard == ["hpc", "hpc"]


def test_answering_an_unknown_prompt_raises_key_error():
    with pytest.raises(KeyError):
        AuthBroker().respond("no-such-prompt", ["x"])
