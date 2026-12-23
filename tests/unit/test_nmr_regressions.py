import json

from qchem_workbench.core.nmr_level import NmrLevel
from qchem_workbench.core.nmr_regressions import SCHEMA, published_regressions, regression_for

VERSIONS = (("basis-set-exchange", "0.12"), ("pyscf", "2.15.1"), ("pyscf-properties", "4eee5a43"))
DEFAULT_LEVEL = NmrLevel(geometry_method="r2scan-3c", geometry_basis="def2-mtzvpp",
                         geometry_grid_level=3, nmr_method="b3lyp", nmr_basis="pcsseg-2",
                         nmr_grid_level=3, engine_versions=VERSIONS)
OTHER_LEVEL = DEFAULT_LEVEL.model_copy(update={"nmr_method": "pbe0"})
NEWER_PYSCF = DEFAULT_LEVEL.model_copy(update={"engine_versions": (
    ("basis-set-exchange", "0.12"), ("pyscf", "2.16.0"), ("pyscf-properties", "4eee5a43"))})


def write_regressions(tmp_path, *, image_digest="sha256:aaa", slope=-1.0, intercept=31.0,
                      level=DEFAULT_LEVEL):
    path = tmp_path / "nmr_regressions.json"
    path.write_text(json.dumps({
        "schema": SCHEMA, "report": "report 2026-12-21", "image_digest": image_digest,
        "provisional": True, "workbench_version": "0.9.0", "profile": "workstation",
        "regressions": [{"level": level.model_dump(mode="json"), "nucleus": "H",
                         "slope": slope, "intercept": intercept, "rmsd_ppm": 0.1,
                         "loo_rmsd_ppm": 0.12, "n": 114}]}), encoding="utf-8")
    return path


def write_published(tmp_path, *, level, nucleus, slope, intercept):
    path = tmp_path / "published.toml"
    path.write_text(
        "[[regression]]\n"
        'id = "test-1"\n'
        f'geometry_method = "{level.geometry_method}"\n'
        f'geometry_basis = "{level.geometry_basis}"\n'
        f"geometry_grid_level = {level.geometry_grid_level}\n"
        f'nmr_method = "{level.nmr_method}"\n'
        f'nmr_basis = "{level.nmr_basis}"\n'
        f"nmr_grid_level = {level.nmr_grid_level}\n"
        f'nucleus = "{nucleus}"\n'
        f"slope = {slope}\n"
        f"intercept = {intercept}\n"
        'source = "A test table"\n'
        'citation = "A. Author, J. Test. 2026, 1, 1"\n'
        'program = "A test program"\n', encoding="utf-8")
    return path


def test_a_regression_fitted_with_another_pyscf_version_is_not_used(tmp_path):
    path = write_regressions(tmp_path)
    reg, why = regression_for(NEWER_PYSCF, "H", path=path)
    assert reg is None and why == (
        "The workbench's regression for B3LYP/pcSseg-2 at r2SCAN-3c structures was fitted with "
        "other versions of PySCF, pyscf-properties or basis-set-exchange (basis-set-exchange "
        "0.12, pyscf 2.15.1, pyscf-properties 4eee5a43), so it is not used for this result.")


def test_a_regression_with_the_same_level_and_package_versions_is_used_from_any_engine(
        tmp_path):
    # Fitted in a cluster's Python environment; the result ran in the engine image.
    path = write_regressions(tmp_path, image_digest="environment:pyscf=2.15.1", slope=-1.05,
                             intercept=31.9)
    reg, why = regression_for(DEFAULT_LEVEL, "H", path=path)
    assert (reg.slope, reg.intercept, why) == (-1.05, 31.9, None)


def test_a_regression_whose_level_records_no_package_versions_is_not_used(tmp_path):
    path = write_regressions(tmp_path, level=DEFAULT_LEVEL.model_copy(
        update={"engine_versions": ()}))
    reg, why = regression_for(DEFAULT_LEVEL, "H", path=path)
    assert reg is None and "(not recorded)" in why


def test_a_published_regression_is_offered_only_at_the_levels_it_was_fitted_for(tmp_path):
    path = write_published(tmp_path, level=DEFAULT_LEVEL, nucleus="C", slope=-1.04,
                           intercept=187.0)
    assert [(r.slope, r.intercept) for r in published_regressions(DEFAULT_LEVEL, "C",
                                                                   path=path)] == [(-1.04, 187.0)]
    assert published_regressions(OTHER_LEVEL, "C", path=path) == []


def test_no_regression_file_means_none_has_been_fitted(tmp_path):
    assert regression_for(DEFAULT_LEVEL, "C",
                          path=tmp_path / "missing.json")[1].startswith(
        "The workbench has not fitted a regression")
