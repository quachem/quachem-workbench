import pytest
from test_release_images import RECORD

from qchem_workbench.executors.arch import choose_variant, normalise_arch


def test_uname_names_are_read_as_docker_architectures():
    assert [normalise_arch(n) for n in ("x86_64", "aarch64", "arm64", "amd64", "AMD64",
                                        "ARM64")] == \
        ["amd64", "arm64", "arm64", "amd64", "amd64", "arm64"]
    with pytest.raises(ValueError, match="x86-64 and arm64"):
        normalise_arch("ppc64le")


def test_an_amd64_computer_with_an_nvidia_gpu_gets_the_gpu_image():
    choice = choose_variant("amd64", has_nvidia_gpu=True, setting="auto", record=RECORD)
    assert choice.variant == "gpu" and choice.note is None


def test_a_computer_without_an_nvidia_gpu_gets_the_cpu_image():
    for arch in ("amd64", "arm64"):
        choice = choose_variant(arch, has_nvidia_gpu=False, setting="auto", record=RECORD)
        assert choice.variant == "cpu" and choice.note is None


def test_an_arm64_target_with_nvidia_gpus_gets_the_cpu_image_and_a_note():
    choice = choose_variant("arm64", has_nvidia_gpu=True, setting="auto", record=RECORD)
    assert choice.variant == "cpu"
    assert choice.note == ("The GPU engine image is not published for arm64 yet, so jobs run on "
                           "the CPU with the cpu image.")


def test_without_a_record_both_architectures_get_the_gpu_image_the_dockerfile_builds():
    assert choose_variant("amd64", has_nvidia_gpu=True, setting="auto").variant == "gpu"
    assert choose_variant("arm64", has_nvidia_gpu=True, setting="auto").variant == "gpu"


def test_an_add_on_gives_the_full_image():
    assert choose_variant("amd64", True, "auto", {"qmmm"}, record=RECORD).variant == "gpu-full"
    assert choose_variant("arm64", False, "auto", {"materials"}, record=RECORD).variant == \
        "cpu-full"
    assert choose_variant("amd64", False, "gpu", {"qmmm"}).variant == "gpu-full"


def test_a_named_variant_is_kept():
    for setting in ("cpu", "gpu", "cpu-full", "gpu-full"):
        choice = choose_variant("arm64", has_nvidia_gpu=False, setting=setting, record=RECORD)
        assert choice.variant == setting and choice.note is None


def test_an_unknown_variant_setting_is_refused():
    with pytest.raises(ValueError, match="auto, cpu, gpu, cpu-full or gpu-full"):
        choose_variant("amd64", has_nvidia_gpu=False, setting="gh200")
