"""The portal descriptions: one TOML file for each group of Open OnDemand versions that work the
same way. A description is data, so one that a researcher contributes cannot run anything, and
its paths can only name pages of the portal the researcher gave (Portal.url)."""

import json
import re
import tomllib
from datetime import date
from importlib import resources
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

PATH_PATTERN = r"^/[A-Za-z0-9_\-./{}]*$"  # on the portal itself: no scheme, host or query
SERIES_PATTERN = r"^\d+\.\d+$"


class _Data(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Pages(_Data):
    dashboard: str = Field(pattern=PATH_PATTERN)
    upload: str = Field(pattern=PATH_PATTERN)
    terminal: str = Field(pattern=PATH_PATTERN)

    @field_validator("*")
    @classmethod
    def _on_the_portal(cls, value: str) -> str:
        if value.startswith("//") or ".." in value.split("/"):
            raise ValueError(f"{value!r} must be a path on the portal, such as /pun/sys/dashboard")
        return value


class Find(_Data):
    version: str
    page_token: str
    terminal_token: str

    @field_validator("*")
    @classmethod
    def _one_group(cls, value: str) -> str:
        try:
            groups = re.compile(value).groups
        except re.error as exc:
            raise ValueError(f"{value!r} is not a regular expression: {exc}") from None
        if groups != 1:
            raise ValueError(f"{value!r} must have one group, around the value to find")
        return value


class Checked(_Data):
    """The run of `qcw portal check` that all of a description's steps passed. It names no
    cluster and no person."""

    on: date
    version: str = Field(pattern=r"^\d+\.\d+(\.\d+)?$")
    quachem: str = Field(pattern=r"^[0-9A-Za-z.+]{1,40}$")


class PortalDescription(_Data):
    schema_version: Literal[1]
    portal: str
    versions: tuple[str, ...] = Field(min_length=1)
    pages: Pages
    find: Find
    upload_fields: dict[str, str]
    checked: Checked | None = None

    @field_validator("versions")
    @classmethod
    def _series(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for series in value:
            if not re.fullmatch(SERIES_PATTERN, series):
                raise ValueError(f"version {series!r} must be a series such as 4.2")
        return value


def read_description(text: str) -> PortalDescription:
    return PortalDescription.model_validate(tomllib.loads(text))


def write_description(description: PortalDescription) -> str:
    """The description as a TOML file. JSON writes a string as TOML's basic strings do."""
    data = description.model_dump(mode="json", exclude_none=True)
    checked = data.get("checked")
    lines = ["# How the workbench uses an Open OnDemand portal of the versions listed below. This "
             "file holds", "# addresses and names only, never code. Every path is on the portal's "
             "own address."]
    lines += [f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in data.items()
              if not isinstance(value, dict)]
    for table in ("pages", "find", "upload_fields", *(["checked"] if checked else [])):
        lines += ["", f"[{table}]"]
        lines += [f"{key} = {value}" if (table, key) == ("checked", "on")
                  else f"{key} = {json.dumps(value, ensure_ascii=False)}"
                  for key, value in data[table].items()]
    return "\n".join(lines) + "\n"


def descriptions() -> list[PortalDescription]:
    """The descriptions in the package, the newest versions first."""
    found = [read_description(entry.read_text(encoding="utf-8"))
             for entry in resources.files(__name__).iterdir() if entry.name.endswith(".toml")]
    return sorted(found, key=lambda d: max(map(_number, d.versions)), reverse=True)


def _number(series: str) -> tuple[int, ...]:
    return tuple(int(part) for part in series.split(".")[:2])


def choose(version: str | None, *, own: Path | None = None) -> tuple[PortalDescription, bool]:
    """The description for a portal's version, and whether that version is one it lists. A version
    in no list gets the newest description, which may still work. own is the researcher's own
    description file, which is used whatever the version."""
    if own is not None:
        description = read_description(own.read_text(encoding="utf-8"))
        candidates = [description]
    else:
        candidates = descriptions()
    series = ".".join(version.split(".")[:2]) if version else None
    for description in candidates:
        if series in description.versions:
            return description, True
    return candidates[0], False


def find_value(pattern: str, html: str) -> str | None:
    match = re.search(pattern, html)
    return match.group(1) if match else None


def origin_of(url: str) -> str:
    """The scheme and host of the portal's address. Raises ValueError for an address without
    https, which would send the sign-in in the clear, unless it is this computer."""
    parts = urlsplit(url)
    host = parts.hostname
    if not host or parts.username or parts.password:
        raise ValueError(f"{url!r} is not a portal address such as https://ondemand.example.edu")
    if parts.scheme != "https" and not (parts.scheme == "http"
                                        and host in ("localhost", "127.0.0.1")):
        raise ValueError(f"the portal address {url!r} must start with https://")
    return f"{parts.scheme}://{parts.netloc}"
