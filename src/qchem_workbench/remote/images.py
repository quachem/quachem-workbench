"""The engine image a remote target runs, and its digest for provenance.

An Apptainer target runs a SIF file: the one named in the target's settings, or the one that
`qcw targets image build` made (Task 12). Its digest is the content of "<sif>.digest" when the
workbench built it (the Docker image ID it was built from), or otherwise the SHA-256 of the
file, computed once over the interactive login and kept in image.json in the target's folder
together with the file's size and modification time. A Docker workstation runs an image
reference, and its digest is the image ID that `docker image inspect` reports there.

Over the automation host the workbench cannot run sha256sum, so it uses the digest it last
recorded; a target never checked over the interactive login has none.

ImageProvisioner puts the engine image on a remote target, over the interactive login only: the
published image (executors/release_images.py) of the target's architecture and variant (the
build's variant, or target_variant()). A Docker workstation whose probe reached GHCR pulls it by
manifest digest itself; the workbench checks the pulled image's ID and architecture against the
release record and tags it variant_tag(). A failed pull falls back to the upload below. An
Apptainer target whose probe did not find GHCR unreachable gets a build job that runs `apptainer
pull` by manifest digest (RegistrySource) and writes the record's image ID as the SIF's digest;
the job exits NO_REGISTRY_EXIT when the node cannot reach the registry, and the provisioner then
uploads the image once instead. The
upload sends the local image when its architecture and variant match the target's, and
otherwise the published image, pulled to this computer first and tagged variant_tag(). A target
whose probe reported no architecture gets the local image, as before these checks.

The upload works as follows. `docker save` writes the image to a file on this computer, which is
streamed to the host and never held in memory. A Docker workstation loads it with `docker load`,
and the workbench checks that the image ID there is the local one. For Apptainer the file is
uploaded to `<root>/images/qcw-engine-<12 hex>.tar.partial`, its SHA-256 is checked on the host
against the local file's, and only then is it renamed and built into a SIF file by `apptainer
build`, inside a Slurm job on a cluster (BUILD_CPUS, BUILD_MEMORY, BUILD_TIME, provisional) or
detached on a workstation. The build writes `<sif>.partial` and renames it only when it
succeeded, and the target uses the SIF only while image-build.json records the build as ready,
together with the SIF's own SHA-256, size and modification time; engine_image() checks them
before a job uses it.

Before `docker save`, the provisioner checks that the disk holding the target's folder has
about the image's size free plus DISK_MARGIN_BYTES (provisional), and refuses the build with a
plain message otherwise. While a cluster build runs, the provisioner reads the build job's own
state from sacct (or scontrol when accounting is off), so a build job that was cancelled or
failed outside the workbench ends the wait. Each check of a running build asks the target's
PollGate (ConnectionHub.poll_gate) first, the same gate as the target's job polling, so the
checks share its budget of no more than one every two minutes; the watcher and the job poll
take turns at it (remote/polling.py), so jobs running on the target never hold off the build's
checks. A check sends one sacct for the build job (an scontrol when accounting is off), and
reads the build's exit file only once Slurm reports the job as ended; on a workstation it reads
the exit file.

An enroot target (a Slurm cluster with Pyxis) runs a .sqsh file built the same way, with these
differences (docs/decisions.md, "Pyxis and enroot on Slurm"). `docker create` and `docker export`
write the image's root filesystem as one flat tar, which is uploaded as
`<root>/images/qcw-engine-<12 hex>.rootfs.tar`, and the image's environment goes with it as
`qcw-engine-<12 hex>.env`, one NAME=value line each (image_environment). The
build job unpacks the tar on the node's local disk, empties etc/fstab, writes the environment to
etc/environment and the image ID to /qcw-image, and packs it with mksquashfs. With the registry
(as for Apptainer), the build job instead runs remote/scripts/qcw-fetch-image.sh, sent with it,
which downloads the layers and the image config, checks every digest against the release
record, unpacks the layers and writes the environment; it exits NO_REGISTRY_EXIT when it cannot
download, and the provisioner then uploads the image once instead.

The variant of each image the provisioner puts on a target (its label
org.quachem.engine.variant: cpu, gpu, cpu-full or gpu-full) is recorded by image ID in
image-variants.json in the target's folder. Before a job is submitted, check_layers() refuses a
job that needs add-on layers (QM/MM, Materials) the target's image lacks; an image whose variant
is not recorded counts as the plain image of the target's device.

A rebuild leaves the verified image in use: image-ready.json records the last SIF that a build
recorded and checked, and jobs keep using it while a new build runs and after one fails, until
a new build is recorded in its place. cancel() stops a build during its upload, cancels
its Slurm job, or stops waiting for a detached workstation build; a failed or cancelled build
is tried again with start(). resume() follows the builds recorded as running when the service
starts again.
"""

import hashlib
import json
import logging
import re
import shlex
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from importlib import resources
from pathlib import Path
from typing import Literal

from .. import DEFAULT_IMAGE, ENGINE_VERSION
from ..core.bundle import DIGEST_PATTERN, EngineImage
from ..core.ids import new_id
from ..core.processes import hidden_window_options
from ..executors.arch import (
    VARIANT_FORMAT,
    VariantChoice,
    choose_variant,
    full_variant,
    layers_message,
    normalise_arch,
    read_variant,
    variant_layers,
)
from ..executors.base import EngineUnavailable, ExecutionState, SubmissionFailed
from ..executors.release_images import (
    PULLED_FORMAT,
    ReleaseImage,
    ReleaseRecordError,
    check_pulled,
    find_image,
    this_release_record,
)
from ..jobs.targets import LOCAL_IMAGE_PATTERN
from ..storage.files import replace_text
from ..storage.folders import utc_now
from .commands import mkdir, sacct, scancel, scontrol_show, untar_into
from .jobscript import MODULE_INIT, _plain
from .slurm import (
    accounting_disabled,
    execution_state,
    parse_sacct,
    parse_sbatch,
    parse_scontrol,
    unknown_job,
)
from .transfer import pack_stage_in

log = logging.getLogger("qchem_workbench.remote")

IMAGE_CACHE = "image.json"
BUILD_STATE = "image-build.json"
SHA256_TIMEOUT_SECONDS = 600.0
# Provisional (docs/decisions.md, "Engine images on remote targets").
BUILD_CPUS, BUILD_MEMORY, BUILD_TIME = 4, "16G", "2:00:00"
# The most memory mksquashfs may use for its caches and queues (its -mem option). Without it,
# mksquashfs 4.6 plans for a quarter of the node's physical memory, not the job's, and Slurm
# killed a 6.4 GB engine image's build at its 8 GB limit on a node with 128 GB
# (docs/evidence/2026-12-08-cluster-uv-vis). Provisional.
MKSQUASHFS_MEMORY = "4G"
# How much of a failed build job's output the workbench copies back into the target's folder.
LOG_TAIL_BYTES = 64 << 10
# Exit code 137 (SIGKILL), which Slurm's out-of-memory kill gives the build script.
KILLED_EXIT = "137"
# Provisional: an upload of the image fails only when no bytes move for this long.
UPLOAD_IDLE_SECONDS = 120.0
CHUNK_BYTES = 1 << 20
PROGRESS_EVERY_BYTES = 32 << 20
# Provisional: the free space docker save needs beyond the image's own size, for the archive's
# headers and for other programs that write to the same disk meanwhile.
DISK_MARGIN_BYTES = 1 << 30
# Provisional: the longest docker save the workbench waits for before it stops it.
SAVE_TIMEOUT_SECONDS = 3600.0
# Provisional: the longest docker pull of a published image, here or on a Docker workstation.
PULL_TIMEOUT_SECONDS = 3600.0
READY_STATE = "image-ready.json"
VARIANTS_FILE = "image-variants.json"
FETCH_SCRIPT = "qcw-fetch-image.sh"
# The environment of an enroot image, written to its /etc/environment. Each value must be in
# the plain word set, so nothing in it can be expanded; ENV_LINE_ERE is the same rule for grep -E
# in the build job, which refuses the file again before using it.
ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
ENV_VALUE = re.compile(r"^[A-Za-z0-9_@%+=:,./-]{0,8192}$")
ENV_LINE_ERE = "[A-Za-z_][A-Za-z0-9_]*=[A-Za-z0-9_@%+=:,./-]*"
# Left out, so Pyxis and enroot decide GPU access from the job's allocation and a CPU-only node
# never runs enroot's NVIDIA hook.
ENV_LEFT_OUT = frozenset({"NVIDIA_VISIBLE_DEVICES", "NVIDIA_DRIVER_CAPABILITIES",
                          "NVIDIA_REQUIRE_CUDA"})
# /etc/environment overrides the job's HOME and the image is read-only, so HOME is the
# container's private, writable /tmp.
ENV_HOME = "/tmp"
# The enroot build job's own exit codes, each reported in plain words.
MKSQUASHFS_MISSING_EXIT, ENV_REFUSED_EXIT = 96, 95
CONTAINER_ID = re.compile(r"^[0-9a-f]{12,64}$")
# The watcher's name at the target's PollGate, where it takes turns with the job poll.
GATE_PARTY = "image-build"
# scancel's answers for a job that has already ended (executors/slurm.py).
_ALREADY_ENDED = ("Invalid job id", "already completing or completed")

ImageStateName = Literal["unknown", "missing", "uploading", "building", "ready", "failed",
                         "cancelled"]


