"""
Python-specific module: test field sources 3d
Copyright 2026 ray-tracing-shapely authors and contributors

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and

===============================================================================
The field of an elliptic disk (C-FIELD-12) and of a patch that is not
Lambertian (C-FIELD-13)
===============================================================================
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis import field_3d as f3

PATCH = np.array([[-1.0, -0.5, 0.0], [1.0, -0.5, 0.0], [1.0, 0.5, 0.0], [-1.0, 0.5, 0.0]])
POINTS = np.array([[0.1, 0.2, 0.3], [1.5, -0.4, 0.7], [0.0, 0.0, 3.0], [-4.0, 2.0, 0.5]])


def _rays(m, count, seed=1):
    """Points on PATCH and directions of a cos^m brightness, equal power each."""
    rng = np.random.default_rng(seed)
    p = np.column_stack([rng.uniform(-1.0, 1.0, count), rng.uniform(-0.5, 0.5, count), np.zeros(count)])
    c = rng.uniform(0.0, 1.0, count) ** (1.0 / (m + 2.0))
    phi, s = rng.uniform(0.0, 2.0 * math.pi, count), np.sqrt(1.0 - c * c)
    return p, np.column_stack([s * np.cos(phi), s * np.sin(phi), c])


# --- C-FIELD-12 ----------------------------------------------------------------------------------


def test_an_elliptic_disk_is_the_many_sided_polygon():
    t = np.linspace(0.0, 2.0 * math.pi, 20001)[:-1]
    pts = np.array([[0.7, -0.4, 0.8], [0.0, 0.0, 1.0], [3.0, 2.0, 0.2], [0.2, -6.0, 2.5]])
    for p, q, n in ((1.0, 5.0, 1.0), (2.0, 0.3, 1.5)):
        want = f3.polygon_vector_flux(np.column_stack([p * np.cos(t), q * np.sin(t), 0.0 * t]), pts, n)
        assert np.allclose(f3.elliptic_disk_vector_flux(p, q, pts, n), want, rtol=1e-6, atol=1e-7)


def test_a_circle_is_the_disk():
    rho, h = np.array([0.0, 0.4, 2.0]), np.array([0.5, 0.1, 1.0])
    J = f3.elliptic_disk_vector_flux(1.1, 1.1, np.column_stack([rho, 0.0 * rho, h]), 1.3)
    jr, jh = f3.disk_vector_flux(1.1, rho, h, 1.3)
    assert np.allclose(J, np.column_stack([jr, 0.0 * jr, jh]), atol=1e-12)


def test_no_light_behind_an_elliptic_disk_and_refusals():
    assert np.all(f3.elliptic_disk_vector_flux(1.0, 2.0, [[0.0, 0.0, -1.0], [3.0, 0.0, 0.0]]) == 0.0)
    assert f3.elliptic_disk_vector_flux(1.0, 2.0, [0.0, 0.0, 1.0]).shape == (3,)
    with pytest.raises(f3.Field3DError, match="q must be positive"):
        f3.elliptic_disk_vector_flux(1.0, 0.0, [0.0, 0.0, 1.0])


# --- C-FIELD-13 ----------------------------------------------------------------------------------


def test_a_lambertian_patch_is_the_polygon():
    want = f3.polygon_vector_flux(PATCH, POINTS, 1.4)
    assert np.allclose(f3.patch_vector_flux(PATCH, POINTS, 0.0, 1.4), want, rtol=1e-9)
    t = np.linspace(0.0, 90.0, 1801)
    table = f3.patch_vector_flux(PATCH, POINTS, (t, np.cos(np.radians(t))), 1.4)      # the same, measured
    assert np.allclose(table, want, rtol=1e-5)
    skew = PATCH @ np.array([[1.0, 0.0, 0.0], [0.4, 1.0, 0.0], [0.0, 0.0, 1.0]])       # a parallelogram
    assert np.allclose(f3.patch_vector_flux(skew, POINTS), f3.polygon_vector_flux(skew, POINTS), rtol=1e-6)


def test_far_away_it_is_the_intensity_over_the_square_of_the_distance():
    for deg in (0.0, 40.0, 70.0):
        d = np.array([math.sin(math.radians(deg)), 0.0, math.cos(math.radians(deg))])
        J = f3.patch_vector_flux(PATCH, 1000.0 * d, 3.0)
        assert np.allclose(J, 2.0 * d[2] ** 4 * d / 1e6, rtol=1e-5)


@pytest.mark.parametrize("m", [-0.5, 2.0, 8.0])
def test_a_cosine_power_patch_is_its_rays(m):
    count, half = 400_000, 0.1
    p, d = _rays(m, count)
    for x, y, z in ((0.0, 0.0, 1.0), (0.8, 0.4, 0.6)):
        hit = (p + d * (z / d[:, 2])[:, None])[:, :2] - (x, y)
        k = int((np.abs(hit) < half).all(axis=1).sum())
        # the patch's power at unit brightness is its area times 2 pi / (m + 2)
        traced = k / count * 2.0 * 2.0 * math.pi / (m + 2.0) / (4.0 * half * half)
        g = half * np.array([-1.0, 0.0, 1.0]) * math.sqrt(0.6)                        # the bin's mean: 3 x 3 Gauss
        w = np.array([5.0, 8.0, 5.0]) / 18.0
        X, Y = np.meshgrid(x + g, y + g)
        J = f3.patch_vector_flux(PATCH, np.column_stack([X.ravel(), Y.ravel(), np.full(9, z)]), m)[:, 2]
        assert abs(float(np.outer(w, w).ravel() @ J) / traced - 1.0) < 4.0 / math.sqrt(k)


def test_patch_refusals():
    with pytest.raises(f3.Field3DError, match="parallelogram"):
        f3.patch_vector_flux(PATCH[[0, 2, 1, 3]], POINTS)
    with pytest.raises(f3.Field3DError, match="exponent"):
        f3.patch_vector_flux(PATCH, POINTS, -1.0)
    with pytest.raises(f3.Field3DError, match="increasing"):
        f3.patch_vector_flux(PATCH, POINTS, ([0.0, 0.0], [1.0, 1.0]))
    with pytest.raises(f3.Field3DError, match="nearer"):
        f3.patch_vector_flux(PATCH, [0.0, 0.0, 0.01])
    assert np.all(f3.patch_vector_flux(PATCH, [0.0, 0.0, -1.0]) == 0.0)
