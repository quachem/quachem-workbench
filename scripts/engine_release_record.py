"""Read the published engine images from the registry for the release workflow.

Usage:
  engine_release_record.py exists REF
      Exit 0 when REF exists in the registry, 1 when the registry says it is not found, and 2
      with the error for any other failure (no network, no permission).
  engine_release_record.py layers REF...
      Print a JSON list in the shape of `docker image inspect`, one entry per platform image of
      each REF (a tag or repository@digest), for scripts/check_engine_layers.py. The layers are the
      diff IDs in each image config's rootfs, which do not depend on how the registry compresses
      the layers.
  engine_release_record.py record REPOSITORY ENGINE_VERSION WORKBENCH_VERSION
      Print engine-images.json (schema qcw.engine-images.v1) for the tags
      <ENGINE_VERSION>-<variant> of the variants cpu, gpu, cpu-full and gpu-full: one entry per
      variant and architecture with the manifest digest, the image ID (the config digest) and the
      digest of the multi-architecture index. qchem_workbench.executors.release_images.check_record
      defines the format. Each image's labels must name its variant and ENGINE_VERSION.

The script reads the registry with `docker buildx imagetools inspect`, which uses the Docker
login of the runner, and uses only the standard library.
"""

import json
import subprocess
import sys

SCHEMA = "qcw.engine-images.v1"
VARIANTS = ("cpu", "gpu", "cpu-full", "gpu-full")
ARCHITECTURES = ("amd64", "arm64")
VARIANT_LABEL = "org.quachem.engine.variant"
VERSION_LABEL = "org.opencontainers.image.version"
# What the registry's answer says when a tag, or the whole repository, does not exist.
NOT_FOUND = ("not found", "manifest unknown", "name unknown")
INDEX_TYPES = ("application/vnd.oci.image.index.v1+json",
               "application/vnd.docker.distribution.manifest.list.v2+json")


class ImagetoolsError(Exception):
    """docker buildx imagetools inspect failed; the message is its error output."""


class RecordError(Exception):
    """The registry does not hold the images a release record needs."""


def imagetools(args: list[str]) -> str:
    """The standard output of `docker buildx imagetools inspect ARGS`."""
    done = subprocess.run(["docker", "buildx", "imagetools", "inspect", *args],
                          capture_output=True, text=True)
    if done.returncode != 0:
        raise ImagetoolsError((done.stderr or done.stdout).strip())
    return done.stdout


def exists(ref: str, run=imagetools) -> bool:
    try:
        run([ref])
    except ImagetoolsError as error:
        if any(marker in str(error).lower() for marker in NOT_FOUND):
            return False
        raise
    return True


def _repository(ref: str) -> str:
    if "@" in ref:
        return ref.split("@", 1)[0]
    name, _, tag = ref.rpartition(":")
    return name if name and "/" not in tag else ref


def _digest(ref: str, run) -> str:
    if "@" in ref:
        return ref.split("@", 1)[1]
    for line in run([ref]).splitlines():
        key, _, value = line.partition(":")
        if key.strip() == "Digest":
            return value.strip()
    raise ImagetoolsError(f"imagetools inspect {ref} printed no digest")


def resolve(ref: str, run=imagetools) -> list[dict]:
    """The Linux images of REF, one per architecture: arch, manifest_digest, image_id,
    index_digest (None when REF names a single manifest), labels and diff_ids."""
    repository = _repository(ref)
    document = json.loads(run(["--raw", ref]))
    digest = _digest(ref, run)
    if document.get("mediaType") in INDEX_TYPES or "manifests" in document:
        index_digest = digest
        manifests = [m["digest"] for m in document["manifests"]
                     if (m.get("platform") or {}).get("os") == "linux"
                     and m["platform"].get("architecture") in ARCHITECTURES]
    else:
        index_digest, manifests = None, [digest]
    images = []
    for manifest in manifests:
        pinned = f"{repository}@{manifest}"
        raw = document if manifest == digest else json.loads(run(["--raw", pinned]))
        config = json.loads(run([pinned, "--format", "{{json .Image}}"]))
        images.append({
            "arch": config.get("architecture"), "manifest_digest": manifest,
            "image_id": raw["config"]["digest"], "index_digest": index_digest,
            "labels": (config.get("config") or {}).get("Labels") or {},
            "diff_ids": (config.get("rootfs") or {}).get("diff_ids") or [],
        })
    return images


def layer_check_input(refs: list[str], run=imagetools) -> list[dict]:
    """Each platform image of REFS in the shape check_engine_layers.py reads."""
    return [{"Id": image["image_id"], "RepoTags": [f"{ref} ({image['arch']})"],
             "Architecture": image["arch"], "Config": {"Labels": image["labels"]},
             "RootFS": {"Type": "layers", "Layers": image["diff_ids"]}}
            for ref in refs for image in resolve(ref, run)]


def build_record(repository: str, engine_version: str, workbench_version: str,
                 run=imagetools) -> dict:
    images = []
    for variant in VARIANTS:
        tag = f"{engine_version}-{variant}"
        ref = f"{repository}:{tag}"
        if not exists(ref, run):
            raise RecordError(f"{ref} is not in the registry, so the record cannot list it.")
        found = sorted(resolve(ref, run), key=lambda image: ARCHITECTURES.index(image["arch"]))
        if not found:
            raise RecordError(f"{ref} holds no Linux amd64 or arm64 image.")
        for image in found:
            label = image["labels"].get(VARIANT_LABEL)
            if label != variant:
                raise RecordError(f"The {image['arch']} image of {ref} has the variant label "
                                  f"{label!r}, and its tag names {variant}.")
            version = image["labels"].get(VERSION_LABEL)
            if version != engine_version:
                raise RecordError(f"The {image['arch']} image of {ref} is engine version "
                                  f"{version!r}, and its tag names {engine_version}.")
            images.append({"variant": variant, "arch": image["arch"], "tag": tag,
                           "gpu": variant.startswith("gpu"),
                           "manifest_digest": image["manifest_digest"],
                           "image_id": image["image_id"],
                           "index_digest": image["index_digest"]})
    return {"schema": SCHEMA, "workbench_version": workbench_version,
            "engine_version": engine_version, "repository": repository, "images": images}


def main(argv: list[str]) -> int:
    command, args = (argv[0], argv[1:]) if argv else ("", [])
    try:
        if command == "exists" and len(args) == 1:
            return 0 if exists(args[0]) else 1
        if command == "layers" and args:
            print(json.dumps(layer_check_input(args), indent=1))
            return 0
        if command == "record" and len(args) == 3:
            print(json.dumps(build_record(*args), indent=1))
            return 0
    except (ImagetoolsError, RecordError) as error:
        print(error, file=sys.stderr)
        return 2
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
