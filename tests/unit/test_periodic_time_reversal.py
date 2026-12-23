import numpy as np
import pytest

from qchem_workbench.runner.periodic.time_reversal import half_mesh


def mesh(*n):
    return np.array([np.array(i) / n for i in np.ndindex(*n)])


def test_a_7_by_7_by_7_mesh_keeps_172_points_whose_weights_count_all_343():
    half = half_mesh(mesh(7, 7, 7))
    assert len(half.kept) == 172
    assert half.weights.sum() == pytest.approx(172)
    assert half.weights * 343 / 172 == pytest.approx([1] + [2] * 171)


def test_an_even_mesh_keeps_its_eight_self_conjugate_points_at_half_the_weight():
    half = half_mesh(mesh(4, 4, 4))
    assert len(half.kept) == 36
    assert (half.weights * 64 / 36 == 1).sum() == 8


def test_every_point_is_a_kept_one_or_the_negative_of_it():
    points = mesh(3, 4, 1)
    half = half_mesh(points)
    for k, (s, conjugate) in zip(points, half.source, strict=True):
        found = points[half.kept[s]] * (-1 if conjugate else 1)
        assert np.allclose((k - found) - np.rint(k - found), 0)


def test_a_mesh_without_the_partner_of_a_point_is_refused():
    with pytest.raises(ValueError, match="no partner"):
        half_mesh([(0, 0, 0), (0.1, 0, 0)])
