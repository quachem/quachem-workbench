import json
from pathlib import Path

import pytest
from helpers import hcn_set, minimum_result, ts_result

from qchem_workbench.core.kinetics import eyring_rate_per_s
from qchem_workbench.core.reaction_sets import Choices, ReactionMember, barrier_table

F = json.loads((Path(__file__).parents[1] / "fixtures" / "barrier-arithmetic.json")
               .read_text("utf-8"))
B = F["barrier_hcn_hnc"]


def _row(table, quantity):
    return next(r for r in table.rows if r.quantity == quantity)


def test_the_hcn_to_hnc_barriers_are_210_009_forward_and_169_126_reverse_kj_mol():
    e = _row(barrier_table("s", hcn_set(), Choices()), "E")
    assert (e.forward_kj, e.reverse_kj, e.reaction_kj) == pytest.approx(
        (B["forward_kj_mol"], B["reverse_kj_mol"], B["reaction_kj_mol"]), rel=1e-10)


def test_an_irc_whose_ends_are_hcn_and_hnc_connects_the_reactant_and_the_product():
    assert barrier_table("s", hcn_set(), Choices()).connection.verdict == "connects"


def test_an_irc_ending_at_a_product_other_than_the_one_given_differs_and_says_where():
    members = hcn_set()
    members[2] = (members[2][0], minimum_result("H2", -1.1), "H2", "completed")
    c = barrier_table("s", members, Choices()).connection
    assert c.verdict == "differs"
    assert c.text == ("The ends of the IRC do not match the products: the end has CHN where the "
                      "products have H2.")


def test_an_irc_end_that_is_an_isomer_of_the_product_says_that_the_bonds_differ():
    members = hcn_set()
    members[2] = (members[2][0], members[0][1], "HCN", "completed")  # HCN given as the product
    c = barrier_table("s", members, Choices()).connection
    assert c.verdict == "differs"
    assert c.text == ("The ends of the IRC do not match the products: the end has the same atoms "
                      "as the products, but its bonds differ.")


def test_a_set_without_a_product_is_only_partly_checked():
    c = barrier_table("s", hcn_set(product=False), Choices()).connection
    assert c.verdict == "partly checked"


def test_a_ts_without_an_irc_is_not_checked():
    t = barrier_table("s", hcn_set(irc=False), Choices())
    assert t.connection.verdict == "not checked"
    assert "correspond to the reactant and product" not in t.methods_sentences


def test_a_reactant_in_another_basis_set_is_refused_naming_the_job_and_the_setting():
    members = hcn_set()
    members[0] = (members[0][0], minimum_result("HCN", B["hcn_hartree"], basis="def2-tzvp"),
                  "HCN", "completed")
    t = barrier_table("s", members, Choices())
    assert t.rows == ()
    assert t.refusal.startswith("HCN ran with basis def2-tzvp and the transition state with "
                                "def2-svp")


def test_a_higher_order_saddle_is_refused_as_a_transition_state():
    t = barrier_table("s", hcn_set(frequencies=(-1199.7, -320.0, 2902.4), irc=False), Choices())
    assert "not a first-order saddle point" in t.refusal


def test_a_member_that_has_not_finished_gives_a_warning_and_no_rows():
    members = hcn_set()
    members[2] = (members[2][0], None, "HNC", "running")
    t = barrier_table("s", members, Choices())
    assert t.rows == () and t.warnings == (
        "HNC has not finished; the barrier will appear when it has.",)


def test_without_frequencies_on_every_member_only_the_electronic_barrier_is_shown():
    t = barrier_table("s", hcn_set(), Choices())
    assert [r.quantity for r in t.rows] == ["E"]
    assert "only the electronic barrier is shown" in t.warnings[0]


def _bimolecular():
    bi = F["bimolecular"]
    return [(ReactionMember(job_id="a", role="reactant"),
             minimum_result("A", -100.0, gibbs=bi["g_a_hartree"]), "A", "completed"),
            (ReactionMember(job_id="b", role="reactant"),
             minimum_result("B", -50.0, gibbs=bi["g_b_hartree"]), "B", "completed"),
            (ReactionMember(job_id="t", role="ts"),
             ts_result(energy=-150.0, gibbs=bi["g_ts_hartree"]), "TS", "completed")]


def test_a_bimolecular_barrier_falls_by_7_926_kj_mol_in_the_1_mol_per_litre_standard_state():
    bi = F["bimolecular"]
    g_atm = _row(barrier_table("s", _bimolecular(), Choices()), "G (RRHO)")
    g_1m = _row(barrier_table("s", _bimolecular(), Choices(standard_state="1M")), "G (RRHO)")
    assert g_atm.forward_kj == pytest.approx(bi["delta_g_1atm_kj_mol"], rel=1e-10)
    assert g_1m.forward_kj == pytest.approx(bi["delta_g_1molar_kj_mol"], rel=1e-10)


def test_a_bimolecular_rate_needs_the_1_mol_per_litre_standard_state():
    atm = barrier_table("s", _bimolecular(), Choices())
    molar = barrier_table("s", _bimolecular(), Choices(standard_state="1M"))
    assert atm.rates == () and any("Choose the 1 mol/L standard state" in n for n in atm.notes)
    [rate] = molar.rates
    assert (rate.unit, rate.half_life_s) == ("L mol^-1 s^-1", None)
    assert rate.k == pytest.approx(eyring_rate_per_s(F["bimolecular"]["delta_g_1molar_kj_mol"],
                                                     298.15), rel=1e-9)


def test_the_wigner_correction_multiplies_the_rate_by_kappa():
    plain = barrier_table("s", hcn_set(thermo=True), Choices()).rates[0]
    tunnel = barrier_table("s", hcn_set(thermo=True), Choices(wigner=True)).rates[0]
    assert tunnel.k / plain.k == pytest.approx(F["wigner"][0]["kappa"], rel=1e-9)


def test_the_forward_rate_at_a_210_kj_mol_barrier_is_the_eyring_value():
    rate = barrier_table("s", hcn_set(thermo=True), Choices()).rates[0]
    assert rate.unit == "s^-1"
    assert rate.k == pytest.approx(eyring_rate_per_s(B["forward_kj_mol"], 298.15), rel=1e-9)


def test_the_diagram_puts_the_reactants_at_0_and_the_ts_and_products_at_their_g_levels():
    t = barrier_table("s", hcn_set(thermo=True), Choices())
    assert t.diagram_quantity == "G (RRHO)"
    assert [(d.label, round(d.relative_kj, 3)) for d in t.diagram] == [
        ("Reactants", 0.0), ("Transition state", 210.009), ("Products", 40.884)]


def test_a_reaction_set_record_needs_a_role_for_every_job():
    from datetime import UTC, datetime

    from pydantic import ValidationError

    from qchem_workbench.storage.records import JobSetRecord, ReactionSetInfo

    info = ReactionSetInfo(members=(ReactionMember(job_id="a", role="reactant"),
                                    ReactionMember(job_id="b", role="ts")))
    fields = dict(set_id="s", project_id="p", name="r", created_at=datetime(2026, 12, 23,
                                                                             tzinfo=UTC),
                  route="cli", kind="reaction", reaction=info)
    assert JobSetRecord(job_ids=("a", "b"), **fields).reaction.members[1].role == "ts"
    with pytest.raises(ValidationError, match="every job of a reaction set has a role"):
        JobSetRecord(job_ids=("a", "b", "c"), **fields)
