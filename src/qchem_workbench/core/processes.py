"""The options that start a child process with no console window on Windows.

The service runs with no console window of its own: autostart and `qcw service start` run it
under pythonw.exe, and a console interpreter started by start_detached has a console with no
window. Windows gives a console program that a process without a console starts a new, visible
console window, so docker and every other console child would flash a window on the
researcher's screen at each job step. CREATE_NO_WINDOW runs the child with a console that has
no window. Every process launch in the workbench passes **hidden_window_options(), or is listed
with its reason in the invariant test
test_on_windows_no_child_process_of_the_service_opens_a_console_window.

The flag values are Microsoft's (Microsoft Learn, "Process Creation Flags"), written out here so
that the options can be built and tested on any system; subprocess defines them only on Windows.
See decisions.md, "Child processes start with no console window on Windows".
"""

import sys
from typing import Any

CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200
DETACHED_PROCESS = 0x00000008


def hidden_window_options(windows_flags: int = 0) -> dict[str, Any]:
    """Keyword arguments for subprocess.run, subprocess.Popen or
    asyncio.create_subprocess_exec. On Windows they set creationflags to CREATE_NO_WINDOW and
    any other Windows process creation flags given; on other systems they are empty, and the
    Windows flags are ignored, because creationflags is a Windows-only option. Pipes, timeouts,
    terminate() and kill() behave as they do without the flag."""
    if sys.platform == "win32":
        return {"creationflags": CREATE_NO_WINDOW | windows_flags}
    return {}
