# Plan 2b checks by hand

These checks cover what unit tests replace with fakes: autostart, sleep prevention, notifications and the browser sign-in. The script `docs/evidence/2026-11-25-plan-2b-scripted-checks/checks.py` did the parts that need no person, and its full output is `result.json` beside it. The rest are listed for the project lead with their commands and expected results, and none of them is claimed here.

## Done by script on 2026-11-25 (Windows 11, branch plan-2b as of 2026-11-25)

| Check | What the script ran | What it saw | Result |
|---|---|---|---|
| 1 and 7, login autostart | It first confirmed that no `qchem-workbench` Run value existed, then ran `qcw service install --json`, `reg query HKCU\Software\Microsoft\Windows\CurrentVersion\Run /v qchem-workbench`, `qcw service uninstall --json` and the same `reg query`, with `QCW_HOME` set to a temporary folder. | Install exited 0 with mode `login`. The value was `...\.venv\Scripts\pythonw.exe -m qchem_workbench.service run --home <temporary folder>`. Uninstall exited 0, and the value was then gone. | Pass |
| Start | `python -m qchem_workbench.service run --home <temporary folder> --demo` | `/api/v1/health` answered 1.09 s after the process started. | Pass |
| 3, sleep prevention as the service reports it | `qcw service status --json` before, during and after `qcw run examples/water-opt-freq.toml --target stub` | Before: "sleep is allowed: no job is queued or running". During: "the computer is kept awake (SetThreadExecutionState)". After the job: "sleep is allowed" again. | Pass (the service's own report; `powercfg /requests` still needs an administrator, below) |
| Stub run | the same `qcw run` | `status` was `completed`, `stand_in` was true, and `phase` was `gas`. | Pass |
| 6, sign-in through `qcw open`, without a browser | `qcw open --print-url --json`, then the script opened the link inside the sign-in file twice with an HTTP client. | The printed URL was the file's `file:///` URL, with no code in it. The first use answered 200 and set the `qcw_session` cookie. The sign-in file was deleted after that use. The second use answered 401 "This sign-in link is not accepted". | Pass |
| Stop | `qcw service stop --json` | The command exited 0, the service process exited 0, and `service.json` was removed. | Pass |

Desktop notifications were switched off for the script's service, because a script cannot see a banner.

## For the project lead, on the development machine

Record the date, what was seen, and pass or fail for each.

1. Run `uv run qcw service install --json`, sign out of Windows and sign in again, then run `uv run qcw service status --json`. Expected: `"running": true`, and no console window opened at sign-in.
2. Submit the r2SCAN-3c water example (about 73 s), with `uv run qcw run examples/water-opt-freq.toml`. While it runs, run `powercfg /requests` in an administrator PowerShell. Expected: a `SYSTEM` entry for the service's `pythonw.exe` or `python.exe`. After the job ends, `powercfg /requests` shows no entry for it.
3. When that job finishes, a Windows notification titled "Job finished: water" appears, at most about 5 s later, because desktop notices are gathered for 5 s.
4. Submit a job with `--start-at` two minutes ahead, put the computer to sleep for five minutes, wake it, and run `uv run qcw jobs show <id> --json`. Expected: the job started after waking, and `late_start.reason` says that the computer was asleep or the service was paused.
5. Run `uv run qcw open`. Expected: the browser opens the approvals page signed in, and the sign-in file is gone afterwards. Opening the same link again from the browser's history shows "This sign-in link is not accepted".
6. Boot mode, from an administrator terminal: run `uv run qcw service install --at-boot --json`, then `schtasks /Query /TN qchem-workbench /XML`. Expected: a task with a `BootTrigger`, the researcher's account and logon type S4U. From a non-administrator terminal, the same install command exits 5 with "this needs administrator rights".
7. Restart Windows and do not log in for five minutes. Then log in and read `logs/service.log` in the data folder. Expected: the service started before the login, and jobs were held as "target unavailable" until Docker Desktop started at the login.
8. Run `uv run qcw service uninstall --at-boot` from an administrator terminal. Expected: `schtasks /Query /TN qchem-workbench` then reports that the task does not exist. Then run `uv run qcw service uninstall` to remove the login value from check 1.

## macOS and Linux, not yet run

These are to run on those systems in both start modes. They did not run before the 0.1.0 release.

- **macOS, login mode:** run `qcw service install`, then `launchctl print gui/$(id -u)/qchem-workbench.service`. While a job runs, `pmset -g assertions` should show `PreventUserIdleSystemSleep` held by `caffeinate`, and a Notification Center banner should appear when the job ends. desktop-notifier needs a signed Python, such as the python.org installer's.
- **macOS, boot mode:** run `sudo qcw service install --at-boot`, then `launchctl print system/qchem-workbench.service`, then reboot without logging in.
- **Linux, login mode:** run `qcw service install`, then `systemctl --user status qchem-workbench.service`. While a job runs, `systemd-inhibit --list` should show `qchem-workbench` with `sleep:idle` and `block`, and a desktop notification should appear when the job ends.
- **Linux, boot mode:** run `sudo qcw service install --at-boot`, then `systemctl status qchem-workbench.service`, then reboot without logging in.
- **WSL2:** the WSL2 Ubuntu on the development machine runs systemd when `/etc/wsl.conf` enables it, so the Linux unit and inhibitor checks can also run there. Record which system ran them.
