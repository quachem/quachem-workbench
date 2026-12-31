"""The guarantees of periodic results (periodic DFT design, section 12), named in plain
English."""

import pytest
from periodic_cases import BN_LAYER, SILICON, periodic_result

from qchem_workbench.core.periodic_exports import bands_csv, dos_csv
from qchem_workbench.core.periodic_labels import labels
from qchem_workbench.core.periodic_methods import periodic_methods_paragraph
from qchem_workbench.core.periodic_sets import compare_periodic
from qchem_workbench.core.periodic_summary import periodic_summary_lines

FULL = {"task": "relax-cell", "bands": True, "band_gap": {}}


def test_every_periodic_result_records_its_pseudopotential_k_mesh_plane_wave_mesh_and_fitting():
    p = periodic_result().provenance
    assert (p.pseudopotential, p.kmesh, p.pw_mesh, p.density_fitting) == (
        "gth-pbe", (7, 7, 7), (27, 27, 27), "FFTDF")


@pytest.mark.parametrize("result", [periodic_result(request=FULL), periodic_result(BN_LAYER)],
                         ids=["solid", "slab"])
def test_a_periodic_result_is_never_labelled_as_a_gas_phase_value(result):
    texts = [*labels(result), *periodic_summary_lines(result), dos_csv("x", result),
             periodic_methods_paragraph(result)]
    if result.bands is not None:
        texts.append(bands_csv("x", result))
    assert labels(result)[0] in ("Periodic solid", "Periodic slab")
    assert not any("gas" in text.lower() for text in texts)


def test_a_smeared_result_always_says_that_metals_are_unvalidated():
    result = periodic_result(request={"smearing": True})
    note = "Metals are unvalidated. Please check your work."
    assert note in labels(result) and note in periodic_summary_lines(result)
    assert note in dos_csv("x", result)


@pytest.mark.parametrize("other", [{"method": "pbe"}, {"basis": "gth-szv-molopt-sr"},
                                   {"kpoint_density": 30}, {"pw_cutoff_hartree": 80}])
def test_a_periodic_set_never_compares_different_methods_basis_sets_or_k_point_densities(other):
    found = compare_periodic([("a", None, periodic_result(SILICON)),
                              ("b", None, periodic_result(SILICON, other))])
    assert found.polymorphs is None and found.adsorption is None
    assert "are not compared" in found.reason


def test_a_periodic_set_never_compares_different_pseudopotentials():
    a, b = periodic_result(), periodic_result()
    settings = dict(b.provenance.settings)
    settings["pseudopotential"] = settings["pseudopotential"].model_copy(
        update={"value": "gth-pbesol"})
    b = b.model_copy(update={"provenance": b.provenance.model_copy(
        update={"settings": settings})})
    found = compare_periodic([("a", None, a), ("b", None, b)])
    assert found.polymorphs is None and "pseudopotential" in found.reason
