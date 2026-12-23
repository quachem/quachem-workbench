import os
import re
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from ..core.bundle import DIGEST_PATTERN, OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
from ..core.calculation import Task
from ..core.gpu import GpuProbe, job_wants_gpu, parse_probe_output
from ..core.gpu_memory import GpuMemoryRequest
from ..core.methods import METHODS
from ..core.processes import hidden_window_options
from .arch import (
    VARIANT_FORMAT,
    full_variant,
    job_kind,
    layers_message,
    normalise_arch,
    read_variant,
    required_layers,
    variant_layers,
)
from .base import (
    KIND_LABEL,
    Allocation,
    Capacity,
    EngineUnavailable,
    ExecutionState,
    ExecutorDefaults,
    ProgressRead,
    Submission,
    SubmissionFailed,
    gpu_memory_env,
    read_bundle_progress,
    script_docker_isolation,
)
from .release_images import (
    PULLED_FORMAT,
    ReleaseRecordError,
    check_pulled,
    find_image,
    this_release_record,
)

CommandRunner = Callable[[list[str]], subprocess.CompletedProcess]
# Runner exit codes: 0 completed result, 2 failed result (both mean the runner finished).
_RUNNER_FINISHED = {0, 2}
_MAX_TRANSIENT_ERRORS = 3  # consecutive UNKNOWN states tolerated by run_to_completion
# The Docker daemon's error when it has no runtime for a --gpus request (moby
# daemon/errors.go, incompatibleDeviceRequest: "could not select device driver %q with
# capabilities: %v"). The daemon raises it when the container starts, so a created container
# remains and is removed.
NO_GPU_RUNTIME = "could not select device driver"
# The daemon's error when another container holds the name (moby daemon/names.go: "Conflict.
# The container name %q is already in use by container %q").
_NAME_CONFLICT = re.compile(r'The container name "/?[^"]+" is already in use', re.IGNORECASE)
JOB_LABEL = "qcw.job_id"
# The allocation is recorded on the container too, so a job adopted after a crash, or after a
# `docker run` that timed out while the daemon still created the container, keeps its CPUs and
# GPU. The GPU label is "none" for a container started without --gpus.
CPUS_LABEL = "qcw.cpus"
GPU_LABEL = "qcw.gpu_device"
CACHE_VOLUME = "qcw-cupy-cache"
_HOST_DEFAULT = object()
_FIND_FORMAT = (f'{{{{.Names}}}}\t{{{{.Label "{CPUS_LABEL}"}}}}\t'
                f'{{{{.Label "{GPU_LABEL}"}}}}')


# The Docker CLI's errors when the daemon cannot be reached: on Linux and macOS ("Cannot connect
# to the Docker daemon at unix:///var/run/docker.sock. Is the docker daemon running?") and under
# Docker Desktop on Windows ("error during connect: ... open //./pipe/dockerDesktopLinuxEngine:
# The system cannot find the file specified."), and since Docker 29 ("failed to connect to the
# docker API at npipe:////./pipe/...; check if the path is correct and if the daemon is running").
# They are compared in lower case.
_DAEMON_UNREACHABLE = ("cannot connect to the docker daemon", "error during connect",
                       "is the docker daemon running", "docker daemon is not running",
                       "failed to connect to the docker api")
# Seconds a Docker CLI call may take before the daemon counts as unreachable. A detached
# `docker run -d` returns once the container is created; `docker run --rm` (the GPU probe and the
# kernel-cache setup) waits for a short container to finish; image builds and pulls take minutes.
COMMAND_TIMEOUT_SECONDS = 60.0
RUN_TO_EXIT_TIMEOUT_SECONDS = 300.0
IMAGE_TIMEOUT_SECONDS = 3600.0


class CommandTimedOut(Exception):
    """A command did not finish within its timeout."""


def daemon_unreachable(stderr: str) -> bool:
    lowered = stderr.lower()
    return any(text in lowered for text in _DAEMON_UNREACHABLE)


def command_timeout(args: list[str]) -> float:
    verb = args[1] if len(args) > 1 else ""
    if verb in ("build", "pull", "push") or args[1:3] == ["image", "pull"]:
        return IMAGE_TIMEOUT_SECONDS
    if verb == "run" and "-d" not in args:
        return RUN_TO_EXIT_TIMEOUT_SECONDS
    return COMMAND_TIMEOUT_SECONDS


