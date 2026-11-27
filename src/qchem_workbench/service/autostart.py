"""Starting the workbench service automatically (spec section 3).

The researcher chooses the mode (a project rule: the user chooses, with each choice's caveats
stated):
- "login" (the default, no administrator rights): a value under HKEY_CURRENT_USER\\Software\\
  Microsoft\\Windows\\CurrentVersion\\Run that runs pythonw.exe, which opens no console window;
  a macOS LaunchAgent with RunAtLoad and KeepAlive on failure; a systemd user unit with
  Restart=on-failure.
- "boot" (administrator rights): a Windows scheduled task with a boot trigger that runs as the
  researcher with the S4U logon type; a macOS LaunchDaemon with UserName set to the researcher;
  a systemd system unit with User= set to the researcher. On Windows and macOS, Docker Desktop
  starts only when someone logs in, so jobs wait, shown as "target unavailable", until then.
"""

import os
import plistlib
import shlex
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

from ..core.processes import hidden_window_options
from .home import Home

LABEL = "qchem-workbench.service"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "qchem-workbench"
UNIT = "qchem-workbench.service"
TASK = "qchem-workbench"
ADMIN_HINT = ("this needs administrator rights: run it from an administrator terminal on "
              "Windows, or with sudo on macOS and Linux")
BOOT_CAVEAT = {
    "win32": "Starting at boot needs administrator rights. Docker Desktop starts only when "
             "someone logs in, so jobs wait, shown as \"target unavailable\", until then. "
             "A boot task runs without a stored password, so it probably cannot read the "
             "SMTP password from Windows Credential Manager, and email notifications may "
             "fail; desktop notifications need a login.",
    "darwin": "Starting at boot needs administrator rights. Docker Desktop starts only when "
              "someone logs in, so jobs wait, shown as \"target unavailable\", until then.",
    "linux": "Starting at boot needs administrator rights. With Docker Engine, which runs as a "
             "system service, jobs also run before anyone logs in.",
}
UNIT_TEMPLATE = """[Unit]
Description=qchem-workbench background service (working name)

[Service]
ExecStart={command}
Restart=on-failure
RestartSec=10
RestartPreventExitStatus=3

[Install]
WantedBy=default.target
"""
SYSTEM_UNIT_TEMPLATE = """[Unit]
Description=qchem-workbench background service (working name)
After=network-online.target docker.service

[Service]
User={user}
ExecStart={command}
Restart=on-failure
RestartSec=10
RestartPreventExitStatus=3

[Install]
WantedBy=multi-user.target
"""
TASK_TEMPLATE = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>qchem-workbench background service (working name)</Description>
  </RegistrationInfo>
  <Triggers>
    <BootTrigger><Enabled>true</Enabled></BootTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{user}</UserId>
      <LogonType>S4U</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <RestartOnFailure><Interval>PT1M</Interval><Count>999</Count></RestartOnFailure>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{command}</Command>
      <Arguments>{arguments}</Arguments>
    </Exec>
  </Actions>
