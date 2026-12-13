"""
Python-specific module: test the étendue of a sheet of rays in 3D (C-ET2D-01, C-ET2D-02, C-ET2D-03)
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

What is checked here, small and exact: a plane wavefront's sheet, 0 (Chaves eq. 18.44); a strip of rays at ±θ (Chaves eq. 18.48, 18.50, 18.51), 2 n L sin θ
whatever the curve's shape; two edge points (eq. 18.54), Hottel's strings, signed, and unchanged moved
rigidly into 3D; the refusals.

What the documentation notebook `notebooks/documentation/etendue_of_a_sheet_of_rays.ipynb` asserts in its
Checked section, run at a release (the two validation tests that were here moved into it): a wavefront's
sheet carries none (exactly for a plane wavefront, as the spacing squared for a spherical one); the edge
points' sheet in any plane in 3D, and along any curve from A to B converging on the strings; a sheet
traced through a lens.
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis.etendue import etendue_strings
from ray_tracing_shapely.analysis.etendue_2d import (Etendue2DError, etendue_2d, etendue_2d_from_points,
                                                     etendue_2d_from_trace, momentum)

N_GLASS = 1.5


def _from(point, n):
    R = np.asarray(point, dtype=float)
    return lambda x: n * (x - R) / np.linalg.norm(x - R)


def _rotation(axis, angle):
    k = np.asarray(axis, dtype=float) / np.linalg.norm(axis)
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(angle) * K + (1 - math.cos(angle)) * K @ K


def test_a_plane_wavefronts_sheet_has_none():
    t = np.linspace(0.0, 2.0 * np.pi, 64, endpoint=False)
    P = np.stack([np.cos(t), 0.5 * np.sin(t), 0.2 * np.cos(2 * t)], axis=1)       # a closed loop in space
    assert abs(etendue_2d_from_trace(P, momentum((0.2, -0.1, 1.0), N_GLASS))) < 1e-14


def test_a_strip_of_rays_at_plus_and_minus_theta():
    th = math.radians(10.0)
    pR = momentum((math.sin(th), 0.0, math.cos(th)), N_GLASS)
    pL = momentum((-math.sin(th), 0.0, math.cos(th)), N_GLASS)
    straight = [[0.0, 0.0, 0.0], [2.0, 0.0, 0.0]]
    bent = [[0.0, 0.0, 0.0], [0.3, 0.4, 0.2], [1.1, -0.5, -0.3], [2.0, 0.0, 0.0]]
    for curve in (straight, bent):                                              # eq. 18.50, 18.51
        assert etendue_2d(curve, pR, pL) == pytest.approx(2 * N_GLASS * 2.0 * math.sin(th), rel=1e-14)
    # the curve closed on itself (eq. 18.48): from A to B crossed by p_R, back from B to A by p_L
    x = np.linspace(0.0, 2.0, 11)[:, None] * np.array([1.0, 0.0, 0.0])
    loop, moms = np.vstack([x, x[::-1]]), [pR] * len(x) + [pL] * len(x)
    assert etendue_2d_from_trace(loop, moms) == pytest.approx(2 * N_GLASS * 2.0 * math.sin(th), rel=1e-14)


def test_two_edge_points_are_the_strings_signed_and_moved_rigidly():
    A, B, RL, RR = (0.0, 0.0), (2.0, 0.0), (-1.0, -3.0), (1.0, -3.0)
    U = etendue_2d_from_points(A, B, RL, RR, 1.3)
    assert abs(U) == pytest.approx(etendue_strings((RL, RR), (A, B), 1.3).U, rel=1e-14)
    assert etendue_2d_from_points(B, A, RL, RR, 1.3) == pytest.approx(-U, rel=1e-14)
    R, s = _rotation((1, 2, 3), 0.7), np.array((0.5, -2.0, 4.0))
    a, b, rl, rr = (R @ np.r_[p, 0.0] + s for p in (A, B, RL, RR))
    assert etendue_2d_from_points(a, b, rl, rr, 1.3) == pytest.approx(U, rel=1e-13)
    x = np.linspace(0.0, 2.0, 20)
    curve = np.stack([x, 0.3 * np.sin(np.pi * x / 2), 0.2 * x * (2 - x)], axis=1)
    assert math.isfinite(etendue_2d(curve, _from(np.r_[RR, 0], 1.3), _from(np.r_[RL, 0], 1.3)))


def test_refusals():
    with pytest.raises(Etendue2DError, match="at least 2"):
        etendue_2d([[0, 0, 0]], (0, 0, 1), (0, 0, 1))
    with pytest.raises(Etendue2DError, match="one momentum per point"):
        etendue_2d([[0, 0, 0], [1, 0, 0], [2, 0, 0]], [[0, 0, 1], [0, 0, 1]], (0, 0, 1))
    with pytest.raises(Etendue2DError, match="at least 3"):
        etendue_2d_from_trace([[0, 0, 0], [1, 0, 0]], (0, 0, 1))
    with pytest.raises(Etendue2DError, match="positive"):
        etendue_2d_from_points((0, 0), (1, 0), (0, -1), (1, -1), 0.0)
    with pytest.raises(Etendue2DError, match="non-zero"):
        momentum((0.0, 0.0, 0.0))
    with pytest.raises(Etendue2DError, match="finite"):
        etendue_2d([[0, 0, 0], [math.nan, 0, 0]], (0, 0, 1), (0, 0, 1))
