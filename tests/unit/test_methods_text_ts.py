from helpers import scan_result, ts_result

from qchem_workbench.api.summary import result_summary
from qchem_workbench.core.methods_text import citations_for, methods_paragraph

TS = (-1199.7, 2267.3, 2902.4)


def test_a_ts_paragraph_states_the_imaginary_frequency_and_both_irc_ends():
    text = methods_paragraph(ts_result(frequencies=TS, irc=True, thermochemistry=True))
    assert "single imaginary frequency of 1199.7i cm⁻¹" in text
    assert ("The intrinsic reaction coordinate was followed in both directions (Gonzalez and "
            "Schlegel, 1990), and both ends were optimised.") in text
    assert "omitting the imaginary mode at the transition state" in text
    assert "correspond to the reactant and product" not in text


def test_a_ts_paragraph_without_an_irc_says_the_connection_was_not_checked():
    text = methods_paragraph(ts_result(frequencies=TS))
    assert ("The intrinsic reaction coordinate was not followed, so the connection to a "
            "reactant and product was not checked.") in text


def test_a_ts_paragraph_cites_geometric_bofill_and_the_irc_method():
    keys = [c.key for c in citations_for(ts_result(frequencies=TS, irc=True))]
    assert {"geometric", "bofill", "gonzalez-schlegel"} <= set(keys)


def test_a_scan_paragraph_names_the_coordinate_range_and_points():
    text = methods_paragraph(scan_result(values=(0.9, 1.0, 1.1),
                                         energies=(-76.0, -76.02, -76.01)))
    assert ("A relaxed scan of the distance between atoms 1 and 2 from 0.9 to 1.1 Å in 3 points "
            "was computed with geomeTRIC") in text


def test_a_guess_without_an_imaginary_frequency_gets_a_warning():
    warnings = result_summary(ts_result(frequencies=TS, guess_imaginary=0))["warnings"]
    assert any("not near a saddle point" in w for w in warnings)


def test_a_higher_order_saddle_gets_the_message_and_the_skipped_irc_warning():
    warnings = result_summary(ts_result(frequencies=(-1199.7, -30.0, 2902.4)))["warnings"]
    assert any("higher-order saddle point" in w and "finer grid" in w for w in warnings)
    assert ("The IRC was not run, because this structure is not a first-order saddle point."
            in warnings)


def test_a_scan_maximum_at_the_end_of_the_range_is_a_warning():
    result = scan_result(values=(0.9, 1.0, 1.1), energies=(-76.2, -76.1, -76.0), guess_point=2)
    block = result.scan.model_copy(update={"guess_warning": "The highest point is at the end."})
    warnings = result_summary(result.model_copy(update={"scan": block}))["warnings"]
    assert "The highest point is at the end." in warnings
