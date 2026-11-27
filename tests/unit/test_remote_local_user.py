"""Logging in over SSH from an account that has no name: no passwd entry and none of LOGNAME,
USER, LNAME or USERNAME, as for uid 1000 in a container (remote/localuser.py)."""

import getpass
import os

import pytest
from conftest import login, ssh_target
from remote_fakes import PASSWORD

from qchem_workbench.remote import localuser


@pytest.fixture
def nameless(monkeypatch):
    """An account without a name. getpass.getuser() reads the four variables and then the
    account database; the stand-in raises as the database does for a uid without an entry."""
    for var in ("LOGNAME", "USER", "LNAME", "USERNAME"):
        monkeypatch.setenv(var, "x")  # recorded, so teardown restores the variable as it was
        monkeypatch.delenv(var)

    def getuser():
        for var in ("LOGNAME", "USER", "LNAME", "USERNAME"):
            if os.environ.get(var):
                return os.environ[var]
        raise KeyError("getpwuid(): uid not found: 1000")

    monkeypatch.setattr(getpass, "getuser", getuser)
    monkeypatch.setattr(localuser, "fallback_name", lambda: "uid1000")


def test_an_account_without_a_name_gets_the_defined_fallback_name(nameless):
    assert localuser.ensure_local_user_name() == "uid1000"
    assert os.environ["LOGNAME"] == "uid1000"


def test_an_account_with_a_name_keeps_it(monkeypatch):
    monkeypatch.setenv("LOGNAME", "ada")
    assert localuser.ensure_local_user_name() == "ada"


def test_a_login_from_an_account_without_a_name_succeeds_with_the_targets_user_name(
        nameless, hub, workstation):
    hub.set_config(ssh_target(workstation, engine="stub"))
    login(hub, "ws", {"Password: ": PASSWORD})
    assert hub.interactive_open("ws")
    assert hub.run("ws", ["mkdir", "-p", "/home/clg_test/qcw/x"], agent=False).exit_status == 0
