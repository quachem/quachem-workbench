"""The local account name that asyncssh needs before it connects.

asyncssh 2.24.1 calls getpass.getuser() for every connection, before it reads any option
(asyncssh/connection.py, SSHClientConnectionOptions.prepare), and raises ValueError("Unknown
local username ...") when it fails. It uses the name as the default login name, for the %u and
%l expansions of ~/.ssh/config, and for host-based authentication, and it has no option that
supplies it. The workbench always passes the login name from the target's settings, so the
local name matters only for those expansions. getpass.getuser() reads LOGNAME, USER, LNAME and
USERNAME and then the account database, so it fails for an account without a passwd entry and
without those variables, such as uid 1000 in a container (docs/decisions.md, "Logging in from
an account without a name").
"""

import getpass
import logging
import os

log = logging.getLogger("qchem_workbench.remote")


def fallback_name() -> str:
    """The name used when the account has none: "uid<number>" on POSIX, "qcw" elsewhere."""
    getuid = getattr(os, "getuid", None)
    return f"uid{getuid()}" if getuid is not None else "qcw"


def ensure_local_user_name() -> str:
    """The local account name, as getpass.getuser() gives it. When it gives none, set LOGNAME
    in this process to fallback_name(), which getpass.getuser() then reads first, so asyncssh
    can connect, and log it once. Other processes are not changed."""
    try:
        return getpass.getuser()
    except Exception:  # KeyError (Python 3.12) or OSError (3.13) for an account without a name
        name = fallback_name()
        os.environ["LOGNAME"] = name
        log.info("this account has no user name (no passwd entry and none of LOGNAME, USER, "
                 "LNAME or USERNAME set), so the workbench set LOGNAME=%s for its SSH logins",
                 name)
        return name
