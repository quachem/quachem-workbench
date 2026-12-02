import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "web" / "app" / "scripts" / "make_mock_molecules.py"
COMMITTED = REPO / "web" / "app" / "src" / "api" / "mock" / "basis.json"


def test_the_demo_basis_set_list_matches_what_its_generator_writes():
    spec = importlib.util.spec_from_file_location("make_mock_molecules", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert COMMITTED.read_bytes().decode("utf-8") == module.basis_list_text(), (
        "regenerate with: python web/app/scripts/make_mock_molecules.py")
