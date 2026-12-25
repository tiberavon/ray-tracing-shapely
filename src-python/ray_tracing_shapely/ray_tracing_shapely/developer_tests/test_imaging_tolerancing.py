"""
Python-specific module: test imaging tolerancing -- RSS sums, error budgets, Newton rings and a Monte Carlo's yield: functional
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
Tolerancing arithmetic: it works
===============================================================================
Functional tests on numbers worked by hand: the RSS of a 3-4-5 triangle, an
error budget and what is left of it, a ring count and its radius each way, the
small-sag estimate of a ring, a thin lens's focal shift, the trials rule and a
yield; the sag error of a radius error against the exact sag, the √N rule, a
budget in proportions and a tolerance moved between shares, the neutral point;
a glass's centring axis, the wavefront per unit figure error, the nearest test plate. A real lens toleranced (Sasián, chapter 10) is in the notebook
`notebooks/46_lens_evaluation_and_systems/46_p3_tolerancing`.
===============================================================================
"""
import math

import pytest

from ray_tracing_shapely.optical_elements.imaging import (TEST_WAVELENGTH_UM, budget_remainder, budget_total,
                                                          combined, criterion_statistics, error_budget,
                                                          focal_shift_from_index, neutral_point, per_item,
                                                          radius_to_rings, rescale_tolerance, rings_to_radius, rss,
                                                          sag_error, share_within, trials_for, centring_axis,
                                                          nearest_test_plate, wavefront_per_sag)


def test_rss_and_the_criterion_statistics():
    assert rss([3.0, 4.0]) == pytest.approx(5.0)
    st = criterion_statistics(0.3, [0.01, 0.02], [0.03, 0.04])
    assert st == pytest.approx({"mean": 0.33, "sigma": 0.05})
    with pytest.raises(ValueError, match="one mean change"):
        criterion_statistics(0.3, [0.01], [0.03, 0.04])


def test_a_budget_and_what_is_left_of_it():
    total = budget_total(0.03, 0.04, 0.05)
    assert total == pytest.approx(math.sqrt(0.005))
    assert budget_remainder(total, 0.03, 0.04) == pytest.approx(0.05)
    assert budget_remainder(0.05, 0.03, 0.04) == pytest.approx(0.0, abs=1e-8)
    with pytest.raises(ValueError, match="exceed the budget"):
        budget_remainder(0.04, 0.03, 0.04)


@pytest.mark.parametrize("radius", [50.0, -50.0, 200.0])
def test_rings_and_radius_each_way(radius):
    h, rings = 12.5, 2.5
    dr = rings_to_radius(radius, h, rings)
    assert radius_to_rings(radius, h, dr) == pytest.approx(rings, rel=1e-10)
    assert abs(radius + dr) < abs(radius)                       # more rings: a deeper, more curved surface
    small = -math.copysign(1.0, radius) * 2.0 * radius ** 2 * rings * TEST_WAVELENGTH_UM * 1e-3 / 2.0 / h ** 2
    assert dr == pytest.approx(small, rel=0.05)                  # the small-sag estimate is close
    assert rings_to_radius(radius, h, -rings) == pytest.approx(-dr, rel=0.01)


def test_a_ring_by_hand_and_the_refusals():
    r, h = 100.0, 10.0
    sag = r - math.sqrt(r * r - h * h)
    deeper = 0.6328e-3 / 2.0                                   # one ring of sag at the edge
    r1 = (h * h + (sag + deeper) ** 2) / (2.0 * (sag + deeper))
    assert radius_to_rings(r, h, r1 - r) == pytest.approx(1.0, rel=1e-9)
    with pytest.raises(ValueError, match="plane"):
        radius_to_rings(math.inf, h, 1.0)
    with pytest.raises(ValueError, match="does not reach"):
        radius_to_rings(5.0, h, 0.1)


def test_focal_shift_trials_and_yield():
    assert focal_shift_from_index(100.0, 1.5, 0.001) == pytest.approx(-0.2)
    with pytest.raises(ValueError, match="no power"):
        focal_shift_from_index(100.0, 1.0, 0.001)
    assert trials_for(5) == 100 and trials_for(30) == 900
    assert share_within([1.0, 1.05, 1.1, 1.3], 1.0, 0.10) == pytest.approx(0.75)
    with pytest.raises(ValueError, match="no values"):
        share_within([], 1.0, 0.1)


