import qchem_workbench


def test_package_reports_its_development_version():
    assert qchem_workbench.__version__ == "0.1.0.dev0"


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
    assert "runs-on: ubuntu-24.04" in web and "working-directory: web" in web
    for step in ("npm ci", "npm run check-licences", "npm run build\n",
                 "npm run build --workspace @qcw/editor", "npm test --workspace @qcw/app",
                 "npm test --workspace @qcw/editor"):
        assert f"- run: {step.strip()}" in web, step
