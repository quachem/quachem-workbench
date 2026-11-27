"""What a cluster's login says beyond its questions: a device-code sign-in URL, and the state of
a login pod that Slurm schedules after the sign-in (docs/evidence/cluster-login-no-capacity-
2026-11-26.txt, recorded from a university cluster on 2026-11-26).

A cluster that signs in through CILogon's device flow sends a keyboard-interactive message whose
instructions hold the URL to open, and no question to answer. Then a login pod may wait for room
in a Slurm partition, which the login reports in further messages; when there is none, the login
ends with "No capacity currently available in Slurm partition ..." or "Unable to start login pod".
That is a cluster that is busy, never a refused password or code, and the researcher can connect
again later.

Only https URLs on cilogon.org, or a host under it, are taken from a prompt, and only after they
are parsed and rebuilt, so no other text of a prompt ever becomes a link.
"""

import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

DEVICE_LOGIN_DOMAINS = ("cilogon.org",)
# A URL is a whole word of the text: it starts after a space or a line break, and ends at one.
_URL = re.compile(r"(?<!\S)https://\S+")
# Characters a device-code URL needs; anything else in a prompt's URL refuses it.
_SAFE_PATH = re.compile(r"^[A-Za-z0-9/._~-]*$")
_SAFE_QUERY = re.compile(r"^[A-Za-z0-9=&_.~-]*$")
_WAITING = re.compile(r"Waiting for login pod capacity in partition '([A-Za-z0-9_.-]+)'"
                      r"(?: \(Slurm reason: ([A-Za-z0-9_ .-]+)\))?")
_NO_CAPACITY = re.compile(r"No capacity currently available in Slurm partition "
                          r"'([A-Za-z0-9_.-]+)'(?: to start [^\s]+)?(?: \(([A-Za-z0-9_ .-]+)\))?")
_UNABLE = re.compile(r"Unable to start login pod")


def device_login_url(text: str) -> str | None:
    """The first https URL in text whose host is cilogon.org or under it, rebuilt from its
    parsed parts; None when there is none. The URL must be a whole word of the text, and one
    with a user part, a port, a fragment or other characters than a device-code link needs is
    refused, never shortened."""
    for match in _URL.finditer(text):
        candidate = match.group(0).rstrip(".,;:)")
        try:
            parts = urlsplit(candidate)
            port = parts.port
        except ValueError:
            continue
        host = (parts.hostname or "").lower()
        if (parts.scheme != "https" or parts.username or parts.password or port is not None
                or parts.fragment or not any(host == d or host.endswith("." + d)
                                             for d in DEVICE_LOGIN_DOMAINS)
                or not _SAFE_PATH.fullmatch(parts.path) or not _SAFE_QUERY.fullmatch(parts.query)):
            continue
        return urlunsplit(("https", host, parts.path or "/", parts.query, ""))
    return None


@dataclass(frozen=True)
class LoginPod:
    state: Literal["waiting", "unavailable"]
    partition: str | None
    reason: str | None

    def message(self, host: str) -> str:
        where = f"Slurm partition '{self.partition}'" if self.partition else "Slurm"
        because = f" (Slurm reason: {self.reason})" if self.reason else ""
        if self.state == "waiting":
            return (f"Signed in. {host} is waiting for login pod capacity in {where}{because}. "
                    "The login goes on by itself once Slurm starts the pod, which can take "
                    "minutes; jobs already on the cluster keep running.")
        return (f"Your sign-in to {host} worked, but there is no login pod capacity now: no "
                f"capacity is available in {where}{because}. This is not a problem with your "
                "password or code. Connect again in a few minutes.")


def login_pod_state(text: str) -> LoginPod | None:
    """The login pod's state that the login's messages report: unavailable once they say there
    is no capacity or the pod could not start, waiting while they say it waits; None when they
    say nothing about a login pod."""
    if (match := _NO_CAPACITY.search(text)) is not None:
        return LoginPod("unavailable", match.group(1), match.group(2))
    if _UNABLE.search(text):
        waiting = _WAITING.search(text)
        return LoginPod("unavailable", waiting.group(1) if waiting else None,
                        waiting.group(2) if waiting else None)
    if (match := _WAITING.search(text)) is not None:
        return LoginPod("waiting", match.group(1), match.group(2))
    return None
