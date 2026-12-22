from qchem_workbench.runner.irc import parse_path_text, saddle_index_of, split_directions

# Energies of the HF/def2-SVP HCN <-> HNC IRC (docs/evidence/2026-11-27-spectroscopy-ts-probe,
# probe-ts-cpu.txt): the saddle point, then the first two points of each direction, with
# illustrative coordinates for the points beside the saddle point. geomeTRIC
# 1.1.1 returns the path from the forward end through the saddle point to the backward end.
SADDLE = [[-0.0198, 0.1311, 0.0], [1.1066, -0.1692, 0.0], [0.4931, 1.1684, 0.0]]
F1 = [[-0.03, 0.13, 0.0], [1.11, -0.17, 0.0], [0.55, 1.15, 0.0]]
F2 = [[-0.04, 0.13, 0.0], [1.12, -0.17, 0.0], [0.62, 1.12, 0.0]]
B1 = [[-0.01, 0.13, 0.0], [1.10, -0.17, 0.0], [0.44, 1.18, 0.0]]
B2 = [[0.00, 0.13, 0.0], [1.09, -0.17, 0.0], [0.38, 1.19, 0.0]]
PATH = [(-92.7253926987, F2), (-92.7224038302, F1), (-92.7214006591, SADDLE),
        (-92.7219013923, B1), (-92.7240857679, B2)]


def test_the_two_directions_are_split_at_the_saddle_point_each_in_order_from_it():
    index = saddle_index_of(PATH, SADDLE)
    forward, backward = split_directions(PATH, index)
    assert index == 2
    assert [e for e, _ in forward] == [-92.7214006591, -92.7224038302, -92.7253926987]
    assert [e for e, _ in backward] == [-92.7214006591, -92.7219013923, -92.7240857679]


def test_the_path_file_frames_are_read_with_their_energies():
    text = ("3\nIteration 0 Energy -92.72140066\nC -0.0198 0.1311 0.0\nN 1.1066 -0.1692 0.0\n"
            "H 0.4931 1.1684 0.0\n3\nIteration 1 Energy -92.72190139\nC -0.01 0.13 0.0\n"
            "N 1.10 -0.17 0.0\nH 0.44 1.18 0.0\n")
    frames = parse_path_text(text)
    assert [e for e, _ in frames] == [-92.72140066, -92.72190139]
    assert frames[1][1][2] == [0.44, 1.18, 0.0]
