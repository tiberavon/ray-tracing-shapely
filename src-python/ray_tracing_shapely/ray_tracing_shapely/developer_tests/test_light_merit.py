"""
Python-specific module: test the light merit, the optimiser on light and the thin-lens zoom (C-LIGHT-06, C-LIGHT-07)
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

What is checked here, small and exact: the share inside a beam and a spot, and each ray's weight inside that gives it; an even disc is even and a peaked one
is not; the soft edge is between the hard counts; the optimiser finds a known best and never returns worse than
its start, returns the best design it scored, and a bounded local search keeps to its box without leaving a ridge
for a lower plateau; the ray matrix of one thin lens keeps C = −1/f wherever it is; one lens behind collimated light is
refused, with its reason; two lenses lay out a small zoom on an ideal gate; a spot read past a train of lenses is
read that much nearer, and a layout on spots reads each position past its own length, every lens its own rim.

What the notebook `52_p4_design_on_light` asserts: the TIR cup's zoom, thin and with real conic lenses.
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis.light_merit import (
    LightDesignError, LightMerit, at_length, light_zoom_layout, one_lens_cannot_zoom, optimise_on_light,
    ray_matrix, ring_powers, thin_trace, unevenness)
from ray_tracing_shapely.analysis.plane_light import PlaneLight


def _beam(angles_deg, power=None):
    t = np.radians(np.asarray(angles_deg, float))
    d = np.c_[np.sin(t), np.zeros_like(t), np.cos(t)]
    return d, np.ones(len(t)) if power is None else np.asarray(power, float)


def test_the_share_inside_a_beam_and_a_spot():
    d, w = _beam([0, 2, 4, 6, 8, 12])
    v = LightMerit(half_angle_deg=5, evenness_weight=0)(None, d, w)
    assert v.share == pytest.approx(3 / 6)
    ok = np.array([True, True, False, True, True, True])
    assert LightMerit(half_angle_deg=5, evenness_weight=0)(None, d, w, ok).share == pytest.approx(2 / 6)
    # a spot of 10 mm at 100 mm: a ray from the axis at 5 deg lands at 8.7 mm, at 6 deg at 10.5 mm
    p = np.zeros((6, 2))
    s = LightMerit(spot_radius_mm=10, distances_mm=(100,), evenness_weight=0)(p, d, w)
    assert s.share == pytest.approx(3 / 6)


def test_each_rays_weight_inside_gives_the_share():
    d, w = _beam([0, 2, 4, 6, 8, 12, 170])          # the last goes backwards: it counts 0
    beam = LightMerit(half_angle_deg=5, evenness_weight=0)
    assert beam.inside(None, d).tolist() == [[1, 1, 1, 0, 0, 0, 0]]
    p = np.zeros((7, 2))
    spot = LightMerit(spot_radius_mm=10, distances_mm=(100, 50), evenness_weight=0, softness=1.0)
    rows = spot.inside(p, d)
    assert rows.shape == (2, 7) and rows[:, -1].tolist() == [0, 0]
    assert (rows @ w / w.sum()).mean() == pytest.approx(spot(p, d, w).share)


def test_an_even_disc_is_even_and_a_peaked_one_is_not():
    rng = np.random.default_rng(3)
    r = np.sqrt(rng.random(80_000))
    w = np.ones_like(r)
    assert unevenness(r, w, 1.0) < 0.03
    assert unevenness(r, w * (1 - r), 1.0) > 0.4
    rings = ring_powers(r, w, 1.0, rings=4)
    assert np.allclose(rings / rings.mean(), 1, atol=0.03)


def test_the_soft_edge_is_between_the_hard_counts():
    d, w = _beam(np.linspace(0, 10, 101))
    hard = LightMerit(half_angle_deg=5, evenness_weight=0)(None, d, w).share
    soft = LightMerit(half_angle_deg=5, evenness_weight=0, softness=0.5)(None, d, w).share
    assert LightMerit(half_angle_deg=4.5, evenness_weight=0)(None, d, w).share < soft
    assert soft < LightMerit(half_angle_deg=5.5, evenness_weight=0)(None, d, w).share
    assert soft == pytest.approx(hard, abs=0.03)


def test_the_optimiser_finds_a_known_best_and_never_returns_worse():
    r = optimise_on_light(lambda x: -float(((x - 2.0) ** 2).sum()), [0.0, 0.0])
    assert np.allclose(r.x, 2.0, atol=1e-3) and not r.kept_start
    g = optimise_on_light(lambda x: -float(((x - 2.0) ** 2).sum()), [0.0, 0.0], [(-5, 5), (-5, 5)],
                          method="global", maxiter=30)
    assert np.allclose(g.x, 2.0, atol=0.05)
    # a score whose start is its best: the start comes back, said so
    kept = optimise_on_light(lambda x: 1.0 if np.allclose(x, 0) else 0.0, [0.0])
    assert kept.value >= kept.start_value == 1.0
    with pytest.raises(LightDesignError):
        optimise_on_light(lambda x: 0.0, [0.0], method="global")


def test_a_bounded_local_search_never_leaves_a_ridge_for_a_lower_plateau():
    # a ridge at x = 0 with refused designs on both sides, a lower plateau beyond; y free. A line search over the
    # bounded interval stepped from the ridge to the plateau and ended at 0.5; the best is 1.0 at (0, 1)
    seen = []

    def score(p):
        x, y = p
        if x < -0.05 or 0.06 < x < 0.5:
            v = -2000.0
        else:
            v = (1.0 - x * x if x <= 0.06 else 0.5 - 0.01 * (x - 5.0) ** 2) - (y - 1.0) ** 2
        seen.append(v)
        return v

    r = optimise_on_light(score, [0.0, 0.0], [(-1.0, 10.0), (-3.0, 3.0)], method="local", maxfev=400)
    assert r.value == pytest.approx(1.0, abs=1e-6) and np.allclose(r.x, (0.0, 1.0), atol=1e-3)
    assert r.value == max(seen)                                   # the best design scored is the one returned
    inside = optimise_on_light(lambda x: float(x[0]), [0.5], [(0.0, 1.0)], method="local")
    assert inside.value <= 1.0 and 0.0 <= inside.x[0] <= 1.0       # the box holds: no score asked outside it


def test_one_thin_lens_keeps_its_c_wherever_it_is():
    for gap in (5.0, 20.0, 60.0):
        m = ray_matrix([(40.0, gap)])
        assert m[1, 0] == pytest.approx(-1 / 40)
        assert m[1, 1] == pytest.approx(1 - gap / 40)
    x, u, ok = thin_trace(np.array([[1.0, 0.0], [20.0, 0.0]]), np.zeros((2, 2)), [(40.0, 0.0)], 10.0)
    assert u[0, 0] == pytest.approx(-1 / 40) and list(ok) == [True, False]


def test_one_lens_behind_collimated_light_is_refused_with_its_reason():
    light = PlaneLight.ideal_gate(10.0, 3.0, rays=4000)
    reason = one_lens_cannot_zoom(light, (5, 20))
    assert reason and "C = −1/f" in reason
    with pytest.raises(LightDesignError, match="cannot zoom"):
        light_zoom_layout(light, (5, 20), (1,), lens_radius=15, max_length=70)
    assert one_lens_cannot_zoom(PlaneLight.ideal_gate(10.0, 30.0, rays=4000), (5, 20)) is None


def test_two_lenses_lay_out_a_small_zoom():
    light = PlaneLight.ideal_gate(8.0, 3.0, rays=1500, seed=2)
    z = light_zoom_layout(light, (6, 15), (1, -1), lens_radius=15, max_length=70, rays=1500, maxiter=15,
                          popsize=8)
    assert z.focal_lengths[0] > 0 > z.focal_lengths[1]
    assert min(z.shares) > 0.6
    assert all(math.isfinite(c) for c in z.C)


def test_a_layout_on_spots_reads_each_past_its_own_length():
    spot = LightMerit(spot_radius_mm=50.0, distances_mm=(1000.0, 2000.0), evenness_weight=0.0)
    assert at_length(spot, 100.0).distances_mm == (900.0, 1900.0)
    beam = LightMerit(half_angle_deg=5.0)
    assert at_length(beam, 100.0) is beam
    with pytest.raises(LightDesignError, match="positive"):
        at_length(spot, 1000.0)
    # one ray at 20 mm passes a rim of 25 mm and not one of 15 mm: one rim per lens
    _, _, ok = thin_trace(np.array([[20.0, 0.0]]), np.zeros((1, 2)), [(50.0, 1.0), (-50.0, 1.0)], (25.0, 15.0))
    assert not ok[0]
    with pytest.raises(LightDesignError, match="one per lens"):
        thin_trace(np.zeros((1, 2)), np.zeros((1, 2)), [(50.0, 1.0)], (25.0, 15.0))
    light = PlaneLight.ideal_gate(8.0, 2.0, rays=1200, seed=3)
    targets = (LightMerit(spot_radius_mm=60.0, distances_mm=(1500.0,), evenness_weight=0.0),
               LightMerit(spot_radius_mm=60.0, distances_mm=(3000.0,), evenness_weight=0.0))
    z = light_zoom_layout(light, (), (-1, 1), lens_radius=(12.0, 20.0), max_length=90, rays=1200, maxiter=10,
                          popsize=6, targets=targets)
    assert z.targets == targets and z.beams_deg == ()
    for t, g, share in zip(targets, z.gaps, z.shares):         # each position read at its distance less its length
        at, u, ok = thin_trace(light.points, light.slopes, list(zip(z.focal_lengths, g)), (12.0, 20.0))
        d = np.c_[u, np.ones(len(u))]
        d /= np.linalg.norm(d, axis=1)[:, None]
        assert share == pytest.approx(at_length(t, float(sum(g)))(at, d, light.power, ok).share, abs=1e-12)
    with pytest.raises(LightDesignError, match="not both"):
        light_zoom_layout(light, (5,), (-1, 1), lens_radius=12, max_length=90, targets=targets)

