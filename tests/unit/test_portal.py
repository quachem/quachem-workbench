"""Reaching a cluster through its Open OnDemand website (remote/portals, portal_session.py and
cli/portal_cmds.py). The portal's terminal is a real shell on this computer here;
tests/slurm_cluster/test_portal.py uses a real portal."""

import asyncio
import base64
import contextlib
import io
import os
import sys
from datetime import date
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from qchem_workbench.cli import main as cli
from qchem_workbench.cli.common import EXIT_INPUT
from qchem_workbench.jobs.targets import TargetConfig
from qchem_workbench.remote.portal_browser import PortalError
from qchem_workbench.remote.portal_session import FOLDER, Answer, PortalSession
from qchem_workbench.remote.portals import (
    Checked,
    choose,
    descriptions,
    origin_of,
    read_description,
    write_description,
)
from qchem_workbench.remote.session import (
    CommandTimedOut,
    Endpoint,
    OutputTooLarge,
    SessionClosed,
)

posix = pytest.mark.skipif(sys.platform == "win32", reason="needs a pseudo-terminal")


# The descriptions ---------------------------------------------------------------------------


@pytest.mark.parametrize("version", ["3.1.16", "4.0.11", "4.1.7", "4.2.6"])
def test_a_tested_portal_version_is_known(version):
    assert choose(version)[1] is True


def test_a_newer_portal_version_gets_the_newest_description_and_is_not_called_known():
    description, known = choose("9.1.0")
    assert (description, known) == (descriptions()[0], False)


def test_no_version_has_two_descriptions():
    listed = [series for d in descriptions() for series in d.versions]
    assert len(listed) == len(set(listed))


def test_a_saved_description_reads_back_the_same():
    given = descriptions()[0].model_copy(update={
        "checked": Checked(on=date(2027, 1, 2), version="4.3.1", quachem="0.13.0")})
    assert read_description(write_description(given)) == given


@pytest.mark.parametrize("path", ["https://elsewhere.example/x", "//elsewhere.example/x",
                                  "/pun/../../x", "pun/sys/dashboard"])
def test_a_description_cannot_name_a_page_outside_the_portal(path):
    text = write_description(descriptions()[0]).replace('"/pun/sys/dashboard"', f'"{path}"')
    with pytest.raises(ValidationError):
        read_description(text)


@pytest.mark.parametrize("url", ["http://ondemand.example.edu", "ondemand.example.edu",
                                 "https://me:secret@ondemand.example.edu", "file:///etc/passwd"])
def test_a_portal_address_without_https_or_with_a_password_is_refused(url):
    with pytest.raises(ValueError):
        origin_of(url)


def test_a_portal_address_keeps_only_its_scheme_and_host():
    assert origin_of("https://ondemand.example.edu/pun/sys/dashboard?x=1"
                     ) == "https://ondemand.example.edu"


# The settings -------------------------------------------------------------------------------


def _target(**remote):
    return TargetConfig.model_validate({
        "name": "hpc", "kind": "slurm", "cpus_per_job": 4, "remote": {
            "host": "ondemand.example.edu", "username": "ada", "remote_root": "/home/ada/qcw",
            "slurm": {}, **remote}})


@pytest.mark.parametrize("remote", [
    {"connection": "portal"},
    {"portal_url": "https://ondemand.example.edu"},
    {"portal_description": "/home/ada/ondemand.toml"},
    {"connection": "portal", "portal_url": "https://ondemand.example.edu",
     "automation": {"host": "auto.example.edu", "identity_file": "/k"}}])
def test_portal_settings_that_do_not_fit_together_are_refused(remote):
    with pytest.raises(ValidationError):
        _target(**remote)


def test_a_portal_target_is_accepted():
    remote = _target(connection="portal", portal_url="https://ondemand.example.edu/").remote
    assert remote.portal_url == "https://ondemand.example.edu"


# One command's answer -----------------------------------------------------------------------


@pytest.mark.parametrize("size", [1, 7, 4096])
def test_an_answer_is_read_from_terminal_text_in_pieces_of_any_size(size):
    output = bytes(range(256)) * 3
    text = ("welcome\r\n\x1b[?2004hQCW-BEGIN-other\r\nQCW-BEGIN-m1\r\n"
            + base64.encodebytes(output).decode().replace("\n", "\r\n")
            + "\r\nQCW-STOP-m1:4:" + base64.b64encode("é failed".encode()).decode() + "\r\n")
    got = bytearray()
    answer = Answer("m1", got.extend)
    ended = [answer.feed(text[i:i + size]) for i in range(0, len(text), size)]
    assert (bytes(got), answer.exit_status, answer.errors.decode()) == (output, 4, "é failed")
    assert ended.index(True) == len(ended) - 1


