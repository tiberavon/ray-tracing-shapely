"""
Python-specific module: test freeform bspline
Copyright 2026 ray-tracing-shapely authors and contributors

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

===============================================================================
A height field as a tensor-product B-spline (C-FREEFORM-01)
===============================================================================
- the basis and its derivatives equal scipy's BSpline (when scipy is there);
- interpolation reproduces a polynomial of the surface's degree exactly, with
  its derivatives and normal;
- the dict round-trips; bad knots, shapes and points are refused.
===============================================================================
"""

from __future__ import annotations

import numpy as np
import pytest

from ray_tracing_shapely.optical_elements.freeform import BSplineSurface, basis

KNOTS = np.array([0.0, 0.0, 0.0, 0.0, 0.3, 0.5, 0.5, 0.8, 1.0, 1.0, 1.0, 1.0])


def test_c_freeform_01_the_basis_is_scipys():
    interp = pytest.importorskip("scipy.interpolate")
    x = np.linspace(0.0, 1.0, 101)
    n = len(KNOTS) - 4
    for deriv in range(4):
        ours = basis(KNOTS, 3, x, deriv)
        ref = np.column_stack([interp.BSpline(KNOTS, np.eye(n)[i], 3)(x, nu=deriv) for i in range(n)])
        assert np.abs(ours - ref).max() < 1e-12 * max(1.0, np.abs(ref).max())
    assert np.allclose(basis(KNOTS, 3, x).sum(axis=1), 1.0)       # a partition of unity, the right end included


def _poly(x, y):
    return 0.3 * x ** 2 - 0.2 * x * y + 0.5 * y ** 2 + x - 2.0


def test_c_freeform_01_interpolation_reproduces_a_quadratic_exactly():
    s = BSplineSurface.from_function(_poly, ((-1.0, 2.0), (-1.5, 1.0)), (7, 6), (2, 2))
    rng = np.random.default_rng(1)
    x, y = rng.uniform(-1.0, 2.0, 60), rng.uniform(-1.5, 1.0, 60)
    assert np.abs(s.sag(x, y) - _poly(x, y)).max() < 1e-13
    assert np.abs(s.sag(x, y, 1, 0) - (0.6 * x - 0.2 * y + 1.0)).max() < 1e-12
    assert np.abs(s.sag(x, y, 1, 1) + 0.2).max() < 1e-12 and np.abs(s.sag(x, y, 0, 2) - 1.0).max() < 1e-12
    n = s.normal(x, y)
    ref = np.column_stack([-(0.6 * x - 0.2 * y + 1.0), -(-0.2 * x + y), np.ones(60)])
    assert np.abs(n - ref / np.linalg.norm(ref, axis=1, keepdims=True)).max() < 1e-12
    lo, hi = s.height_bounds()
    grid = s.sag(*np.meshgrid(np.linspace(-1, 2, 30), np.linspace(-1.5, 1, 30)))
    assert lo <= grid.min() and grid.max() <= hi                        # the convex hull


def test_c_freeform_01_the_dict_round_trips_and_bad_input_is_refused():
    s = BSplineSurface.from_function(_poly, ((-1.0, 2.0), (-1.5, 1.0)), (6, 6), (3, 3))
    d = s.to_dict()
    assert d["type"] == "bspline_sag" and d["degree"] == [3, 3]
    back = BSplineSurface.from_dict(d)
    assert np.array_equal(back.heights, s.heights) and back.domain == s.domain
    with pytest.raises(ValueError, match="clamped"):
        BSplineSurface([0, 0.1, 0.2, 0.3, 0.7, 1, 1, 1], KNOTS, np.zeros((4, 8)))
    with pytest.raises(ValueError, match="control heights"):
        BSplineSurface(KNOTS, KNOTS, np.zeros((8, 7)))
    with pytest.raises(ValueError, match="outside the surface's domain"):
        s.sag([2.5], [0.0])
    with pytest.raises(ValueError, match="not a 'bspline_sag'"):
        BSplineSurface.from_dict({**d, "type": "nurbs"})


def test_c_k3d_03_a_cut_height_field_keeps_each_strip_s_plane_and_steps_at_the_cut():
    from ray_tracing_shapely.optical_elements.freeform.fit import fit_cut_height_field
    xs, ys = np.meshgrid(np.linspace(0.0, 1.0, 7), np.linspace(-1.0, 1.0, 7))

    def strip(a, z):
        P = np.column_stack([a + xs.ravel(), ys.ravel(), np.full(xs.size, z)])
        return P, np.tile([0.0, 0.0, 1.0], (len(P), 1))
    fit = fit_cut_height_field([strip(0.0, 0.5), strip(1.0, 0.8)], [0.0, 1.0, 2.0], (-1.0, 1.0), (2, 2))
    assert fit.sag_error < 1e-9 and fit.normal_error_deg < 1e-6
    assert fit.surface.sag(np.array([0.3, 1.0 - 1e-12, 1.0, 1.7]), np.zeros(4)) == pytest.approx(
        [0.5, 0.5, 0.8, 0.8], abs=1e-9)                                     # the step is at the cut
    with pytest.raises(ValueError, match="increasing"):
        fit_cut_height_field([strip(0.0, 0.5)], [1.0, 0.0], (-1.0, 1.0), (2, 2))
    with pytest.raises(ValueError, match="strips between"):
        fit_cut_height_field([strip(0.0, 0.5)], [0.0, 1.0, 2.0], (-1.0, 1.0), (2, 2))
    with pytest.raises(ValueError, match="outside"):
        fit_cut_height_field([strip(1.0, 0.5)], [0.0, 1.0], (-1.0, 1.0), (2, 2))
    with pytest.raises(ValueError, match="too few"):
        fit_cut_height_field([strip(0.0, 0.5)], [0.0, 1.0], (-1.0, 1.0), (8, 8))
