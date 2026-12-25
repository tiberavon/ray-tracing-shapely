"""
Python-specific module: test imaging decentred -- a decentred listing's surfaces placed: functional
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
Decentred surfaces in SIGMA's convention: they are placed
===============================================================================
Functional tests on made-up listings. The tilts' signs: a 45° plane mirror
tilted by α sends a ray along z toward −y, by β toward −x, and γ takes +y″
toward +x‴. The frame as turns about fixed axes. Decentres from one common
axis, and a new-axis surface carrying the axis on. A fold set up both ways.
Two rays' closest approach. The refusals. A textbook's decentred systems are
in `notebooks/49_kidger_intermediate_optical_design/49_p9_decentred_systems`.
===============================================================================
"""
import math

import numpy as np
import pytest

from ray_tracing_shapely.optical_elements.imaging.decentred import (DecentredSurface, closest_approach,
                                                                    fixed_axis_angles, sigma_rotation, surface_frames)


def _reflect(d, n):
    d, n = np.asarray(d, float), np.asarray(n, float)
    return d - 2.0 * (d @ n) * n


def _turn(axis, t):
    c, s = math.cos(t), math.sin(t)
    return {"x": np.array([[1, 0, 0], [0, c, -s], [0, s, c]]), "y": np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]),
            "z": np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])}[axis]


def test_the_tilts_signs():
    z = np.array([0.0, 0.0, 1.0])
    assert _reflect(z, sigma_rotation(45, 0)[:, 2]) == pytest.approx([0, -1, 0], abs=1e-12)
    assert _reflect(z, sigma_rotation(0, 45)[:, 2]) == pytest.approx([-1, 0, 0], abs=1e-12)
    # gamma: a point on +y'' has a positive x''' coordinate
    R = sigma_rotation(0, 0, 10)
    assert (R.T @ np.array([0.0, 1.0, 0.0]))[0] == pytest.approx(math.sin(math.radians(10)), abs=1e-12)
    # alpha first, then beta about the new y'
    a, b = math.radians(20), math.radians(30)
    expected = _turn("x", -a) @ _turn("y", b)
    assert np.abs(sigma_rotation(20, 30) - expected).max() < 1e-12


def test_fixed_axis_angles_give_the_frame_back():
    for a, b, g in ((5, 10, 3), (-40, 75, 120), (169.688, 0, 0), (0, 90, 0), (30, -90, 15)):
        R = sigma_rotation(a, b, g)
        rx, ry, rz = fixed_axis_angles(R)
        assert np.abs(_turn("z", rz) @ _turn("y", ry) @ _turn("x", rx) - R).max() < 1e-12
    with pytest.raises(ValueError):
        fixed_axis_angles(np.diag([1.0, 1.0, -1.0]))


def test_decentres_from_one_axis_and_a_new_axis():
    # global convention: separations are differences of z, decentres do not add up
    f = surface_frames([DecentredSurface(0.0, 10.0, dy=5.0, alpha=10.0), DecentredSurface(0.0, 20.0, dy=-2.0)])
    assert f[0].vertex == pytest.approx([0, 5, 10]) and f[1].vertex == pytest.approx([0, -2, 30])
    assert f[1].rotation == pytest.approx(np.eye(3))
    # a 45-degree fold set up with new-axis surfaces, the new axis at 180 + 2 alpha (here -90, along -y): the next
    # surface 50 along it
    fold = surface_frames([DecentredSurface(0.0, 10.0, mirror=True, alpha=45.0),
                           DecentredSurface(0.0, 0.0, new_axis=True, alpha=-90.0),
                           DecentredSurface(0.02, 50.0, dx=1.0)])
    assert fold[2].vertex == pytest.approx([1, -50, 10], abs=1e-12)
    assert _reflect([0, 0, 1], fold[0].normal) == pytest.approx(fold[2].normal, abs=1e-12)
    assert fold[2].centre_of_curvature(0.02) == pytest.approx([1, -100, 10], abs=1e-12)
    assert fold[2].to_local([1, -60, 10]) == pytest.approx([0, 0, 10], abs=1e-12)
    # the same surface placed in the global convention instead
    same = surface_frames([DecentredSurface(0.0, 10.0, mirror=True, alpha=45.0),
                           DecentredSurface(0.02, 0.0, dx=1.0, dy=-50.0, alpha=-90.0)])
    assert same[1].vertex == pytest.approx(fold[2].vertex) and same[1].rotation == pytest.approx(fold[2].rotation)


def test_closest_approach_and_refusals():
    p, gap, t = closest_approach([0, 0, 0], [1, 0, 0], [5, 1, 3], [0, 1, 0])
    assert p == pytest.approx([5, 0, 1.5]) and gap == pytest.approx(3.0) and t == pytest.approx(5.0)
    with pytest.raises(ValueError):
        closest_approach([0, 0, 0], [0, 0, 1], [1, 0, 0], [0, 0, 2])
