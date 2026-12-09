"""The release-notes section (scripts/engine_release_notes.py) lists each published engine image
with its reference and digest, and says how each platform gets its image. The fixture is a
literal engine-images.json of a release before Phase 2, so the arm64 GPU image is absent."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).parents[2]

CPU_AMD64 = "sha256:" + "a" * 64
CPU_ARM64 = "sha256:" + "c" * 64
GPU_AMD64 = "sha256:" + "e" * 64
CPU_FULL_AMD64 = "sha256:" + "3" * 64
CPU_FULL_ARM64 = "sha256:" + "4" * 64
GPU_FULL_AMD64 = "sha256:" + "5" * 64
IMAGE_ID = "sha256:" + "b" * 64


def _entry(variant, arch, manifest):
    return {"variant": variant, "arch": arch, "tag": f"0.6.0-{variant}",
            "gpu": variant.startswith("gpu"), "manifest_digest": manifest,
            "image_id": IMAGE_ID, "index_digest": "sha256:" + "9" * 64}


RECORD = {
    "schema": "qcw.engine-images.v1", "workbench_version": "0.7.0", "engine_version": "0.6.0",
    "repository": "ghcr.io/quachem/engine",
    "images": [_entry("cpu", "amd64", CPU_AMD64), _entry("cpu", "arm64", CPU_ARM64),
               _entry("gpu", "amd64", GPU_AMD64), _entry("cpu-full", "amd64", CPU_FULL_AMD64),
               _entry("cpu-full", "arm64", CPU_FULL_ARM64),
               _entry("gpu-full", "amd64", GPU_FULL_AMD64)],
}


def _script():
    path = ROOT / "scripts" / "engine_release_notes.py"
    spec = importlib.util.spec_from_file_location("engine_release_notes", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_release_notes_list_each_image_with_its_reference_and_digest():
    text = _script().release_notes(RECORD)
    assert text.startswith("## Engine images\n")
    assert f"| `cpu` | amd64 | `ghcr.io/quachem/engine:0.6.0-cpu` | `{CPU_AMD64}` |" in text
    assert f"| `cpu` | arm64 | `ghcr.io/quachem/engine:0.6.0-cpu` | `{CPU_ARM64}` |" in text
    assert f"| `gpu` | amd64 | `ghcr.io/quachem/engine:0.6.0-gpu` | `{GPU_AMD64}` |" in text
    assert (f"| `gpu-full` | amd64 | `ghcr.io/quachem/engine:0.6.0-gpu-full` "
            f"| `{GPU_FULL_AMD64}` |") in text
    assert "| `gpu` | arm64 (GH200) | not published yet | |" in text


def test_the_release_notes_say_how_to_get_the_image_on_each_platform():
    text = _script().release_notes(RECORD)
    for line in ("- Windows or Linux PC:", "- Apple silicon Mac:",
                 "- Slurm cluster with Apptainer:", "- Slurm cluster with Pyxis and enroot:",
                 "- GH200 nodes: not published yet"):
        assert line in text
    assert "The `full` images add the QM/MM and Materials layers" in text


def test_the_gh200_line_names_the_image_once_the_record_has_an_arm64_gpu_image():
    record = dict(RECORD, images=RECORD["images"] + [_entry("gpu", "arm64", "sha256:" + "6" * 64)])
    text = _script().release_notes(record)
    assert "not published yet" not in text
    assert "| `gpu` | arm64 | `ghcr.io/quachem/engine:0.6.0-gpu` |" in text


def test_writing_the_section_into_notes_that_have_one_replaces_it_and_keeps_the_rest(tmp_path):
    script = _script()
    notes = tmp_path / "notes.md"
    notes.write_text("Release text.\n\n## Engine images\n\nold table\n\n## Fixes\n\n- one\n",
                     encoding="utf-8")
    record = tmp_path / "engine-images.json"
    record.write_text(json.dumps(RECORD), encoding="utf-8")
    assert script.main([str(record), "--notes", str(notes)]) == 0
    assert script.main([str(record), "--notes", str(notes)]) == 0
    text = notes.read_text(encoding="utf-8")
    assert text.count("## Engine images") == 1
    assert "old table" not in text
    assert text.startswith("Release text.\n\n## Fixes\n\n- one\n\n## Engine images\n")


def test_the_release_notes_name_the_source_bundle_attached_beside_the_record():
    text = _script().release_notes(RECORD)
    assert ("The source of the images' GPL, LGPL and MPL components and of their Ubuntu packages "
            "is attached to this release as `engine-sources-0.6.0.tar.gz`.") in text
