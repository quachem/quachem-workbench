import pytest

from qchem_workbench.core.result import ExcitedState, OrbitalPair
from qchem_workbench.validation.quest import QuestState, match_quest
from qchem_workbench.validation.symmetry_labels import mulliken_frame, normalise_label, relabel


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


def test_a_c2v_label_is_refused_when_the_c2_axis_is_not_the_z_axis():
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


# Literal structures in PySCF's standard frame (bohr), with covalent radii (bohr) of C 1.38,
# N 1.34, O 1.25, F 1.08, B 1.59 and H 0.59 (pyscf.data.radii.COVALENT). For C2v, PySCF's z axis
# is the C2 axis.
R = {"C": 1.38, "N": 1.34, "O": 1.25, "F": 1.08, "B": 1.59, "H": 0.59}
Z = {"C": 6, "N": 7, "O": 8, "F": 9, "B": 5, "H": 1}


def frame(group, atoms):
    return mulliken_frame(group, [Z[a] for a, _ in atoms], [xyz for _, xyz in atoms],
                          [R[a] for a, _ in atoms])


FORMALDEHYDE_XZ = [("C", (0, 0, -1.1)), ("O", (0, 0, 1.2)), ("H", (1.77, 0, -2.2)),
                   ("H", (-1.77, 0, -2.2))]


def test_a_planar_c2v_molecule_gets_its_x_axis_perpendicular_to_the_plane():
    # Plane xz in PySCF's frame, so PySCF's y axis is Mulliken's x axis.
    assert frame("C2v", FORMALDEHYDE_XZ) == (1, 0, 2)
    yz = [(a, (y, x, z)) for a, (x, y, z) in FORMALDEHYDE_XZ]
    assert frame("C2v", yz) == (0, 1, 2)


def test_a_nonplanar_c2v_molecule_takes_the_plane_with_more_non_hydrogen_atoms():
    # Diazirine: the CN2 ring in the xz plane, the hydrogens in the yz plane.
    diazirine = [("C", (0, 0, -1.0)), ("N", (1.17, 0, 1.0)), ("N", (-1.17, 0, 1.0)),
                 ("H", (0, 1.7, -1.9)), ("H", (0, -1.7, -1.9))]
    assert frame("C2v", diazirine) == (1, 0, 2)


def test_a_nonplanar_c2v_molecule_with_tied_heavy_atom_counts_takes_the_plane_with_more_bonds():
    # Difluorodiazirine: C, N, N in the xz plane with three ring bonds; C, F, F in the yz plane
    # with two C-F bonds.
    difluoro = [("C", (0, 0, -1.0)), ("N", (1.17, 0, 1.0)), ("N", (-1.17, 0, 1.0)),
                ("F", (0, 2.0, -2.3)), ("F", (0, -2.0, -2.3))]
    assert frame("C2v", difluoro) == (1, 0, 2)


def test_a_planar_d2h_molecule_gets_its_z_axis_through_the_most_atoms():
    # Ethylene in PySCF's xy plane with C=C along PySCF's x axis: Mulliken's x is PySCF's z and
    # Mulliken's z is PySCF's x.
    ethylene = [("C", (1.26, 0, 0)), ("C", (-1.26, 0, 0)), ("H", (2.33, 1.74, 0)),
                ("H", (2.33, -1.74, 0)), ("H", (-2.33, 1.74, 0)), ("H", (-2.33, -1.74, 0))]
    assert frame("D2h", ethylene) == (2, 1, 0)
    assert relabel("B3u", "D2h", frame("D2h", ethylene)) == "B1u"


def test_a_d2h_molecule_whose_in_plane_axes_tie_on_atoms_and_bonds_is_refused():
    # Rectangular cyclobutadiene: no atom on either in-plane axis, and each axis cuts two C-C
    # bonds.
    cyclobutadiene = [("C", (sx * 1.49, sy * 1.265, 0)) for sx in (1, -1) for sy in (1, -1)] + [
        ("H", (sx * 2.93, sy * 2.71, 0)) for sx in (1, -1) for sy in (1, -1)]
    with pytest.raises(ValueError, match="each passes through 0 atoms and cuts 2 bonds"):
        frame("D2h", cyclobutadiene)