@dataclass(frozen=True)
class ImageState:
    state: ImageStateName
    reference: str | None
    digest: str | None  # the Docker image ID the image was built from
    message: str
    updated_at: datetime | None
    # The built image file's own SHA-256 (a SIF or a .sqsh file), checked before use.
    sif_sha256: str | None = None
    sif_stat: str | None = None  # its "<size>:<mtime>" when that SHA-256 was taken
    build_job: str | None = None  # the Slurm job ID of a cluster build
    build_token: str | None = None  # names the build's script, log and exit file
    registry: bool = False  # the build job fetches the image from GHCR itself


class BuildCancelled(Exception):
    """The researcher cancelled the build; the message says what was stopped."""


class _Once:
    """Calls a function once and keeps its result or its exception for later calls."""

    def __init__(self, function: Callable[[], dict]):
        self._function, self._result, self._error = function, None, None

    def __call__(self) -> dict:
        if self._result is None and self._error is None:
            try:
                self._result = self._function()
            except Exception as exc:
                self._error = exc
        if self._error is not None:
            raise self._error
        return self._result


class RegistryUnreachable(Exception):
    """A build job could not fetch the image from the registry (it exited NO_REGISTRY_EXIT)."""


class PullFailed(Exception):
    """A Docker workstation could not pull the published image; the message says why."""


class BuildRunning(Exception):
    """A build of the target's image is already uploading or building."""


class BuildNotRunning(Exception):
    """No build of the target's image is uploading or building, so there is nothing to
    cancel."""


def _gb(size: int) -> str:
    return f"{size / 2**30:.1f} GB"


def _free_bytes(path: Path) -> int:
    return shutil.disk_usage(path).free


def variant_tag(variant: str, arch: str) -> str:
    """The local name of an engine image of one variant and architecture."""
    return f"qcw-engine:{ENGINE_VERSION}-{variant}-{arch}"


def managed_sif(root: str, image_id: str) -> str:
    return managed_image(root, image_id, "apptainer")


def managed_image(root: str, image_id: str, runtime: str) -> str:
    """The image file the workbench builds for a runtime: a SIF file for Apptainer and a .sqsh
    file for enroot."""
    suffix = "sqsh" if runtime == "enroot" else "sif"
    return f"{root}/images/qcw-engine-{image_id.removeprefix('sha256:')[:12]}.{suffix}"


# Serialises every read and write of image-build.json and image.json in this process. The API
# reads the build state while a build thread replaces the file, and Windows refuses a read of
# a file that is being replaced, or a replace of a file that is open, with a sharing error.
_FILES_LOCK = threading.RLock()


def _read(path: Path) -> str:
    with _FILES_LOCK:
        return path.read_text(encoding="utf-8")


def _write(path: Path, text: str) -> None:
    with _FILES_LOCK:
        replace_text(path, text)


def build_state(hub, name: str) -> ImageState:
    path = hub.target_dir(name) / BUILD_STATE
    try:
        data = json.loads(_read(path))
        data["updated_at"] = datetime.fromisoformat(data["updated_at"])
        return ImageState(**data)
    except (FileNotFoundError, ValueError, KeyError, TypeError):
        remote = hub.config(name).remote
        if remote.image is not None:
            return ImageState("unknown", remote.image, None,
                              f"The target runs {remote.image}; the workbench checks it when "
                              "you connect.", None)
        return ImageState("missing", None, None,
                          f"No engine image yet. Build one with: qcw targets image build {name}",
                          None)


def _state_text(state: ImageState) -> str:
    return json.dumps({**asdict(state), "updated_at": state.updated_at.isoformat()
                       if state.updated_at else None}, indent=2)


def _save_state(hub, name: str, state: ImageState) -> None:
    _write(hub.target_dir(name) / BUILD_STATE, _state_text(state))


def ready_state(hub, name: str) -> ImageState | None:
    """The last image a build recorded as ready and checked, which jobs use while a rebuild
    runs and after one fails; None when there is none. A record from before image-ready.json
    existed is read from image-build.json."""
    try:
        data = json.loads(_read(hub.target_dir(name) / READY_STATE))
        data["updated_at"] = datetime.fromisoformat(data["updated_at"])
        return ImageState(**data)
    except (FileNotFoundError, ValueError, KeyError, TypeError):
        built = build_state(hub, name)
        return built if built.state == "ready" else None


def _save_ready(hub, name: str, state: ImageState) -> None:
    _write(hub.target_dir(name) / READY_STATE, _state_text(state))


def remote_sha256(hub, name: str, path: str) -> str:
    """The SHA-256 of a file on the target, as "sha256:<hex>", over the interactive login."""
    host = hub.config(name).remote.host
    result = hub.run(name, ["sha256sum", path], agent=False, interactive_only=True,
                     timeout=SHA256_TIMEOUT_SECONDS)
    if result.exit_status != 0:
        raise EngineUnavailable(f"sha256sum {path} failed on {host}: {result.stderr.strip()}")
    words = result.text.split()
    digest = "sha256:" + (words[0] if words else "")
    if not DIGEST_PATTERN.fullmatch(digest):
        raise EngineUnavailable(f"sha256sum {path} on {host} did not print a SHA-256 "
                                f"digest (it printed {result.text.strip()[:80]!r}).")
    return digest


def _cache_path(hub, name):
    return hub.target_dir(name) / IMAGE_CACHE


def _load(hub, name) -> dict:
    try:
        return json.loads(_read(_cache_path(hub, name)))
    except (FileNotFoundError, ValueError):
        return {}


def _save(hub, name, data: dict) -> None:
    _write(_cache_path(hub, name), json.dumps(data, indent=2))


