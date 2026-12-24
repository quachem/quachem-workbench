import pytest
from helpers import nmr_block, nmr_result_for

from qchem_workbench.chem.nmr_equivalence import equivalence_groups
from qchem_workbench.chem.smiles import molecule_from_smiles
from qchem_workbench.core.nmr_shifts import TmsConversion, shifts_for

ACETONE = molecule_from_smiles("CC(C)=O", name="acetone")  # atoms C0 C1 C2 O3 H4..H9


def acetone_result(isos=(180.0, 0.0, 180.0, -400.0, 29.9, 29.9, 29.9, 29.9, 29.9, 30.2)):
    return nmr_result_for(ACETONE, nmr_block(ACETONE, list(isos)))


def tms(level_label="B3LYP/pcSseg-2 at r2SCAN-3c structures"):
    return TmsConversion(
        kind="tms",
        job_id="J-TMS",
        result_id="R-TMS",
        level=level_label,
        sigma_h_ppm=31.8,
        sigma_c_ppm=184.0,
    )


def test_carbon_and_hydrogen_shifts_are_the_tms_shielding_minus_each_shielding():
    s = shifts_for(
        acetone_result(), {"H": tms(), "C": tms()}, equivalence_groups(ACETONE).groups, job_id="J1"
    )
    by_atom = {a.atom: a.shift_ppm for a in s.atoms}
    assert by_atom[1] == pytest.approx(184.0) and by_atom[0] == pytest.approx(4.0)
    assert by_atom[4] == pytest.approx(1.9)


def test_the_methyl_group_shift_is_the_mean_of_its_three_hydrogens():
    s = shifts_for(
        acetone_result(), {"H": tms(), "C": tms()}, equivalence_groups(ACETONE).groups, job_id="J1"
    )
    groups = [g for g in s.groups if g.element == "H"]
    # One group of six: both methyls are equivalent, so the mean shielding is
    # (5 * 29.9 + 30.2) / 6 = 29.95.
    assert [(g.count, g.shielding_ppm, g.shift_ppm) for g in groups] == [
        (6, pytest.approx(29.95), pytest.approx(1.85))
    ]


def test_oxygen_shows_a_shielding_and_no_shift():
    s = shifts_for(
        acetone_result(), {"H": tms(), "C": tms()}, equivalence_groups(ACETONE).groups, job_id="J1"
    )
    [o] = [g for g in s.groups if g.element == "O"]
    assert (o.shielding_ppm, o.shift_ppm) == (-400.0, None)


def test_a_tms_reference_at_another_level_is_refused():
    with pytest.raises(ValueError, match="another level"):
        shifts_for(
            acetone_result(),
            {"H": tms("PBE0/pcSseg-2 at r2SCAN-3c structures"), "C": tms()},
            equivalence_groups(ACETONE).groups,
            job_id="J1",
        )


def test_a_tms_conversion_averages_the_twelve_hydrogens_and_four_carbons_of_the_reference():
    from qchem_workbench.core.nmr_level import level_of_result
    from qchem_workbench.core.nmr_shifts import tms_conversion

    tms_molecule = molecule_from_smiles("C[Si](C)(C)C", name="TMS")
    isos = [184.0, 400.0, 184.0, 184.0, 184.0] + [31.8] * 11 + [31.2]
    reference = nmr_result_for(tms_molecule, nmr_block(tms_molecule, isos))
    conv = tms_conversion(reference, "J-TMS", level_of_result(acetone_result()))
    assert (conv.sigma_c_ppm, conv.sigma_h_ppm) == (184.0, pytest.approx(31.75))


def test_auto_takes_tms_when_no_regression_is_fitted_and_says_so(tmp_path):
    from qchem_workbench.core.nmr_shifts import choose_conversions

    conv, notes = choose_conversions(
        acetone_result(),
        policy="auto",
        tms=tms(),
        regressions_path=tmp_path / "none.json",
        published_path=tmp_path / "none.toml",
    )
    assert conv == {"H": tms(), "C": tms()}
    assert notes[0] == (
        "No fitted regression applies to this level for 1H yet, so its shifts are "
        "taken against TMS computed at the same level."
    )


def test_a_published_id_that_does_not_match_the_level_is_refused(tmp_path):
    from qchem_workbench.core.nmr_shifts import choose_conversions

    with pytest.raises(ValueError, match="not fitted at this job's levels"):
        choose_conversions(
            acetone_result(),
            policy="published:cheshire-1",
            tms=tms(),
                regressions_path=tmp_path / "none.json",
            published_path=tmp_path / "none.toml",
        )


def _image_acetone():
    """acetone_result as a 0.9 engine image records it: the level's package versions and the
    pyscf-properties commit of container/engine/requirements.lock."""
    result = acetone_result()
    prov = result.provenance.model_copy(update={
        "engine_versions": {"pyscf": "2.15.1", "basis-set-exchange": "0.12",
                            "pyscf-properties": "0.1.0"},
        "engine_commits": {"pyscf-properties": "4eee5a430fb47eca5962f36fdcaf75c2b87e7ede"}})
    return result.model_copy(update={"provenance": prov})


def test_the_shipped_fitted_lines_convert_the_default_level_and_state_their_error():
    from qchem_workbench.core.nmr_shifts import choose_conversions

    conv, notes = choose_conversions(_image_acetone(), policy="auto", tms=tms())
    assert (conv["H"].kind, conv["C"].kind) == ("regression", "regression")
    assert (conv["C"].slope, conv["C"].n) == (pytest.approx(-1.0571, abs=1e-4), 143)
    assert notes[1].startswith("13C shifts use the workbench's line fitted to the measured shifts "
                               "of DELTA50 (Cohen et al., Molecules 2023), with a leave-one-out "
                               "RMSD of 2.07 ppm over its 143 shifts.")


def test_13c_shifts_against_tms_carry_the_warning_of_the_delta50_comparison(tmp_path):
    from qchem_workbench.core.nmr_shifts import TMS_13C_WARNING, choose_conversions

    conv, notes = choose_conversions(acetone_result(), policy="auto", tms=tms(),
                                     regressions_path=tmp_path / "none.json",
                                     published_path=tmp_path / "none.toml")
    assert conv["C"] == tms() and TMS_13C_WARNING in notes
    assert "5 to 9 ppm off on average" in TMS_13C_WARNING
    assert sum(TMS_13C_WARNING == n for n in notes) == 1  # for 13C only


def test_choosing_tms_at_a_fitted_level_still_warns_about_13c():
    from qchem_workbench.core.nmr_shifts import TMS_13C_WARNING, choose_conversions

    conv, notes = choose_conversions(_image_acetone(), policy="tms", tms=tms())
    assert conv["C"] == tms() and TMS_13C_WARNING in notes


def test_the_export_sentence_gives_the_fitted_lines_error_and_the_tms_warning():
    from qchem_workbench.core.nmr_shifts import (
        TMS_13C_WARNING,
        choose_conversions,
        conversion_sentence,
    )

    conv, _ = choose_conversions(_image_acetone(), policy="auto", tms=tms())
    fitted = shifts_for(_image_acetone(), conv, equivalence_groups(ACETONE).groups, job_id="J1")
    assert "(leave-one-out RMSD 2.07 ppm over the 143 shifts it was fitted to)" in (
        conversion_sentence(fitted, "C"))
    against_tms = shifts_for(acetone_result(), {"H": tms(), "C": tms()},
                             equivalence_groups(ACETONE).groups, job_id="J1")
    assert conversion_sentence(against_tms, "C").endswith(TMS_13C_WARNING)
    assert TMS_13C_WARNING not in conversion_sentence(against_tms, "H")