# The session, with a real shell -------------------------------------------------------------


class ShellBrowser:
    """A portal whose terminal is a shell on this computer, with a home folder of its own."""

    version, known_version, description = "4.2.6", True, None

    def __init__(self, home, program=("/bin/bash", "--norc")):
        self.home, self.program = home, program
        self.opened, self.sent, self.closed = 0, [], False

    async def sign_in(self, fill=None):
        pass

    async def upload(self, folder, name, data):
        assert folder == f"{self.home}/{FOLDER}"
        with open(f"{folder}/{name}", "wb") as f:
            f.write(data)

    async def open_terminal(self, on_data, on_close):
        import pty

        self.opened += 1
        main, side = pty.openpty()
        process = await asyncio.create_subprocess_exec(
            *self.program, stdin=side, stdout=side, stderr=side, start_new_session=True,
            env={"HOME": str(self.home), "PATH": os.environ["PATH"], "TERM": "xterm-256color"})
        os.close(side)
        return ShellTerminal(self, main, process, on_data, on_close)

    async def close(self):
        self.closed = True


class ShellTerminal:
    def __init__(self, browser, main, process, on_data, on_close):
        self.browser, self.main, self.process = browser, main, process
        self.on_data, self.on_close = on_data, on_close
        asyncio.get_running_loop().add_reader(main, self._read)

    def _read(self):
        try:
            data = os.read(self.main, 65536)
        except OSError:
            data = b""
        if data:
            self.on_data(data.decode("utf-8", errors="replace"))
        else:
            asyncio.get_running_loop().remove_reader(self.main)
            self.on_close("")

    async def send(self, text):
        self.browser.sent.append(text)
        data = text.encode()
        while data:
            data = data[os.write(self.main, data[:512]):]
            await asyncio.sleep(0)

    async def close(self):
        asyncio.get_running_loop().remove_reader(self.main)
        with contextlib.suppress(ProcessLookupError):
            os.killpg(self.process.pid, 9)
        await self.process.wait()
        os.close(self.main)


def _session(browser, user=None):
    if user is None:
        import getpass

        user = getpass.getuser()
    return PortalSession("hpc", Endpoint("ondemand.example.edu", 443, user),
                         "https://ondemand.example.edu", browser=browser)


def _with_session(home, use, **kwargs):
    async def main():
        session = _session(ShellBrowser(home, **kwargs))
        await session.open("interface")
        try:
            return await use(session)
        finally:
            await session.close()
    return asyncio.run(asyncio.wait_for(main(), 60))


@posix
def test_a_command_returns_its_output_error_text_and_exit_status(tmp_path):
    async def use(session):
        return await session.run("printf 'a\\0b'; echo é >&2; exit 3", timeout=20)
    result = _with_session(tmp_path, use)
    assert (result.stdout, result.stderr, result.exit_status) == (b"a\0b", "é\n", 3)


@posix
def test_data_sent_to_a_command_arrives_unchanged_and_leaves_no_file(tmp_path):
    data = os.urandom(300_000)

    async def use(session):
        return await session.upload("cat", data, idle_seconds=20)
    assert _with_session(tmp_path, use).stdout == data
    assert os.listdir(tmp_path / FOLDER) == []


@posix
def test_a_command_past_its_time_limit_is_stopped_and_the_next_one_works(tmp_path):
    async def use(session):
        with pytest.raises(CommandTimedOut):
            await session.run("sleep 30", timeout=0.5)
        with pytest.raises(OutputTooLarge):
            await session.stream("head -c 5000 /dev/zero", io.BytesIO(), idle_seconds=20,
                                 max_bytes=1000)
        return await session.run("echo next", timeout=20)
    assert _with_session(tmp_path, use).stdout == b"next\n"