def test_a_planar_d2h_molecule_with_no_atoms_on_its_axes_gets_z_along_the_axis_cutting_more_bonds():
    # Biphenylene in PySCF's xy plane, long axis along PySCF's x: neither in-plane axis passes
    # through an atom; the long axis cuts four C-C bonds (two in each benzene ring) and the short
    # axis two (the bonds joining the rings). Mulliken's x is PySCF's z, his z PySCF's x.
    biphenylene = []
    for s in (1, -1):
        biphenylene += [("C", (s * 1.425, 1.325, 0)), ("C", (s * 1.425, -1.325, 0)),
                        ("C", (s * 3.72, 2.65, 0)), ("C", (s * 3.72, -2.65, 0)),
                        ("C", (s * 6.015, 1.325, 0)), ("C", (s * 6.015, -1.325, 0)),
                        ("H", (s * 3.72, 4.70, 0)), ("H", (s * 3.72, -4.70, 0)),
                        ("H", (s * 7.79, 2.35, 0)), ("H", (s * 7.79, -2.35, 0))]
    assert frame("D2h", biphenylene) == (2, 1, 0)
    turned = [(a, (y, x, z)) for a, (x, y, z) in biphenylene]
    assert frame("D2h", turned) == (1, 2, 0)


def test_a_nonplanar_d2h_molecule_takes_the_plane_of_its_non_hydrogen_atoms():
    # 1,4-Cyclohexadiene with its C6 ring in PySCF's xy plane and the CH2 hydrogens above and
    # below it: the xy plane holds six carbons, the xz plane two. Then z goes along PySCF's x
    # axis, which passes through the two CH2 carbons.
    diene = [("C", (2.8, 0, 0)), ("C", (-2.8, 0, 0)), ("C", (1.27, 2.4, 0)),
             ("C", (-1.27, 2.4, 0)), ("C", (1.27, -2.4, 0)), ("C", (-1.27, -2.4, 0)),
             ("H", (3.9, 0, 1.7)), ("H", (3.9, 0, -1.7)), ("H", (-3.9, 0, 1.7)),
             ("H", (-3.9, 0, -1.7)), ("H", (2.3, 4.2, 0)), ("H", (-2.3, 4.2, 0)),
             ("H", (2.3, -4.2, 0)), ("H", (-2.3, -4.2, 0))]
    assert frame("D2h", diene) == (2, 1, 0)


def test_a_nonplanar_d2h_molecule_whose_planes_tie_on_atoms_and_bonds_is_refused():
    # Diborane: both borons lie on the B-B axis, so the plane of the terminal hydrogens and the
    # plane of the bridging hydrogens each hold two borons and five bonds (B-B and four B-H).
    diborane = [("B", (1.67, 0, 0)), ("B", (-1.67, 0, 0)), ("H", (2.75, 1.95, 0)),
                ("H", (2.75, -1.95, 0)), ("H", (-2.75, 1.95, 0)), ("H", (-2.75, -1.95, 0)),
                ("H", (0, 0, 1.86)), ("H", (0, 0, -1.86))]
    with pytest.raises(ValueError, match="no symmetry plane holds more"):
        frame("D2h", diborane)


def test_a_d2_molecule_is_refused_because_the_convention_does_not_fix_its_axes():
    with pytest.raises(ValueError, match="D2 molecule"):
        frame("D2", FORMALDEHYDE_XZ)


def test_groups_whose_names_do_not_depend_on_the_axes_keep_pyscfs_frame():
    assert [frame(g, FORMALDEHYDE_XZ) for g in ("Cs", "C2h", "C1")] == [(0, 1, 2)] * 3
