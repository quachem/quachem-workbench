import qchem_workbench


def test_every_declared_version_matches_the_package_version():
    import json
    import re
    from pathlib import Path

    version = qchem_workbench.__version__
    assert re.fullmatch(r"\d+\.\d+\.\d+", version)
    web = Path(__file__).parents[2] / "web"
    lock = json.loads((web / "package-lock.json").read_text(encoding="utf-8"))["packages"]
    for package in ("app", "editor"):
        declared = json.loads((web / package / "package.json").read_text(encoding="utf-8"))
        assert (declared["version"], lock[package]["version"]) == (version, version), package
    app = json.loads((web / "app" / "package.json").read_text(encoding="utf-8"))
    assert app["dependencies"]["@qcw/editor"] == version
    mock = (web / "app" / "src" / "api" / "mock" / "mockApi.ts").read_text(encoding="utf-8")
    assert f'const VERSION = "{version}";' in mock
    assert f'const ENGINE_VERSION = "{qchem_workbench.ENGINE_VERSION}";' in mock


def test_the_readme_badge_reads_the_latest_release_and_names_no_version():
    from pathlib import Path

    text = (Path(__file__).parents[2] / "README.md").read_text(encoding="utf-8")
    assert ("https://img.shields.io/github/v/release/quachem/quachem-workbench"
            "?include_prereleases&label=release") in text
    assert qchem_workbench.__version__ not in text


def test_the_wheel_metadata_names_the_inchi_licence_and_ships_its_text():
    import tomllib
    from pathlib import Path

    root = Path(__file__).parents[2]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["license"] == "Apache-2.0 AND LicenseRef-IUPAC-InChI-Trust-1.0"
    assert project["license-files"] == ["LICENSE", "NOTICE", "web/licences/inchi-1.06-LICENCE.txt"]
    text = (root / "web" / "licences" / "inchi-1.06-LICENCE.txt").read_text(encoding="utf-8")
    assert text.startswith("IUPAC/InChI-Trust Licence for the")


def test_continuous_integration_builds_and_tests_the_web_packages_on_ubuntu():
    from pathlib import Path

    text = (Path(__file__).parents[2] / ".github" / "workflows" / "host-tests.yml").read_text(
        encoding="utf-8")
    web = text[text.index("\n  web:"):]
    assert "runs-on: ubuntu-" in web and "working-directory: web" in web
    for step in ("npm ci", "npm run check-licences", "npm run build\n",
                 "npm run build --workspace @qcw/editor", "npm test --workspace @qcw/app",
                 "npm test --workspace @qcw/editor"):
        assert f"- run: {step.strip()}" in web, step
