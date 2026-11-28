"""The scale factors the job page offers: the workbench's fitted factor when it was fitted on the
result's engine image, and published factors with their sources."""

import json

from qchem_workbench.core.scale_factors import (
    SCHEMA,
    factors_for_job,
    published_factors,
)


def _fitted_file(tmp_path, digest="sha256:aaa"):
    path = tmp_path / "f.json"
    path.write_text(json.dumps({"schema": SCHEMA, "report": "r", "image_digest": digest,
        "workbench_version": "0", "profile": "full", "provisional": True,
        "factors": [{"method": "r2scan-3c", "basis": "def2-mtzvpp", "factor": 0.9702,
                     "relative_factor": 0.98, "n_fundamentals": 120,
                     "rms_residual_cm1": 30.0}]}))
    return path


def test_the_published_factors_for_r2scan_3c_carry_their_source():
    [f] = published_factors("r2scan-3c", "def2-mtzvpp")
    assert (f.factor, f.label) == (0.9688, "r2SCAN-3c") and "Tikhonov" in f.source


def test_each_published_factor_names_the_program_its_authors_used():
    factors = [f for m, b in (("r2scan-3c", "def2-mtzvpp"), ("b3lyp-d3bj", "def2-tzvp"),
                              ("pbe0-d3bj", "def2-tzvp")) for f in published_factors(m, b)]
    assert [(f.citation, f.program) for f in factors] == [
        ("Tikhonov et al. 2024", "ORCA 5 (Tikhonov et al. 2024, Methods)"),
        ("Tikhonov et al. 2024",
         "ORCA 5 (Tikhonov et al. 2024, Methods) (ORCA B3LYP, VWN5 correlation)"),
        ("Tikhonov et al. 2024", "ORCA 5 (Tikhonov et al. 2024, Methods)")]


def test_the_unpublished_database_v5_factor_is_not_a_published_factor():
    assert [f.factor for f in published_factors("b3lyp-d3bj", "def2-tzvp")] == [0.9671]


def test_the_b3lyp_source_on_the_ir_tab_names_orcas_vwn5_correlation(tmp_path):
    out = factors_for_job("b3lyp-d3bj", "def2-tzvp", "sha256:aaa", path=tmp_path / "absent.json")
    assert out.published[0].source.endswith("(ORCA B3LYP, VWN5 correlation)")


def test_a_method_without_a_published_factor_is_offered_none():
    assert published_factors("hf", "def2-svp") == []


def test_a_fitted_factor_from_another_engine_image_is_not_offered(tmp_path):
    out = factors_for_job("r2scan-3c", "def2-mtzvpp", "sha256:bbb", path=_fitted_file(tmp_path))
    assert out.fitted is None and out.fitted_note == (
        "The workbench's factor for r2SCAN-3c was fitted with another engine image, so it is "
        "not used for this result.")


def test_a_fitted_factor_from_the_same_image_is_offered_first(tmp_path):
    out = factors_for_job("r2scan-3c", "def2-mtzvpp", "sha256:aaa", path=_fitted_file(tmp_path))
    assert (out.fitted.factor, out.fitted.kind, out.fitted.provisional, out.fitted_note) == (
        0.9702, "fitted", True, None)
    assert [(p.factor, p.kind) for p in out.published] == [(0.9688, "published")]


def test_a_method_the_workbench_has_not_fitted_says_so(tmp_path):
    out = factors_for_job("r2scan-3c", "def2-mtzvpp", "sha256:aaa", path=tmp_path / "absent.json")
    assert (out.fitted, out.fitted_note) == (
        None, "The workbench has not fitted a factor for r2SCAN-3c yet.")


def test_an_unreadable_fitted_factor_file_is_reported_without_hiding_the_published_ones(
        tmp_path):
    path = tmp_path / "f.json"
    path.write_text("{not json")
    out = factors_for_job("r2scan-3c", "def2-mtzvpp", "sha256:aaa", path=path)
    assert out.fitted is None and out.fitted_note == (
        "The workbench's fitted factors cannot be read, so none is offered; the service log "
        "names the problem.")
    assert [p.factor for p in out.published] == [0.9688]
