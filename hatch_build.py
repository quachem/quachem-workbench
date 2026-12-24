"""Build hooks: write the package's dependencies into its metadata, and put the built interface
bundle (web/app/dist, from `npm run build` in web/) into the package as qchem_workbench/web,
where api/webapp.py serves it.

A wheel or source archive built without the bundle would start a service that answers "the
interface is not built", so those builds stop with a message. An editable install (`uv sync`,
`uv run`) needs no bundle: a source checkout serves web/app/dist when it exists. The engine image
also builds without it: the image runs only the job runner and never the service, so its
Dockerfile sets QCW_BUILD_WITHOUT_INTERFACE=1 and the wheel it installs leaves the interface out.
That wheel also requires only the runner's packages, since the image holds none of the app's.

A bundle that holds the 2D sketcher must also hold its licence notice: the sketcher carries the
InChI library under a modified LGPL (docs/decisions.md, "The 2D sketcher (Ketcher)"), and the
licence text is shipped in third-party-licences.json, which `npm run build` writes. A build whose
bundle has sketcher.html but no manifest, or a manifest without the reviewed component and its
licence text, stops with a message.
"""

import json
import os
import tomllib
from pathlib import Path

try:
    from hatchling.builders.hooks.plugin.interface import BuildHookInterface
    from hatchling.metadata.plugin.interface import MetadataHookInterface
except ImportError:  # the checks below are also run by the tests, which do not need hatchling
    BuildHookInterface = MetadataHookInterface = object

BUNDLE = Path("web") / "app" / "dist"
REGISTRY = Path("web") / "bundled-components.json"
WITHOUT_INTERFACE = "QCW_BUILD_WITHOUT_INTERFACE"
HOW = "run `npm run build` in the web folder, which writes the manifest before it builds the bundle"


def licence_notice_problems(bundle: Path, registry_file: Path, web: Path) -> list[str]:
    """Why the bundle's licence manifest does not carry the reviewed components, or an empty list.
    A bundle without a sketcher page needs none."""
    if not (bundle / "sketcher.html").is_file():
        return []
    manifest_file = bundle / "third-party-licences.json"
    if not manifest_file.is_file():
        return [f"{manifest_file} is missing, so the sketcher would ship without its licence "
                f"notice: {HOW}"]
    try:
        components = json.loads(manifest_file.read_text(encoding="utf-8")).get("components", [])
    except ValueError:
        return [f"{manifest_file} is not valid JSON: {HOW}"]
    problems = []
    registry = json.loads(registry_file.read_text(encoding="utf-8"))
    for key, entry in registry.items():
        text = (web / entry["licenceFile"]).read_text(encoding="utf-8")
        found = [c for c in components if c.get("package") == key
                 and c.get("component") == entry["component"]
                 and c.get("version") == entry["version"]]
        if not found:
            problems.append(f"{manifest_file} has no entry for {entry['component']} "
                            f"{entry['version']} in {key}: {HOW}")
        elif found[0].get("licenceText") != text:
            problems.append(f"{manifest_file} holds a different licence text for "
                            f"{entry['component']} {entry['version']} than "
                            f"{entry['licenceFile']}: {HOW}")
    return problems


def dependencies(lists: dict[str, list[str]], without_interface: bool) -> list[str]:
    """What the package requires, from the lists in pyproject.toml's [tool.quachem.dependencies]."""
    return lists["runner"] + ([] if without_interface else lists["app"])


class DependenciesHook(MetadataHookInterface):
    PLUGIN_NAME = "custom"

    def update(self, metadata: dict) -> None:
        project = tomllib.loads((Path(self.root) / "pyproject.toml").read_text(encoding="utf-8"))
        metadata["dependencies"] = dependencies(project["tool"]["quachem"]["dependencies"],
                                                os.environ.get(WITHOUT_INTERFACE) == "1")


class InterfaceBundleHook(BuildHookInterface):
    PLUGIN_NAME = "custom"

    def initialize(self, version: str, build_data: dict) -> None:
        if version == "editable" or os.environ.get(WITHOUT_INTERFACE) == "1":
            return
        folder = Path(self.root) / BUNDLE
        if not (folder / "index.html").is_file():
            raise FileNotFoundError(
                f"{folder} has no index.html: run `npm ci` and `npm run build` in the web folder "
                "before building the package")
        problems = licence_notice_problems(folder, Path(self.root) / REGISTRY,
                                           Path(self.root) / "web")
        if problems:
            raise FileNotFoundError("; ".join(problems))
        # The source archive keeps the bundle where it is, so a wheel built from it finds it.
        inside = "qchem_workbench/web" if self.target_name == "wheel" else BUNDLE.as_posix()
        build_data["force_include"][str(folder)] = inside
