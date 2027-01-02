"""Save a finished job as the plain PySCF script that runs the same calculation
(docs/superpowers/plans/2026-12-23-save-as-script.md).

The script imports PySCF and the packages the job used, never this package. It is written from
the settings the result records, and the workbench refuses, with a plain reason, a job whose
numbers a script would not repeat."""

import re
from dataclasses import dataclass
from typing import Literal

from ..core.calculation import Task
from ..core.methods import METHODS, method_display
from ..core.molecule import Molecule
from ..core.patches import PYSCF_KRYLOV_PER_RHS_LINDEP
from ..core.result import Result, is_stub
from ..core.script import SCRIPT_MAX_BYTES
from ..storage.docker_run import docker_run_line
from . import ground, saddle, spectra, vibrations
from .agreement import moves_atoms
from .writer import Script, ScriptRefused, comment, file_stem, one_line

__all__ = ["OTHER_ENGINE_REFUSAL", "PERIODIC_REFUSAL", "SavedScript", "ScriptRefused",
           "save_as_script", "script_refusal"]

# Why a QM/MM job and a protein preparation have no script.
OTHER_ENGINE_REFUSAL = ("it combines OpenMM with the workbench's own code for proteins, which a "
                        "plain PySCF script does not have")
# Why a periodic job has none yet. A script would have to repeat runner/periodic: the gradient in
# blocks, the half k-mesh, the cutoff of each element and periodic D3.
PERIODIC_REFUSAL = ("it runs the workbench's own code for the forces, the k-points and the "
                    "dispersion of a crystal, and nobody has written a script that repeats it")

_TASK_TEXT = {Task.SINGLE_POINT: "a single point", Task.OPT: "an optimisation",
              Task.FREQ: "frequencies", Task.OPT_FREQ: "an optimisation and frequencies",
              Task.TS: "a transition-state search", Task.SCAN: "a relaxed scan"}
_WRITTEN = {Task.SINGLE_POINT, Task.FREQ, Task.OPT, Task.OPT_FREQ, Task.TS}
# The distributions that a package of Script.need installs, as the engine's records name them.
_DISTRIBUTIONS = {
    "pyscf": ("pyscf", "numpy", "scipy"),
    "gpu4pyscf": ("gpu4pyscf-cuda12x", "gpu4pyscf", "gpu4pyscf-libxc-cuda12x", "cupy-cuda12x",
                  "cupy", "cutensor-cu12"),
}
_PROPERTIES = ("pyscf-properties @ https://github.com/pyscf/properties/archive/"
               "4eee5a430fb47eca5962f36fdcaf75c2b87e7ede.tar.gz")
# The image names a script may give. A cluster's image is a file whose path names the
# researcher's account, so any other name is left out.
_PUBLIC_IMAGE = re.compile(r"(?:ghcr\.io/quachem/[a-z0-9._/-]+|qcw-engine)(?::[A-Za-z0-9._-]+)?")


@dataclass(frozen=True)
class SavedScript:
    file_name: str
    text: str
    device: Literal["cpu", "gpu"]


def _check(molecule: Molecule | None, result: Result) -> None:
    if result.status != "completed":
        raise ScriptRefused("the job did not complete, so it has no numbers for a script to "
                            "repeat")
    if is_stub(result):
        raise ScriptRefused("the demonstration target wrote stand-in values for this job, and "
                            "no calculation ran")
    if result.scf_fallback is not None:
        raise ScriptRefused("the job's energy came from the second-order solver and its stability "
                            "checks, which the script cannot write")
    if molecule is None or molecule.content_hash != result.provenance.molecule_hash:
        raise ScriptRefused("the structure in the job's record is not the one its result names")
    if result.provenance.device is None:
        raise ScriptRefused("the job's record does not say whether it ran on the CPU or the GPU")


def _devices(result: Result) -> list[tuple[str, str | None]]:
    """(device, launch mode) of each part of the job."""
    p = result.provenance
    steps = [s for s in (result.excited_states, result.nmr) if s is not None]
    return [(p.device, p.gpu_mode), *((s.device, s.gpu_mode) for s in steps)]


def _write_patch_notes(script: Script, result: Result, *, gpu: bool) -> None:
    """The engine's patches that this calculation can meet, as the job recorded them."""
    names = {p.name for p in result.provenance.engine_patches}
    spec = METHODS[result.provenance.settings["method"].value]
    on_gpu = result.provenance.device == "gpu"
    if on_gpu and spec.gpu_patch is not None and spec.gpu_patch in names:
        script.note(f"{spec.display} on the GPU needs a GPU4PySCF that includes "
                    "pyscf/gpu4pyscf pull request 1032. The workbench's engine has it. "
                    "GPU4PySCF 1.9.2 as published stops with \"Only wb97x-3c is supported\".")
    if gpu and not script.synchronous:
        script.note("On Windows (WSL2), GPU4PySCF with the published Libxc can crash. The "
                    "workbench's engine has a patched Libxc; without it, set "
                    "CUDA_LAUNCH_BLOCKING=1 there.")
    if (PYSCF_KRYLOV_PER_RHS_LINDEP in names
            and (result.vibrations is not None or result.nmr is not None)):
        script.note("The workbench's engine fixes a fallback in PySCF 2.15.1's solver for the "
                    "orbital response. Without the fix, the script can stop with \"Singular "
                    "matrix\" for some molecules.")


