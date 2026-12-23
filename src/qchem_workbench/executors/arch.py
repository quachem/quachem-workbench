"""Architectures and engine image variants.

Docker names architectures amd64 and arm64; uname and Windows report x86_64, AMD64, aarch64 or
ARM64. The engine is published as four variants: cpu, gpu, cpu-full and gpu-full, where -full adds
the QM/MM and Materials add-on layers."""

from collections.abc import Collection
from typing import NamedTuple

from .release_images import VARIANTS, has_image

SETTINGS = ("auto", *VARIANTS)
_ARCH_NAMES = {"x86_64": "amd64", "amd64": "amd64", "x64": "amd64",
               "aarch64": "arm64", "arm64": "arm64"}
# The architectures whose gpu image the Dockerfile builds; the gpu stages stop on arm64 until
# GH200 support is added.
GPU_ARCHITECTURES_FROM_SOURCE = ("amd64",)


class VariantChoice(NamedTuple):
    variant: str
    # A sentence for the researcher when the choice differs from what the hardware could use.
    note: str | None = None


def normalise_arch(name: str) -> str:
    """Docker's name (amd64 or arm64) for an architecture name from uname, Windows or Docker."""
    arch = _ARCH_NAMES.get(name.strip().lower())
    if arch is None:
        raise ValueError(f"The engine runs on x86-64 and arm64 computers; this one reports the "
                         f"architecture {name!r}.")
    return arch


def choose_variant(arch: str, has_nvidia_gpu: bool, setting: str = "auto",
                   addons: Collection[str] = (), *, record: dict | None = None) -> VariantChoice:
    """The image variant for a computer of architecture `arch`.

    A named setting (cpu, gpu, cpu-full, gpu-full) is kept. With "auto", a computer with an
    NVIDIA GPU gets the gpu image when one exists for its architecture: in `record` when a
    release record is given, otherwise when the Dockerfile builds it. Every other computer gets
    the cpu image. Add-ons give the -full image of the chosen device."""
    if setting not in SETTINGS:
        raise ValueError(f"The image variant {setting!r} is not one of "
                         "auto, cpu, gpu, cpu-full or gpu-full.")
    note = None
    if setting == "auto":
        gpu_available = (has_image(record, arch, "gpu") if record is not None
                         else arch in GPU_ARCHITECTURES_FROM_SOURCE)
        device = "gpu" if has_nvidia_gpu and gpu_available else "cpu"
        if has_nvidia_gpu and not gpu_available:
            note = (f"The GPU engine image is not published for {arch} yet, so jobs run on the "
                    "CPU with the cpu image.")
    else:
        device = setting.removesuffix("-full")
    full = setting.endswith("-full") or bool(addons)
    return VariantChoice(f"{device}-full" if full else device, note)


# The label every engine image carries with its variant, and the docker image inspect format
# that reads it (an image without the label gives "<no value>").
VARIANT_LABEL = "org.quachem.engine.variant"
VARIANT_FORMAT = f'{{{{index .Config.Labels "{VARIANT_LABEL}"}}}}'
# The add-on layers of the -full images, with their names in messages.
ADDON_NAMES = {"qmmm": "QM/MM", "materials": "Materials"}
# The add-on layers each job kind needs: QM/MM jobs need OpenMM and the force fields, and
# periodic jobs need ASE and spglib.
JOB_LAYERS: dict[str, frozenset[str]] = {"qmmm": frozenset({"qmmm"}),
                                         "prepare-protein": frozenset({"qmmm"}),
                                         "periodic": frozenset({"materials"})}


def job_kind(bundle) -> str:
    """The kind of job a bundle holds, which names its add-on needs in JOB_LAYERS. A script job,
    which has no calculation, is of the kind "script", a QM/MM job of the kind "qmmm" and a
    periodic job of the kind "periodic"."""
    if getattr(bundle, "prepare", None) is not None:
        return "prepare-protein"
    if getattr(bundle, "qmmm", None) is not None:
        return "qmmm"
    if getattr(bundle, "periodic", None) is not None:
        return "periodic"
    if bundle.calculation is None:
        return "script"
    return str(bundle.calculation.task)


def required_layers(kind: str) -> frozenset[str]:
    """The add-on layers (qmmm, materials) a job of this kind needs."""
    return JOB_LAYERS.get(kind, frozenset())


def read_variant(text: str | None) -> str | None:
    """The variant a label value names, or None for an image without the label."""
    value = (text or "").strip()
    return value if value in VARIANTS else None


def variant_layers(variant: str) -> frozenset[str]:
    return frozenset(ADDON_NAMES) if variant.endswith("-full") else frozenset()


def full_variant(variant: str) -> str:
    """The image of the same device with the add-on layers."""
    return f"{variant.removesuffix('-full')}-full"


def layers_message(layers: frozenset[str] | set[str], variant: str, whose: str) -> str:
    """The start of the message for a job whose image lacks `layers`: "This job needs the QM/MM
    layer, which <whose> engine image (cpu) does not have"."""
    names = [ADDON_NAMES[layer] for layer in sorted(layers, key=list(ADDON_NAMES).index)]
    if len(names) == 1:
        return (f"This job needs the {names[0]} layer, which {whose} engine image ({variant}) "
                "does not have")
    return (f"This job needs the {' and '.join(names)} layers, which {whose} engine image "
            f"({variant}) does not have")
