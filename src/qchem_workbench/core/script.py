"""A script job: the researcher's own PySCF script, its input files and its limits.

The limits are provisional. They are chosen to fit the HTTP API's 16 MB request limit with
the script and its inputs sent as base64 text."""

import hashlib
import re
from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .errors import InputError
from .setting import ResolvedSetting

SCRIPT_MAX_BYTES = 256 * 1024
INPUTS_MAX_FILES = 20
INPUTS_MAX_BYTES = 10 * 1024 * 1024
FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
# The job folder holds the molecule as these files, so an input cannot take their names.
RESERVED_INPUT_NAMES = frozenset({"structure.xyz", "structure.json"})
DEFAULT_TIME_LIMIT_MINUTES = 1440  # provisional: a safety stop, not a measured figure
MAX_TIME_LIMIT_MINUTES = 10080

_NAME_RULE = ("1 to 100 letters, digits, '.', '_' or '-', starting with a letter or digit")
_USER = "Set in the job input"
_DEFAULT_SOURCE = ("Workbench default: a safety stop for a script that does not end, not a "
                   "measured figure; provisional")


def _script_name_problem(name: str) -> str | None:
    if FILE_NAME.fullmatch(name) is None or not name.endswith(".py"):
        return f"the script name {name!r} must be {_NAME_RULE}, and end in .py"
    return None


def _input_name_problem(name: str) -> str | None:
    if FILE_NAME.fullmatch(name) is None:
        return f"the input file name {name!r} must be {_NAME_RULE}"
    if name in RESERVED_INPUT_NAMES:
        return (f"an input file cannot be called {name}, because the job folder holds the "
                "molecule under that name")
    return None


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ScriptRequest(BaseModel):
    """The [script] table of a job input."""

    model_config = ConfigDict(extra="forbid")

    file: str
    inputs: list[str] = Field(default_factory=list, max_length=INPUTS_MAX_FILES)
    device: Literal["cpu", "gpu"] = "cpu"
    time_limit_minutes: int | None = Field(default=None, ge=1, le=MAX_TIME_LIMIT_MINUTES)


class ScriptInput(BaseModel):
    """One input file of a script job, recorded by its size and hash."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    bytes: int = Field(ge=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @field_validator("name")
    @classmethod
    def _plain_name(cls, name: str) -> str:
        if problem := _input_name_problem(name):
            raise ValueError(problem)
        return name


class ScriptJob(BaseModel):
    """A resolved script job: the script text and hash, its inputs, the device and the time
    limit. A job record stores it, and the runner runs it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    text: str
    sha256: str
    inputs: tuple[ScriptInput, ...] = ()
    device: Literal["cpu", "gpu"]
    time_limit_minutes: ResolvedSetting

    @field_validator("name")
    @classmethod
    def _plain_name(cls, name: str) -> str:
        if problem := _script_name_problem(name):
            raise ValueError(problem)
        return name

    @field_validator("time_limit_minutes")
    @classmethod
    def _limit_in_range(cls, setting: ResolvedSetting) -> ResolvedSetting:
        value = setting.value
        if (not isinstance(value, int) or isinstance(value, bool)
                or not 1 <= value <= MAX_TIME_LIMIT_MINUTES):
            raise ValueError(f"the time limit must be a whole number of minutes from 1 to "
                             f"{MAX_TIME_LIMIT_MINUTES}")
        return setting

    @model_validator(mode="after")
    def _hash_matches(self) -> "ScriptJob":
        if sha256_hex(self.text.encode("utf-8")) != self.sha256:
            raise ValueError(f"the script's SHA-256 does not match the text of {self.name}")
        names = [i.name for i in self.inputs]
        if len(set(names)) != len(names):
            raise ValueError("an input file is recorded twice")
        return self


def resolve_script(request: ScriptRequest, script_text: str,
                   inputs: Mapping[str, bytes]) -> ScriptJob:
    """Check the script and its inputs against the limits and record each with its size and
    SHA-256. `inputs` holds the bytes of every file the [script] table names, and only those."""
    if problem := _script_name_problem(request.file):
        raise InputError(problem)
    script_bytes = script_text.encode("utf-8")
    if len(script_bytes) > SCRIPT_MAX_BYTES:
        raise InputError(f"the script {request.file} is {len(script_bytes)} bytes, and a script "
                         "holds at most 256 KiB (262144 bytes)")
    if len(request.inputs) > INPUTS_MAX_FILES:
        raise InputError(f"the [script] table names {len(request.inputs)} input files, and a "
                         f"script job takes at most {INPUTS_MAX_FILES} input files")
    seen: set[str] = set()
    for name in request.inputs:
        if problem := _input_name_problem(name):
            raise InputError(problem)
        if name in seen:
            raise InputError(f"the input file {name} is named twice in the [script] table")
        seen.add(name)
        if name not in inputs:
            raise InputError(f"the input file {name} is named in the [script] table but was "
                             "not found or not sent")
    extra = sorted(set(inputs) - seen)
    if extra:
        raise InputError(f"the input file {extra[0]} was sent, but the [script] table does not "
                         "name it in inputs")
    total = sum(len(inputs[name]) for name in request.inputs)
    if total > INPUTS_MAX_BYTES:
        raise InputError(f"the input files come to {total} bytes together, and a script job "
                         "takes at most 10 MiB (10485760 bytes) of inputs")
    if request.time_limit_minutes is not None:
        limit = ResolvedSetting(value=request.time_limit_minutes, origin="user", source=_USER,
                                provisional=False)
    else:
        limit = ResolvedSetting(value=DEFAULT_TIME_LIMIT_MINUTES, origin="default",
                                source=_DEFAULT_SOURCE, provisional=True)
    return ScriptJob(
        name=request.file,
        text=script_text,
        sha256=sha256_hex(script_bytes),
        inputs=tuple(ScriptInput(name=name, bytes=len(inputs[name]),
                                 sha256=sha256_hex(inputs[name])) for name in request.inputs),
        device=request.device,
        time_limit_minutes=limit,
    )
