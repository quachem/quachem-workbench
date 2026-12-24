"""The engine images that a release records.

Each tagged release attaches engine-images.json (schema qcw.engine-images.v1), which lists one
entry per variant and architecture: the tag <ENGINE_VERSION>-<variant>, whether the image has the
GPU layer, the per-architecture manifest digest (what a pull by digest names), the image ID (the
config digest, which Docker reports and results record) and the digest of the multi-architecture
index. The workbench pulls by manifest digest and checks the pulled image's ID against the record.
"""

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from ..core.bundle import DIGEST_PATTERN

SCHEMA = "qcw.engine-images.v1"
RECORD_URL = ("https://github.com/quachem/quachem-workbench/releases/download/v{version}/"
              "engine-images.json")
VARIANTS = ("cpu", "gpu", "cpu-full", "gpu-full")
ARCHITECTURES = ("amd64", "arm64")
FROM_SOURCE = "Build from source with: qcw engine build --from-source"
TIMEOUT_SECONDS = 30.0


class ReleaseRecordError(Exception):
    """The release record is missing, unreadable or does not fit this workbench."""


@dataclass(frozen=True)
class ReleaseImage:
    repository: str
    variant: str
    arch: str
    tag: str
    gpu: bool
    manifest_digest: str
    image_id: str
    index_digest: str | None

    @property
    def pull_reference(self) -> str:
        return f"{self.repository}@{self.manifest_digest}"

    @property
    def tag_reference(self) -> str:
        return f"{self.repository}:{self.tag}"

    @property
    def platform(self) -> str:
        return f"linux/{self.arch}"


def check_record(record: Any, engine_version: str | None = None) -> dict:
    """Return the record when its schema, every image entry and (when given) its engine version
    are what this workbench expects; raise ReleaseRecordError naming the first problem."""
    if not isinstance(record, dict):
        raise ReleaseRecordError("The release record is not a JSON object.")
    if record.get("schema") != SCHEMA:
        raise ReleaseRecordError(f"The release record has schema {record.get('schema')!r}; "
                                 f"this workbench reads {SCHEMA}.")
    record_engine = record.get("engine_version")
    if not isinstance(record_engine, str) or not record_engine:
        raise ReleaseRecordError("The release record names no engine version.")
    if engine_version is not None and record_engine != engine_version:
        raise ReleaseRecordError(
            f"The release record lists images of engine version {record_engine}, and this "
            f"workbench uses engine version {engine_version}, which has no published image. "
            + FROM_SOURCE)
    if not isinstance(record.get("repository"), str) or not record["repository"]:
        raise ReleaseRecordError("The release record names no image repository.")
    images = record.get("images")
    if not isinstance(images, list) or not images:
        raise ReleaseRecordError("The release record lists no images.")
    seen = set()
    for number, entry in enumerate(images, start=1):
        _check_entry(entry, number, record_engine)
        key = (entry["arch"], entry["variant"])
        if key in seen:
            raise ReleaseRecordError(f"The release record lists the {key[1]} image for "
                                     f"{key[0]} twice.")
        seen.add(key)
    return record


def _check_entry(entry: Any, number: int, engine_version: str) -> None:
    def problem(field: str, value: Any) -> ReleaseRecordError:
        return ReleaseRecordError(f"Image {number} of the release record has {field} "
                                  f"{value!r}, which this workbench does not accept.")

    if not isinstance(entry, dict):
        raise ReleaseRecordError(f"Image {number} of the release record is not a JSON object.")
    if entry.get("variant") not in VARIANTS:
        raise problem("variant", entry.get("variant"))
    if entry.get("arch") not in ARCHITECTURES:
        raise problem("arch", entry.get("arch"))
    if entry.get("tag") != f"{engine_version}-{entry['variant']}":
        raise problem("tag", entry.get("tag"))
    if not isinstance(entry.get("gpu"), bool) or entry["gpu"] != entry["variant"].startswith(
            "gpu"):
        raise problem("gpu", entry.get("gpu"))
    for field in ("manifest_digest", "image_id"):
        value = entry.get(field)
        if not isinstance(value, str) or not DIGEST_PATTERN.fullmatch(value):
            raise problem(field, value)
    index = entry.get("index_digest")
    if index is not None and (not isinstance(index, str) or not DIGEST_PATTERN.fullmatch(index)):
        raise problem("index_digest", index)


