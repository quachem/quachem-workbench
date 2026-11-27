import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
spec = importlib.util.spec_from_file_location("hatch_build", ROOT / "hatch_build.py")
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)
WEB = ROOT / "web"
REGISTRY = WEB / "bundled-components.json"
LICENCE = (WEB / "licences" / "inchi-1.06-LICENCE.txt").read_text(encoding="utf-8")
MISSING = ("is missing, so the sketcher would ship without its licence notice: run "
           "`npm run build` in the web folder, which writes the manifest before it builds "
           "the bundle")


def bundle(tmp_path, *, sketcher=True, manifest=True, text=None):
    folder = tmp_path / "dist"
    folder.mkdir(parents=True)
    (folder / "index.html").write_text("<title>i</title>")
    if sketcher:
        (folder / "sketcher.html").write_text("<title>s</title>")
    if manifest:
        entry = {"package": "indigo-ketcher@1.49.0", "component": "InChI", "version": "1.06",
                 "licenceText": LICENCE if text is None else text}
        (folder / "third-party-licences.json").write_text(
            json.dumps({"packages": [], "components": [entry]}))
    return folder


def problems(folder):
    return hook.licence_notice_problems(folder, REGISTRY, WEB)


def test_a_bundle_with_the_sketcher_and_its_licence_notice_passes(tmp_path):
    assert problems(bundle(tmp_path)) == []


def test_a_bundle_without_a_sketcher_needs_no_notice(tmp_path):
    assert problems(bundle(tmp_path, sketcher=False, manifest=False)) == []


def test_a_sketcher_without_the_manifest_stops_the_build_with_a_message(tmp_path):
    found = problems(bundle(tmp_path, manifest=False))
    assert len(found) == 1 and found[0].endswith(MISSING)


def test_a_manifest_without_the_inchi_entry_stops_the_build(tmp_path):
    folder = bundle(tmp_path)
    manifest = {"packages": [], "components": []}
    (folder / "third-party-licences.json").write_text(json.dumps(manifest))
    assert "has no entry for InChI 1.06 in indigo-ketcher@1.49.0" in problems(folder)[0]


def test_a_manifest_with_another_licence_text_stops_the_build(tmp_path):
    found = problems(bundle(tmp_path, text="changed"))
    assert ("holds a different licence text for InChI 1.06 than "
            "licences/inchi-1.06-LICENCE.txt") in found[0]


def test_a_manifest_that_is_not_json_stops_the_build(tmp_path):
    folder = bundle(tmp_path)
    (folder / "third-party-licences.json").write_text("{nope")
    assert "is not valid JSON" in problems(folder)[0]


def test_the_hook_refuses_a_missing_bundle_and_an_editable_install_needs_none(tmp_path):
    h = hook.InterfaceBundleHook.__new__(hook.InterfaceBundleHook)
    h.root = str(tmp_path)
    h.target_name = "wheel"
    h.initialize("editable", {})  # no bundle needed
    with pytest.raises(FileNotFoundError, match="has no index.html"):
        h.initialize("standard", {"force_include": {}})


def test_the_engine_image_build_leaves_the_interface_out_without_a_bundle(tmp_path, monkeypatch):
    h = hook.InterfaceBundleHook.__new__(hook.InterfaceBundleHook)
    h.root = str(tmp_path)
    h.target_name = "wheel"
    build_data = {"force_include": {}}
    monkeypatch.setenv("QCW_BUILD_WITHOUT_INTERFACE", "1")
    h.initialize("standard", build_data)
    assert build_data == {"force_include": {}}