def _default_runner(args: list[str]) -> subprocess.CompletedProcess:
    timeout = command_timeout(args)
    try:
        return subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", check=False, timeout=timeout,
                              **hidden_window_options())
    except subprocess.TimeoutExpired as exc:
        raise CommandTimedOut(f"{' '.join(args[:2])} did not finish within {timeout:g} s") from exc


def _report(message: str) -> None:
    """Write a note to stderr, which never holds --json output."""
    print(f"qcw: {message}", file=sys.stderr)


def default_run_as(platform: str = sys.platform) -> str | None:
    """The --user value for the engine container. On Linux, files the container writes into the
    bind-mounted bundle keep the container's UID, so the container runs as the host user. Docker
    Desktop on Windows and macOS maps bind-mount ownership to the host user itself, so the
    image's own unprivileged user runs there."""
    if platform.startswith("linux"):
        return f"{os.getuid()}:{os.getgid()}"
    return None


def handle_for(job_id: str) -> str:
    return f"qcw-{job_id}"


def wants_gpu(bundle: JobBundle) -> bool:
    return job_wants_gpu(bundle.calculation, bundle.script, periodic=bundle.periodic)


def can_fall_back_to_cpu(bundle: JobBundle) -> bool:
    """True for an auto job whose method also runs its task on the CPU. Every periodic method
    runs on the CPU."""
    if bundle.periodic is not None:
        return bundle.periodic.resolved.value("device") == "auto"
    calc = bundle.calculation
    return calc is not None and calc.value("device") == "auto" and (
        calc.task == Task.SINGLE_POINT or METHODS[calc.value("method")].cpu_gradients)


