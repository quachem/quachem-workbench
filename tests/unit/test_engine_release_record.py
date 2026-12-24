"""The release record writer (scripts/engine_release_record.py) reads the published engine images
from the registry and writes engine-images.json, which the workbench reads with
qchem_workbench.executors.release_images.check_record. The fake registry answers the three
`docker buildx imagetools inspect` forms the script uses, with literal digests."""

import importlib.util
import json
from pathlib import Path

import pytest

from qchem_workbench.executors.release_images import check_record, find_image

ROOT = Path(__file__).parents[2]
REPO = "ghcr.io/quachem/engine"
INDEX = "application/vnd.oci.image.index.v1+json"
MANIFEST = "application/vnd.oci.image.manifest.v1+json"


def _digest(char):
    return "sha256:" + char * 64


# variant -> {arch: (manifest digest, image ID)}, and the index digest of each tag.
IMAGES = {
    "cpu": {"amd64": (_digest("a"), _digest("b")), "arm64": (_digest("c"), _digest("d"))},
    "gpu": {"amd64": (_digest("e"), _digest("f"))},
    "cpu-full": {"amd64": (_digest("1"), _digest("2")), "arm64": (_digest("3"), _digest("4"))},
    "gpu-full": {"amd64": (_digest("5"), _digest("6"))},
}
INDEXES = {"cpu": _digest("7"), "gpu": _digest("8"), "cpu-full": _digest("9"),
           "gpu-full": _digest("0")}


def _script():
    path = ROOT / "scripts" / "engine_release_record.py"
    spec = importlib.util.spec_from_file_location("engine_release_record", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SCRIPT = _script()


class FakeRegistry:
    """Answers imagetools inspect for the tags 0.6.0-<variant>, the manifests by digest and their
    image configs. `labels` overrides the variant label of one manifest digest."""

    def __init__(self, images=IMAGES, version_label="0.6.0", labels=None):
        self.images, self.version_label, self.labels = images, version_label, labels or {}
        self.manifests = {}
        for variant, arches in images.items():
            for arch, (manifest, image_id) in arches.items():
                self.manifests[manifest] = (variant, arch, image_id)

    def __call__(self, args):
        raw = args[0] == "--raw"
        image = "--format" in args
        ref = args[1] if raw else args[0]
        if "@" in ref:
            digest = ref.split("@")[1]
            if digest not in self.manifests:
                raise SCRIPT.ImagetoolsError(f"ERROR: {ref}: not found")
            variant, arch, image_id = self.manifests[digest]
            if image:
                labels = {"org.quachem.engine.variant": self.labels.get(digest, variant),
                          "org.opencontainers.image.version": self.version_label}
                return json.dumps({"architecture": arch, "os": "linux",
                                   "config": {"Labels": labels},
                                   "rootfs": {"type": "layers",
                                              "diff_ids": [_digest("e"), "sha256:" + arch]}})
            if raw:
                return json.dumps({"schemaVersion": 2, "mediaType": MANIFEST,
                                   "config": {"digest": image_id}})
            return f"Name:      {ref}\nMediaType: {MANIFEST}\nDigest:    {digest}\n"
        variant = ref.rsplit(":", 1)[1].removeprefix("0.6.0-")
        if variant not in self.images:
            raise SCRIPT.ImagetoolsError(f"ERROR: {ref}: not found")
        if raw:
            return json.dumps({"schemaVersion": 2, "mediaType": INDEX, "manifests": [
                {"mediaType": MANIFEST, "digest": manifest,
                 "platform": {"architecture": arch, "os": "linux"}}
                for arch, (manifest, _) in self.images[variant].items()]})
        return f"Name:      {ref}\nMediaType: {INDEX}\nDigest:    {INDEXES[variant]}\n"


def test_the_written_record_passes_the_workbenchs_own_check():
    record = SCRIPT.build_record(REPO, "0.6.0", "0.7.0", FakeRegistry())
    assert check_record(record, engine_version="0.6.0") is record
    image = find_image(record, "arm64", "cpu-full")
    assert image.pull_reference == f"{REPO}@{_digest('3')}"
    assert image.image_id == _digest("4") and image.index_digest == _digest("9")
    assert [(e["variant"], e["arch"]) for e in record["images"]] == [
        ("cpu", "amd64"), ("cpu", "arm64"), ("gpu", "amd64"), ("cpu-full", "amd64"),
        ("cpu-full", "arm64"), ("gpu-full", "amd64")]
    assert record["workbench_version"] == "0.7.0" and record["repository"] == REPO


def test_a_missing_variant_tag_stops_the_record():
    images = {k: v for k, v in IMAGES.items() if k != "gpu-full"}
    with pytest.raises(SCRIPT.RecordError, match="0.6.0-gpu-full"):
        SCRIPT.build_record(REPO, "0.6.0", "0.7.0", FakeRegistry(images))


def test_an_image_whose_variant_label_differs_from_its_tag_stops_the_record():
    registry = FakeRegistry(labels={_digest("e"): "cpu"})
    with pytest.raises(SCRIPT.RecordError,
                       match="amd64 image of .*:0.6.0-gpu has the variant label 'cpu'"):
        SCRIPT.build_record(REPO, "0.6.0", "0.7.0", registry)


def test_an_image_of_another_engine_version_stops_the_record():
    with pytest.raises(SCRIPT.RecordError, match="engine version '0.5.0'"):
        SCRIPT.build_record(REPO, "0.6.0", "0.7.0", FakeRegistry(version_label="0.5.0"))


def test_the_layer_check_input_holds_each_images_diff_ids_and_variant_label():
    entries = SCRIPT.layer_check_input(
        [f"{REPO}:0.6.0-cpu", f"{REPO}@{_digest('5')}"], FakeRegistry())
    assert entries == [
        {"Id": _digest("b"), "RepoTags": [f"{REPO}:0.6.0-cpu (amd64)"], "Architecture": "amd64",
         "Config": {"Labels": {"org.quachem.engine.variant": "cpu",
                               "org.opencontainers.image.version": "0.6.0"}},
         "RootFS": {"Type": "layers", "Layers": [_digest("e"), "sha256:amd64"]}},
        {"Id": _digest("d"), "RepoTags": [f"{REPO}:0.6.0-cpu (arm64)"], "Architecture": "arm64",
         "Config": {"Labels": {"org.quachem.engine.variant": "cpu",
                               "org.opencontainers.image.version": "0.6.0"}},
         "RootFS": {"Type": "layers", "Layers": [_digest("e"), "sha256:arm64"]}},
        {"Id": _digest("6"), "RepoTags": [f"{REPO}@{_digest('5')} (amd64)"],
         "Architecture": "amd64",
         "Config": {"Labels": {"org.quachem.engine.variant": "gpu-full",
                               "org.opencontainers.image.version": "0.6.0"}},
         "RootFS": {"Type": "layers", "Layers": [_digest("e"), "sha256:amd64"]}},
    ]


def test_exists_is_false_only_when_the_registry_says_not_found():
    script = SCRIPT
    assert script.exists(f"{REPO}:0.6.0-cpu", FakeRegistry())
    assert not script.exists(f"{REPO}:0.6.0-cpu", FakeRegistry({}))

    def offline(args):
        raise SCRIPT.ImagetoolsError("ERROR: dial tcp: lookup ghcr.io: no such host")

    with pytest.raises(script.ImagetoolsError, match="no such host"):
        script.exists(f"{REPO}:0.6.0-cpu", offline)
