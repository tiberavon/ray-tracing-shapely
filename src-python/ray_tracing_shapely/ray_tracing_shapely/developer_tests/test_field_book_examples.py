"""
Python-specific module: test field book examples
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
The worked examples of Chaves, Introduction to Nonimaging Optics, sections
4.14 and 5.7, through the library
===============================================================================
- Example 4.1: radiation of half-angle 20 degrees on a line of length 3,
  U = 2.05212: the beam's figure, and Hottel's strings from a distant source;
- Example 4.2: a source of 3 tilted by 60 degrees, half-angle 10,
  U = 0.520945, four ways (the projected source, the flux of p across it,
  the phase-space area, the strings from a distant tilted source);
- Example 4.3: a parabola of rim angle 30 degrees in light of half-angle 5,
  U = 0.186826 before it (the chord), at it (the flux of p along the mirror)
  and after reflection (the same, the directions reflected by the mirror's
  own normals, a ConicMirror);
- Example 5.1: J of a flat source at (0.5, 0.35) = (0.66965, 0.943858), the
  half-angle 35.355 degrees;
- Example 5.2: J inside a CPC of 30 degrees, n = 1.5, at (1, 1.5): the code
  is the book's formula to round-off, (0.399038, 1.95), half-angle 41.565;
  the book prints (0.398825, 1.94984), its own formula's value to 2e-4.
===============================================================================
"""

import math

import pytest

from ray_tracing_shapely.analysis import etendue as et
from ray_tracing_shapely.analysis.vector_flux import LambertianSegments, half_angle_deg, vector_flux
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements.flowline import CPC
from ray_tracing_shapely.optical_elements.mirrors.conic import ConicMirror


def _from_far(length, gamma, theta, distance=1e5):
    """Hottel's strings from a Lambertian source so far along the direction tilted by ``gamma`` from
    the vertical that it subtends +-``theta`` at the centre of a target [0, length] on the x axis."""
    phi = math.pi / 2 - gamma
    u = (math.cos(phi), math.sin(phi))
    v = (-u[1], u[0])
    h = distance * math.tan(theta)
    centre = (length / 2 + distance * u[0], distance * u[1])
    F = (centre[0] - h * v[0], centre[1] - h * v[1])
    G = (centre[0] + h * v[0], centre[1] + h * v[1])
    return et.etendue_strings((F, G), ((0.0, 0.0), (length, 0.0))).U


def test_example_4_1():
    theta = math.radians(20)
    assert et.etendue_of_beam(3.0, 20.0).u_2d == pytest.approx(2.05212, abs=5e-6)
    assert _from_far(3.0, 0.0, theta) == pytest.approx(2 * 3 * math.sin(theta), rel=1e-9)


@pytest.mark.validation
def test_example_4_2():
    a, gamma, theta = 3.0, math.radians(60), math.radians(10)
    phi = math.pi / 2 - gamma
    projected = 2 * a * math.cos(gamma) * math.sin(theta)                    # possibility 1, eq. 4.93
    flux_of_p = a * (math.cos(phi - theta) - math.cos(phi + theta))         # possibility 2, eq. 4.95
    p_a1, p_b1 = math.cos(phi - theta), math.cos(phi + theta)
    phase_space = a * (p_a1 - p_b1)                                          # possibility 4, eq. 4.98
    strings = _from_far(a, gamma, theta)
    for u in (projected, flux_of_p, phase_space, strings):
        assert u == pytest.approx(0.520945, abs=5e-7)
    assert et.etendue_of_beam(a * math.cos(gamma), 10.0).u_2d == pytest.approx(projected, rel=1e-12)


@pytest.mark.validation
def test_example_4_3():
    theta, rim = math.radians(5), math.radians(30)
    # the book's parabola c(phi) = 2 / (1 - cos phi) (cos phi, sin phi): focus at 0, vertex (-1, 0)
    edge = 2 * math.sin(math.pi - rim) / (1 - math.cos(math.pi - rim))     # c(pi - rim)'s height: 4 - 2 sqrt 3
    assert edge == pytest.approx(4 - 2 * math.sqrt(3), abs=1e-12)
    mirror = ConicMirror(Scene(), (-1.0, 0.0), (1.0, 0.0), 2.0, -1.0, extent=(-edge, edge))
    P1, P2 = mirror.point_at(mirror.extent[1]), mirror.point_at(mirror.extent[0])
    assert P1 == pytest.approx((6 - 4 * math.sqrt(3), 4 - 2 * math.sqrt(3)), abs=1e-12)
    chord = 2 * math.dist(P1, P2) * math.sin(theta)                          # eq. 4.100
    p1, p2 = (math.cos(-theta), math.sin(-theta)), (math.cos(theta), math.sin(theta))
    before = after = 0.0
    k = 20_000
    s0, s1 = mirror.extent
    for i in range(k):                                                       # eq. 4.101, along the mirror
        s = s0 + (i + 0.5) * (s1 - s0) / k
        a, b = mirror.point_at(s - 1e-7), mirror.point_at(s + 1e-7)
        dc = ((b[0] - a[0]) / 2e-7 * (s1 - s0) / k, (b[1] - a[1]) / 2e-7 * (s1 - s0) / k)
        nx, ny = mirror.normal_at(s)
        before += (p1[0] - p2[0]) * dc[0] + (p1[1] - p2[1]) * dc[1]

        def reflect(p):
            d = p[0] * nx + p[1] * ny
            return (p[0] - 2 * d * nx, p[1] - 2 * d * ny)
        q1, q2 = reflect(p1), reflect(p2)
        after += (q1[0] - q2[0]) * dc[0] + (q1[1] - q2[1]) * dc[1]
    for u in (chord, abs(before), abs(after)):
        assert u == pytest.approx(0.186826, abs=5e-7)


@pytest.mark.validation
def test_example_5_1():
    field = LambertianSegments([[[-0.5, 0.0], [0.5, 0.0]]])
    J = vector_flux(field, (0.5, 0.35))
    assert J == pytest.approx((0.66965, 0.943858), abs=5e-6)
    assert half_angle_deg(field, (0.5, 0.35)) == pytest.approx(35.355, abs=5e-4)


@pytest.mark.validation
def test_example_5_2():
    n, alpha, P, A = 1.5, math.radians(30), (1.0, 1.5), (-1.0, 0.0)
    design = dict(CPC(Scene(), 2.0, 30.0).design_field(), n=n)
    field = LambertianSegments.from_dict(design)
    J = vector_flux(field, P)
    # the book's formula: J = 2 n sin(theta) nrm(nrm(P - A) + (-sin a, cos a)), theta half the angle between
    u = ((P[0] - A[0]) / math.dist(P, A), (P[1] - A[1]) / math.dist(P, A))
    r = (-math.sin(alpha), math.cos(alpha))
    theta = math.acos(u[0] * r[0] + u[1] * r[1]) / 2
    s = (u[0] + r[0], u[1] + r[1])
    book_formula = (2 * n * math.sin(theta) * s[0] / math.hypot(*s), 2 * n * math.sin(theta) * s[1] / math.hypot(*s))
    assert J == pytest.approx(book_formula, abs=1e-12)
    assert J == pytest.approx((0.399038, 1.95), abs=5e-7)
    assert half_angle_deg(field, P) == pytest.approx(math.degrees(theta), abs=1e-9) == pytest.approx(41.565, abs=5e-4)
    assert J == pytest.approx((0.398825, 1.94984), abs=3e-4)                   # as printed: the book's rounding
