"""Login prompts relayed to the browser (spec section 3: "the app passes the login prompt (for
example Duo) into the browser interface").

When an SSH login asks a question, the session calls AuthBroker.ask(), which records a pending
prompt and waits. The browser fetches the pending prompts and answers one; the answer goes
straight to the waiting login and is never stored, logged or sent anywhere else. A prompt
expires after timeout_seconds (provisional: 300 s, docs/decisions.md, "Host keys, prompts and
keepalive").

A pending prompt holds only the question. The answer is handed to the waiting future and the
broker keeps no reference to it, and no message the broker raises or announces contains it:
listeners hear only the target's name.
"""

import asyncio
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from ..core.ids import new_id
from ..storage.folders import utc_now

PromptKind = Literal["keyboard_interactive", "password", "passphrase", "host_key"]


@dataclass(frozen=True)
class PromptField:
    text: str
    echo: bool  # False for a password: the browser masks what is typed


@dataclass(frozen=True)
class HostKeyInfo:
    host: str
    port: int
    algorithm: str
    fingerprint: str  # "SHA256:..."


@dataclass(frozen=True)
class AuthPrompt:
    prompt_id: str
    target: str
    kind: PromptKind
    name: str
    instructions: str
    fields: tuple[PromptField, ...]
    host_key: HostKeyInfo | None
    requested_by: str  # "interface", "cli" or "service"
    created_at: datetime
    expires_at: datetime


class AuthCancelled(Exception):
    """The prompt was cancelled, timed out, or its target was disconnected."""


class AuthBroker:
    def __init__(self, *, clock: Callable[[], datetime] = utc_now,
                 timeout_seconds: float = 300.0):
        self._clock = clock
        self.timeout_seconds = timeout_seconds  # provisional (docs/decisions.md)
        self._lock = threading.Lock()
        self._pending: dict[str, tuple[AuthPrompt, asyncio.AbstractEventLoop,
                                       asyncio.Future]] = {}
        self.listeners: list[Callable[[str], None]] = []

    async def ask(self, target: str, kind: PromptKind, *, requested_by: str, name: str = "",
                  instructions: str = "", fields: Sequence[PromptField] = (),
                  host_key: HostKeyInfo | None = None,
                  prompt_id: str | None = None) -> list[str] | bool:
        """Wait for the answer to one prompt. A caller that may need to cancel its own prompt
        later (a session being closed) passes the prompt_id it chose."""
        loop = asyncio.get_running_loop()
        future: asyncio.Future = loop.create_future()
        now = self._clock()
        prompt = AuthPrompt(prompt_id=prompt_id or new_id(), target=target, kind=kind, name=name,
                            instructions=instructions, fields=tuple(fields), host_key=host_key,
                            requested_by=requested_by, created_at=now,
                            expires_at=now + timedelta(seconds=self.timeout_seconds))
        with self._lock:
            self._pending[prompt.prompt_id] = (prompt, loop, future)
        self._announce(target)
        try:
            return await asyncio.wait_for(future, self.timeout_seconds)
        except TimeoutError:
            raise AuthCancelled(f"the login prompt for target {target} was not answered within "
                                f"{self.timeout_seconds:g} s") from None
        finally:
            with self._lock:
                self._pending.pop(prompt.prompt_id, None)
            self._announce(target)

    def pending(self, target: str | None = None) -> list[AuthPrompt]:
        with self._lock:
            prompts = [p for p, _, _ in self._pending.values()]
        return sorted((p for p in prompts if target is None or p.target == target),
                      key=lambda p: p.created_at)

    def get(self, prompt_id: str) -> AuthPrompt:
        with self._lock:
            return self._pending[prompt_id][0]

    def _settle(self, prompt_id: str, *, value=None, error: Exception | None = None) -> None:
        with self._lock:
            _, loop, future = self._pending[prompt_id]

        def settle() -> None:
            if not future.done():
                if error is not None:
                    future.set_exception(error)
                else:
                    future.set_result(value)
        loop.call_soon_threadsafe(settle)

    def respond(self, prompt_id: str, responses: Sequence[str]) -> None:
        prompt = self.get(prompt_id)
        if prompt.kind == "host_key":
            raise ValueError("a host-key prompt is answered by accepting or refusing the key")
        if len(responses) != len(prompt.fields):
            raise ValueError(f"this prompt needs {len(prompt.fields)} answer(s), not "
                             f"{len(responses)}")
        self._settle(prompt_id, value=list(responses))

    def answer_host_key(self, prompt_id: str, accept: bool) -> None:
        if self.get(prompt_id).kind != "host_key":
            raise ValueError("this prompt is not a host-key prompt")
        self._settle(prompt_id, value=bool(accept))

    def cancel(self, prompt_id: str, reason: str) -> None:
        self._settle(prompt_id, error=AuthCancelled(reason))

    def cancel_target(self, target: str, reason: str) -> None:
        for prompt in self.pending(target):
            try:
                self.cancel(prompt.prompt_id, reason)
            except KeyError:
                pass  # answered meanwhile

    def _announce(self, target: str) -> None:
        for listener in list(self.listeners):
            try:
                listener(target)
            except Exception:  # a listener's failure must not break a login
                pass
