"""Check that the engine images of one architecture share their core and add-on layers.

Usage: docker image inspect IMAGE... | python scripts/check_engine_layers.py [FILE]

The script reads `docker image inspect` output (from FILE, or standard input when FILE is absent
or "-") for any of the images cpu, gpu, cpu-full and gpu-full, and compares the uncompressed layer
digests in RootFS.Layers. It reports a problem when the core layer, which holds PySCF, differs
between two images of one architecture, when the GPU layer differs between gpu and gpu-full, or
when the QM/MM or Materials add-on layer differs between cpu-full and gpu-full. Each image is
compared with the first image of the same architecture that has the layer, in the order cpu, gpu,
cpu-full, gpu-full.

How the layers are located: the image's label org.quachem.engine.variant names its variant, and
container/engine/Dockerfile ends every image with the shared layers in a fixed order and then
the metadata layer (/opt/qcw). Empty layers, which a WORKDIR step adds, are left out first. The
layers before the shared ones belong to the base (Ubuntu or the CUDA devel base) and differ in
number between bases, so the shared layers are counted from the end. A change to the order of
the COPY --link steps in the Dockerfile needs the same change in LAYOUT.
"""

import json
import sys
from pathlib import Path

VARIANT_LABEL = "org.quachem.engine.variant"
# The diff ID of an empty layer (an empty tar archive).
EMPTY_LAYER = "sha256:5f70bf18a086007016e948b04aed3b82103a36bea41755b6cddfaf10ace3c6ef"
# The shared layers of each variant, in Dockerfile order, just before its metadata layer.
LAYOUT = {
    "cpu": ("core",),
    "gpu": ("core", "gpu"),
    "cpu-full": ("core", "qmmm", "materials"),
    "gpu-full": ("core", "gpu", "qmmm", "materials"),
}


def _name(image: dict) -> str:
    tags = image.get("RepoTags") or []
    return tags[0] if tags else image.get("Id", "an image without an ID")[:19]


def shared_layers(image: dict) -> dict[str, str]:
    """The diff ID of each shared layer of an image whose variant label is known."""
    variant = image["Config"]["Labels"][VARIANT_LABEL]
    names = LAYOUT[variant]
    layers = [layer for layer in image["RootFS"]["Layers"] if layer != EMPTY_LAYER]
    if len(layers) < len(names) + 1:
        raise ValueError(f"{_name(image)} has {len(layers)} non-empty layers, fewer than the "
                         f"{len(names) + 1} that the {variant} variant ends with")
    return dict(zip(names, layers[-len(names) - 1:-1], strict=True))


def check(images: list[dict]) -> list[str]:
    """Problems found, each naming the architecture, the image and the layer; empty when the
    shared layers match."""
    problems = []
    by_arch: dict[str, dict[str, dict]] = {}
    for image in images:
        name = _name(image)
        variant = ((image.get("Config") or {}).get("Labels") or {}).get(VARIANT_LABEL)
        if variant is None:
            problems.append(f"{name} has no {VARIANT_LABEL} label, so its layers cannot be "
                            "located")
            continue
        if variant not in LAYOUT:
            problems.append(f"{name} has the unknown variant {variant!r}; the check knows "
                            + ", ".join(LAYOUT))
            continue
        arch = image.get("Architecture", "unknown")
        found = by_arch.setdefault(arch, {})
        if variant in found:
            problems.append(f"{arch}: {_name(found[variant])} and {name} are both the {variant} "
                            "variant; give one image of each")
            continue
        found[variant] = image

    for arch, found in by_arch.items():
        reference: dict[str, tuple[str, str]] = {}
        for variant in LAYOUT:
            if variant not in found:
                continue
            image = found[variant]
            try:
                layers = shared_layers(image)
            except ValueError as error:
                problems.append(f"{arch}: {error}")
                continue
            for layer, digest in layers.items():
                if layer not in reference:
                    reference[layer] = (_name(image), digest)
                elif reference[layer][1] != digest:
                    first, expected = reference[layer]
                    problems.append(f"{arch}: the {layer} layer of {_name(image)} is {digest}, "
                                    f"but {first} has {expected}")
    return problems


def main(argv: list[str]) -> int:
    source = argv[0] if argv else "-"
    text = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")
    images = json.loads(text)
    problems = check(images)
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        return 1
    for image in images:
        layers = shared_layers(image)
        print(f"{image.get('Architecture')} {_name(image)}: "
              + ", ".join(f"{layer} {digest}" for layer, digest in layers.items()))
    print("The core and add-on layers are the same in every image of each architecture.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
