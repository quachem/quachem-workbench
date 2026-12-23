"""Hydrogen link atoms and their chain rule (core/boundary.py)."""

import numpy as np
import pytest

from qchem_workbench.core.boundary import (
    add_link_gradients,
    distribute_link_gradient,
    link_position,
)


def test_link_atom_sits_at_0714_of_the_q1_m1_distance():
    h = link_position(np.array([0.0, 0, 0]), np.array([1.526, 0, 0]), ratio=0.714)
    assert h == pytest.approx([1.089564, 0.0, 0.0], abs=1e-9)


def test_link_atom_gradient_splits_into_q1_and_m1_by_the_ratio():
    g_q1, g_m1 = distribute_link_gradient(np.array([0.1, -0.2, 0.3]), ratio=0.714)
    assert g_q1 == pytest.approx([0.0286, -0.0572, 0.0858])
    assert g_m1 == pytest.approx([0.0714, -0.1428, 0.2142])


def test_link_atom_chain_rule_matches_finite_difference_of_a_test_function():
    # f(h) = sum((h - c)^2 * w) for the link position h; its gradient on Q1 and M1 by the chain
    # rule must match central differences of f(link_position(q1, m1)).
    c, w = np.array([0.3, -0.7, 1.1]), np.array([1.0, 2.0, 3.0])
    coords = np.array([[0.1, 0.2, -0.3], [1.4, 0.5, 0.2]])
    ratio = 0.714

    def f(x):
        return float(np.sum(w * (link_position(x[0], x[1], ratio) - c) ** 2))

    h = link_position(coords[0], coords[1], ratio)
    analytic = np.zeros((2, 3))
    add_link_gradients(analytic, np.array([2 * w * (h - c)]), [(0, 1)], ratio)
    numeric = np.zeros((2, 3))
    step = 1e-5
    for i in range(2):
        for k in range(3):
            plus, minus = coords.copy(), coords.copy()
            plus[i, k] += step
            minus[i, k] -= step
            numeric[i, k] = (f(plus) - f(minus)) / (2 * step)
    assert analytic == pytest.approx(numeric, abs=1e-8)
