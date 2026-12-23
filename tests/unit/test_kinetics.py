# tests/unit/test_kinetics.py
import json
from pathlib import Path

import pytest

from qchem_workbench.core.kinetics import (
    eyring_rate_per_s,
    free_rotor_entropy_j_mol_k,
    half_life_s,
    harmonic_entropy_j_mol_k,
    qrrho_entropy_correction_j_mol_k,
    qrrho_weight,
    standard_state_shift_kj_mol,
    wigner_kappa,
)
from qchem_workbench.core.units import HARTREE_TO_KJ_PER_MOL

F = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "barrier-arithmetic.json").read_text("utf-8")
)


def test_one_species_gains_7_926_kj_mol_from_1_atm_to_1_mol_per_litre_at_298_15_k():
    case = F["standard_state"][0]
    assert standard_state_shift_kj_mol(case["temperature_k"], case["pressure_pa"]) == pytest.approx(
        case["shift_kj_mol"], rel=1e-12
    )


@pytest.mark.parametrize("case", F["eyring"], ids=lambda c: f"{c['delta_g_kj_mol']} kJ/mol")
def test_the_eyring_rate_and_half_life_match_the_literal_values(case):
    k = eyring_rate_per_s(case["delta_g_kj_mol"], case["temperature_k"])
    assert k == pytest.approx(case["rate_per_s"], rel=1e-12)
    assert half_life_s(k) == pytest.approx(case["half_life_s"], rel=1e-12)


def test_a_transmission_coefficient_multiplies_the_rate():
    assert eyring_rate_per_s(80.0, 298.15, kappa=2.0) == pytest.approx(
        2 * 0.05996094108818976, rel=1e-12
    )


@pytest.mark.parametrize("case", F["wigner"], ids=lambda c: str(c["imaginary_cm1"]))
def test_the_wigner_factor_depends_on_the_size_of_the_imaginary_frequency_only(case):
    assert wigner_kappa(case["imaginary_cm1"], case["temperature_k"]) == pytest.approx(
        case["kappa"], rel=1e-12
    )
    assert wigner_kappa(-case["imaginary_cm1"], case["temperature_k"]) == pytest.approx(
        case["kappa"], rel=1e-12
    )


@pytest.mark.parametrize("mode", F["qrrho"]["modes"], ids=lambda m: str(m["frequency_cm1"]))
def test_each_mode_has_the_literal_weight_and_entropies(mode):
    t = F["qrrho"]["temperature_k"]
    assert qrrho_weight(mode["frequency_cm1"]) == pytest.approx(mode["weight"], rel=1e-12)
    assert harmonic_entropy_j_mol_k(mode["frequency_cm1"], t) == pytest.approx(
        mode["harmonic"], rel=1e-10
    )
    assert free_rotor_entropy_j_mol_k(mode["frequency_cm1"], t) == pytest.approx(
        mode["rotor"], rel=1e-10
    )


def test_the_quasi_rrho_correction_skips_the_imaginary_mode():
    q = F["qrrho"]
    freqs = [-1199.7] + [m["frequency_cm1"] for m in q["modes"]]
    assert qrrho_entropy_correction_j_mol_k(freqs, q["temperature_k"]) == pytest.approx(
        q["correction_j_mol_k"], rel=1e-10
    )


def test_the_hcn_to_hnc_barrier_from_the_probe_is_210_009_kj_mol():
    b = F["barrier_hcn_hnc"]
    assert (b["ts_hartree"] - b["hcn_hartree"]) * HARTREE_TO_KJ_PER_MOL == pytest.approx(
        b["forward_kj_mol"], rel=1e-12
    )
