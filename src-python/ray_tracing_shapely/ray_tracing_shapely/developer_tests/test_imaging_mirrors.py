"""
Python-specific module: test imaging mirrors -- mirror systems to fourth order, closed forms against the sums: functional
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
mirrors
===============================================================================
Mirror systems to fourth order: the closed forms against the mirrors' own coefficients and the sums surface by
surface.
"""
import math

import pytest

from ray_tracing_shapely.optical_elements.imaging.mirrors import (
    TWO_MIRROR_KINDS, MirrorSystem, TwoMirror, afocal_two_mirror_sums, asphere_coma, aspheric_sums,
    astigmatism_free_pupils, concentric_two_mirror, mirror_seidel_sums, offner, paraboloid_coma, paul, paul_baker,
    schmidt_a4, schwarzschild, sphere_spherical, trace, two_mirror_conics, two_mirror_structural)
from ray_tracing_shapely.optical_elements.imaging.structural import Component, combine, reflecting_surface

CASES = [(5.0, 0.6, -1.0, -2.25), (3.2, 1.4, 0.3, -0.7), (-2.0, 0.3, -0.4, 1.1)]   # (m, L, K1, K2)


def _approx(a, b, rel=1e-10, abs_=1e-12):
    return all(x == pytest.approx(y, rel=rel, abs=abs_) for x, y in zip(a, b))


@pytest.mark.parametrize("m,L,K1,K2", CASES)
def test_table_16_2_is_the_two_mirrors_own_coefficients_and_the_surface_sums(m, L, K1, K2):
    t = TwoMirror(100.0, m, L)
    p1, p2 = t.powers
    ub, y1 = 0.01, 1.0
    y2, yb2 = y1 * t.secondary_height, t.separation * ub
    both = combine([Component(reflecting_surface(K1, 1.0), p1, y1, 0.0),
                    Component(reflecting_surface(K2, (1 + m) / (1 - m)), p2, y2, yb2)],
                   phi=1.0 / t.focal_length, y_p=y1, K=ub * y1)
    table = two_mirror_structural(m, L, K1, K2)
    assert _approx(table.as_tuple()[:5], both.as_tuple()[:5])
    sums = table.seidel_sums(y_p=y1, phi=1.0 / t.focal_length, K=ub * y1)
    per_surface = mirror_seidel_sums(t.surfaces(2.0 * y1, ub), [K1, K2])
    assert _approx(sums.as_tuple()[:5], per_surface.as_tuple()[:5], rel=1e-9, abs_=1e-15)


@pytest.mark.parametrize("m,L", [(5.0, 0.6), (8.0, 0.9), (-3.0, 0.4)])
def test_table_16_3_conics_free_the_telescope_of_spherical_aberration(m, L):
    for kind in TWO_MIRROR_KINDS:
        s = two_mirror_structural(m, L, *two_mirror_conics(kind, m, L))
        assert s.sigma_I == pytest.approx(0.0, abs=1e-9), kind
    assert two_mirror_conics("cassegrain", m, L)[0] == -1.0
    assert two_mirror_conics("dall_kirkham", m, L)[1] == 0.0
    assert two_mirror_conics("pressman_carmichel", m, L)[0] == 0.0
    rc = two_mirror_structural(m, L, *two_mirror_conics("ritchey_chretien", m, L))
    assert rc.sigma_II == pytest.approx(0.0, abs=1e-9)
    assert two_mirror_structural(m, L, -1.0, two_mirror_conics("cassegrain", m, L)[1]).sigma_II == pytest.approx(-1.0)


def test_concentric_and_schwarzschild_solutions():
    for sign in (1, -1):
        m, L = concentric_two_mirror(sign)
        s = two_mirror_structural(m, L, 0.0, 0.0)
        assert _approx(s.as_tuple()[:3], (0.0, 0.0, 0.0), abs_=1e-12)
        t = TwoMirror(100.0, m, L)
        r1, r2 = t.radii
        assert r1 == pytest.approx(-t.separation + r2)                  # the centres of curvature coincide
    sols = schwarzschild()
    assert len(sols) == 2
    for sol in sols:
        s = two_mirror_structural(sol["m"], sol["L"], sol["K1"], sol["K2"])
        assert _approx(s.as_tuple()[:4], (0.0,) * 4, abs_=1e-9)
        r1, r2 = TwoMirror(100.0, sol["m"], sol["L"]).radii
        assert r1 == pytest.approx(r2)                                   # equal radii, opposite as the light sees them
    assert sorted(abs(s["m"]) for s in sols) == pytest.approx([math.sqrt(0.5)] * 2)


