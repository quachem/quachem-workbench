import pytest

from qchem_workbench.core.result import ExcitedState, OrbitalPair
from qchem_workbench.validation.quest import QuestState, match_quest
from qchem_workbench.validation.symmetry_labels import normalise_label, relabel


def cs(index, label, energy, spin="singlet"):
    """A computed state with a literal label and energy (eV)."""
    return ExcitedState(index=index, spin=spin, energy_ev=energy, energy_hartree=energy / 27.2114,
                        wavelength_nm=1239.84 / energy, oscillator_strength=0.0,
                        transition_dipole_au=(0.0, 0.0, 0.0),
                        pairs=(OrbitalPair(occupied=7, virtual=8, label="HOMO → LUMO",
                                           weight=0.9),),
                        converged=True, symmetry=label)


def qs(label, tbe, spin=1):
    """A QUESTDB state with a literal label (PySCF spelling) and estimate (eV)."""
    return QuestState(molecule="test", label=f"^{spin}{label}", spin=spin, nature="V",
                      type="npi", flags=frozenset(), tbe_ev=tbe, safe=True, t1_percent=90.0)


def test_quest_labels_normalise_to_pyscf_spelling():
    assert [normalise_label(s) for s in ("^1B_{1u}", "^1A''", "^3A_2", "^1A'")] == [
        "B1u", 'A"', "A2", "A'"]


def test_a_fluorescence_marker_and_spaces_are_dropped_from_a_label():
    assert [normalise_label(s) for s in ("^1A'' [F]", "^1A^'' [F] ", "^1A_2[F]   ")] == [
        'A"', 'A"', "A2"]


def test_a_c2v_label_swaps_b1_and_b2_when_pyscfs_x_axis_is_the_input_y_axis():
    assert relabel("B1", "C2v", (1, 0, 2)) == "B2" and relabel("A2", "C2v", (1, 0, 2)) == "A2"


def test_a_c2v_label_keeps_its_name_when_the_frames_agree():
    assert [relabel(x, "C2v", (0, 1, 2)) for x in ("A1", "A2", "B1", "B2")] == [
        "A1", "A2", "B1", "B2"]


def test_a_c2v_label_is_refused_when_the_c2_axis_is_not_the_input_z_axis():
    with pytest.raises(ValueError, match="C2 axis"):
        relabel("B1", "C2v", (2, 1, 0))


def test_a_d2h_label_follows_its_axis_through_the_permutation():
    # PySCF's z axis along the input x axis: B1u (z-like) becomes B3u (x-like).
    assert relabel("B1u", "D2h", (2, 1, 0)) == "B3u"


def test_a_d2h_label_keeps_its_parity_and_ag_is_unchanged():
    assert [relabel(x, "D2h", (0, 2, 1)) for x in ("B1g", "B2u", "B3g", "Ag", "Au")] == [
        "B2g", "B1u", "B3g", "Ag", "Au"]


def test_labels_of_groups_whose_names_do_not_depend_on_the_axes_are_unchanged():
    assert [relabel(x, g, (2, 0, 1)) for x, g in (('A"', "Cs"), ("Bu", "C2h"), ("B", "C2"))] == [
        'A"', "Bu", "B"]


def test_an_axes_tuple_that_is_not_a_permutation_is_refused():
    with pytest.raises(ValueError, match="permutation"):
        relabel("B1u", "D2h", (0, 0, 2))


def test_states_pair_in_energy_order_within_each_spin_and_irrep():
    computed = [cs(1, "A2", 3.9), cs(2, "B2", 7.0), cs(3, "A2", 9.5)]
    reference = [qs("A2", 3.98), qs("A2", 9.2)]
    assert [(m.reference.tbe_ev, m.computed.index) for m in match_quest(computed, reference)] == [
        (3.98, 1), (9.2, 3)]


def test_singlets_and_triplets_of_the_same_irrep_pair_separately():
    computed = [cs(1, "A2", 3.9), cs(1, "A2", 3.5, spin="triplet")]
    reference = [qs("A2", 3.57, spin=3), qs("A2", 3.97)]
    assert [(m.reference.spin, m.computed.spin, m.computed.energy_ev)
            for m in match_quest(computed, reference)] == [(3, "triplet", 3.5), (1, "singlet", 3.9)]


def test_a_reference_state_beyond_the_computed_states_of_its_irrep_is_unmatched():
    computed = [cs(1, "A2", 3.9), cs(2, "B1", 9.0)]
    [first, second] = match_quest(computed, [qs("A2", 3.98), qs("A2", 8.6)])
    assert first.computed.index == 1
    assert (second.computed, second.reason) == (
        None, "no computed singlet A2 state number 2: 1 were computed")


def test_a_state_is_not_paired_above_an_unlabelled_computed_state_of_its_spin():
    computed = [cs(1, "A2", 3.9), cs(2, None, 7.0), cs(3, "A2", 9.5)]
    [first, second] = match_quest(computed, [qs("A2", 3.98), qs("A2", 9.2)])
    assert first.computed.index == 1
    assert (second.computed, second.reason) == (
        None, "a computed singlet state without a label lies at or below 9.500 eV")
