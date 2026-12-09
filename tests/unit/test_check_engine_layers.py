"""The layer check (scripts/check_engine_layers.py) confirms that the engine images of one
architecture share the same core layer, and that the full images share their add-on layers, so
every image computes with the same PySCF. The fixtures are trimmed `docker image inspect` entries
with short literal digests; EMPTY is the diff ID of an empty layer, which a WORKDIR step adds."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).parents[2]
EMPTY = "sha256:5f70bf18a086007016e948b04aed3b82103a36bea41755b6cddfaf10ace3c6ef"


def _script():
    path = ROOT / "scripts" / "check_engine_layers.py"
    spec = importlib.util.spec_from_file_location("check_engine_layers", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _image(tag, variant, layers, arch="amd64"):
    return {"Id": "sha256:" + tag.encode().hex(), "RepoTags": [tag], "Architecture": arch,
            "Config": {"Labels": {"org.quachem.engine.variant": variant}},
            "RootFS": {"Type": "layers", "Layers": layers}}


def _four_images():
    return [
        _image("engine:cpu", "cpu", ["sha256:ubuntu", "sha256:os-cpu", "sha256:core",
                                     "sha256:meta-cpu", EMPTY]),
        _image("engine:gpu", "gpu", ["sha256:cuda1", "sha256:cuda2", "sha256:os-gpu",
                                     "sha256:core", "sha256:gpu", "sha256:meta-gpu", EMPTY]),
        _image("engine:cpu-full", "cpu-full", ["sha256:ubuntu", "sha256:os-cpu", "sha256:core",
                                               "sha256:qmmm", "sha256:materials",
                                               "sha256:meta-cpu-full", EMPTY]),
        _image("engine:gpu-full", "gpu-full", ["sha256:cuda1", "sha256:cuda2", "sha256:os-gpu",
                                               "sha256:core", "sha256:gpu", "sha256:qmmm",
                                               "sha256:materials", "sha256:meta-gpu-full", EMPTY]),
    ]


def test_the_check_passes_when_the_core_and_add_on_layers_match():
    assert _script().check(_four_images()) == []


def test_a_different_core_layer_is_reported_with_the_image_and_both_digests():
    images = _four_images()
    images[1]["RootFS"]["Layers"][3] = "sha256:core-rebuilt"
    assert _script().check(images) == [
        "amd64: the core layer of engine:gpu is sha256:core-rebuilt, "
        "but engine:cpu has sha256:core"]


def test_a_different_add_on_layer_in_a_full_image_is_reported_by_name():
    images = _four_images()
    images[3]["RootFS"]["Layers"][5] = "sha256:qmmm-rebuilt"
    assert _script().check(images) == [
        "amd64: the qmmm layer of engine:gpu-full is sha256:qmmm-rebuilt, "
        "but engine:cpu-full has sha256:qmmm"]


def test_images_of_different_architectures_are_compared_only_within_their_own():
    images = [
        _image("engine:cpu-amd64", "cpu", ["sha256:ubuntu", "sha256:core-amd64", "sha256:m"]),
        _image("engine:cpu-arm64", "cpu", ["sha256:ubuntu-arm", "sha256:core-arm64", "sha256:m"],
               arch="arm64"),
        _image("engine:cpu-full-arm64", "cpu-full",
               ["sha256:ubuntu-arm", "sha256:core-arm64", "sha256:qmmm-arm64",
                "sha256:materials-arm64", "sha256:m-full"], arch="arm64"),
    ]
    assert _script().check(images) == []


def test_an_image_without_the_variant_label_is_reported():
    images = _four_images()
    del images[0]["Config"]["Labels"]["org.quachem.engine.variant"]
    assert _script().check(images) == [
        "engine:cpu has no org.quachem.engine.variant label, so its layers cannot be located"]


def test_two_images_of_the_same_variant_and_architecture_are_reported():
    images = _four_images() + [_image("engine:cpu-again", "cpu", ["sha256:core", "sha256:m"])]
    assert _script().check(images) == [
        "amd64: engine:cpu and engine:cpu-again are both the cpu variant; give one image of each"]


def test_the_command_reads_docker_inspect_json_and_exits_1_when_a_layer_differs(tmp_path, capsys):
    script = _script()
    good = tmp_path / "good.json"
    good.write_text(json.dumps(_four_images()))
    assert script.main([str(good)]) == 0
    images = _four_images()
    images[2]["RootFS"]["Layers"][4] = "sha256:materials-rebuilt"
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(images))
    assert script.main([str(bad)]) == 1
    assert ("amd64: the materials layer of engine:gpu-full is sha256:materials, "
            "but engine:cpu-full has sha256:materials-rebuilt") in capsys.readouterr().err
