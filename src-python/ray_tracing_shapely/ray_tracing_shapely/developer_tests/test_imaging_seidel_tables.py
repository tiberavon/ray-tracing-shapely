"""
Python-specific module: test imaging seidel tables -- per-surface Seidel terms, the aimed chief ray, the real meridional trace: functional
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
Seidel tables: it works
===============================================================================
Functional tests on made-up lenses:
- the per-surface terms add up to the sums;
- the aimed table is the paraxial one moved by its own stop shift, with S_I,
  S_IV and C_L unchanged;
- a stop at the first surface needs no aiming;
- the real trace focuses a paraboloid exactly and refracts by Snell's law;
- a steep ray meets a sphere beyond its equator (a hyper-hemisphere);
- a near object's chief ray is found by its slope;
- bad inputs are refused.
Textbook listings are read in the notebook
`notebooks/48_kidger_fundamental_optical_design/48_p1_seidel_tables`.
===============================================================================
"""
import math

import pytest

from ray_tracing_shapely.optical_elements.imaging.mirrors import trace
from ray_tracing_shapely.optical_elements.imaging.pupils import seidel_sums, seidel_terms
from ray_tracing_shapely.optical_elements.imaging.seidel_tables import (aimed_chief_start, paraxial_surfaces,
                                                                        real_meridional, seidel_table)

# a made-up air-spaced triplet, the stop behind the middle lens
C = [1 / 40.0, -1 / 300.0, -1 / 35.0, 1 / 42.0, 0.0, 1 / 600.0, -1 / 32.0]
T = [4.0, 9.0, 2.0, 1.5, 7.5, 4.5]
N = [1.0, 1.62, 1.0, 1.60, 1.0, 1.0, 1.62, 1.0]
DN = [0.0, 0.62 / 60.0, 0.0, 0.60 / 36.0, 0.0, 0.0, 0.62 / 60.0, 0.0]
STOP, FIELD, EPD = 4, 18.0, 20.0
FIELDS = ("S_I", "S_II", "S_III", "S_IV", "S_V", "C_L", "C_T")


def _values(s):
    return [getattr(s, f) for f in FIELDS]


def test_the_terms_add_up_to_the_sums():
    s = trace(C, T, N, STOP, field=math.tan(math.radians(FIELD)), epd=EPD)
    terms = seidel_terms(s, dn=DN[:-1], dn_prime=DN[1:])
    total = seidel_sums(s, dn=DN[:-1], dn_prime=DN[1:])
    for f in FIELDS:
        assert sum(getattr(t, f) for t in terms) == pytest.approx(getattr(total, f), abs=1e-15)


def test_the_aimed_table_is_a_stop_shift_of_the_paraxial_one():
    par = seidel_table(C, T, N, STOP, field=FIELD, epd=EPD, dn=DN)
    aim = seidel_table(C, T, N, STOP, field=FIELD, epd=EPD, dn=DN, aimed=True)
    assert aim.aimed and aim.stop_shift != 0.0
    moved = par.sums.stop_shifted(aim.stop_shift)
    assert _values(aim.sums) == pytest.approx(_values(moved), abs=1e-12)
    for f in ("S_I", "S_IV", "C_L"):                       # the chief ray does not enter these
        assert getattr(aim.sums, f) == pytest.approx(getattr(par.sums, f), abs=1e-15)
    assert any(abs(getattr(aim.sums, f) - getattr(par.sums, f)) > 1e-6 for f in ("S_II", "S_III", "S_V"))
    # the aimed chief ray crosses the real stop at its centre
    yb, ub = aimed_chief_start(C, T, N, STOP, field=FIELD)
    hit = real_meridional(C, T, N, (yb, 0.0), (ub, 1.0), last=STOP)[-1]
    assert hit[0] == pytest.approx(0.0, abs=1e-10)
    assert ub == pytest.approx(math.tan(math.radians(FIELD)))
    # a start given from elsewhere gives the same table
    given = seidel_table(C, T, N, STOP, field=FIELD, epd=EPD, dn=DN, chief=(yb, ub))
    assert _values(given.sums) == pytest.approx(_values(aim.sums), abs=1e-15)


