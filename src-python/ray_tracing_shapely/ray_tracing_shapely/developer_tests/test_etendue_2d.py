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

What is checked, on sheets whose étendue is known (a sheet traced through an optic is the sheet-étendue
notebook's):
- A sheet normal to a wavefront (Chaves eq. 18.44): 0 around a closed curve, exactly for a plane
  wavefront, and converging to 0 as the square of the spacing for a spherical one.
- A strip of rays at ±θ (eq. 18.48, 18.50, 18.51): 2 n L sin θ, L the curve's extent along p_R − p_L,
  whatever the curve's shape.
- Two edge points (eq. 18.54): Hottel's strings, equal in size to `etendue_strings` on the same points, and
  the limit of the line integral of eq. 18.49 over any curve from A to B; a sheet in any plane in 3D has the
  2D étendue of that plane's optic (Fig. 18.14). The refusals.
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis.etendue import etendue_strings
from ray_tracing_shapely.analysis.etendue_2d import (Etendue2DError, etendue_2d, etendue_2d_from_points,
                                                     etendue_2d_from_trace, momentum)

N_GLASS = 1.5


def _loop(count):
    t = np.linspace(0.0, 2.0 * np.pi, count, endpoint=False)
    return np.stack([np.cos(t), 0.5 * np.sin(t), 0.2 * np.cos(2 * t)], axis=1)


def _from(point, n):
    R = np.asarray(point, dtype=float)
    return lambda x: n * (x - R) / np.linalg.norm(x - R)


def _rotation(axis, angle):
    k = np.asarray(axis, dtype=float) / np.linalg.norm(axis)
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(angle) * K + (1 - math.cos(angle)) * K @ K


def test_a_sheet_normal_to_a_wavefront_has_none():
    P = _loop(64)
    plane = momentum((0.2, -0.1, 1.0), N_GLASS)
    assert abs(etendue_2d_from_trace(P, plane)) < 1e-14                       # a plane wavefront: exact
    errors = []
    for count in (100, 200, 400, 800):
        P = _loop(count)
        errors.append(abs(etendue_2d_from_trace(P, [_from((0.3, -0.2, -5.0), N_GLASS)(x) for x in P])))
    assert errors[-1] < 1e-8
    assert all(3.8 < a / b < 4.2 for a, b in zip(errors, errors[1:]))       # as the spacing squared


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


def test_two_edge_points_give_hottels_strings_in_any_plane():
    A, B, RL, RR = (0.0, 0.0), (2.0, 0.0), (-1.0, -3.0), (1.0, -3.0)
    U = etendue_2d_from_points(A, B, RL, RR, 1.3)
    assert abs(U) == pytest.approx(etendue_strings((RL, RR), (A, B), 1.3).U, rel=1e-14)
    assert etendue_2d_from_points(B, A, RL, RR, 1.3) == pytest.approx(-U, rel=1e-14)      # signed
    for axis, angle, shift in (((1, 2, 3), 0.7, (0.5, -2.0, 4.0)), ((0, 1, 0), 2.1, (0.0, 0.0, 0.0))):
        R, s = _rotation(axis, angle), np.array(shift)
        a, b, rl, rr = (R @ np.r_[p, 0.0] + s for p in (A, B, RL, RR))
        assert etendue_2d_from_points(a, b, rl, rr, 1.3) == pytest.approx(U, rel=1e-13)   # Fig. 18.14
    diffs = []
    for count in (20, 40, 80):
        x = np.linspace(0.0, 2.0, count)
        curve = np.stack([x, 0.3 * np.sin(np.pi * x / 2), 0.2 * x * (2 - x)], axis=1)  # any curve from A to B
        diffs.append(abs(etendue_2d(curve, _from(np.r_[RR, 0], 1.3), _from(np.r_[RL, 0], 1.3)) - U))
    assert diffs[-1] < 2e-5 and all(3.5 < a / b < 4.5 for a, b in zip(diffs, diffs[1:]))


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