def has_image(record: dict, arch: str, variant: str) -> bool:
    return any(e["arch"] == arch and e["variant"] == variant for e in record["images"])


def find_image(record: dict, arch: str, variant: str) -> ReleaseImage:
    """The image of one variant for one architecture, from a record check_record accepted."""
    for entry in record["images"]:
        if entry["arch"] == arch and entry["variant"] == variant:
            return ReleaseImage(
                repository=record["repository"], variant=variant, arch=arch,
                tag=entry["tag"], gpu=entry["gpu"], manifest_digest=entry["manifest_digest"],
                image_id=entry["image_id"], index_digest=entry.get("index_digest"))
    listed = ", ".join(f"{e['variant']} for {e['arch']}" for e in record["images"])
    raise ReleaseRecordError(
        f"Engine version {record['engine_version']} has no {variant} image for {arch}; the "
        f"release publishes {listed}.")


# The docker image inspect format whose output check_pulled reads.
PULLED_FORMAT = "{{.Id}} {{.Architecture}}"


def check_pulled(image: ReleaseImage, inspected: str, tag: str) -> None:
    """Raise ReleaseRecordError unless a pulled image, as `docker image inspect --format
    PULLED_FORMAT` reports it, has the ID and architecture the release records; `tag` is the
    name it was to get. Docker's classic image store reports the config digest (the record's
    image_id) as the ID, and its containerd image store the manifest digest that was pulled, so
    either one matches."""
    image_id, _, pulled_arch = inspected.strip().partition(" ")
    if image_id not in (image.image_id, image.manifest_digest):
        raise ReleaseRecordError(
            f"The downloaded image's ID {image_id} differs from the image the release records "
            f"({image.image_id}), so it was not tagged {tag}. Retry the download, or build "
            "from source with: qcw engine build --from-source")
    if pulled_arch != image.arch:
        raise ReleaseRecordError(
            f"The downloaded image is for {pulled_arch or 'an unknown architecture'}, and "
            f"Docker on this computer runs {image.arch} images, so it was not tagged {tag}.")


def default_cache() -> Path:
    from ..service.home import resolve_home

    return resolve_home().root / "engine-images"


def download_record(version: str, *, cache: Path | None = None,
                    transport: httpx.BaseTransport | None = None) -> dict:
    """The release record of workbench version `version`, from the cache when an earlier
    download kept it, otherwise from the GitHub release. Only a record that passes check_record
    is cached."""
    folder = Path(cache) if cache is not None else default_cache()
    cached = folder / f"engine-images-{version}.json"
    if cached.is_file():
        try:
            return check_record(json.loads(cached.read_text(encoding="utf-8")))
        except (OSError, ValueError, ReleaseRecordError):
            pass  # an unreadable copy is downloaded again
    url = RECORD_URL.format(version=version)

    def failed(reason: str) -> ReleaseRecordError:
        return ReleaseRecordError(f"The release record of version {version} could not be "
                                  f"downloaded from GitHub: {reason}. {FROM_SOURCE}")

    try:
        with httpx.Client(transport=transport, timeout=TIMEOUT_SECONDS,
                          follow_redirects=True) as client:
            response = client.get(url)
    except httpx.HTTPError as exc:
        raise failed(str(exc) or type(exc).__name__) from exc
    if response.status_code != 200:
        raise failed(f"HTTP {response.status_code} from {url}")
    try:
        record = response.json()
    except ValueError as exc:
        raise failed(f"the file at {url} is not JSON") from exc
    check_record(record)
    folder.mkdir(parents=True, exist_ok=True)
    partial = cached.with_suffix(".json.partial")
    partial.write_text(json.dumps(record, indent=1), encoding="utf-8")
    os.replace(partial, cached)
    return record


def cached_release_record(cache: Path | None = None) -> dict | None:
    """This workbench version's release record when an earlier download kept it, otherwise
    None. It never downloads, so a page can call it on every request."""
    from .. import ENGINE_VERSION, __version__

    folder = Path(cache) if cache is not None else default_cache()
    try:
        text = (folder / f"engine-images-{__version__}.json").read_text(encoding="utf-8")
        return check_record(json.loads(text), engine_version=ENGINE_VERSION)
    except (OSError, ValueError, ReleaseRecordError):
        return None


def this_release_record() -> dict:
    """The release record of this workbench version, checked against its engine version."""
    from .. import ENGINE_VERSION, __version__

    return check_record(download_record(__version__), engine_version=ENGINE_VERSION)
