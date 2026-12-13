"""
Python-specific module: test field flux 3d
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
The flux through a polygon as a contour integral (C-FIELD-11)
===============================================================================
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis import field_3d as f3

SOURCE = np.array([[0.0, 0.0, 0.0], [2.0, 0.0, 0.0], [2.2, 1.0, 0.0], [0.0, 1.3, 0.0]])
CELL = np.array([[0.5, -0.2, 1.0], [1.5, 0.1, 1.2], [1.2, 1.4, 1.5]])               # a tilted triangle


def _surface(source, tri, n=1.0, m=40):
    """The flux through a triangle by Gauss-Legendre over it (collapsed coordinates)."""
    x, w = np.polynomial.legendre.leggauss(m)
    u, w = 0.5 * (x + 1.0), 0.5 * w
    a, b, c = tri
    p = a + u[:, None, None] * ((b - a) + u[None, :, None] * (c - b))
    J = f3.polygon_vector_flux(source, p.reshape(-1, 3), n).reshape(m, m, 3)
    return float(np.einsum("i,i,j,ijk,k->", w, u, w, J, np.cross(b - a, c - b)))


@pytest.mark.validation
def test_the_contour_is_the_surface_integral():
    for n in (1.0, 1.5):
        want = _surface(SOURCE, CELL, n)
        assert want > 0.1
        assert math.isclose(f3.flux_through_polygon(SOURCE, CELL, n), want, rel_tol=1e-12)
    assert math.isclose(f3.flux_through_polygon(SOURCE, CELL[::-1]), -f3.flux_through_polygon(SOURCE, CELL), rel_tol=1e-12)


def test_the_curl_of_the_potential_is_the_vector_flux():
    p, e = np.array([0.7, 0.3, 0.8]), 1e-4
    d = np.array([(f3.vector_potential_polygon(SOURCE, p + e * v) - f3.vector_potential_polygon(SOURCE, p - e * v))
                  / (2.0 * e) for v in np.eye(3)])
    curl = [d[1, 2] - d[2, 1], d[2, 0] - d[0, 2], d[0, 1] - d[1, 0]]
    assert np.allclose(curl, f3.polygon_vector_flux(SOURCE, p), atol=1e-7)


def test_two_polygons_exchange_the_same_etendue():
    cell = CELL + [0.0, 0.0, 1.0]
    back = f3.flux_through_polygon(cell[::-1], SOURCE[::-1])               # both turned to face each other
    assert math.isclose(back, f3.flux_through_polygon(SOURCE, cell), rel_tol=1e-10)


@pytest.mark.validation
def test_a_long_cell_tends_to_the_strings():
    u_2d = 2.0 * (math.sqrt(1.0 + 1.0) - 1.0)                              # two facing strips 1 wide, 1 apart
    got = []
    for L in (20.0, 200.0):
        s = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, L, 0.0], [0.0, L, 0.0]])
        got.append(f3.flux_through_polygon(s, s + [0.0, 0.0, 1.0], order=400) / f3.trough_etendue(u_2d, L)["U_3d"])
    assert abs(got[1] - 1.0) < 0.15 * abs(got[0] - 1.0) < 0.15 * 0.1       # the ends' part falls as 1 / L


def test_the_disks_potential():
    for rho, h, n in ((0.3, 0.5, 1.0), (2.0, 1.0, 1.4)):
        A = f3.vector_potential_disk(1.2, rho, h, n)
        assert math.isclose(2.0 * math.pi * rho * A, f3.disk_etendue(1.2, rho, h, n), rel_tol=1e-13)
        t = np.linspace(0.0, 2.0 * math.pi, 3001)[:-1]
        ngon = np.column_stack([1.2 * np.cos(t), 1.2 * np.sin(t), 0.0 * t])
        assert np.allclose(f3.vector_potential_polygon(ngon, [rho, 0.0, h], n), [0.0, A, 0.0], atol=1e-5)
    assert f3.vector_potential_disk(1.2, 0.0, 0.5) == 0.0


def test_refusals():
    with pytest.raises(f3.Field3DError, match="behind"):
        f3.flux_through_polygon(SOURCE, CELL - [0.0, 0.0, 1.1])
    with pytest.raises(f3.Field3DError, match="a cell"):
        f3.flux_through_polygon(SOURCE, CELL[:2])