def test_sag_error_is_the_small_sag_limit():
    d, r, dr = 20.0, 200.0, 0.5           # a made-up shallow surface
    h = d / 2.0
    exact = (r + dr - math.sqrt((r + dr) ** 2 - h * h)) - (r - math.sqrt(r * r - h * h))
    assert sag_error(d, r, dr) == pytest.approx(-exact, rel=0.01)
    assert sag_error(d, 2 * r, dr) == pytest.approx(sag_error(d, r, dr) / 4.0)
    with pytest.raises(ValueError, match="zero radius"):
        sag_error(d, 0.0, dr)


def test_root_n_rule_and_budgets():
    assert combined(1.0, 4) == pytest.approx(2.0) and per_item(2.0, 4) == pytest.approx(1.0)
    assert per_item(combined(0.3, 7), 7) == pytest.approx(0.3)
    shares = error_budget(0.5, [3.0, 4.0])
    assert shares == pytest.approx([0.3, 0.4]) and rss(shares) == pytest.approx(0.5)
    assert error_budget(0.3, [1.0] * 9) == pytest.approx([0.1] * 9)
    assert rescale_tolerance(2.0, 0.1, 0.05) == pytest.approx(1.0)
    with pytest.raises(ValueError, match="at least one"):
        per_item(1.0, 0)
    with pytest.raises(ValueError, match="all proportions are zero"):
        error_budget(1.0, [0.0, 0.0])
    with pytest.raises(ValueError, match="zero or more"):
        error_budget(1.0, [1.0, -1.0])


def test_neutral_point_cancels_the_coma():
    a, b = 0.8, -2.4                     # coma per mm of decenter, per radian of tilt
    big_l = neutral_point(a, b)
    theta = 1e-3
    assert a * (big_l * theta) + b * theta == pytest.approx(0.0, abs=1e-15)
    with pytest.raises(ValueError, match="no neutral point"):
        neutral_point(0.0, b)


def test_centring_axis_through_the_two_centres():
    # a meniscus r1 = 20, r2 = 14, t = 8: centres at z = 20 and z = 22, 2 mm apart; the second decentred by 0.01
    a = centring_axis(20.0, 14.0, 8.0, 0.01)
    assert a.centre_distance == pytest.approx(2.0)
    assert a.tilt == pytest.approx(math.atan(0.005))
    # the line through (0, 20) and (0.01, 22), at z = 0
    assert a.offset == pytest.approx(0.0 - 0.01 / 2.0 * 20.0)
    # a biconvex lens's centres far apart: the same decentre hardly moves the axis
    assert abs(centring_axis(50.0, -50.0, 5.0, 0.01).offset) < abs(a.offset) / 10
    assert centring_axis(math.inf, -50.0, 5.0, 0.01) == (0.0, 0.01, math.inf)
    assert centring_axis(50.0, math.inf, 5.0, 0.01) == (0.0, 0.0, math.inf)
    with pytest.raises(ValueError, match="monocentric"):
        centring_axis(20.0, 12.0, 8.0, 0.01)
    with pytest.raises(ValueError, match="plane"):
        centring_axis(math.inf, math.inf, 5.0, 0.01)


def test_wavefront_per_sag():
    assert wavefront_per_sag(1.0, 1.5) == pytest.approx(0.5)
    assert wavefront_per_sag(1.6, 1.0) == pytest.approx(0.6)
    assert wavefront_per_sag(1.0, mirror=True) == 2.0
    assert wavefront_per_sag(1.5, mirror=True) == 3.0


def test_nearest_test_plate():
    plates = [18.0, 20.0, 25.0, math.inf]
    p = nearest_test_plate(-19.5, plates)
    assert p.radius == -20.0 and p.change == pytest.approx(0.5 / 19.5) and p.rings is None
    assert nearest_test_plate(3000.0, plates).radius == math.inf
    # by rings: the plate's ring count is radius_to_rings of the change
    q = nearest_test_plate(19.5, plates, 5.0)
    assert q.radius == 20.0 and q.rings == pytest.approx(radius_to_rings(19.5, 5.0, 0.5))
    flat = nearest_test_plate(3000.0, plates, 5.0)
    sag = 3000.0 - math.sqrt(3000.0 ** 2 - 25.0)
    assert flat.radius == math.inf and flat.rings == pytest.approx(-sag / (TEST_WAVELENGTH_UM * 1e-3 / 2.0))
    with pytest.raises(ValueError, match="plane"):
        nearest_test_plate(math.inf, plates)
    with pytest.raises(ValueError, match="no test plates"):
        nearest_test_plate(20.0, [])
    with pytest.raises(ValueError, match="positive"):
        nearest_test_plate(20.0, [-20.0])
    with pytest.raises(ValueError, match="reaches"):
        nearest_test_plate(20.0, [4.0], 5.0)