</Task>
"""


class AutostartError(RuntimeError):
    """A command that installs or removes autostart failed."""


def current_user() -> str:
    """The account the service runs as, as autostart names it in a scheduled task or a unit."""
    return os.environ.get("USER") or os.environ.get("USERNAME") or Path.home().name


def is_elevated() -> bool:
    """Whether this process has administrator rights on Windows. On macOS and Linux the service
    never runs as root (qcw service install refuses it), so this is False there."""
    if os.name != "nt":
        return False
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


@dataclass(frozen=True)
class AutostartPlan:
    platform: str
    action: str
    mode: str
    description: str
    write: dict[Path, str] = field(default_factory=dict)
    remove: tuple[Path, ...] = ()
    commands: tuple[tuple[str, ...], ...] = ()
    optional_commands: tuple[tuple[str, ...], ...] = ()  # run first; a failure is ignored
    registry_set: tuple[str, str] | None = None
    registry_delete: str | None = None
    needs_admin: bool = False

    @property
    def starts_now(self) -> bool:
        """Whether applying the plan starts the managed service at once (launchctl bootstrap,
        systemctl enable --now, schtasks /Run). The Windows Run value starts it only at the
        next login."""
        return self.action == "install" and (self.platform != "win32" or self.mode == "boot")


def windows_python(python: Path) -> Path:
    pythonw = Path(python).with_name("pythonw.exe")
    return pythonw if pythonw.exists() else Path(python)


def service_command(python: Path, home: Home | None, *, managed: bool = False) -> list[str]:
    """The command that runs the service. A managed command, which autostart runs, adds
    --if-not-running: when another service already holds the data folder, such as one that a
    command started, it exits 0 instead of 3, so launchd and systemd do not restart it every
    10 seconds."""
    command = [str(python), "-m", "qchem_workbench.service", "run"]
    if home is not None:
        command += ["--home", str(home.root)]
    if managed:
        command.append("--if-not-running")
    return command


def _plist(user_home: Path) -> Path:
    return user_home / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def _daemon(system_root: Path) -> Path:
    return system_root / "Library" / "LaunchDaemons" / f"{LABEL}.plist"


def _unit(user_home: Path) -> Path:
    return user_home / ".config" / "systemd" / "user" / UNIT


def _system_unit(system_root: Path) -> Path:
    return system_root / "etc" / "systemd" / "system" / UNIT


def _task_xml(home: Home) -> Path:
    return home.root / "boot-task.xml"


def _platform(platform: str) -> str:
    if platform in ("win32", "darwin"):
        return platform
    if platform.startswith("linux"):
        return "linux"
    raise AutostartError(f"starting the service automatically is not supported on {platform}")


def plan_install(platform: str, *, python: Path, home: Home, user_home: Path,
                 uid: int | None = None, user: str | None = None, mode: str = "login",
                 system_root: Path = Path("/")) -> AutostartPlan:
    platform = _platform(platform)
    if mode == "boot":
        return _plan_boot_install(platform, python=python, home=home, user=user or "",
                                  system_root=system_root)
    if mode != "login":
        raise AutostartError(f"the start mode must be login or boot, not {mode!r}")
    if platform == "win32":
        value = subprocess.list2cmdline(service_command(windows_python(python), home,
                                                        managed=True))
        return AutostartPlan("win32", "install", "login",
                             f"The service starts when you log in to Windows (registry value "
                             f"{RUN_VALUE} under HKEY_CURRENT_USER\\{RUN_KEY}).",
                             registry_set=(RUN_VALUE, value))
    if platform == "darwin":
        path = _plist(user_home)
        agent = {"Label": LABEL,
                 "ProgramArguments": service_command(python, home, managed=True),
                 "RunAtLoad": True, "KeepAlive": {"SuccessfulExit": False},
                 "ProcessType": "Background",
                 "StandardOutPath": str(home.logs / "launchd.log"),
                 "StandardErrorPath": str(home.logs / "launchd.log")}
        domain = f"gui/{uid}"
        return AutostartPlan("darwin", "install", "login",
                             f"The service starts when you log in to macOS (LaunchAgent {path}).",
                             write={path: plistlib.dumps(agent).decode("utf-8")},
                             optional_commands=(("launchctl", "bootout", f"{domain}/{LABEL}"),),
                             commands=(("launchctl", "bootstrap", domain, str(path)),))
    path = _unit(user_home)
    return AutostartPlan("linux", "install", "login",
                         f"The service starts when you log in (systemd user unit {path}).",
                         write={path: UNIT_TEMPLATE.format(
                             command=shlex.join(service_command(python, home,
                                                                managed=True)))},
                         commands=(("systemctl", "--user", "daemon-reload"),
                                   ("systemctl", "--user", "enable", "--now", UNIT)))


def _plan_boot_install(platform: str, *, python: Path, home: Home, user: str,
                       system_root: Path) -> AutostartPlan:
    caveat = BOOT_CAVEAT[platform]
    if platform == "win32":
        command = service_command(windows_python(python), home, managed=True)
        xml = TASK_TEMPLATE.format(user=escape(user), command=escape(command[0]),
                                   arguments=escape(subprocess.list2cmdline(command[1:])))
        path = _task_xml(home)
        return AutostartPlan("win32", "install", "boot",
                             f"The service starts when Windows starts, as {user} (scheduled task "
                             f"{TASK}). {caveat}", write={path: xml},
                             # /Run starts the task now, so the managed service takes over
                             # from one that a command started.
                             commands=(("schtasks", "/Create", "/TN", TASK, "/XML", str(path),
                                        "/F"), ("schtasks", "/Run", "/TN", TASK)),
                             needs_admin=True)
    if platform == "darwin":
        path = _daemon(system_root)
        daemon = {"Label": LABEL, "UserName": user,
                  "ProgramArguments": service_command(python, home, managed=True),
                  "RunAtLoad": True,
                  "KeepAlive": {"SuccessfulExit": False},
                  "StandardOutPath": str(home.logs / "launchd.log"),
                  "StandardErrorPath": str(home.logs / "launchd.log")}
        return AutostartPlan("darwin", "install", "boot",
                             f"The service starts when macOS starts, as {user} (LaunchDaemon "
                             f"{path}). {caveat}",
                             write={path: plistlib.dumps(daemon).decode("utf-8")},
                             optional_commands=(("launchctl", "bootout", f"system/{LABEL}"),),
                             commands=(("launchctl", "bootstrap", "system", str(path)),),
                             needs_admin=True)
    path = _system_unit(system_root)
    unit = SYSTEM_UNIT_TEMPLATE.format(user=user,
                                       command=shlex.join(service_command(python, home,
                                                                          managed=True)))
    return AutostartPlan("linux", "install", "boot",
                         f"The service starts when the computer starts, as {user} (systemd "
                         f"system unit {path}). {caveat}", write={path: unit},
                         commands=(("systemctl", "daemon-reload"),
                                   ("systemctl", "enable", "--now", UNIT)), needs_admin=True)


def plan_uninstall(platform: str, *, home: Home, user_home: Path, uid: int | None = None,
                   mode: str = "login", system_root: Path = Path("/")) -> AutostartPlan:
    platform = _platform(platform)
    done = "The service no longer starts automatically."
    if mode == "boot":
        if platform == "win32":
            return AutostartPlan("win32", "uninstall", "boot", done,
                                 commands=(("schtasks", "/Delete", "/TN", TASK, "/F"),),
                                 remove=(_task_xml(home),), needs_admin=True)
        if platform == "darwin":
            return AutostartPlan("darwin", "uninstall", "boot", done,
                                 optional_commands=(("launchctl", "bootout", f"system/{LABEL}"),),
                                 remove=(_daemon(system_root),), needs_admin=True)
        return AutostartPlan("linux", "uninstall", "boot", done,
                             optional_commands=(("systemctl", "disable", "--now", UNIT),),
                             remove=(_system_unit(system_root),),
                             commands=(("systemctl", "daemon-reload"),), needs_admin=True)
    if platform == "win32":
        return AutostartPlan("win32", "uninstall", "login", done, registry_delete=RUN_VALUE)
    if platform == "darwin":
        return AutostartPlan("darwin", "uninstall", "login", done,
                             optional_commands=(("launchctl", "bootout", f"gui/{uid}/{LABEL}"),),
                             remove=(_plist(user_home),))
    return AutostartPlan("linux", "uninstall", "login", done,
                         optional_commands=(("systemctl", "--user", "disable", "--now", UNIT),),
                         remove=(_unit(user_home),),
                         commands=(("systemctl", "--user", "daemon-reload"),))


class WindowsRunKey:
    def set(self, name: str, value: str) -> None:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)

    def delete(self, name: str) -> None:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            try:
                winreg.DeleteValue(key, name)
            except FileNotFoundError:
                pass

    def get(self, name: str) -> str | None:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            try:
                return winreg.QueryValueEx(key, name)[0]
            except FileNotFoundError:
                return None


def apply_plan(plan: AutostartPlan, *, runner=subprocess.run, registry=None) -> None:
    hint = f"; {ADMIN_HINT}" if plan.needs_admin else ""
    try:
        for path, content in plan.write.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            # schtasks reads a task definition as UTF-16, as its XML declaration states.
            path.write_text(content, encoding="utf-16" if path.suffix == ".xml" else "utf-8")
        if plan.registry_set is not None or plan.registry_delete is not None:
            registry = registry or WindowsRunKey()
            if plan.registry_set is not None:
                registry.set(*plan.registry_set)
            if plan.registry_delete is not None:
                registry.delete(plan.registry_delete)
        for command in plan.optional_commands:
            runner(list(command), capture_output=True, text=True, check=False,
                   **hidden_window_options())
        for path in plan.remove:
            path.unlink(missing_ok=True)
    except PermissionError as exc:
        raise AutostartError(f"could not change {exc.filename or 'a system file'}: "
                             f"{exc.strerror}{hint}") from exc
    for command in plan.commands:
        done = runner(list(command), capture_output=True, text=True, check=False,
                      **hidden_window_options())
        if done.returncode != 0:
            raise AutostartError(f"{' '.join(command)} failed: {done.stderr.strip()}{hint}")