def _install_line(script: Script, result: Result) -> str:
    """pip install for the packages the script needs, at the versions the job used. A cluster's
    local version suffix (2.15.1+site) is left out."""
    recorded = result.provenance.engine_versions
    parts = []
    for package in script.packages:
        if package == "pyscf-properties":
            parts.append(f"\"{_PROPERTIES}\"")
            continue
        found = [n for n in _DISTRIBUTIONS.get(package, (package,)) if n in recorded]
        parts += [f"{n}=={recorded[n].split('+')[0]}" for n in found] or [package]
    return "pip install " + " ".join(dict.fromkeys(parts))


def _run_lines(script: Script, result: Result, file_name: str, *, gpu: bool) -> list[str]:
    """How to get the software the job used: the pip line, and the docker run line when the job
    ran in an engine image with a public name."""
    lines = ["#", *comment("To install the versions the job used (PySCF runs on Linux and macOS, "
                           "and on Windows under WSL):"),
             f"#   {_install_line(script, result)}"]
    image = result.provenance.image
    if image is None or not _PUBLIC_IMAGE.fullmatch(image.reference):
        return lines
    run = docker_run_line(image.digest, file_name, gpu=gpu,
                          workbench_version=result.provenance.workbench_version)
    return [*lines, *comment(f"To run it as the job ran, in the engine image {image.reference}, on "
                             "a computer that has that image, from this file's folder:"),
            f"#   {run}"]


def _header(name: str, result: Result) -> list[str]:
    p = result.provenance
    settings = p.settings
    level = method_display(settings["method"].value, settings["basis"].value)
    what = " and ".join([f"{_TASK_TEXT[p.task]} with {level}", *spectra.step_display(result)])
    lines = [*comment(f"The job \"{one_line(name)}\" of Quachem Workbench as a PySCF script."),
             "#", *comment(f"It runs the same calculation as the job: {what}."),
             "#", *comment(f"Job ID: {result.job_id}"),
             *comment(f"Workbench version: {p.workbench_version}")]
    if p.memory is not None:
        lines += comment(f"PySCF planned for {p.memory.max_memory_mb} MB of memory. Set "
                         "PYSCF_MAX_MEMORY (in MB) to change its own default of 4000, and "
                         "OMP_NUM_THREADS to set the CPU threads.")
    return lines


def save_as_script(name: str, molecule: Molecule | None, result: Result) -> SavedScript:
    """The script of the finished calculation `name`, which started from `molecule`;
    ScriptRefused with the reason when a script would not give the job's numbers."""
    _check(molecule, result)
    try:
        return _write(name, molecule, result)
    except KeyError as exc:  # a result that an older workbench wrote
        raise ScriptRefused(f"the job's record has no {exc.args[0]}, which the script "
                            "needs; an older workbench wrote it") from exc


def script_refusal(name: str, molecule: Molecule | None, result: Result) -> str | None:
    """Why the workbench cannot save the job as a script, or None when it can."""
    try:
        save_as_script(name, molecule, result)
    except ScriptRefused as exc:
        return str(exc)
    return None


def _write(name: str, molecule: Molecule, result: Result) -> SavedScript:
    p = result.provenance
    devices = _devices(result)
    gpu = any(device == "gpu" for device, _ in devices)
    script = Script(synchronous=any(mode == "synchronous" for _, mode in devices))
    _write_patch_notes(script, result, gpu=gpu)
    ground.write_structure(script, molecule)
    ground.write_scf(script, molecule, result)
    # A new kind of calculation, such as a periodic one, gets its own branch here. Until it has
    # one it is refused, so no script leaves out a part of its job.
    if p.task is Task.SCAN:
        saddle.write_scan(script, result)
    elif p.task in _WRITTEN:
        if p.task in (Task.OPT, Task.OPT_FREQ):
            ground.write_optimisation(script, p.settings)
        elif p.task is Task.TS:
            saddle.write_search(script, result)
        ground.write_energy(script, result, moved=moves_atoms(p.task))
        if result.vibrations is not None:
            vibrations.write_vibrations(script, result)
        if p.task is Task.TS:
            saddle.write_irc(script, result)
    else:
        raise ScriptRefused(f"the workbench cannot save a {p.task.value} job as a script")
    if result.excited_states is not None:
        spectra.write_uv_vis(script, molecule, result)
    if result.nmr is not None:
        spectra.write_nmr(script, molecule, result)
    script.note("The script prints the job's value beside each of its own, with the difference. "
                "The limits come from the workbench's tests on small molecules, with the same "
                "versions on the same kind of device. A larger molecule, another version or "
                "another device can differ more.")
    file_name = f"{file_stem(name)}-{p.task.value}.py"
    text = script.text(_header(name, result)
                       + _run_lines(script, result, file_name, gpu=gpu))
    if len(text.encode("utf-8")) > SCRIPT_MAX_BYTES:
        raise ScriptRefused("the script would be larger than the 256 KiB a script job takes")
    return SavedScript(file_name=file_name, text=text,
                       device="gpu" if gpu else "cpu")
