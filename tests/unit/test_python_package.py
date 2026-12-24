"""The published Python package: what it requires, and which version a run publishes."""

import importlib.util
import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

import qchem_workbench
from qchem_workbench.cli.main import app

ROOT = Path(__file__).parents[2]


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hook = load(ROOT / "hatch_build.py")
versions = load(ROOT / "scripts" / "package_version.py")
SOURCE = '"""doc"""\n__version__ = "1.2.3"\nENGINE_VERSION = "9.9.9"\n'
LISTS = {"runner": ["pydantic>=2"], "app": ["typer>=0.29", "rdkit"]}


def test_a_plain_install_requires_the_runners_and_the_apps_packages():
    assert hook.dependencies(LISTS, without_interface=False) == [
        "pydantic>=2", "typer>=0.29", "rdkit"]


def test_the_engine_images_install_requires_only_the_runners_packages():
    assert hook.dependencies(LISTS, without_interface=True) == ["pydantic>=2"]


def test_the_distribution_is_quachem_and_keeps_the_app_extra_for_older_instructions():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert (project["name"], project["optional-dependencies"]["app"]) == ("quachem", [])


def test_a_release_publishes_the_version_its_tag_names():
    assert versions.package_version(SOURCE, "", "v1.2.3") == "1.2.3"


def test_a_tag_that_names_another_version_stops_the_release():
    with pytest.raises(SystemExit, match="v1.2.4 does not name the package's version, 1.2.3"):
        versions.package_version(SOURCE, "", "v1.2.4")


def test_a_trial_publishes_a_development_version():
    assert versions.package_version(SOURCE, "17", "main") == "1.2.3.dev17"


def test_the_version_option_prints_the_version():
    result = CliRunner().invoke(app, ["--version"])
    assert (result.exit_code, result.output.strip()) == (0, qchem_workbench.__version__)