@posix
def test_a_terminal_that_the_portal_closed_is_opened_again_for_the_next_command(tmp_path):
    async def use(session):
        with pytest.raises(SessionClosed):
            await session.run("kill -9 $PPID; sleep 5", timeout=20)
        assert session.state == "open"
        return await session.run("echo next", timeout=20), session.browser.opened
    result, opened = _with_session(tmp_path, use)
    assert (result.stdout, opened) == (b"next\n", 2)


@posix
def test_nothing_is_typed_into_a_terminal_that_asks_for_a_password(tmp_path):
    async def main():
        browser = ShellBrowser(tmp_path, ("/bin/sh", "-c", "printf \"ada's password: \"; read x"))
        session = _session(browser)
        await session.open("interface")
        return session, browser
    session, browser = asyncio.run(asyncio.wait_for(main(), 30))
    assert (session.state, browser.sent, browser.closed) == ("closed", [], True)
    assert "asks for a sign-in of its own" in session.last_error


@posix
def test_a_sign_in_as_another_user_is_refused(tmp_path):
    async def main():
        session = _session(ShellBrowser(tmp_path), user="somebody-else")
        await session.open("interface")
        return session
    session = asyncio.run(asyncio.wait_for(main(), 30))
    assert session.state == "closed" and "somebody-else" in session.last_error


def test_the_service_never_opens_a_portal_sign_in_by_itself():
    class NoBrowser:
        async def sign_in(self, fill=None):
            raise AssertionError("a sign-in window opened")

    session = _session(NoBrowser(), user="ada")
    asyncio.run(session.open("service"))
    assert (session.state, session.met_prompt) == ("closed", True)


def test_a_failed_sign_in_says_why():
    class Refusing:
        async def sign_in(self, fill=None):
            raise PortalError("The sign-in window was closed before you had signed in.")

        async def close(self):
            pass

    session = _session(Refusing(), user="ada")
    asyncio.run(session.open("interface"))
    assert session.last_error == "The sign-in window was closed before you had signed in."


# Sharing a description ----------------------------------------------------------------------


def _share(tmp_path, monkeypatch, text, *args):
    opened = []
    monkeypatch.setattr("webbrowser.open", lambda url: opened.append(url) or True)
    file = tmp_path / "mine.toml"
    file.write_text(text, encoding="utf-8")
    return CliRunner().invoke(cli.app, ["portal", "share", str(file), *args]), opened


CHECKED = descriptions()[0].model_copy(update={
    "versions": ("4.3",), "checked": Checked(on=date(2027, 1, 2), version="4.3.1",
                                             quachem="0.13.0")})


def test_a_shared_description_leaves_out_the_comments_the_researcher_wrote(tmp_path, monkeypatch):
    text = "# my cluster is hpc.example.edu\n" + write_description(CHECKED)
    result, opened = _share(tmp_path, monkeypatch, text, "--yes")
    assert result.exit_code == 0, result.output
    query = parse_qs(urlsplit(opened[0]).query)
    assert query["filename"] == ["src/qchem_workbench/remote/portals/ondemand-4.3.toml"]
    assert read_description(query["value"][0]) == CHECKED
    assert "hpc.example.edu" not in opened[0]


def test_nothing_is_shared_without_an_answer(tmp_path, monkeypatch):
    assert _share(tmp_path, monkeypatch, write_description(CHECKED))[1] == []


@pytest.mark.parametrize("more", [(), ("--actor", "agent-1")])
def test_an_unchecked_description_and_an_agent_cannot_share(tmp_path, monkeypatch, more):
    described = CHECKED if more else CHECKED.model_copy(update={"checked": None})
    result, opened = _share(tmp_path, monkeypatch, write_description(described), "--yes", *more)
    assert (result.exit_code, opened) == (EXIT_INPUT, [])


@pytest.mark.parametrize(("error", "says"), [
    ("Page.goto: net::ERR_CERT_DATE_INVALID at https://x.example.edu/pun", "is out of date"),
    ("Page.goto: net::ERR_CERT_AUTHORITY_INVALID at https://x.example.edu/pun",
     "does not trust the security certificate"),
    ("Page.goto: net::ERR_NAME_NOT_RESOLVED at https://x.example.edu/pun",
     "could not be opened: Page.goto: net::ERR_NAME_NOT_RESOLVED")])
def test_a_portal_page_that_does_not_open_says_why(error, says):
    from qchem_workbench.remote.portal_browser import cannot_open

    assert says in cannot_open("https://x.example.edu", error)
