from helpers import scan_result, ts_result

from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.ts_exports import irc_csv, mode_frames, scan_csv

H2 = Molecule(elements=("H", "H"), coordinates_angstrom=((0.0, 0.0, 0.0), (0.74, 0.0, 0.0)))


def test_a_four_frame_mode_animation_moves_the_largest_atom_by_0_3_angstrom_at_its_peak():
    text = mode_frames(H2, [[0.5, 0, 0], [-0.5, 0, 0]], frames=4)
    assert len(text.strip().splitlines()) == 16
    assert "mode 0, frame 2 of 4" in text
    # frame 2: sin(pi/2) = 1, so atom 1 moves +0.3 and atom 2 moves -0.3
    assert "H 0.300000 0.000000 0.000000\nH 0.440000 0.000000 0.000000" in text
    # frame 4: sin(3 pi/2) = -1
    assert "H -0.300000 0.000000 0.000000\nH 1.040000 0.000000 0.000000" in text


def test_the_irc_csv_runs_from_the_backward_end_through_the_saddle_to_the_forward_end():
    # ts_result's IRC: the saddle at -92.72140066 hartree, HNC forward at -92.7858171779 and
    # HCN backward at -92.8013889099, each 0.5 bohr amu^1/2 away.
    assert irc_csv(ts_result(irc=True)) == (
        "direction,path_bohr_amu,energy_hartree,relative_kj_mol\n"
        "backward,-0.500000,-92.8013889099,-210.0091\n"
        "backward,0.000000,-92.7214006600,0.0000\n"
        "forward,0.500000,-92.7858171779,-169.1255\n")


def test_the_scan_csv_lists_each_point_relative_to_the_lowest_converged_point():
    text = scan_csv(scan_result(values=(0.9, 1.0, 1.1), energies=(-76.0, None, -76.01)))
    assert text == ("distance_1_2_angstrom,energy_hartree,relative_kj_mol,converged\n"
                    "0.9000,-76.0000000000,26.2550,true\n"
                    "1.0000,,,false\n"
                    "1.1000,-76.0100000000,0.0000,true\n")
