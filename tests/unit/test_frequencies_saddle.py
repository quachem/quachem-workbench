import pytest

np = pytest.importorskip("numpy")


def test_the_imaginary_mode_is_left_out_of_the_frequencies_thermochemistry_uses():
    from qchem_workbench.runner.frequencies import real_mode_frequencies_au

    # PySCF returns an imaginary mode as a negative real number when imaginary_freq=False.
    frequencies = np.array([-0.005466, 0.010330, 0.013224])
    assert real_mode_frequencies_au(frequencies).tolist() == [0.010330, 0.013224]
