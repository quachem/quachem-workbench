"""The [periodic] table and its resolved settings (core/periodic.py)."""

import json
from pathlib import Path

import pytest
from periodic_cases import SILICON, cubic, slab
from pydantic import ValidationError

from qchem_workbench.core.defaults import PERIODIC_DEFAULTS
from qchem_workbench.core.elastic_sets import ELASTIC_DEFAULTS
from qchem_workbench.core.eos_sets import EOS_DEFAULTS
from qchem_workbench.core.errors import InputError
from qchem_workbench.core.gth import BASIS_DISPLAY
from qchem_workbench.core.periodic import PERIODIC_METHODS, PeriodicRequest, resolve_periodic


def resolved(structure=SILICON, **request):
    return resolve_periodic(PeriodicRequest(**request), structure)


def test_the_default_method_is_pbe_d3bj_and_provisional_with_its_source():
    s = resolved().settings["method"]
    assert (s.value, s.origin, s.provisional) == ("pbe-d3bj", "default", True)
    assert "Phys. Rev. Lett. 1996, 77, 3865" in s.source


def test_silicon_resolves_the_k_mesh_7_7_7_from_the_default_density():
    r = resolved()
    assert r.value("kmesh") == [7, 7, 7] and r.kmesh_capped is False
    assert r.value("kpoint_density_angstrom") == 25.0


def test_pbesol_uses_the_pbe_pseudopotentials_and_says_why():
    s = resolved(method="pbesol").settings["pseudopotential"]
    assert s.value == "gth-pbe"
    assert "GTH-PBEsol pseudopotential for boron only" in s.source


def test_hse06_is_refused_for_a_relaxation_and_offered_for_the_band_gap_step():
    with pytest.raises(ValidationError, match="HSE06 is offered for the band-gap step only"):
        PeriodicRequest(task="relax-cell", method="hse06")
    step = resolved(band_gap={}).band_gap
    assert step["method"].value == "hse06"
    assert step["kmesh"].value == [4, 4, 4]


def test_kmesh_and_kpoint_density_together_are_refused():
    with pytest.raises(ValidationError, match="and not both"):
        PeriodicRequest(kmesh=(3, 3, 3), kpoint_density=20)


def test_a_given_mesh_is_never_capped():
    r = resolved(kmesh=(16, 16, 16))
    assert r.value("kmesh") == [16, 16, 16] and r.kmesh_capped is False


def test_smearing_on_resolves_fermi_dirac_at_0_01_hartree():
    r = resolved(smearing=True)
    assert r.value("smearing") == "fermi-dirac"
    assert r.value("smearing_width_ev") == pytest.approx(0.01 * 27.211386, abs=1e-6)
    assert resolved().value("smearing") is None


def test_keep_symmetry_defaults_true_for_relax_cell_and_false_for_relax_atoms():
    assert resolved(task="relax-cell").value("keep_symmetry") is True
    assert resolved(task="relax-atoms").value("keep_symmetry") is False


def test_a_basis_set_that_misses_an_element_is_refused_by_name():
    magnesium_oxide = cubic(4.21, [("Mg", (0, 0, 0)), ("O", (0.5, 0.5, 0.5))])
    with pytest.raises(InputError, match="TZV2P-MOLOPT-GTH does not cover Mg"):
        resolved(magnesium_oxide, basis="gth-tzv2p-molopt")


def test_a_slab_is_refused_for_relax_cell_and_for_k_points_along_its_vacuum():
    with pytest.raises(InputError, match="choose relax-atoms for a slab"):
        resolved(slab(), task="relax-cell")
    with pytest.raises(InputError, match="third entry of kmesh must be 1"):
        resolved(slab(), kmesh=(3, 3, 2))


def test_fixed_atoms_are_refused_for_relax_cell_and_with_kept_symmetry():
    fixed = SILICON.model_copy(update={"fixed_atoms": (0,)})
    with pytest.raises(InputError, match="it takes no fixed atoms"):
        resolved(fixed, task="relax-cell")
    with pytest.raises(InputError, match="cannot be combined with fixed atoms"):
        resolved(fixed, task="relax-atoms", keep_symmetry=True)


def test_every_periodic_default_records_a_source():
    r = resolved(task="relax-cell", smearing=True, bands=True, band_gap={})
    every = {**r.settings, **{f"gap.{k}": v for k, v in r.band_gap.items()}}
    assert [k for k, s in every.items() if len(s.source) < 10] == []


def test_the_forms_methods_basis_sets_and_defaults_are_the_services():
    options = json.loads((Path(__file__).parents[2] / "web" / "app" / "src" / "submit"
                          / "periodicOptions.json").read_text(encoding="utf-8"))
    assert options["methods"] == [{"name": m.name, "display": m.display, "hybrid": m.hybrid}
                                  for m in PERIODIC_METHODS.values()]
    assert options["basisSets"] == [{"name": n, "display": d} for n, d in BASIS_DISPLAY.items()]
    assert options["defaults"] == {
        "method": PERIODIC_DEFAULTS["method"].value, "basis": PERIODIC_DEFAULTS["basis"].value,
        "kpointDensity": PERIODIC_DEFAULTS["kpoint_density_angstrom"].value,
        "bandGapDensity": PERIODIC_DEFAULTS["band_gap_kpoint_density_angstrom"].value,
        "eosPoints": EOS_DEFAULTS["points"].value,
        "eosRangePercent": EOS_DEFAULTS["range_percent"].value,
        "elasticMaxStrainPercent": ELASTIC_DEFAULTS["max_strain_percent"].value}
