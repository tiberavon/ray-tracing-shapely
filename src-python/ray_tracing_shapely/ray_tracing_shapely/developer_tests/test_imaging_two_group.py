"""
Python-specific module: test imaging two group -- the first order of a lens of two thin groups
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
Telephoto, reverse telephoto, two positive groups
===============================================================================
Closed forms against thin-lens first-order optics, with the layouts of
Sasián's §8.4, §8.8 and §8.9: f = 100 at TTL 80; f = 100 with BFL 200; groups
of 200 and 300 mm giving 144 mm; Kidger's Petzval rule of thumb and the coma
that cancels its astigmatism, against the structural combination. The
structural combination is checked against Optiland in the bridge's tests.
===============================================================================
"""
import math

import pytest

from ray_tracing_shapely.optical_elements.imaging import (
    Structural, TwoGroup, astigmatism_free_coma, equal_groups, petzval_rule_of_thumb, reverse_telephoto,
    separation_for_focal_length, telephoto)


def test_telephoto_meets_its_track_and_cancels_petzval():
    fA, fB, d = telephoto(100.0, 80.0)
    g = TwoGroup(fA, fB, d, epd=25.0, half_field=6.2)
    assert fB == -fA
    assert fA == pytest.approx(50.0 * (1.0 + math.sqrt(0.2)), rel=1e-15)
    assert g.f == pytest.approx(100.0, rel=1e-13)
    assert g.d + g.bfl == pytest.approx(80.0, rel=1e-13)


def test_telephoto_short_root_is_stronger():
    long_ = telephoto(100.0, 80.0)
    short = telephoto(100.0, 80.0, long_front=False)
    assert abs(short[0]) < abs(long_[0]) and short[2] < long_[2]
    g = TwoGroup(*short, epd=25.0, half_field=6.2)
    assert g.f == pytest.approx(100.0, rel=1e-13)
    assert g.d + g.bfl == pytest.approx(80.0, rel=1e-13)


@pytest.mark.parametrize("ttl", [100.0, 120.0, 74.9])
def test_telephoto_refuses_what_two_opposite_groups_cannot_do(ttl):
    with pytest.raises(ValueError):
        telephoto(100.0, ttl)


def test_reverse_telephoto_back_focus_and_unit_magnification():
    fA, fB, d = reverse_telephoto(100.0, 200.0)
    assert (fA, fB, d) == (-100.0, 100.0, 100.0)
    g = TwoGroup(fA, fB, d, epd=25.0, half_field=12.0, stop=1)
    assert g.f == pytest.approx(100.0, rel=1e-15)
    assert g.bfl == pytest.approx(200.0, rel=1e-15)
    # The rear group images the front group's virtual focus at m = −1: its conjugate factor is 0.
    YA, YB = g.conjugate_factors()
    assert YA == 1.0   # an object at infinity
    assert YB == pytest.approx(0.0, abs=1e-15)
    with pytest.raises(ValueError):
        reverse_telephoto(100.0, 90.0)


def test_separation_for_the_petzval_layout():
    d = separation_for_focal_length(200.0, 300.0, 144.0)
    assert d == pytest.approx(250.0 / 3.0, rel=1e-15)
    assert TwoGroup(200.0, 300.0, d, epd=144.0 / 3.7, half_field=16.5).f == pytest.approx(144.0, rel=1e-14)


def test_rays_through_the_stop_and_the_invariant():
    g = TwoGroup(200.0, 300.0, 250.0 / 3.0, epd=40.0, half_field=10.0)
    (y1, u1), (y2, u2) = g.marginal()
    assert (y1, u1) == (20.0, -0.1)
    assert y2 == pytest.approx(20.0 - 250.0 / 30.0, rel=1e-15)
    assert u2 == pytest.approx(-20.0 / 144.0, rel=1e-14)   # the marginal ray reaches the axis at the focus
    t = math.tan(math.radians(10.0))
    assert g.chief() == [(0.0, t), (pytest.approx(250.0 / 3.0 * t, rel=1e-15), t)]
    assert g.K == pytest.approx(20.0 * t, rel=1e-15)
    # Stop at B: the chief ray crosses the axis there.
    h = TwoGroup(-100.0, 100.0, 100.0, epd=25.0, half_field=12.0, stop=1)
    (yb1, ub1), (yb2, _) = h.chief()
    assert yb2 == 0.0
    assert yb1 + 100.0 * (ub1 - yb1 / -100.0) == pytest.approx(0.0, abs=1e-13)


