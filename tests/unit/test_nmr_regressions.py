import json

from qchem_workbench.core.nmr_level import NmrLevel
from qchem_workbench.core.nmr_regressions import SCHEMA, published_regressions, regression_for

DEFAULT_LEVEL = NmrLevel(geometry_method="r2scan-3c", geometry_basis="def2-mtzvpp",
                         geometry_grid_level=3, nmr_method="b3lyp", nmr_basis="pcsseg-2",
                         nmr_grid_level=3)
OTHER_LEVEL = DEFAULT_LEVEL.model_copy(update={"nmr_method": "pbe0"})


def write_regressions(tmp_path, *, image_digest, slope=-1.0, intercept=31.0):
    path = tmp_path / "nmr_regressions.json"
    path.write_text(json.dumps({
        "schema": SCHEMA, "report": "report 2026-12-21", "image_digest": image_digest,
        "provisional": True, "workbench_version": "0.9.0", "profile": "workstation",
        "regressions": [{"level": DEFAULT_LEVEL.model_dump(mode="json"), "nucleus": "H",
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


def test_a_regression_from_another_engine_image_is_not_used(tmp_path):
    path = write_regressions(tmp_path, image_digest="sha256:aaa")
    reg, why = regression_for(DEFAULT_LEVEL, "H", "sha256:bbb", path=path)
    assert reg is None and why == (
        "The workbench's regression for B3LYP/pcSseg-2 at r2SCAN-3c structures was fitted with "
        "another engine image, so it is not used for this result.")


def test_a_regression_from_the_same_image_and_level_is_used(tmp_path):
    path = write_regressions(tmp_path, image_digest="sha256:aaa", slope=-1.05, intercept=31.9)
    reg, why = regression_for(DEFAULT_LEVEL, "H", "sha256:aaa", path=path)
    assert (reg.slope, reg.intercept, why) == (-1.05, 31.9, None)


def test_a_published_regression_is_offered_only_at_the_levels_it_was_fitted_for(tmp_path):
    path = write_published(tmp_path, level=DEFAULT_LEVEL, nucleus="C", slope=-1.04,
                           intercept=187.0)
    assert [(r.slope, r.intercept) for r in published_regressions(DEFAULT_LEVEL, "C",
                                                                   path=path)] == [(-1.04, 187.0)]
    assert published_regressions(OTHER_LEVEL, "C", path=path) == []


def test_no_regression_file_means_none_has_been_fitted(tmp_path):
    assert regression_for(DEFAULT_LEVEL, "C", "sha256:aaa",
                          path=tmp_path / "missing.json")[1].startswith(
        "The workbench has not fitted a regression")