@pytest.mark.parametrize("m,K1,K2", [(0.25, -1.0, -1.0), (0.3, -0.5, 0.2), (-0.4, 0.1, -2.0)])
def test_table_16_4_afocal_pair(m, K1, K2):
    r1 = -2.0
    s = trace([1 / r1, 1 / (m * r1)], [(1 - m) * r1 / 2], [1.0, -1.0, 1.0], 0, epd=2.0, field=1.0)
    assert s[1].u_prime == pytest.approx(0.0, abs=1e-15)                # afocal
    assert _approx(mirror_seidel_sums(s, [K1, K2]).as_tuple()[:5], afocal_two_mirror_sums(m, K1, K2).as_tuple())
    assert _approx(afocal_two_mirror_sums(m, -1.0, -1.0).as_tuple()[:3], (0.0, 0.0, 0.0))   # Mersenne


def test_three_mirror_systems():
    zero = (0.0, 0.0, 0.0)
    p = paul(-1000.0, 0.3).seidel_sums(field=0.01, epd=100.0)
    assert _approx(p.as_tuple()[:3], zero, abs_=1e-14) and abs(p.S_IV) > 1e-5
    pb = paul_baker(-1000.0, 0.3)
    assert _approx(pb.seidel_sums(field=0.01, epd=100.0).as_tuple()[:4], zero + (0.0,), abs_=1e-14)
    assert -1.0 < pb.conics[1] < 0.0                                     # an ellipsoid
    o = offner(500.0)
    assert _approx(o.seidel_sums(field=20.0, object_slope=0.05).as_tuple()[:5], zero + (0.0, 0.0), abs_=1e-14)


def test_one_mirror():
    r = -400.0
    for K in (0.0, -0.5, -1.0):
        e = math.sqrt(-K)
        S = 1.0 / (1.0 + e)                                              # the stop at s̄ = r/(1 + ε), eq. 16.3
        assert astigmatism_free_pupils(r, K)[0] == pytest.approx(r * S)
        m = reflecting_surface(K, 1.0, S)
        assert m.sigma_III == pytest.approx(0.0, abs=1e-14)
        assert m.sigma_II == pytest.approx(-e) and m.sigma_I == pytest.approx(1.0 - e * e)    # eqs. 16.5, 16.6
    assert astigmatism_free_pupils(r, -1.0)[1] == math.inf
    y, ub = 30.0, 0.02
    s = trace([1 / r], [], [1.0, -1.0], 0, epd=2 * y, field=ub)
    W = mirror_seidel_sums(s).wave_coefficients_mm()
    assert W["W040"] == pytest.approx(sphere_spherical(y, r))           # eq. 16.7
    Wp = mirror_seidel_sums(s, [-1.0]).wave_coefficients_mm()
    assert Wp["W040"] == pytest.approx(0.0, abs=1e-15) and Wp["W131"] == pytest.approx(paraboloid_coma(y, r, ub))
    n = 1.5                                                              # a Schmidt plate at the centre of curvature
    plate = trace([0.0, 0.0, 1 / r], [5.0, -r], [1.0, n, 1.0, -1.0], 0, epd=2 * y, field=ub)
    a4 = schmidt_a4(n, r)
    assert mirror_seidel_sums(plate, a4=[0.0, a4, 0.0]).S_I == pytest.approx(0.0, abs=1e-12)
    q = aspheric_sums(plate, a4=[0.0, a4, 0.0])
    assert q.S_II / 2 == pytest.approx(asphere_coma(a4, plate[1].y, plate[1].ybar, 1.0 - n))   # eq. 16.11


def test_refusals():
    with pytest.raises(ValueError, match="2 surfaces need 1 thicknesses and 3 indices"):
        trace([0.01, 0.02], [], [1.0, -1.0, 1.0], 0, epd=1.0, field=0.0)
    with pytest.raises(ValueError, match="needs the entrance pupil"):
        trace([0.01], [], [1.0, -1.0], 0, field=0.0)
    with pytest.raises(ValueError, match="object_slope"):
        trace([0.01], [], [1.0, -1.0], 0, field=1.0, object_distance=100.0)
    with pytest.raises(ValueError, match="unknown two-mirror kind"):
        two_mirror_conics("gregory", 5.0, 0.5)
    with pytest.raises(ValueError, match="m not 0 or 1"):
        TwoMirror(100.0, 1.0, 0.5)
    with pytest.raises(ValueError, match="oblate"):
        astigmatism_free_pupils(-100.0, 0.5)
    with pytest.raises(ValueError, match="1 surfaces need 1 conics"):
        aspheric_sums(trace([0.01], [], [1.0, -1.0], 0, epd=1.0, field=0.0), conics=[0.0, 0.0])
    with pytest.raises(ValueError, match="sign is"):
        concentric_two_mirror(0)
    assert isinstance(paul(-100.0, 0.5), MirrorSystem)
