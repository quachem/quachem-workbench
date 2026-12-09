"""The patches the engine image applies to its dependencies, as its record states them.

The engine image's Dockerfile writes the record (/opt/qcw/engine-patches.json) when it builds a
patched library or patches an installed file, and the runner and `qcw engine info` read it from
the image. The launch mode
depends on the record, never on a version string (docs/decisions.md, "The engine image builds
Libxc with the host-memory patch").
"""

import json

from pydantic import ValidationError

from .result import EnginePatch

RECORD_SCHEMA = "qcw.engine-patches.v1"

# Libxc 7.1.2 as built for gpu4pyscf-libxc-cuda12x 0.9.0, with functional data kept in host
# memory and device copies for the kernels (container/engine/patches/). With it, the host never
# reads CUDA managed memory, so a GPU without concurrent managed access needs no synchronous
# kernel launches.
LIBXC_HOST_MEMORY = "libxc-host-memory"

# PySCF 2.15.1's per-root Krylov fallback (pyscf/lib/linalg_helper.py, _per_rhs_refine), with
# each root's projected system solved in the eigenvectors of its overlap above lindep, as the
# main krylov solve does (container/engine/patches/; docs/decisions.md, "The engine image
# patches PySCF's per-root Krylov fallback"). Without it, a CPU frequency job can fail in the
# CPHF solve with "LinAlgError: Singular matrix". The launch mode does not depend on it.
PYSCF_KRYLOV_PER_RHS_LINDEP = "pyscf-krylov-per-rhs-lindep"

# GPU4PySCF 1.9.2 with pyscf/gpu4pyscf#1032 backported: r2SCAN-3c from its xc name, with its D4
# dispersion and the gCP correction in the energy, gradient and Hessian (container/engine/patches/;
# docs/decisions.md, "The engine image backports GPU4PySCF's r2SCAN-3c support"). Without it, the
# GPU engine refuses r2SCAN-3c. The patch changes several files, so its entry lists them under
# "libraries".
GPU4PYSCF_3C_GCP = "gpu4pyscf-3c-gcp"


def parse_patch_record(text: str) -> tuple[EnginePatch, ...]:
    """The patches in a record. A record that cannot be read raises ValueError, because a
    damaged record would otherwise change the launch mode without anyone noticing."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"the engine patch record is not valid JSON: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema") != RECORD_SCHEMA:
        raise ValueError(f"the engine patch record does not have schema {RECORD_SCHEMA}")
    entries = data.get("patches")
    if not isinstance(entries, list):
        raise ValueError("the engine patch record has no list of patches")
    patches = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("an entry of the engine patch record is not an object")
        try:
            patches.append(EnginePatch(**{k: entry.get(k) for k in EnginePatch.model_fields}))
        except ValidationError as exc:
            fields = ", ".join(str(e["loc"][0]) for e in exc.errors())
            raise ValueError(f"an entry of the engine patch record has an invalid {fields}") \
                from exc
    return tuple(patches)


def patch_libraries(text: str) -> tuple[tuple[str, str], ...]:
    """(library, library_sha256) of each file a patch in a record changed: the patched file,
    relative to site-packages, and the SHA-256 the build recorded for it. An entry names one file
    in library and library_sha256, or several in a list "libraries" of such objects. The runner
    checks each installed file against it (runner/patches.py), so a record cannot vouch for a
    library it did not build. An entry without them raises ValueError."""
    parse_patch_record(text)
    libraries = []
    for entry in json.loads(text)["patches"]:
        files = entry.get("libraries")
        if files is None:
            files = [entry]
        elif not isinstance(files, list) or not files:
            raise ValueError("an entry of the engine patch record has an empty or invalid list "
                             "of libraries")
        for item in files:
            library = item.get("library") if isinstance(item, dict) else None
            digest = item.get("library_sha256") if isinstance(item, dict) else None
            valid_digest = (isinstance(digest, str) and len(digest) == 64
                            and all(c in "0123456789abcdef" for c in digest))
            if not isinstance(library, str) or not library or not valid_digest:
                raise ValueError("an entry of the engine patch record has no valid library and "
                                 "library_sha256")
            libraries.append((library, digest))
    return tuple(libraries)


def has_libxc_host_memory_patch(patches: tuple[EnginePatch, ...]) -> bool:
    return any(p.name == LIBXC_HOST_MEMORY for p in patches)