class LocalDockerExecutor(ExecutorDefaults):
    name = "local"
    owns_delayed_start = False
    min_poll_seconds = 2.0

    def __init__(self, image: str, docker: str = "docker", gpus: bool | None = None,
                 cpus: int | None = None, command_runner: CommandRunner | None = None,
                 run_as: str | None | object = _HOST_DEFAULT, cache_volume: str = CACHE_VOLUME,
                 release_record: Callable[[], dict] = this_release_record):
        """release_record gives the release record from which a job that needs add-on layers
        missing from `image` downloads the -full image."""
        if cpus is not None and cpus < 1:
            raise ValueError(f"cpus must be at least 1 (got {cpus})")
        self.image = image
        self.docker = docker
        self.gpus = shutil.which("nvidia-smi") is not None if gpus is None else gpus
        self._cpus = cpus  # None: Docker's own CPU count (docker info NCPU), read on first use
        self._gpu_devices: tuple[str, ...] | None = None
        self._run = command_runner or _default_runner
        self.run_as = default_run_as() if run_as is _HOST_DEFAULT else run_as
        self.cache_volume = cache_volume
        self._release_record = release_record
        self._cache_ready = False
        self._cache_lock = threading.Lock()
        self.last_error: str | None = None
        # Set when docker run reports that it has no GPU runtime, so that later auto jobs
        # start without --gpus.
        self.gpu_runtime_missing = False

    def _docker(self, *args: str) -> subprocess.CompletedProcess:
        """Run one Docker CLI command. Docker missing, a command that times out and a daemon
        that cannot be reached raise EngineUnavailable, so the job manager keeps the job and
        tries again; any other non-zero exit is returned for the caller to judge."""
        try:
            proc = self._run([self.docker, *args])
        except FileNotFoundError as exc:
            raise EngineUnavailable(
                f"Docker was not found ({self.docker}). Install Docker Desktop and retry."
            ) from exc
        except CommandTimedOut as exc:
            raise EngineUnavailable(f"Docker did not answer: {exc}") from exc
        if proc.returncode != 0 and daemon_unreachable(proc.stderr or ""):
            command = " ".join(args[:2]) if args[0] in ("image", "volume") else args[0]
            raise EngineUnavailable(
                f"docker {command} failed: Docker is not running or cannot be reached "
                f"({proc.stderr.strip()}). Start Docker Desktop; waiting jobs start once it is "
                "back.")
        return proc

    def image_reference(self, image: str | None = None) -> EngineImage:
        """The ID of `image` (by default the executor's image) in the local daemon."""
        image = image or self.image
        proc = self._docker("image", "inspect", "--format", "{{.Id}}", image)
        if proc.returncode != 0:
            detail = proc.stderr.strip()
            raise EngineUnavailable(
                f"The engine image {image} was not found"
                + (f" ({detail})" if detail else "") + ". Build it with: qcw engine build"
            )
        digest = proc.stdout.strip()
        if not DIGEST_PATTERN.fullmatch(digest):
            raise EngineUnavailable(
                f"Docker did not report an image ID for {image} (got {digest!r}). "
                "Build the image with: qcw engine build"
            )
        return EngineImage(reference=image, digest=digest)

    def _variant(self, image: str) -> str | None:
        """The variant label of a local image; None when the image or its label is missing."""
        proc = self._docker("image", "inspect", "--format", VARIANT_FORMAT, image)
        return read_variant(proc.stdout) if proc.returncode == 0 else None

    def image_for(self, bundle: JobBundle) -> str:
        """The image the job runs on: the executor's image, unless the job needs add-on layers
        it lacks. Then the -full image of the same device runs, tagged
        qcw-engine:<ENGINE_VERSION>-<variant>-<arch>, downloaded from the release record when
        this computer does not have it yet. A job whose image cannot be had fails before it
        starts. An image without a variant label counts as the plain image of this computer's
        device."""
        from .. import ENGINE_VERSION

        layers = required_layers(job_kind(bundle))
        if not layers:
            return self.image
        variant = self._variant(self.image) or ("gpu" if self.gpus else "cpu")
        if layers <= variant_layers(variant):
            return self.image
        full = full_variant(variant)
        version = self._docker("version", "--format", "{{.Server.Arch}}")
        if version.returncode != 0:
            raise EngineUnavailable(f"docker version failed: {version.stderr.strip()}")
        try:
            arch = normalise_arch(version.stdout)
        except ValueError as exc:
            raise SubmissionFailed(str(exc)) from None
        tag = f"qcw-engine:{ENGINE_VERSION}-{full}-{arch}"
        if layers <= variant_layers(self._variant(tag) or "cpu"):
            return tag
        try:
            self._pull(full, arch, tag)
        except ReleaseRecordError as exc:
            lacking = layers_message(layers, variant, "this computer's")
            reason = str(exc).rstrip(".")
            raise SubmissionFailed(
                f"{lacking}, and the {full} image could not be downloaded: {reason}. Get it "
                f"with: qcw engine build --variant {full} --tag {tag}") from None
        return tag

    def _pull(self, variant: str, arch: str, tag: str) -> None:
        """Pull `variant` for `arch` by the manifest digest that the release record gives, check
        it as qcw engine build does, and tag it `tag`. Raises ReleaseRecordError."""
        image = find_image(self._release_record(), arch, variant)
        _report(f"downloading the {variant} image for {arch}: {image.tag_reference}")
        reference = image.pull_reference
        pulled = self._docker("pull", "--platform", image.platform, reference)
        if pulled.returncode != 0:
            raise ReleaseRecordError(f"docker pull {reference} failed: {pulled.stderr.strip()}")
        inspected = self._docker("image", "inspect", "--format", PULLED_FORMAT, reference)
        if inspected.returncode != 0:
            raise ReleaseRecordError(f"docker image inspect {reference} failed: "
                                     f"{inspected.stderr.strip()}")
        check_pulled(image, inspected.stdout, tag)
        tagged = self._docker("tag", reference, tag)
        if tagged.returncode != 0:
            raise ReleaseRecordError(f"docker tag {tag} failed: {tagged.stderr.strip()}")

    def _cpu_count(self) -> int:
        """The CPUs Docker can use. Under Docker Desktop this is the virtual machine's count,
        which can be lower than the host's."""
        if self._cpus is None:
            proc = self._docker("info", "--format", "{{.NCPU}}")
            text = proc.stdout.strip()
            if proc.returncode != 0 or not text.isdigit() or int(text) < 1:
                raise EngineUnavailable(f"docker info failed: {proc.stderr.strip() or text!r}")
            self._cpus = int(text)
        return self._cpus

    def _gpu_list(self) -> tuple[str, ...]:
        if not self.gpus:
            return ()
        if self._gpu_devices is None:
            try:
                proc = self._run(["nvidia-smi", "--query-gpu=index", "--format=csv,noheader"])
            except FileNotFoundError:
                self._gpu_devices = ()
            except CommandTimedOut:
                return ()  # asked again on the next call
            else:
                if proc.returncode != 0:
                    return ()  # a driver that failed once may answer later; not cached
                self._gpu_devices = tuple(line.strip() for line in proc.stdout.splitlines()
                                          if line.strip().isdigit())
        return self._gpu_devices

    def capacity(self) -> Capacity:
        return Capacity(cpus=self._cpu_count(), gpu_devices=self._gpu_list(),
                        gpu_runtime=self.gpus)

    def build_run_command(self, bundle_dir: Path, name: str, *, gpus: bool,
                          cpus: int | None = None, gpu_device: str = "all",
                          job_id: str | None = None, script: bool = False,
                          image: str | None = None,
                          gpu_memory: GpuMemoryRequest | None = None) -> list[str]:
        # The runner records the tag and the image ID in the result, and docker runs the image
        # by that ID, so the image that runs is the one recorded even if the tag moves. The ID
        # comes from the local daemon, so a missing image raises EngineUnavailable before any
        # container is created.
        image = self.image_reference(image)
        threads = cpus if cpus is not None else self._cpu_count()
        cmd = [self.docker, "run", "-d", "--name", name, "--network", "none"]
        if job_id is not None:
            cmd += ["--label", f"{JOB_LABEL}={job_id}",
                    "--label", f"{CPUS_LABEL}={threads}",
                    "--label", f"{GPU_LABEL}={gpu_device if gpus else 'none'}"]
        if script:
            cmd += ["--label", f"{KIND_LABEL}=script"]
        if self.run_as is not None:
            cmd += ["--user", self.run_as]
        if script:
            bundle = Path(bundle_dir).resolve()
            cmd += script_docker_isolation(str(bundle), str(bundle / OUTPUT_DIR), threads)
        else:
            cmd += ["-v", f"{Path(bundle_dir).resolve()}:/bundle",
                    "-v", f"{self.cache_volume}:/cache",
                    "--cpus", str(threads),
                    "-e", f"OMP_NUM_THREADS={threads}"]
        cmd += ["-e", f"QCW_IMAGE_REFERENCE={image.reference}",
                "-e", f"QCW_IMAGE_DIGEST={image.digest}"]
        if gpus:
            # The runner warns when an auto job given a GPU runs on the CPU (runner/device.py).
            cmd += ["-e", "QCW_GPU_ASSIGNED=1",
                    "--gpus", "all" if gpu_device == "all" else f"device={gpu_device}"]
            for item in gpu_memory_env(gpu_memory):
                cmd += ["-e", item]
        return cmd + [image.digest, "/bundle"]

    def probe_gpu(self) -> GpuProbe:
        """Run the runner's GPU probe in the engine container, with no network and the same GPU
        flag a job would get. It never raises for a probe failure, which gives gpu=None and a
        reason; a missing image or Docker raises EngineUnavailable."""
        image = self.image_reference()
        cmd = ["run", "--rm", "--network", "none"]
        if self.gpus:
            cmd += ["--gpus", "all"]
        cmd += ["--entrypoint", "python", image.digest, "-m", "qchem_workbench.runner.gpuprobe"]
        proc = self._docker(*cmd)
        if proc.returncode != 0:
            stderr = proc.stderr.strip()
            if NO_GPU_RUNTIME in stderr:
                return GpuProbe(None, f"Docker has no GPU runtime ({stderr})")
            return GpuProbe(None, f"the GPU probe container exited with code "
                                  f"{proc.returncode}: {stderr}")
        probe = parse_probe_output(proc.stdout)
        if probe.gpu is None and not self.gpus:
            return GpuProbe(None, f"{probe.reason}; nvidia-smi was not found on this computer, "
                                  "so containers start without --gpus")
        return probe

    def stage_in(self, bundle_dir: Path) -> None:
        return None  # the bundle folder is already on this machine

    def _remove_if_never_started(self, name: str) -> str | None:
        """Remove a container that docker created but never started, which holds the name.
        Returns None when no container holds the name afterwards, otherwise why one still may;
        a failure is also written to stderr and never raised."""
        try:
            state = self._docker("inspect", "-f", "{{.State.Status}}", name)
            if state.returncode != 0:
                return None  # no container was created
            status = state.stdout.strip()
            if status != "created":
                return f"it is in state {status!r}"
            removed = self._docker("rm", "-f", name)
            if removed.returncode == 0:
                return None
            detail = f"docker rm failed: {removed.stderr.strip()}"
        except Exception as exc:  # a cleanup failure must not replace the error being raised
            detail = f"{type(exc).__name__}: {exc}"
        _report(f"could not remove the container {name}, which never started ({detail})")
        return detail

    def _ensure_cache_volume(self) -> None:
        """Create the kernel cache volume if it is missing and set /cache and /cache/cupy to the
        mode the engine image expects (1777), so a job running as any UID can write the kernel
        cache. The setup container is idempotent, so it runs once per executor instance before
        the first job, whether or not the volume already existed; a setup that failed is
        therefore run again by the next submit. A lock keeps concurrent submits from starting a
        job before setup has finished."""
        if self._cache_ready:
            return
        with self._cache_lock:
            if self._cache_ready:
                return
            if self._docker("volume", "inspect", self.cache_volume).returncode != 0:
                created = self._docker("volume", "create", self.cache_volume)
                if created.returncode != 0:
                    raise EngineUnavailable(
                        f"The kernel cache volume {self.cache_volume} could not be created: "
                        f"{created.stderr.strip()}")
            image = self.image_reference()
            setup = self._docker(
                "run", "--rm", "--network", "none", "--user", "0", "--entrypoint", "sh",
                "-v", f"{self.cache_volume}:/cache", image.digest, "-c",
                "mkdir -p /cache/cupy && chmod 1777 /cache /cache/cupy")
            if setup.returncode != 0:
                raise EngineUnavailable(
                    f"The kernel cache volume {self.cache_volume} could not be set up: "
                    f"{setup.stderr.strip()}")
            self._cache_ready = True

    def submit(self, bundle_dir: Path, allocation: Allocation | None = None,
               begin_at: datetime | None = None) -> Submission:
        if begin_at is not None:
            raise ValueError("the local executor does not own delayed starts; the scheduler "
                             "starts the job at its start time")
        bundle = JobBundle.read(Path(bundle_dir))
        name = handle_for(bundle.job_id)
        alloc = allocation or Allocation(cpus=self._cpu_count(), gpu_device="all")
        image = self.image_for(bundle)
        script = bundle.script is not None
        if script:
            # The bundle is mounted read-only, so output/ must exist before the container
            # starts; Docker would otherwise create it as root on Linux.
            (Path(bundle_dir) / OUTPUT_DIR).mkdir(exist_ok=True)
        else:
            self._ensure_cache_volume()
        gpus = (alloc.gpu_device is not None and self.gpus and wants_gpu(bundle)
                and not (self.gpu_runtime_missing and can_fall_back_to_cpu(bundle)))
        cmd = self.build_run_command(bundle_dir, name, gpus=gpus, cpus=alloc.cpus,
                                     gpu_device=alloc.gpu_device or "all", job_id=bundle.job_id,
                                     script=script, image=image, gpu_memory=alloc.gpu_memory)
        proc = self._docker(*cmd[1:])
        if proc.returncode == 0:
            return Submission(job_id=bundle.job_id, handle=name)
        stderr = proc.stderr.strip()
        if _NAME_CONFLICT.search(stderr):
            # The name belongs to another container, which may be a running job. Leave it alone.
            raise SubmissionFailed(
                f"A container for this job already exists: {name}. "
                f"If it is stale, run: docker rm -f {name}"
            )
        leftover = self._remove_if_never_started(name)
        if gpus and NO_GPU_RUNTIME in stderr:
            self.gpu_runtime_missing = True
            if can_fall_back_to_cpu(bundle) and leftover is not None:
                raise SubmissionFailed(
                    f"Docker has no GPU runtime ({stderr}), and the container {name}, which "
                    f"never started, could not be removed before the job was started again "
                    f"on the CPU ({leftover}). Remove it with: docker rm -f {name}"
                )
            if can_fall_back_to_cpu(bundle):
                _report(f"Docker has no GPU runtime ({stderr}), so this auto job runs without "
                        "the GPU, on the CPU.")
                return self.submit(bundle_dir, allocation)
            raise EngineUnavailable(
                "This job needs the GPU, but Docker has no GPU runtime, so containers cannot "
                f"use the NVIDIA GPU (docker run: {stderr}). Install the NVIDIA Container "
                "Toolkit (on Windows, use Docker Desktop with the WSL2 backend), or choose a "
                "device and method that run on the CPU."
            )
        raise SubmissionFailed(f"docker run failed: {stderr}")

    def status(self, submission: Submission) -> ExecutionState:
        try:
            proc = self._docker("inspect", "-f", "{{.State.Status}} {{.State.ExitCode}}",
                                submission.handle)
        except EngineUnavailable as exc:
            self.last_error = str(exc)
            return ExecutionState.UNKNOWN
        if proc.returncode != 0:
            stderr = proc.stderr.strip()
            # Docker 29 writes this in lower case ("error: no such object: ..."), older
            # versions capitalise it, so the match ignores case.
            if "no such object" in stderr.lower() or "no such container" in stderr.lower():
                self.last_error = None
                return ExecutionState.GONE
            self.last_error = f"docker inspect failed: {stderr}"
            return ExecutionState.UNKNOWN
        fields = proc.stdout.split()
        if len(fields) != 2 or not fields[1].lstrip("-").isdigit():
            self.last_error = f"unexpected docker inspect output: {proc.stdout!r}"
            return ExecutionState.UNKNOWN
        self.last_error = None
        state, code = fields[0], int(fields[1])
        if state == "created":
            return ExecutionState.QUEUED
        if state in ("running", "restarting", "paused"):
            return ExecutionState.RUNNING
        if state == "exited" and code in _RUNNER_FINISHED:
            return ExecutionState.COMPLETED
        return ExecutionState.FAILED

    def find_submission(self, job_id: str) -> Submission | None:
        """The container that carries this job's label, which a crash may have left unrecorded."""
        proc = self._docker("ps", "-a", "--filter", f"label={JOB_LABEL}={job_id}",
                            "--format", _FIND_FORMAT)
        if proc.returncode != 0:
            raise EngineUnavailable(f"docker ps failed: {proc.stderr.strip()}")
        rows = [line.strip().split("\t") for line in proc.stdout.splitlines() if line.strip()]
        if not rows:
            return None
        name, cpus, gpu = (rows[0] + ["", ""])[:3]
        allocation = None
        if cpus.isdigit() and int(cpus) >= 1 and gpu:
            allocation = Allocation(cpus=int(cpus), gpu_device=None if gpu == "none" else gpu)
        return Submission(job_id=job_id, handle=name, allocation=allocation)

    def cancel(self, submission: Submission, actor: str | None = None) -> None:
        """Remove the container. The executor keeps no memory of the cancel; the job manager
        records it in the job's history, so a cancel survives a restart."""
        proc = self._docker("rm", "-f", submission.handle)
        if proc.returncode != 0 and "no such container" not in proc.stderr.lower():
            raise EngineUnavailable(f"docker rm failed: {proc.stderr.strip()}")

    def stage_out(self, submission: Submission, bundle_dir: Path) -> None:
        out = Path(bundle_dir) / OUTPUT_DIR
        out.mkdir(parents=True, exist_ok=True)
        try:
            logs = self._docker("logs", submission.handle)
            if logs.returncode != 0:
                text = f"The container logs could not be read: {logs.stderr.strip()}\n"
            else:
                text = logs.stdout + logs.stderr
            (out / "container.log").write_text(text, encoding="utf-8")
        finally:
            try:
                removed = self._docker("rm", "-f", submission.handle)
                if removed.returncode != 0:
                    _report(f"could not remove the finished container {submission.handle}: "
                            f"{removed.stderr.strip()}")
            except Exception as exc:  # must not replace the error already propagating
                _report(f"could not remove the finished container {submission.handle}: "
                        f"{type(exc).__name__}: {exc}")

    def read_progress(self, submission: Submission, bundle_dir: Path,
                      offset: int) -> ProgressRead:
        """Read the job's progress file in the bundle folder, which the container writes
        through its bind mount."""
        return read_bundle_progress(bundle_dir, offset)

    def run_to_completion(self, bundle_dir: Path, poll_seconds: float = 2.0) -> ExecutionState:
        submission = self.submit(bundle_dir)
        try:
            state = self._poll(submission, Path(bundle_dir), poll_seconds)
            self.stage_out(submission, bundle_dir)
            return state
        except BaseException:
            try:
                self.cancel(submission)
            except Exception as exc:  # must not replace the error already propagating
                _report(f"could not remove the container {submission.handle} after the run "
                        f"stopped: {type(exc).__name__}: {exc}")
            raise

    def _poll(self, submission: Submission, bundle_dir: Path,
              poll_seconds: float) -> ExecutionState:
        errors = 0
        while True:
            state = self.status(submission)
            if state == ExecutionState.UNKNOWN:
                errors += 1
                if errors > _MAX_TRANSIENT_ERRORS:
                    raise EngineUnavailable(self.last_error or "Docker could not be reached")
                time.sleep(poll_seconds)
                continue
            errors = 0
            if state == ExecutionState.GONE:
                # The container was removed. The result file, if any, says whether the runner
                # finished before that.
                finished = (bundle_dir / OUTPUT_DIR / RESULT_FILE).is_file()
                return ExecutionState.COMPLETED if finished else ExecutionState.FAILED
            if state not in (ExecutionState.QUEUED, ExecutionState.RUNNING):
                return state
            time.sleep(poll_seconds)