def _variants(hub, name: str) -> dict:
    try:
        data = json.loads(_read(hub.target_dir(name) / VARIANTS_FILE))
    except (FileNotFoundError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def record_variant(hub, name: str, image_id: str, variant: str) -> None:
    """Record the variant of the image with this ID, which the provisioner put on target name."""
    with _FILES_LOCK:
        _write(hub.target_dir(name) / VARIANTS_FILE,
               json.dumps({**_variants(hub, name), image_id: variant}, indent=2))


def image_variant(hub, name: str, image_id: str) -> str | None:
    """The recorded variant of the image with this ID on target name, or None when the
    workbench did not put it there or it has no variant label."""
    return read_variant(_variants(hub, name).get(image_id))


def _wants_gpu(config, facts) -> bool:
    """Whether a cluster's jobs ask for GPUs, or a workstation has NVIDIA GPUs."""
    if config.remote.slurm is not None:
        return config.remote.slurm.gpus_per_job > 0
    return facts is not None and bool(facts.gpus)


def target_variant(config, facts, record: dict | None = None) -> VariantChoice | None:
    """The engine image variant for a remote target: its image_variant setting, or with auto
    the one choose_variant() gives for the architecture the probe reported and the target's
    GPUs, from the images in the release record when one is given and otherwise from the images
    the Dockerfile builds. None for auto before a probe has reported the architecture."""
    setting = config.remote.image_variant
    if setting != "auto":
        return VariantChoice(setting)
    if facts is None or facts.arch is None:
        return None
    try:
        arch = normalise_arch(facts.arch)
    except ValueError as exc:
        return VariantChoice("cpu", str(exc))
    return choose_variant(arch, _wants_gpu(config, facts), setting, record=record)


def _target_device(hub, name: str) -> str:
    """The device of the target's image when its variant is not recorded: the one its
    image_variant setting names, or gpu where jobs ask for or the host has GPUs."""
    config = hub.config(name)
    if config.remote.image_variant != "auto":
        return config.remote.image_variant.removesuffix("-full")
    return "gpu" if _wants_gpu(config, hub.facts(name)) else "cpu"


def check_layers(hub, name: str, image: EngineImage, layers: frozenset[str]) -> None:
    """Raise SubmissionFailed, before anything reaches the target, when its engine image lacks
    add-on layers a job needs."""
    if not layers:
        return
    variant = image_variant(hub, name, image.digest) or _target_device(hub, name)
    if layers <= variant_layers(variant):
        return
    lacking = layers_message(layers, variant, "the target's")
    raise SubmissionFailed(f"{lacking}. "
                           f"Get it with: qcw targets image build {name} "
                           f"--variant {full_variant(variant)}")


# One lock per target folder: the target-check thread and a scheduler pass may both ask for a
# target's engine image at once (service/host.py, Prober), and the second waits for the first
# and reads its cached digest, so a multi-gigabyte SIF file is hashed once, not twice in parallel.
_IMAGE_LOCKS: dict[Path, threading.Lock] = {}
_IMAGE_LOCKS_GUARD = threading.Lock()


def engine_image(hub, name: str) -> EngineImage:
    """The engine image jobs on the target use, with its digest, checked on the target. One
    caller at a time checks each target; see _IMAGE_LOCKS."""
    folder = hub.target_dir(name).resolve()
    with _IMAGE_LOCKS_GUARD:
        lock = _IMAGE_LOCKS.setdefault(folder, threading.Lock())
    with lock:
        return _engine_image(hub, name)


def _engine_image(hub, name: str) -> EngineImage:
    from ..executors.stub import StubExecutor

    config = hub.config(name)
    remote = config.remote
    if config.engine == "stub":
        return StubExecutor().image_reference()
    if remote.runtime == "docker":
        return _docker_image(hub, name, remote.image)
    path = hub.image_path(name)
    if path is None:
        raise EngineUnavailable(f"Target {name} has no engine image. Build one with: "
                                f"qcw targets image build {name}")
    cache = _load(hub, name)
    facts = hub.facts(name)
    if facts is None:
        if cache.get("path") == path and DIGEST_PATTERN.fullmatch(cache.get("digest", "")):
            return EngineImage(reference=path, digest=cache["digest"])
        raise EngineUnavailable(f"The workbench has not checked the engine image on "
                                f"{remote.host} yet. Connect once from the workbench window.")
    if facts.image_stat is None:
        raise EngineUnavailable(f"The engine image {path} does not exist on {remote.host}. "
                                f"Build it with: qcw targets image build {name}")
    built = ready_state(hub, name)
    if remote.image is None and built is not None and built.reference == path:
        return _checked_build(hub, name, path, built, facts)
    if facts.image_digest and DIGEST_PATTERN.fullmatch(facts.image_digest):
        digest = facts.image_digest
    elif cache.get("path") == path and cache.get("stat") == facts.image_stat:
        digest = cache["digest"]
    else:
        digest = remote_sha256(hub, name, path)
    _save(hub, name, {"path": path, "stat": facts.image_stat, "digest": digest})
    return EngineImage(reference=path, digest=digest)


def _checked_build(hub, name: str, path: str, built: ImageState, facts) -> EngineImage:
    """An image file the workbench built, used only while it is the file the build recorded: its
    digest file names the recorded image ID, and its size and modification time match, or else
    its SHA-256 matches the one taken when the build ended."""
    host = hub.config(name).remote.host
    again = f"Build the image again with: qcw targets image build {name}"
    if facts.image_digest != built.digest:
        raise EngineUnavailable(f"The digest file of {path} on {host} names "
                                f"{facts.image_digest or 'nothing'}, not {built.digest}, the image "
                                f"the workbench built. {again}")
    if facts.image_stat != built.sif_stat:
        sha = remote_sha256(hub, name, path)
        if sha != built.sif_sha256:
            raise EngineUnavailable(f"The image file {path} on {host} differs from the one the "
                                    f"workbench built: its SHA-256 is {sha}, not "
                                    f"{built.sif_sha256}. {again}")
        from dataclasses import replace

        _save_ready(hub, name, replace(built, sif_stat=facts.image_stat))
    _save(hub, name, {"path": path, "stat": facts.image_stat, "digest": built.digest})
    return EngineImage(reference=path, digest=built.digest)


def _docker_image(hub, name: str, image: str | None) -> EngineImage:
    remote = hub.config(name).remote
    if image is None:
        raise EngineUnavailable(f"Target {name} names no Docker image. Load one with: "
                                f"qcw targets image build {name}")
    cache = _load(hub, name)
    if hub.facts(name) is None:
        if cache.get("path") == image and DIGEST_PATTERN.fullmatch(cache.get("digest", "")):
            return EngineImage(reference=image, digest=cache["digest"])
        raise EngineUnavailable(f"Not connected to {remote.host}; connect to check the image.")
    # The settings allow only plain words in an image reference; it is quoted as well, because
    # this command is a shell string rather than a checked word list.
    result = hub.run(name, f"docker image inspect --format '{{{{.Id}}}}' {shlex.quote(image)}",
                     agent=False, interactive_only=True)
    digest = result.text.strip()
    if result.exit_status != 0 or not DIGEST_PATTERN.fullmatch(digest):
        raise EngineUnavailable(f"The engine image {image} was not found on {remote.host} "
                                f"({result.stderr.strip() or digest}). Load it with: "
                                f"qcw targets image build {name}")
    _save(hub, name, {"path": image, "stat": None, "digest": digest})
    return EngineImage(reference=image, digest=digest)


def _build_header(root: str, token: str, image_id: str, paths, slurm, modules) -> list[str]:
    """The first lines of a build job's script, after every value in the script is checked
    against the plain word set (remote/jobscript.py), so the script needs no quoting."""
    if not DIGEST_PATTERN.fullmatch(image_id) or not token.replace("-", "").isalnum():
        raise ValueError("the image ID or the build token is not in the expected form")
    for value, what in ((root, "remote root"), *paths):
        _plain(value, what)
    for module in modules:
        _plain(module, "module")
    images = f"{root}/images"
    lines = ["#!/bin/bash", f"#SBATCH --job-name=qcw-image-{token.split('-', 1)[0]}",
             f"#SBATCH --output={images}/build-{token}.out",
             f"#SBATCH --cpus-per-task={BUILD_CPUS}", f"#SBATCH --mem={BUILD_MEMORY}",
             f"#SBATCH --time={BUILD_TIME}"]
    if slurm is not None and slurm.partition:
        lines.append(f"#SBATCH --partition={_plain(slurm.partition, 'partition')}")
    if slurm is not None and slurm.account:
        lines.append(f"#SBATCH --account={_plain(slurm.account, 'account')}")
    return lines + ([*MODULE_INIT, *(f"module load {m}" for m in modules)] if modules else [])


def _finish(root: str, token: str, image_id: str, image: str, removed: str) -> list[str]:
    """The last lines of a build job's script: on success the digest file and the image file
    get their final names; in every case the partial files and the upload are removed and the
    exit code goes to the exit file."""
    return [
        'if [ "$rc" -eq 0 ]; then',
        f"  echo {image_id} > {image}.digest.partial && mv -f {image}.digest.partial "
        f"{image}.digest && mv -f {image}.partial {image}",
        "  rc=$?",
        "fi",
        f"rm -f {image}.partial {image}.digest.partial {removed}",
        f'echo "$rc" > {root}/images/build-{token}.exit',
        'exit "$rc"',
    ]


@dataclass(frozen=True)
class RegistrySource:
    """A published image that a build job fetches from the registry itself: its
    per-architecture manifest digest and the image ID the release records for it."""

    manifest_digest: str
    image_id: str
    repository: str = "ghcr.io/quachem/engine"

    @property
    def registry_host(self) -> str:
        return self.repository.split("/", 1)[0]

    @property
    def path(self) -> str:
        """The repository without its registry host, as the registry's API names it."""
        return self.repository.split("/", 1)[1]

    @property
    def reference(self) -> str:
        return f"{self.repository}@{self.manifest_digest}"

    def checked(self) -> "RegistrySource":
        """Raise ValueError unless every value is in the plain word set, so a build script can
        hold it unquoted."""
        if not (DIGEST_PATTERN.fullmatch(self.manifest_digest)
                and DIGEST_PATTERN.fullmatch(self.image_id)) or "/" not in self.repository:
            raise ValueError("the manifest digest, the image ID or the repository is not in the "
                             "expected form")
        _plain(self.repository, "image repository")
        return self


# The exit code (EX_TEMPFAIL) of a build job that could not fetch the image from the registry;
# the provisioner then uploads the image instead, once.
NO_REGISTRY_EXIT = 75
# Messages of apptainer pull (Go's network errors) that mean the node could not reach the
# registry or its blob storage, rather than a failure of the pull itself.
NETWORK_ERRORS = ("dial tcp|no such host|i/o timeout|connection refused|connection reset|"
                  "network is unreachable|TLS handshake timeout|context deadline exceeded|"
                  "temporary failure in name resolution|could not resolve host")


def _build_script(root: str, token: str, image_id: str, tar: str | None, sif: str, slurm,
                  modules, *, source: RegistrySource | None = None) -> str:
    """The Apptainer build job's script: apptainer build from the uploaded archive tar, or with
    a registry source apptainer pull by the manifest digest. The pull exits NO_REGISTRY_EXIT
    when curl is on the node and the registry does not answer within 10 s (any HTTP answer, 401
    included, counts), or when the pull fails with a network error. The SIF is written as
    <sif>.partial and renamed only after the build succeeded, so a failed or cut-off build never
    leaves a SIF file under its final name."""
    if source is None:
        lines = _build_header(root, token, image_id, ((tar, "archive path"), (sif, "SIF path")),
                              slurm, modules)
        lines += [
            f"rm -f {sif}.partial {sif}.digest.partial",
            f"apptainer build --force {sif}.partial docker-archive://{tar}",
            "rc=$?",
            *_finish(root, token, image_id, sif, tar),
        ]
        return "\n".join(lines) + "\n"
    source.checked()
    pull_log = f"{root}/images/build-{token}.pull"
    lines = _build_header(root, token, image_id, ((sif, "SIF path"),), slurm, modules)
    lines += [
        f"rm -f {sif}.partial {sif}.digest.partial",
        "if command -v curl >/dev/null 2>&1 && ! curl -s -o /dev/null --max-time 10 "
        f"https://{source.registry_host}/v2/; then",
        f'  echo "This node cannot reach {source.registry_host}." >&2',
        f"  rc={NO_REGISTRY_EXIT}",
        "else",
        f"  apptainer pull --disable-cache {sif}.partial docker://{source.reference} "
        f"> {pull_log} 2>&1",
        "  rc=$?",
        f"  cat {pull_log}",
        f"  if [ \"$rc\" -ne 0 ] && grep -qiE '{NETWORK_ERRORS}' {pull_log}; then",
        f"    rc={NO_REGISTRY_EXIT}",
        "  fi",
        "fi",
        *_finish(root, token, image_id, sif, pull_log),
    ]
    return "\n".join(lines) + "\n"


def fetch_script() -> str:
    """remote/scripts/qcw-fetch-image.sh, which the enroot build job runs to download the image
    layers from the registry."""
    return (resources.files("qchem_workbench.remote") / "scripts" / FETCH_SCRIPT).read_text(
        encoding="utf-8")


def _pack_lines(image_id: str, env: str, sqsh: str) -> list[str]:
    """Build-script lines that prepare the unpacked root in $ROOTFS for enroot, with env as its
    /etc/environment, and pack it with mksquashfs, setting rc."""
    return [
        '  rm -f "$ROOTFS/etc/fstab" "$ROOTFS/etc/environment" "$ROOTFS/qcw-image" \\',
        f'    && : > "$ROOTFS/etc/fstab" && cp {env} "$ROOTFS/etc/environment" \\',
        f'    && echo {image_id} > "$ROOTFS/qcw-image" \\',
        '    && mkdir -p "$ROOTFS/bundle" "$ROOTFS/cache" \\',
        f'    && mksquashfs "$ROOTFS" {sqsh}.partial -noappend -all-root -comp zstd '
        f"-processors {BUILD_CPUS}",
        "  rc=$?",
    ]


def _enroot_build_script(root: str, token: str, image_id: str, tar: str | None,
                         env: str | None, sqsh: str, slurm, modules, *,
                         source: RegistrySource | None = None) -> str:
    """The enroot build job's script (docs/decisions.md, "Pyxis and enroot on Slurm"). It
    unpacks the flat root filesystem on the node's local disk, prepares it for enroot and packs
    it with mksquashfs into <sqsh>.partial, renamed only when every step succeeded. enroot
    mounts the entries of the image's /etc/fstab, so that file is emptied, and it sets the
    container's environment from /etc/environment. /qcw-image holds the image ID, which a job
    checks before it runs (remote/jobscript.py). The unpacked folder, the tar and the
    environment file are removed in every case.

    With a registry source, the root filesystem and the environment come from the registry
    instead: images/fetch-<token>.sh (fetch_script()) downloads and checks the layers, and
    exits NO_REGISTRY_EXIT when it cannot reach the registry."""
    if source is not None:
        return _enroot_fetch_script(root, token, image_id, sqsh, slurm, modules, source)
    lines = _build_header(root, token, image_id, ((tar, "archive path"),
                                                  (env, "environment file path"),
                                                  (sqsh, "image path")), slurm, modules)
    lines += [
        f'ROOTFS="${{SLURM_TMPDIR:-/tmp}}/qcw-image-{token}"',
        # scancel and the time limit send SIGTERM; the unpacked root, the partial files and the
        # uploads go then too (chmod first: unpacked folders may lack write permission).
        f'cleanup() {{ chmod -R u+w "$ROOTFS" 2>/dev/null; rm -rf "$ROOTFS"; rm -f {sqsh}.partial '
        f"{sqsh}.digest.partial {tar} {env}; }}",
        "trap cleanup EXIT",
        "trap 'exit 143' TERM",
        "trap 'exit 130' INT",
        f"rm -f {sqsh}.partial {sqsh}.digest.partial",
        'rm -rf "$ROOTFS"',
        "if ! command -v mksquashfs >/dev/null 2>&1; then",
        '  echo "mksquashfs is not on the compute node." >&2',
        f"  rc={MKSQUASHFS_MISSING_EXIT}",
        f"elif grep -qvxE '{ENV_LINE_ERE}' {env}; then",
        '  echo "The environment file holds a line that is not a plain NAME=value pair." >&2',
        f"  rc={ENV_REFUSED_EXIT}",
        "else",
        f'  mkdir -p "$ROOTFS" && tar -xf {tar} -C "$ROOTFS" \\',
        '    && rm -f "$ROOTFS/etc/fstab" "$ROOTFS/etc/environment" "$ROOTFS/qcw-image" \\',
        f'    && : > "$ROOTFS/etc/fstab" && cp {env} "$ROOTFS/etc/environment" \\',
        f'    && echo {image_id} > "$ROOTFS/qcw-image" \\',
        '    && mkdir -p "$ROOTFS/bundle" "$ROOTFS/cache" \\',
        f'    && mksquashfs "$ROOTFS" {sqsh}.partial -noappend -all-root -comp zstd '
        f"-processors {BUILD_CPUS} -mem {MKSQUASHFS_MEMORY}",
        "  rc=$?",
        "fi",
        *_finish(root, token, image_id, sqsh, f"{tar} {env}"),
    ]
    return "\n".join(lines) + "\n"


def _enroot_fetch_script(root: str, token: str, image_id: str, sqsh: str, slurm, modules,
                         source: RegistrySource) -> str:
    """The enroot build job's script for a registry source (_enroot_build_script)."""
    source.checked()
    fetch = f"{root}/images/fetch-{token}.sh"
    lines = _build_header(root, token, image_id, ((sqsh, "image path"),), slurm, modules)
    lines += [
        f'ROOTFS="${{SLURM_TMPDIR:-/tmp}}/qcw-image-{token}"',
        # scancel and the time limit send SIGTERM; the unpacked root, the downloads and the
        # partial files go then too (chmod first: unpacked folders may lack write permission).
        'cleanup() { chmod -R u+w "$ROOTFS" 2>/dev/null; rm -rf "$ROOTFS" "$ROOTFS.download" '
        f'"$ROOTFS.env"; rm -f {sqsh}.partial {sqsh}.digest.partial {fetch}; }}',
        "trap cleanup EXIT",
        "trap 'exit 143' TERM",
        "trap 'exit 130' INT",
        f"rm -f {sqsh}.partial {sqsh}.digest.partial",
        'rm -rf "$ROOTFS" "$ROOTFS.download" "$ROOTFS.env"',
        "if ! command -v mksquashfs >/dev/null 2>&1; then",
        '  echo "mksquashfs is not on the compute node." >&2',
        f"  rc={MKSQUASHFS_MISSING_EXIT}",
        "else",
        f"  sh {fetch} https://{source.registry_host} {source.path} {source.manifest_digest} "
        f'{image_id} "$ROOTFS" "$ROOTFS.env"',
        "  rc=$?",
        "fi",
        'if [ "$rc" -eq 0 ]; then',
        f"  if grep -qvxE '{ENV_LINE_ERE}' \"$ROOTFS.env\"; then",
        '    echo "The image\'s environment holds a line that is not a plain NAME=value pair." '
        ">&2",
        f"    rc={ENV_REFUSED_EXIT}",
        "  else",
        *("  " + line for line in _pack_lines(image_id, '"$ROOTFS.env"', sqsh)),
        "  fi",
        "fi",
        *_finish(root, token, image_id, sqsh, fetch),
    ]
    return "\n".join(lines) + "\n"


def image_environment(env_json: str) -> str:
    """The image's environment (docker image inspect's .Config.Env as JSON) as the lines of an
    enroot /etc/environment file, without ENV_LEFT_OUT and with HOME set to ENV_HOME. Raises
    ValueError naming the first entry that is not a plain NAME=value pair."""
    try:
        entries = json.loads(env_json)
    except ValueError:
        raise ValueError("docker image inspect did not print the image's environment as "
                         "JSON") from None
    if entries is None:
        entries = []
    if not isinstance(entries, list) or not all(isinstance(e, str) for e in entries):
        raise ValueError("the image's environment is not a list of NAME=value entries")
    lines = []
    for entry in entries:
        name, sep, value = entry.partition("=")
        if name in ENV_LEFT_OUT or name == "HOME":
            continue
        if not sep or not ENV_NAME.fullmatch(name) or not ENV_VALUE.fullmatch(value):
            raise ValueError(f"the image's environment variable {name or entry!r} is not a plain "
                             "NAME=value pair (a value may hold letters, digits and "
                             "_@%+=:,./- only), so the workbench does not write it into the "
                             "enroot image")
        lines.append(entry)
    lines.append(f"HOME={ENV_HOME}")
    return "".join(f"{line}\n" for line in lines)


class ImageProvisioner:
    """Puts the workbench's engine image on a remote target over the interactive login only
    (never the automation host), and records the result in image-build.json in the target's
    folder. See the module's description for the steps and checks."""

    def __init__(self, hub, *, run=subprocess.run, popen=subprocess.Popen,
                 docker: str = "docker",
                 clock: Callable[[], datetime] = utc_now, check_seconds: float = 120.0,
                 wait: Callable[[float], None] | None = None,
                 on_ready: Callable[[str, str], None] | None = None,
                 free_bytes: Callable[[Path], int] = _free_bytes,
                 record: Callable[[], dict] = this_release_record):
        """wait(seconds) runs between two checks of a running build; by default the
        provisioner waits check_seconds, or less when the build is cancelled meanwhile.
        record() gives this version's release record (executors/release_images.py)."""
        self.hub, self._run_local, self._popen, self._docker = hub, run, popen, docker
        self._clock, self._check, self._wait = clock, check_seconds, wait
        self._on_ready = on_ready
        self._free_bytes = free_bytes
        self._record = record
        self.listeners: list[Callable[[str], None]] = []
        self._lock = threading.Lock()
        self._active: set[str] = set()
        # Per running build: set once the researcher cancelled it (after scancel succeeded).
        self._cancels: dict[str, threading.Event] = {}
        # Targets whose build job a cancel request is stopping right now, so a watcher that
        # reads CANCELLED from sacct meanwhile reports it as the researcher's cancel.
        self._cancelling: set[str] = set()

    def _set(self, name: str, state: ImageStateName, message: str, *, reference=None,
             digest=None, sif_sha256=None, sif_stat=None, build_job=None,
             build_token=None, registry=False) -> ImageState:
        value = ImageState(state, reference, digest, message, self._clock(), sif_sha256,
                           sif_stat, build_job, build_token, registry)
        _save_state(self.hub, name, value)
        for listener in list(self.listeners):
            try:
                listener(name)
            except Exception:  # a listener's failure must not stop a build
                pass
        return value

    def _claim(self, name: str) -> threading.Event | None:
        """Mark a build of target name as running in this process, or None when one already
        runs."""
        with self._lock:
            if name in self._active:
                return None
            self._active.add(name)
            event = self._cancels[name] = threading.Event()
            return event

    def _release(self, name: str) -> None:
        with self._lock:
            self._active.discard(name)
            self._cancels.pop(name, None)
            self._cancelling.discard(name)

    def start(self, name: str, local_image: str, *, variant: str = "auto",
              background: bool = True) -> ImageState:
        """Start putting the engine image on target name: the published image of `variant`
        (auto: target_variant()) for the target's architecture, or local_image when the
        target cannot fetch that. While a build of it is uploading or building, here or as
        image-build.json records it, this raises BuildRunning: that build ends or is cancelled
        first, so two builds never write the same files."""
        if not re.fullmatch(LOCAL_IMAGE_PATTERN, local_image):
            raise ValueError(f"{local_image!r} is not a local Docker image reference such as "
                             + DEFAULT_IMAGE)
        recorded = build_state(self.hub, name)
        busy = BuildRunning(f"The engine image of target {name} is {recorded.state}. Wait for "
                            "that build to end, or cancel it first with: qcw targets image "
                            f"cancel {name}")
        if self._claim(name) is None:
            raise busy
        if recorded.state in ("uploading", "building"):
            self._release(name)
            raise busy
        try:
            state = self._set(name, "uploading", "Preparing the engine image for "
                                                 f"{self.hub.config(name).remote.host}.")
        except Exception:
            self._release(name)
            raise
        if background:
            threading.Thread(target=self._provision, args=(name, local_image, variant),
                             daemon=True, name=f"qcw-image-{name}").start()
            return state
        return self._provision(name, local_image, variant)

    def _provision(self, name: str, local_image: str, variant: str) -> ImageState:
        try:
            return self._provision_or_raise(name, local_image, variant)
        except BuildCancelled as exc:
            return self._set(name, "cancelled", str(exc))
        except Exception as exc:  # every failure ends as a recorded "failed" state
            return self._set(name, "failed", str(exc))
        finally:
            self._release(name)

    def _cancelled(self, name: str) -> bool:
        with self._lock:
            event = self._cancels.get(name)
        return event is not None and event.is_set()

    def cancel(self, name: str) -> ImageState:
        """Cancel the build of target name: during the upload the upload stops; on a cluster
        the build's Slurm job is cancelled with scancel over the interactive login; on a
        workstation, whose build runs detached, the workbench stops waiting for it. Raises
        BuildNotRunning when nothing uploads or builds, and NotConnected when the Slurm job
        needs the interactive login to be cancelled."""
        state = build_state(self.hub, name)
        with self._lock:
            event = self._cancels.get(name)
        if state.state not in ("uploading", "building"):
            raise BuildNotRunning(f"No image build runs for target {name}; its engine image is "
                                  f"{state.state}.")
        host = self.hub.config(name).remote.host
        if state.state == "building" and state.build_job:
            with self._lock:
                self._cancelling.add(name)
            try:
                self._scancel(name, state.build_job, host)
            except Exception:
                with self._lock:
                    self._cancelling.discard(name)
                raise
        if event is not None:  # the thread that runs the build records the cancel
            event.set()
            return build_state(self.hub, name)
        # No thread follows this build (the service stopped while it ran): record it now.
        return self._set(name, "cancelled", self._cancel_message(state, host),
                         reference=state.reference, digest=state.digest,
                         build_job=state.build_job, build_token=state.build_token)

    @staticmethod
    def _cancel_message(state: ImageState, host: str) -> str:
        if state.state == "uploading":
            return f"You cancelled the image build during the upload to {host}."
        if state.build_job:
            return f"You cancelled the image build (Slurm job {state.build_job}) on {host}."
        return (f"You cancelled the image build on {host}. The build runs detached there and "
                "may go on until it ends; the workbench uses a SIF file only when a build it "
                "follows records it.")

    def _scancel(self, name: str, slurm_id: str, host: str) -> None:
        result = self.hub.run(name, scancel(slurm_id), agent=False, interactive_only=True)
        if result.exit_status != 0 and not any(t in result.stderr for t in _ALREADY_ENDED):
            raise EngineUnavailable(f"scancel {slurm_id} failed on {host}: "
                                    f"{result.stderr.strip()}")

    def resume(self) -> None:
        """Follow, on a thread each, the builds that image-build.json records as building when
        the service starts. A build recorded as uploading cannot go on, because its upload
        ended with the last service, so it is recorded as failed."""
        for name in self.hub.names():
            state = build_state(self.hub, name)
            if state.state == "uploading":
                self._set(name, "failed", "The workbench service stopped during the upload of "
                                          "the engine image. Build the image again.")
            elif state.state == "building":
                if not (state.build_token and state.reference and state.digest):
                    self._set(name, "failed", "The workbench cannot follow this image build "
                                              "after a restart. Build the image again.",
                              reference=state.reference)
                elif self._claim(name) is not None:
                    threading.Thread(target=self._follow, args=(name, state), daemon=True,
                                     name=f"qcw-image-{name}").start()

    def _follow(self, name: str, state: ImageState) -> ImageState:
        remote = self.hub.config(name).remote
        try:
            return self._await_build(name, remote.host, f"{remote.remote_root}/images",
                                     state.build_token, state.reference, state.digest,
                                     state.build_job, registry=state.registry)
        except RegistryUnreachable:
            return self._set(name, "failed", f"The build job on {remote.host} could not "
                                             "download the image from GHCR. Build the image "
                                             "again: the workbench then uploads it from this "
                                             "computer when the cluster still cannot reach "
                                             "GHCR.", reference=state.reference)
        except Exception as exc:
            return self._set(name, "failed", str(exc), reference=state.reference)
        finally:
            self._release(name)

    def _check_disk(self, name: str, local_image: str, step: str = "docker save") -> None:
        """Refuse the build before docker save (or docker export) when the disk that holds the
        target's folder has less free space than the image's size plus DISK_MARGIN_BYTES."""
        folder = self.hub.target_dir(name)
        inspect = self._run_local([self._docker, "image", "inspect", "--format", "{{.Size}}",
                                   local_image], capture_output=True, text=True,
                                  **hidden_window_options())
        text = (inspect.stdout or "").strip()
        if inspect.returncode != 0 or not text.isdigit():
            raise RuntimeError(f"The size of the local engine image {local_image} could not be "
                               f"read: {(inspect.stderr or text).strip()}")
        size = int(text)
        need, free = size + DISK_MARGIN_BYTES, self._free_bytes(folder)
        if free < need:
            raise RuntimeError(
                f"{step} needs about {_gb(need)} free on the disk that holds {folder}: "
                f"the image takes about {_gb(size)}, and the workbench keeps "
                f"{_gb(DISK_MARGIN_BYTES)} more free. The disk has {_gb(free)} free. Free some "
                "space there and build the image again.")

    def _local_variant(self, local_image: str) -> str | None:
        inspect = self._run_local([self._docker, "image", "inspect", "--format", VARIANT_FORMAT,
                                   local_image], capture_output=True, text=True,
                                  **hidden_window_options())
        return read_variant(inspect.stdout) if inspect.returncode == 0 else None

    def _local_image_id(self, local_image: str) -> str:
        inspect = self._run_local([self._docker, "image", "inspect", "--format", "{{.Id}}",
                                   local_image], capture_output=True, text=True,
                                  **hidden_window_options())
        image_id = (inspect.stdout or "").strip()
        if inspect.returncode != 0 or not DIGEST_PATTERN.fullmatch(image_id):
            raise RuntimeError(f"The local engine image {local_image} was not found. Build it "
                               "with: qcw engine build")
        return image_id

    def _save_local(self, name: str, local_image: str, stem: str) -> Path:
        """docker save the image to a file in the target's folder."""
        archive = self.hub.target_dir(name) / f"upload-{stem}.tar"
        return self._write_local(name, [self._docker, "save", "-o", str(archive), local_image],
                                 archive, "docker save", local_image)

    def _image_environment(self, local_image: str) -> str:
        """The local image's environment as the lines of an enroot /etc/environment file
        (image_environment)."""
        inspect = self._run_local([self._docker, "image", "inspect", "--format",
                                   "{{json .Config.Env}}", local_image], capture_output=True,
                                  text=True, **hidden_window_options())
        if inspect.returncode != 0:
            raise RuntimeError(f"The environment of the local engine image {local_image} could "
                               f"not be read: {(inspect.stderr or '').strip()}")
        try:
            return image_environment(inspect.stdout or "")
        except ValueError as exc:
            raise RuntimeError(f"The engine image {local_image} cannot be built for enroot: "
                               f"{exc}.") from None

    def _export_local(self, name: str, local_image: str, stem: str, token: str) -> Path:
        """Write the image's root filesystem to a file in the target's folder as one flat tar:
        docker create makes a stopped container from the image, docker export writes its
        files, and docker rm removes the container in every case. The container is named after
        the target and this build, so builds for other targets never touch it."""
        archive = self.hub.target_dir(name) / f"upload-{stem}.rootfs.tar"
        container = _plain(f"qcw-export-{name}-{token}", "export container name")
        created = self._run_local([self._docker, "create", "--name", container, local_image],
                                  capture_output=True, text=True, **hidden_window_options())
        if created.returncode != 0 or not CONTAINER_ID.fullmatch(
                (created.stdout or "").strip()):
            raise RuntimeError(f"docker create {local_image} failed: "
                               f"{(created.stderr or created.stdout or '').strip()}")
        try:
            return self._write_local(name, [self._docker, "export", "-o", str(archive),
                                            container], archive, "docker export", local_image)
        finally:
            removed = self._run_local([self._docker, "rm", "-f", container],
                                      capture_output=True, text=True,
                                      **hidden_window_options())
            if removed.returncode != 0:
                log.warning("the container %s was not removed: %s", container,
                            (removed.stderr or "").strip())

    def _write_local(self, name: str, command: list[str], archive: Path, step: str,
                     local_image: str) -> Path:
        """Run docker save or docker export, which writes archive. A cancel stops it, and so
        does SAVE_TIMEOUT_SECONDS (provisional); either removes the partial file."""
        archive.unlink(missing_ok=True)
        try:
            code, stderr = self._run_stoppable(name, command, f"{step} {local_image}",
                                               f"{step} wrote {local_image}",
                                               SAVE_TIMEOUT_SECONDS)
        except BaseException:
            archive.unlink(missing_ok=True)
            raise
        if code != 0 or not archive.is_file():
            archive.unlink(missing_ok=True)
            raise RuntimeError(f"{step} {local_image} failed: {stderr.strip()}")
        return archive

    def _run_stoppable(self, name: str, command: list[str], step: str, doing: str,
                       seconds: float) -> tuple[int, str]:
        """Run a long local docker command and return its exit code and error output. A
        cancel stops it, and so does the time limit `seconds`; step names the command and
        doing what it was doing, in the messages."""
        proc = self._popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                           text=True, **hidden_window_options())
        deadline = time.monotonic() + seconds
        while True:
            try:
                _, stderr = proc.communicate(timeout=0.5)
                return proc.returncode, stderr or ""
            except subprocess.TimeoutExpired:
                stop = None
                if self._cancelled(name):
                    stop = BuildCancelled(f"You cancelled the image build while {doing}.")
                elif time.monotonic() >= deadline:
                    stop = RuntimeError(f"{step} did not finish within {seconds:g} s, "
                                        "so the workbench stopped it. Build the image again.")
                if stop is not None:
                    proc.kill()
                    proc.communicate()
                    raise stop from None

    def _send(self, name: str, command, archive: Path, local_image: str, host: str):
        """Stream archive from disk to command over the interactive login. Returns the result
        and the archive's SHA-256, taken from the bytes as they were sent."""
        digest = hashlib.sha256()
        reported = [0]

        def pieces():
            with open(archive, "rb") as fh:
                while piece := fh.read(CHUNK_BYTES):
                    if self._cancelled(name):  # the session closes the channel
                        raise BuildCancelled(f"You cancelled the image build during the "
                                             f"upload to {host}.")
                    digest.update(piece)
                    yield piece

        def progress(sent: int) -> None:
            if sent - reported[0] >= PROGRESS_EVERY_BYTES:
                reported[0] = sent
                self._set(name, "uploading", f"Uploaded {sent / 2**20:.0f} MB of "
                                             f"{local_image} to {host}.")

        source = pieces()
        try:
            result = self.hub.stream_in(name, command, source, idle_seconds=UPLOAD_IDLE_SECONDS,
                                        progress=progress)
        finally:
            # A stalled or failed upload leaves the generator suspended with the archive open;
            # closing it closes the file, which Windows needs before the archive is deleted.
            try:
                source.close()
            except ValueError:  # still running in the session's reader thread
                pass
        return result, "sha256:" + digest.hexdigest()

    def _provision_or_raise(self, name: str, local_image: str, setting: str) -> ImageState:
        from .hub import NotConnected

        config = self.hub.config(name)
        remote = config.remote
        host = remote.host
        if not self.hub.interactive_open(name):
            raise NotConnected(f"Not connected to {host}. Putting the engine image on it needs "
                               f"your interactive login to {host}, never the automation host; "
                               "connect from the workbench window.")
        facts = self.hub.facts(name)
        record = _Once(self._record)
        arch, variant = self._wanted(config, facts, setting, record)
        if arch is not None and variant is not None:
            reachable = facts.registry_reachable
            if remote.runtime == "docker" and reachable is True:
                try:
                    return self._pull_on_docker(name, find_image(record(), arch, variant),
                                                host)
                except ReleaseRecordError:
                    pass  # no published image to pull; _image_for says why when it matters
                except PullFailed as exc:
                    self._set(name, "uploading", f"The target could not pull the image from "
                                                 f"GHCR ({exc}); uploading it from this "
                                                 "computer instead.")
            elif remote.runtime in ("apptainer", "enroot") and reachable is not False:
                # A login node without curl reports nothing, so the build job finds out.
                try:
                    image = find_image(record(), arch, variant)
                except ReleaseRecordError:
                    image = None
                if image is not None:
                    try:
                        return self._fetch_on_host(name, config, image)
                    except RegistryUnreachable as exc:
                        self._set(name, "uploading", str(exc))
            local_image = self._image_for(name, local_image, arch, variant, record, host)
        return self._upload(name, config, local_image)

    def _wanted(self, config, facts, setting: str,
                record: Callable[[], dict]) -> tuple[str | None, str | None]:
        """The target's architecture and the image variant it gets, (None, None) before a
        probe has reported the architecture. An automatic variant follows the images the
        release record lists, or the Dockerfile's when the record cannot be had."""
        if facts is None or facts.arch is None:
            return None, None
        try:
            arch = normalise_arch(facts.arch)
        except ValueError as exc:
            raise RuntimeError(str(exc)) from None
        if setting != "auto":
            return arch, setting
        try:
            published = record()
        except ReleaseRecordError:
            published = None
        choice = target_variant(config, facts, published)
        return arch, None if choice is None else choice.variant

    def _image_for(self, name: str, local_image: str, arch: str, variant: str, record,
                   host: str) -> str:
        """The local image to upload to a target of architecture `arch` that gets `variant`:
        local_image when it is that image (an image without a variant label counts as any
        variant), otherwise the published one, pulled to this computer as variant_tag(). When
        the release record cannot be had, local_image of the right architecture is used."""
        local_arch = self._local_arch(local_image)
        local_variant = self._local_variant(local_image)
        if local_arch == arch and local_variant in (variant, None):
            return local_image
        try:
            image = find_image(record(), arch, variant)
        except ReleaseRecordError as exc:
            if local_arch != arch:
                raise RuntimeError(f"The local engine image {local_image} is for {local_arch}, "
                                   f"and {host} runs {arch} images. {exc}") from None
            self._set(name, "uploading", f"The {variant} image could not be downloaded "
                                         f"({str(exc).rstrip('.')}); uploading {local_image}, "
                                         f"the {local_variant} image, instead.")
            return local_image
        tag = variant_tag(variant, arch)
        self._set(name, "uploading", f"Downloading the {variant} image for {arch} to this "
                                     f"computer: {image.tag_reference}.")
        self._pull_local(name, image, tag)
        return tag

    def _local_arch(self, local_image: str) -> str:
        inspect = self._run_local([self._docker, "image", "inspect", "--format",
                                   "{{.Architecture}}", local_image], capture_output=True,
                                  text=True, **hidden_window_options())
        text = (inspect.stdout or "").strip()
        if inspect.returncode != 0:
            raise RuntimeError(f"The local engine image {local_image} was not found. Build it "
                               "with: qcw engine build")
        try:
            return normalise_arch(text)
        except ValueError:
            return text or "an unknown architecture"

    def _pull_local(self, name: str, image: ReleaseImage, tag: str) -> None:
        """Pull a published image to this computer by its manifest digest, check it against
        the release record and tag it `tag`."""
        reference = image.pull_reference
        code, stderr = self._run_stoppable(
            name, [self._docker, "pull", "--platform", image.platform, reference],
            f"docker pull {reference}", f"docker pull downloaded {image.tag_reference}",
            PULL_TIMEOUT_SECONDS)
        if code != 0:
            raise RuntimeError(f"docker pull {reference} failed: {stderr.strip()}")
        inspect = self._run_local([self._docker, "image", "inspect", "--format",
                                   PULLED_FORMAT, reference], capture_output=True, text=True,
                                  **hidden_window_options())
        try:
            check_pulled(image, inspect.stdout or "", tag)
        except ReleaseRecordError as exc:
            raise RuntimeError(str(exc)) from None
        tagged = self._run_local([self._docker, "tag", reference, tag], capture_output=True,
                                 text=True, **hidden_window_options())
        if tagged.returncode != 0:
            raise RuntimeError(f"docker tag {tag} failed: {(tagged.stderr or '').strip()}")

    def _pull_on_docker(self, name: str, image: ReleaseImage, host: str) -> ImageState:
        """Have a Docker workstation pull the published image by its manifest digest, check its
        image ID and architecture against the release record and tag it variant_tag(). Raises
        PullFailed when the pull itself fails, so the caller uploads the image instead."""
        reference, tag = image.pull_reference, variant_tag(image.variant, image.arch)
        self._set(name, "building", f"{host} is downloading the {image.variant} image for "
                                    f"{image.arch} from GHCR: {image.tag_reference}.")
        try:
            pulled = self.hub.run(name, ["docker", "pull", "--platform", image.platform,
                                         reference], agent=False, interactive_only=True,
                                  timeout=PULL_TIMEOUT_SECONDS)
        except EngineUnavailable as exc:
            raise PullFailed(str(exc).rstrip(".")) from None
        if self._cancelled(name):
            raise BuildCancelled(f"You cancelled the image build while {host} downloaded it.")
        if pulled.exit_status != 0:
            lines = pulled.stderr.strip().splitlines()
            raise PullFailed(lines[-1] if lines else
                             f"docker pull exited with code {pulled.exit_status}")
        # The format holds a space, so this command is a shell string, quoted word by word.
        inspect = self.hub.run(name, f"docker image inspect --format {shlex.quote(PULLED_FORMAT)} "
                                     f"{shlex.quote(reference)}", agent=False,
                               interactive_only=True)
        pulled_id, _, pulled_arch = inspect.text.strip().partition(" ")
        if inspect.exit_status != 0 or pulled_id != image.image_id:
            raise RuntimeError(f"The image that {host} pulled has the ID {pulled_id or 'none'}, "
                               "which differs from the image the release records "
                               f"({image.image_id}). Build the image again.")
        if pulled_arch != image.arch:
            raise RuntimeError(f"The image that {host} pulled is for {pulled_arch or 'an '
                               'unknown architecture'}, not {image.arch}. Build the image "
                               "again.")
        self._command(name, ["docker", "tag", reference, tag], host)
        record_variant(self.hub, name, image.image_id, image.variant)
        if self._on_ready is not None:
            self._on_ready(name, tag)
        return self._set(name, "ready", f"{tag} was pulled from GHCR on {host}.",
                         reference=tag, digest=image.image_id)

    def _upload(self, name: str, config, local_image: str) -> ImageState:
        """Put local_image on the target from this computer: docker load on a Docker
        workstation, otherwise an upload and a build job."""
        remote = config.remote
        host, root = remote.host, remote.remote_root
        image_id = self._local_image_id(local_image)
        variant = self._local_variant(local_image)
        if variant is not None:
            record_variant(self.hub, name, image_id, variant)
        stem = image_id.removeprefix("sha256:")[:12]
        # Names this build's script, log, exit file and local export container.
        token = f"{stem}-{new_id().replace('-', '')[:8]}"
        environment = None
        if remote.runtime == "enroot":
            environment = self._image_environment(local_image)
            self._check_disk(name, local_image, "docker export")
            archive = self._export_local(name, local_image, stem, token)
        else:
            self._check_disk(name, local_image)
            archive = self._save_local(name, local_image, stem)
        try:
            if self._cancelled(name):
                raise BuildCancelled(f"You cancelled the image build before its upload to "
                                     f"{host}.")
            if remote.runtime == "docker":
                return self._load_on_docker(name, local_image, image_id, archive, host)
            return self._build_on_host(name, config, local_image, image_id, stem, archive,
                                       host, root, environment, token)
        finally:
            try:
                archive.unlink(missing_ok=True)
            except OSError as exc:  # never hides the build's own error
                log.warning("the local archive %s was not deleted: %s", archive, exc)

    def _load_on_docker(self, name, local_image, image_id, archive, host) -> ImageState:
        result, _ = self._send(name, "docker load", archive, local_image, host)
        if result.exit_status != 0:
            raise RuntimeError(f"docker load failed on {host}: {result.stderr.strip()}")
        inspect = self.hub.run(
            name, f"docker image inspect --format '{{{{.Id}}}}' {shlex.quote(local_image)}",
            agent=False, interactive_only=True)
        loaded = inspect.text.strip()
        if inspect.exit_status != 0 or loaded != image_id:
            raise RuntimeError(f"After docker load, {local_image} on {host} has the image ID "
                               f"{loaded or 'none'}, not {image_id}, the local one.")
        if self._on_ready is not None:
            self._on_ready(name, local_image)
        return self._set(name, "ready", f"{local_image} is loaded on {host}.",
                         reference=local_image, digest=image_id)

    def _build_on_host(self, name, config, local_image, image_id, stem, archive, host, root,
                       environment: str | None, token: str) -> ImageState:
        """Upload the archive and build the image file from it: with apptainer build, or for
        enroot (environment is then the image's /etc/environment) with mksquashfs."""
        remote = config.remote
        images = f"{root}/images"
        sif = managed_image(root, image_id, remote.runtime)
        tar = (f"{images}/qcw-engine-{stem}.rootfs.tar" if environment is not None
               else f"{images}/qcw-engine-{stem}.tar")
        env = f"{images}/qcw-engine-{stem}.env"
        partial = f"{tar}.partial"
        _plain(partial, "archive path")
        self._command(name, mkdir(images), host)
        self._check_remote_disk(name, images, archive.stat().st_size, host)
        try:
            result, local_sha = self._send(
                name, f"sh -c {shlex.quote('cat > ' + shlex.quote(partial))}", archive,
                local_image, host)
            if result.exit_status != 0:
                error = result.stderr.strip()
                if "No space left" in error:
                    raise RuntimeError(f"The disk that holds {images} on {host} filled up "
                                       f"during the upload ({error}). Free some space there "
                                       "and build the image again.")
                raise RuntimeError(f"The upload to {host} failed: {error}")
            remote_sha = remote_sha256(self.hub, name, partial)
            if remote_sha != local_sha:
                raise RuntimeError(f"The upload of {local_image} to {host} arrived damaged: "
                                   f"{partial} has the SHA-256 {remote_sha}, not {local_sha}. "
                                   "Build the image again.")
        except BaseException:
            # A failed, stalled, damaged or cancelled upload leaves no partial file behind.
            self._remove_partial(name, partial, host)
            raise
        self._command(name, ["mv", "-f", partial, tar], host)
        files = {}
        if environment is None:
            script = _build_script(root, token, image_id, tar, sif, remote.slurm, remote.modules)
        else:
            script = _enroot_build_script(root, token, image_id, tar, env, sif, remote.slurm,
                                          remote.modules)
            files[env.rsplit("/", 1)[1]] = (environment.encode(), 0o644)
        files[f"build-{token}.sh"] = (script.encode(), 0o755)
        uploaded = self.hub.upload(name, untar_into(images), pack_stage_in(files, folders=False),
                                   agent=False, idle_seconds=UPLOAD_IDLE_SECONDS)
        if uploaded.exit_status != 0:
            raise RuntimeError(f"The build script could not be written on {host}: "
                               f"{uploaded.stderr.strip()}")
        if environment is not None:
            local_sha = "sha256:" + hashlib.sha256(environment.encode()).hexdigest()
            remote_sha = remote_sha256(self.hub, name, env)
            if remote_sha != local_sha:
                raise RuntimeError(f"The image's environment file arrived damaged on {host}: "
                                   f"{env} has the SHA-256 {remote_sha}, not {local_sha}. "
                                   "Build the image again.")
        return self._start_build(name, config, images, token, sif, image_id)

    def _fetch_on_host(self, name: str, config, image: ReleaseImage) -> ImageState:
        """Submit a build job that fetches the published image from the registry itself, with
        nothing uploaded. Raises RegistryUnreachable when the job exits NO_REGISTRY_EXIT."""
        remote = config.remote
        host, root = remote.host, remote.remote_root
        images = f"{root}/images"
        image_id = image.image_id
        token = f"{image_id.removeprefix('sha256:')[:12]}-{new_id().replace('-', '')[:8]}"
        sif = managed_image(root, image_id, remote.runtime)
        source = RegistrySource(image.manifest_digest, image_id, image.repository)
        files = {}
        if remote.runtime == "enroot":
            script = _enroot_build_script(root, token, image_id, None, None, sif, remote.slurm,
                                          remote.modules, source=source)
            files[f"fetch-{token}.sh"] = (fetch_script().encode(), 0o755)
        else:
            script = _build_script(root, token, image_id, None, sif, remote.slurm,
                                   remote.modules, source=source)
        files[f"build-{token}.sh"] = (script.encode(), 0o755)
        self._command(name, mkdir(images), host)
        uploaded = self.hub.upload(name, untar_into(images), pack_stage_in(files, folders=False),
                                   agent=False, idle_seconds=UPLOAD_IDLE_SECONDS)
        if uploaded.exit_status != 0:
            raise RuntimeError(f"The build script could not be written on {host}: "
                               f"{uploaded.stderr.strip()}")
        record_variant(self.hub, name, image_id, image.variant)
        return self._start_build(name, config, images, token, sif, image_id, registry=True)

    def _start_build(self, name: str, config, images: str, token: str, sif: str,
                     image_id: str, *, registry: bool = False) -> ImageState:
        """Start the build script images/build-<token>.sh: with sbatch on a cluster, detached
        on a workstation. Then follow it until it ends."""
        host = config.remote.host
        script_path = f"{images}/build-{token}.sh"
        if self._cancelled(name):
            raise BuildCancelled(f"You cancelled the image build before it started on {host}.")
        build_job = None
        if config.kind == "slurm":
            started = self.hub.run(name, ["sbatch", "--parsable", script_path], agent=False,
                                   interactive_only=True)
        else:
            detached = f"nohup sh {script_path} > {images}/build-{token}.out 2>&1 &"
            started = self.hub.run(name, f"sh -c {shlex.quote(detached)}", agent=False,
                                   interactive_only=True)
        if started.exit_status != 0:
            raise RuntimeError(f"The image build could not start on {host}: "
                               f"{started.stderr.strip()}")
        if config.kind == "slurm":
            try:
                build_job = parse_sbatch(started.text)
            except ValueError as exc:
                raise RuntimeError(f"The image build job on {host} could not be followed: "
                                   f"{exc}") from None
        self._set(name, "building", self._building_message(sif, host, build_job),
                  reference=sif, digest=image_id, build_job=build_job, build_token=token,
                  registry=registry)
        return self._await_build(name, host, images, token, sif, image_id, build_job,
                                 registry=registry)

    def _remove_partial(self, name: str, partial: str, host: str) -> None:
        try:
            self._command(name, ["rm", "-f", partial], host, check=False)
        except EngineUnavailable as exc:  # the next build overwrites the partial file
            log.warning("the partial upload %s on %s was not removed: %s", partial, host, exc)

    def _check_remote_disk(self, name: str, folder: str, size: int, host: str) -> None:
        """Refuse the upload when the disk that holds folder on the host has less free space
        than the archive and the image file built from it need: about twice the archive, plus
        DISK_MARGIN_BYTES (provisional). df -Pk prints POSIX columns in kilobytes. When df
        cannot answer, the upload goes ahead and a full disk is reported when it happens."""
        result = self.hub.run(name, ["df", "-Pk", folder], agent=False, interactive_only=True)
        lines = result.text.strip().splitlines()
        fields = lines[-1].split() if result.exit_status == 0 and len(lines) >= 2 else []
        if len(fields) < 4 or not fields[3].isdigit():
            log.warning("df -Pk %s on %s gave no free space (exit %s): %s", folder, host,
                        result.exit_status, result.stderr.strip())
            return
        free, need = int(fields[3]) * 1024, 2 * size + DISK_MARGIN_BYTES
        if free < need:
            raise RuntimeError(
                f"The disk that holds {folder} on {host} has {_gb(free)} free, and the upload "
                f"and the build need about {_gb(need)}: {_gb(size)} for the archive, about as "
                f"much again for the image file, and {_gb(DISK_MARGIN_BYTES)} more. Free some "
                "space there, or choose a remote_root on a larger disk, and build the image "
                "again.")

    def _command(self, name, command, host, *, check=True):
        result = self.hub.run(name, command, agent=False, interactive_only=True)
        if check and result.exit_status != 0:
            raise RuntimeError(f"{command[0]} failed on {host}: {result.stderr.strip()}")
        return result

    def _pause(self, name: str) -> None:
        """Wait before the next check of a build: check_seconds, or less when the build is
        cancelled meanwhile. The check then runs only when the target's gate allows it."""
        if self._wait is not None:
            self._wait(self._check)
            return
        with self._lock:
            event = self._cancels.get(name)
        if event is not None:
            event.wait(self._check)

    def _exit_code(self, name: str, images: str, token: str) -> str | None:
        result = self.hub.run(name, ["cat", f"{images}/build-{token}.exit"], agent=False,
                              interactive_only=True)
        return result.text.strip() if result.exit_status == 0 else None

    def _job_ended(self, name: str, slurm_id: str):
        """The build job's Slurm record once Slurm reports it ended, "gone" when Slurm no longer
        knows the job, and None while it is queued or running or its state is not known. sacct
        answers first; scontrol answers when accounting is off or has no record yet."""
        result = self.hub.run(name, sacct([slurm_id]), agent=False, interactive_only=True)
        record = None
        if result.exit_status == 0:
            record = parse_sacct(result.text).get(slurm_id)
        elif not accounting_disabled(result.stderr):
            log.warning("sacct for the image build job %s failed: %s", slurm_id,
                        result.stderr.strip())
            return None
        if record is None:
            shown = self.hub.run(name, scontrol_show(slurm_id), agent=False,
                                 interactive_only=True)
            if shown.exit_status != 0:
                return "gone" if unknown_job(shown.stderr) else None
            record = parse_scontrol(shown.text)
        if record is None or execution_state(record) in (
                ExecutionState.QUEUED, ExecutionState.RUNNING, ExecutionState.UNKNOWN):
            return None
        return record

    def _await_build(self, name, host, images, token, sif, image_id,
                     build_job=None, *, registry: bool = False) -> ImageState:
        try:
            return self._check_until_ended(name, host, images, token, sif, image_id, build_job,
                                           registry)
        finally:
            try:
                self.hub.poll_gate(name).withdraw(GATE_PARTY)
            except KeyError:
                pass  # the target was removed meanwhile, and its gate with it

    def _check_until_ended(self, name, host, images, token, sif, image_id,
                           build_job, registry: bool) -> ImageState:
        from .hub import NotConnected

        kept = {"reference": sif, "digest": image_id, "build_job": build_job,
                "build_token": token, "registry": registry}
        log_file = f"{images}/build-{token}.out"
        waiting = None
        while True:
            self._pause(name)
            if self._cancelled(name):
                return self._set(name, "cancelled", self._cancel_message(
                    ImageState("building", sif, image_id, "", None, build_job=build_job), host),
                    **kept)
            gate = self.hub.poll_gate(name)
            if not gate.begin_if_due(GATE_PARTY):
                continue  # the target was checked less than its interval ago, or the job
                # poll is owed this turn (remote/polling.py)
            try:
                ended = code = None
                if build_job is None:  # a workstation: the detached build's exit file
                    code = self._exit_code(name, images, token)
                else:
                    ended = self._job_ended(name, build_job)
                    if ended is not None:  # the script writes its exit file before it ends
                        code = self._exit_code(name, images, token)
                gate.finished(changed=ended is not None or code is not None)
            except (NotConnected, EngineUnavailable):
                gate.finished(changed=False)
                if waiting is None:
                    waiting = (f"Building {sif} on {host}; the workbench checks the build "
                               "again when you connect.")
                    self._set(name, "building", waiting, **kept)
                continue
            if waiting is not None:  # the check worked again after a drop
                waiting = None
                self._set(name, "building", self._building_message(sif, host, build_job),
                          **kept)
            if code is not None:
                if code == str(NO_REGISTRY_EXIT) and registry:
                    raise RegistryUnreachable(f"The build job on {host} could not download the "
                                              "image from GHCR; uploading it from this "
                                              "computer instead.")
                if code != "0":
                    return self._set(name, "failed",
                                     self._build_failed(name, code, host, log_file, registry) +
                                     self._copied_log(name, log_file, token),
                                     reference=sif)
                return self._record_ready(name, host, sif, image_id)
            if ended is None:
                continue
            if ended == "gone":
                return self._set(name, "failed",
                                 f"Slurm no longer knows the image build job {build_job} on "
                                 f"{host}, and the build left no exit code. Build the image "
                                 "again.", **kept)
            with self._lock:
                ours = name in self._cancelling
            if ended.state == "CANCELLED":
                message = (f"You cancelled the image build (Slurm job {build_job}) on {host}."
                           if ours else
                           f"The image build job {build_job} on {host} was cancelled outside "
                           "the workbench before it finished. Build the image again.")
                return self._set(name, "cancelled", message, **kept)
            limit = {"TIMEOUT": f" (its time limit is {BUILD_TIME})",
                     "OUT_OF_MEMORY": f" (it asks Slurm for {BUILD_MEMORY} of memory)"}.get(
                ended.state, "")
            return self._set(name, "failed",
                             f"The image build job {build_job} on {host} ended as "
                             f"{ended.state} before the build finished{limit}. Its output is "
                             f"in {log_file}. Build the image again."
                             + self._copied_log(name, log_file, token), **kept)

    def _copied_log(self, name: str, log_file: str, token: str) -> str:
        """Copy the end of a failed build's output into the target's folder, so it can be read
        without a login of one's own, and name the copy; "" when it cannot be read."""
        try:
            result = self.hub.run(name, ["tail", "-c", str(LOG_TAIL_BYTES), log_file],
                                  agent=False, interactive_only=True)
        except Exception as exc:  # the login dropped: the message still names the remote file
            log.warning("could not copy the image build log %s: %s", log_file, exc)
            return ""
        if result.exit_status != 0:
            return ""
        local = self.hub.target_dir(name) / f"image-build-{token}.out"
        _write(local, result.text)
        return f" The workbench copied the end of that output to {local}."

    def _build_failed(self, name: str, code: str, host: str, log_file: str,
                      registry: bool = False) -> str:
        if self.hub.config(name).remote.runtime != "enroot":
            tool = "apptainer pull" if registry else "apptainer build"
            return f"{tool} exited with code {code} on {host}. Its output is in {log_file}."
        if code == str(MKSQUASHFS_MISSING_EXIT):
            return (f"mksquashfs is not on the compute node, so the image could not be built on "
                    f"{host}. Ask the site for squashfs-tools on its compute nodes, or use the "
                    f"Apptainer runtime if the cluster offers it. The build's output is in "
                    f"{log_file}.")
        if registry and code == "1":
            return (f"The enroot image build on {host} exited with code 1: the image downloaded "
                    "from GHCR failed a check against the release record, or a later step "
                    f"failed. Its output is in {log_file}.")
        if code == str(ENV_REFUSED_EXIT):
            return (f"The image's environment file on {host} holds a line that is not a plain "
                    f"NAME=value pair, so the build stopped. Its output is in {log_file}. Build "
                    "the image again.")
        killed = (f" Code {KILLED_EXIT} means it was killed, which Slurm does when a job "
                  f"uses more than its memory ({BUILD_MEMORY} for an image build)."
                  if code == KILLED_EXIT else "")
        return (f"The enroot image build exited with code {code} on {host}.{killed} Its output "
                f"is in {log_file}.")

    @staticmethod
    def _building_message(sif: str, host: str, build_job: str | None) -> str:
        return f"Building {sif} on {host}" + (f" in Slurm job {build_job}." if build_job
                                              else ".")

    def _record_ready(self, name, host, sif, image_id) -> ImageState:
        """Record the built image file by its own SHA-256, size and modification time, after
        checking that its digest file names the image it was built from."""
        self.hub.refresh_facts(name, sif)  # the probe now finds the SIF and its digest file
        facts = self.hub.facts(name)
        if facts is None or facts.image_stat is None or facts.image_digest != image_id:
            return self._set(name, "failed",
                             f"The build on {host} reported success, but {sif} or its digest "
                             f"file does not name {image_id}. Build the image again.",
                             reference=sif)
        sif_sha = remote_sha256(self.hub, name, sif)
        state = self._set(name, "ready", f"{sif} is ready on {host}.", reference=sif,
                          digest=image_id, sif_sha256=sif_sha, sif_stat=facts.image_stat)
        _save_ready(self.hub, name, state)
        return state