def test_a_stop_anywhere_agrees_with_a_stop_at_a_group():
    g = TwoGroup(200.0, 300.0, 83.3, epd=20.0, half_field=10.0)
    for stop, at in ((0, 0.0), (1, 83.3)):
        a, b = TwoGroup(200.0, 300.0, 83.3, epd=20.0, half_field=10.0, stop=stop), \
            TwoGroup(200.0, 300.0, 83.3, epd=20.0, half_field=10.0, stop_at=at)
        assert [v for r in a.chief() for v in r] == pytest.approx([v for r in b.chief() for v in r], rel=1e-14,
                                                                 abs=1e-14)
    # Between the groups the chief ray crosses the axis at the stop; in front, it reaches A off axis.
    s = 30.0
    (yb1, ub0), _ = TwoGroup(200.0, 300.0, 83.3, epd=20.0, half_field=10.0, stop_at=s).chief()
    assert yb1 + s * (ub0 - yb1 / 200.0) == pytest.approx(0.0, abs=1e-14)
    (yb1, ub0), _ = TwoGroup(200.0, 300.0, 83.3, epd=20.0, half_field=10.0, stop_at=-s).chief()
    assert yb1 == pytest.approx(s * ub0, rel=1e-15)
    assert g.stop_position == 0.0


def test_the_telecentric_stop_and_equal_groups():
    g = TwoGroup(10.0, 5.0, 5.0, epd=2.0, half_field=2.0)
    assert g.exit_chief_slope() == pytest.approx(0.0, abs=1e-15)   # f_B = d: the stop at A is telecentric
    fg = equal_groups(5.0, 2.82)
    t = TwoGroup(fg, fg, 2.82, epd=2.0, half_field=5.0).telecentric_stop()
    assert t.f == pytest.approx(5.0, rel=1e-13)
    assert t.stop_at < 0.0 and t.exit_chief_slope() == pytest.approx(0.0, abs=1e-15)
    with pytest.raises(ValueError, match="d < f"):
        equal_groups(5.0, 5.0)
    with pytest.raises(ValueError, match="behind group B"):
        TwoGroup(10.0, 5.0, 5.0, epd=2.0, half_field=2.0, stop_at=6.0)
    with pytest.raises(ValueError, match="group 0 or 1"):
        TwoGroup(10.0, 5.0, 5.0, epd=2.0, half_field=2.0, stop=2)


def test_the_petzval_rule_of_thumb_shares_the_deviation():
    fA, fB, d = petzval_rule_of_thumb(80.0)
    g = TwoGroup(fA, fB, d, epd=20.0, half_field=8.0)
    assert g.f == pytest.approx(80.0, rel=1e-13)
    (y1, _), (y2, _) = g.marginal()
    assert y1 / fA == pytest.approx(y2 / fB, rel=1e-13)
    with pytest.raises(ValueError):
        petzval_rule_of_thumb(-50.0)


def test_the_second_groups_coma_cancels_the_astigmatism():
    n = 1.6
    g = TwoGroup(*petzval_rule_of_thumb(80.0), epd=20.0, half_field=8.0, stop=0)
    (y1, _), (y2, _) = g.marginal()
    (_, _), (yb2, _) = g.chief()
    K = g.K
    s2b = astigmatism_free_coma(K, (1 / g.fA, 1 / g.fB), yb2 / y2)
    # each group free of spherical aberration, coma S_II = 0.5 K y^2 phi^2 sigma_II, equal and opposite
    sigma_b = s2b / (0.5 * K * y2 * y2 / g.fB ** 2)
    sigma_a = -s2b / (0.5 * K * y1 * y1 / g.fA ** 2)
    total = g.combine(Structural(0.0, sigma_a, 1.0, 1 / n, 0.0),
                      Structural(0.0, sigma_b, 1.0, 1 / n, 0.0)).seidel_sums(y_p=10.0, phi=1 / g.f, K=K)
    assert total.S_I == pytest.approx(0.0, abs=1e-15)
    assert total.S_II == pytest.approx(0.0, abs=1e-12)
    assert total.S_III == pytest.approx(0.0, abs=1e-12)
    assert total.S_IV == pytest.approx(K * K * (1 / g.fA + 1 / g.fB) / n, rel=1e-12)
    with pytest.raises(ValueError, match="at the stop"):
        astigmatism_free_coma(K, (0.01, 0.01), 0.0)
