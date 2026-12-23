import pytest

np = pytest.importorskip("numpy")


def test_the_hessian_file_is_the_3n_by_3n_cartesian_matrix_in_atom_major_order(tmp_path):
    from qchem_workbench.runner.hessian_file import write_hessian

    h = np.zeros((2, 2, 3, 3))
    h[0, 1, 2, 0] = 7.0  # atom 0 z, atom 1 x
    write_hessian(tmp_path / "h.txt", h)
    flat = np.loadtxt(tmp_path / "h.txt")
    assert flat.shape == (6, 6) and flat[2, 3] == 7.0 and np.count_nonzero(flat) == 1