def test_a_stop_at_the_first_surface_needs_no_aiming():
    par = seidel_table(C, T, N, 0, field=FIELD, epd=EPD, dn=DN)
    aim = seidel_table(C, T, N, 0, field=FIELD, epd=EPD, dn=DN, aimed=True)
    assert aim.stop_shift == pytest.approx(0.0, abs=1e-14)
    assert _values(aim.sums) == pytest.approx(_values(par.sums), abs=1e-14)


def test_the_real_trace_focuses_a_paraboloid_and_obeys_snell():
    r = -200.0                                             # concave mirror, focus 100 in front
    for h in (5.0, 30.0, 60.0):
        hits = real_meridional([1 / r, 0.0], [-100.0], [1.0, -1.0, -1.0], (h, -10.0), (0.0, 1.0),
                               conics=[-1.0, 0.0])
        assert hits[-1][0] == pytest.approx(0.0, abs=1e-9)
        assert hits[-1][1] == pytest.approx(-100.0, abs=1e-9)
    # a plane face into glass of index 1.5, then a plane back to air: the ray leaves parallel to itself
    a = math.radians(25.0)
    hits = real_meridional([0.0, 0.0, 0.0], [10.0, 10.0], [1.0, 1.5, 1.0, 1.0], (0.0, 0.0),
                           (math.sin(a), math.cos(a)))
    inside = math.asin(math.sin(a) / 1.5)
    assert hits[1][0] == pytest.approx(10.0 * math.tan(inside), rel=1e-12)
    assert hits[2][0] - hits[1][0] == pytest.approx(10.0 * math.tan(a), rel=1e-12)



def test_a_steep_ray_meets_a_sphere_beyond_its_equator():
    R, n = -1.0, 1.5                                 # glass to air; the point 2/3 of a radius beyond the centre
    centre = R
    for angle in (10.0, 45.0, 60.0, 75.0):
        a = math.radians(angle)
        (y, z), (y2, z2) = real_meridional([1 / R, 0.0], [1.0], [n, 1.0, 1.0], (0.0, centre + 2 * R / 3),
                                           (math.sin(a), math.cos(a)))
        assert math.hypot(y, z - centre) == pytest.approx(abs(R), abs=1e-12)
        assert z > centre + 2 * R / 3                # forward of the point
    assert z < centre                                # at 75 degrees: past the equator, on the far side

def test_a_near_object_chief_ray_is_found_by_its_slope():
    d, height = 1e-4, 8.0                                  # the object right at the first surface
    s = seidel_table(C, T, N, STOP, field=height, object_distance=d, object_slope=0.2, aimed=True)
    yb, ub = s.surfaces[0].ybar, s.surfaces[0].ubar
    assert yb == pytest.approx(height + d * ub, abs=1e-12)
    pt = (height, -d)
    assert real_meridional(C, T, N, pt, (ub, 1.0), last=STOP)[-1][0] == pytest.approx(0.0, abs=1e-9)


def test_paraxial_surfaces_from_given_starts():
    s = trace(C, T, N, STOP, field=0.1, epd=EPD)
    again = paraxial_surfaces(C, T, N, marginal=(s[0].y, s[0].u), chief=(s[0].ybar, s[0].ubar))
    for a, b in zip(s, again):
        assert (a.y, a.u, a.u_prime, a.ybar, a.ubar) == pytest.approx((b.y, b.u, b.u_prime, b.ybar, b.ubar))


def test_refusals():
    with pytest.raises(ValueError, match="not both"):
        seidel_table(C, T, N, STOP, field=FIELD, epd=EPD, aimed=True, chief=(0.0, 0.1))
    with pytest.raises(ValueError, match="thicknesses"):
        paraxial_surfaces(C, T[:-1], N, marginal=(1.0, 0.0), chief=(0.0, 0.1))
    with pytest.raises(ValueError, match="index changes"):
        seidel_table(C, T, N, STOP, field=FIELD, epd=EPD, dn=DN[:-1])
    with pytest.raises(ValueError, match="misses"):
        real_meridional([1 / 10.0], [], [1.0, 1.5], (20.0, -1.0), (0.0, 1.0))
    with pytest.raises(ValueError, match="does not enter"):
        aimed_chief_start(C, T, N, STOP, field=90.0)
    with pytest.raises(ValueError, match="outside"):
        aimed_chief_start(C, T, N, 9, field=5.0)
