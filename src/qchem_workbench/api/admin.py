"""The route that changes how the service starts on the researcher's computer (spec section 4,
Scheduling: the service "starts with the computer"). It changes more than a setting, so only a
browser session may call it; the command line has `qcw service install` and `qcw service
uninstall` for the same change, and this route uses the same plans (service/autostart.py) and
records the change in the same way (kind "settings", with the route and the actor).

The service runs as the researcher and never as root. Starting at boot needs administrator
rights, so the route does not attempt it on macOS and Linux, and on Windows only when the service
itself was started with administrator rights; otherwise it answers 409 with the command to run in
the researcher's own terminal, where sudo or the administrator prompt asks for the password. The
route never asks for or accepts a password.

Compute targets on other machines (SSH and Slurm) are not handled here: Plan 3 owns their routes,
the login prompts and the connections (its Task 13).
"""

import logging
import os
import sys
import threading
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from ..service.audit import record_change
from ..service.autostart import (
    BOOT_CAVEAT,
    AutostartError,
    AutostartPlan,
    apply_plan,
    current_user,
    is_elevated,
    plan_install,
    plan_uninstall,
)
from ..service.settings import Settings
from .app import Browser, Ctx, Who, browser_errors, errors

log = logging.getLogger("qchem_workbench.service")
router = APIRouter(prefix="/api/v1")

StartMode = Literal["none", "login", "boot"]
START_MODE_HELP = {
    "none": "The service starts when a command or the workbench window needs it, and stops when "
            "the computer restarts.",
    "login": "The service starts when you log in. No administrator rights are needed.",
}
# The command that sets the boot mode, run in the researcher's own terminal.
BOOT_COMMANDS = {
    "win32": "qcw service install --at-boot, run in an administrator terminal",
    "darwin": "sudo qcw service install --at-boot",
    "linux": "sudo qcw service install --at-boot",
}
_CHANGING = threading.Lock()


def _platform() -> str:
    return sys.platform


def _key(platform: str) -> str:
    return "win32" if platform == "win32" else "darwin" if platform == "darwin" else "linux"


def _boot_here(platform: str) -> bool:
    """Whether this service can install or remove the boot mode itself."""
    return platform == "win32" and is_elevated()


class StartModeOut(BaseModel):
    mode: StartMode
    help: dict[str, str]
    boot_can_be_set_here: bool
    boot_command: str


class StartModeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: StartMode


@router.get("/service/start-mode", response_model=StartModeOut, responses=errors(validates=False))
def show_start_mode(ctx: Ctx, who: Who) -> StartModeOut:
    platform = _platform()
    key = _key(platform)
    return StartModeOut(
        mode=ctx.settings.load().start_mode,
        help={**START_MODE_HELP, "boot": BOOT_CAVEAT[key]},
        boot_can_be_set_here=_boot_here(platform), boot_command=BOOT_COMMANDS[key])


def _refuse_boot(platform: str, action: str) -> AutostartError:
    command = BOOT_COMMANDS[_key(platform)].replace("install", action)
    return AutostartError(
        f"Changing the boot start needs administrator rights, which the workbench service does "
        f"not have. Run this in your own terminal, where it asks for your password itself "
        f"(this window never asks for a password): {command}")


def _roll_back(ctx, platform: str, tried: list[AutostartPlan], previous: str, common: dict,
               settings_written: bool) -> None:
    """Undo, as far as the system allows, what a failed change did: apply the opposite of every
    plan that was started, last first, and write the previous mode back. A step that cannot be
    undone is logged, and the original error is still the one the caller gets."""
    for plan in reversed(tried):
        try:
            if plan.action == "install":
                undo = plan_uninstall(platform, mode=plan.mode, **common)
            else:
                undo = plan_install(platform, python=Path(sys.executable), user=current_user(),
                                    mode=plan.mode, **common)
            apply_plan(undo)
        except Exception:
            log.exception("could not undo the %s of the %s start after a failed change; check "
                          "how the service starts with qcw settings show", plan.action, plan.mode)
    if settings_written:
        try:
            ctx.settings.update(start_mode=previous)
        except Exception:
            log.exception("could not write the previous start mode %s back to the settings",
                          previous)


@router.put("/service/start-mode", response_model=Settings, responses=browser_errors(409, 413, 507))
def set_start_mode(body: StartModeIn, ctx: Ctx, who: Browser) -> Settings:
    """Install or remove the service's autostart entry, as `qcw service install` and
    `qcw service uninstall` do, and record the mode. The running service keeps running; the
    managed one starts at the next login or boot (and exits at once if one is already running).
    409 with the command to run in your own terminal when the change needs administrator rights,
    and with the failed command's message when the system refuses the change."""
    platform = _platform()
    with _CHANGING:
        current = ctx.settings.load().start_mode
        if body.mode == current:
            return ctx.settings.load()
        common = {"home": ctx.home, "user_home": Path.home(),
                  "uid": os.getuid() if hasattr(os, "getuid") else None}
        plans: list[AutostartPlan] = []
        # The new start goes in before the old one is removed, so a failure in between leaves a
        # start that works (a second one exits at once when another service holds the data folder).
        if body.mode != "none":
            plans.append(plan_install(platform, python=Path(sys.executable), user=current_user(),
                                      mode=body.mode, **common))
        if current != "none":
            plans.append(plan_uninstall(platform, mode=current, **common))
        for plan in plans:
            if plan.needs_admin and not _boot_here(platform):
                raise _refuse_boot(platform, plan.action)
        tried: list[AutostartPlan] = []
        settings_written = False
        try:
            for plan in plans:
                tried.append(plan)
                apply_plan(plan)
            settings = ctx.settings.update(start_mode=body.mode)
            settings_written = True
            record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="settings",
                          data={"start_mode": body.mode})
            return settings
        except BaseException:
            # No half-applied change is left behind: the entries this request touched go back to
            # the previous mode, and so does the setting when it was already written.
            _roll_back(ctx, platform, tried, current, common, settings_written)
            raise


def add_handlers(app: FastAPI) -> None:
    """An autostart change that cannot be made is 409: the operation is not possible now, and the
    message says why and what to run."""
    async def autostart(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=409)

    app.add_exception_handler(AutostartError, autostart)
