"""The automation key and its command whitelist (spec section 3).

The key is an Ed25519 key that the workbench generates in its data folder, readable only by
the researcher. Its line in the cluster's authorized_keys carries the three restrictions the
Alliance Automation page asks for: restrict, from= (the researcher's fixed public addresses)
and command= (qcw-remote-guard, which allows exactly the commands the workbench sends to an
automation host; remote/commands.py holds the same grammar in Python).
"""

from importlib import resources
from pathlib import Path

import asyncssh

from ..storage.private import write_private_file
from .commands import GUARD, GUARD_VERSION, PROGRESS_READ_GUARD, SACCT_STEPS_GUARD

KEY_NAME = "automation_ed25519"


def guard_script() -> str:
    return (resources.files("qchem_workbench.remote") / "scripts" / GUARD).read_text(
        encoding="utf-8")


def guard_outdated_message(target: str, host: str, installed: int) -> str:
    """What the researcher reads when an automation host's guard, of version `installed` or
    older, refuses a command that this workbench's guard allows."""
    missing = []
    if installed < PROGRESS_READ_GUARD:
        missing.append("their progress is shown")
    if installed < SACCT_STEPS_GUARD:
        missing.append("a job that ran out of memory is reported as such")
    return (f"The automation host {host} of target {target} refused a command of this "
            f"workbench: its {GUARD} is older than version {GUARD_VERSION}, which this "
            f"workbench needs. Jobs are not affected, but {', and '.join(missing)}"
            f"{',' if len(missing) > 1 else ''} only while you are logged in. Reinstall the "
            f"guard while you are logged in, with: qcw targets automation guard {target} "
            "(docs/guides/alliance-automation-node.md). If the cluster's support reviewed the "
            "script, send them the new copy.")


def guard_path(root: str) -> str:
    return f"{root}/bin/{GUARD}"


def generate_automation_key(path: Path, *, comment: str = "qchem-workbench automation") -> str:
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"{path} already exists; remove it first to make a new key")
    key = asyncssh.generate_private_key("ssh-ed25519", comment=comment)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_private_file(path, key.export_private_key().decode("ascii"))
    return public_key_line(path)


def public_key_line(path: Path) -> str:
    key = asyncssh.read_private_key(Path(path))
    return key.export_public_key().decode("ascii").strip()


def fingerprint(path: Path) -> str:
    return asyncssh.read_private_key(Path(path)).get_fingerprint("sha256")


def authorized_keys_line(public_key: str, *, root: str, user: str,
                         source_addresses: tuple[str, ...]) -> str:
    return (f'restrict,from="{",".join(source_addresses)}",'
            f'command="{guard_path(root)} {root} {user}" {public_key}')
