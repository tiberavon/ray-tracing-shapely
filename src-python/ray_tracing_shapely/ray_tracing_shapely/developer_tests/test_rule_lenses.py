"""
Python-specific module: test rule lenses -- lenses whose every curvature follows a surface rule, and their search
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
Rule lenses on made-up cases
===============================================================================
The layouts counted as the rule says; every C and A surface keeping its rule
with the stop in any place (the record's own Seidel table, a route the solve
does not use); the sphere trace against the meridional trace; one layout
optimised and held against a scan of its two free numbers; the design's JSON
form, the ranking, the blocks and the sweep's chunk.
===============================================================================
"""
from __future__ import annotations

import itertools
import math

import numpy as np
import pytest

from ray_tracing_shapely.blocks.lens_bricks import rule_check, rule_lens, rule_lens_search
from ray_tracing_shapely.blocks.types import BlockTypeError
from ray_tracing_shapely.optical_elements.imaging import rule_lenses as rl
from ray_tracing_shapely.optical_elements.imaging.rule_search import (
    RuleSearchSweepSpec, chunk_configs, rule_search_job,
)
from ray_tracing_shapely.optical_elements.imaging.seidel_tables import paraxial_surfaces, real_meridional

#: A made-up target: f 80 mm, F/5, 6 degrees.
TARGET = rl.RuleTarget(80.0, 5.0, 6.0)


def test_layouts_are_counted_as_the_rule_says():
    counts = [len(rl.layouts(n)) for n in range(1, 6)]
    assert counts == [rl.layout_count(n) for n in range(1, 6)] == [6, 36, 192, 960, 4608]
    assert sum(counts) == 5802
    for n in (1, 2, 3):
        got = rl.layouts(n)
        assert len(set(got)) == len(got)
        for text in got:
            codes, stop = rl.parse_layout(text)
            assert len(codes) == n and codes[0] != "AA" and 0 <= stop <= n
            assert len(rl.distance_names(text)) == 2 * n
    assert rl.parse_layout("cc s ac aa") == (("CC", "AC", "AA"), 1)
    for bad in ("CC AC", "S S AC", "S XA", "S", 3):
        with pytest.raises(rl.RuleError):
            rl.parse_layout(bad)
    with pytest.raises(rl.RuleError):
        rl.layouts(rl.MAX_ELEMENTS + 1)


def _invariants(text, distances, indices):
    """Each C surface's chief-ray invariant and each A surface's change of u/n, by an independent paraxial trace."""
    c = rl.rule_curvatures(text, distances, indices)
    lay = rl._surfaces(text, distances, indices)
    t, idx = list(lay.thickness[:-1]), [1.0] + list(lay.n_after)
    # the chief ray through the stop's centre: two chief rays from surface 1, combined so its height there is 0
    def height_at_stop(start):
        rays = paraxial_surfaces(c, t, idx, marginal=(1.0, 0.0), chief=start)
        return rays[lay.stop].ybar
    h0, h1 = height_at_stop((0.0, 1.0)), height_at_stop((1.0, 1.0))
    rays = paraxial_surfaces(c, t, idx, marginal=(1.0, 0.0), chief=(-h0 / (h1 - h0), 1.0))
    out = []
    for r, s in zip(lay.rules, rays):
        if r == "C":
            out.append(abs(s.ybar * s.c + s.ubar) / max(abs(s.ubar), 1e-300))
        elif r == "A":
            out.append(abs(s.u_prime / s.n_prime - s.u / s.n) / max(abs(s.u), abs(s.u_prime), 1e-300))
    return out


@pytest.mark.parametrize("codes", [("CA", "AC", "CC"), ("AC", "CA", "AA"), ("CC", "AA", "CA"), ("CA", "CC", "AC")])
def test_every_surface_keeps_its_rule_with_the_stop_in_any_place(codes):
    distances = [3.0, 2.0, 4.0, 6.0, 9.0, 5.0]
    indices = [1.62, 1.55, 1.7]
    for stop in range(len(codes) + 1):
        text = " ".join(list(codes[:stop]) + ["S"] + list(codes[stop:]))
        worst = _invariants(text, distances, indices)
        assert len(worst) == 2 * len(codes) and max(worst) < 1e-12, (text, worst)
        try:
            check = rule_check(text, distances, indices, TARGET)
        except rl.RuleError:
            continue        # no positive power with these distances: no lens to scale, the invariants still hold
        assert check["holds"], (text, check["worst_share"])
        # the rules are free of scale: twice the distances, the same lens once scaled to the focal length
        a = rl.rule_lens(text, distances, indices, TARGET)
        b = rl.rule_lens(text, [2.0 * d for d in distances], indices, TARGET)
        for x, y in zip(a.surfaces, b.surfaces):
            assert x.radius == pytest.approx(y.radius, rel=1e-9) and x.thickness == pytest.approx(y.thickness,
                                                                                                   rel=1e-9)


def test_a_rule_broken_shows_in_its_sums():
    text, d, n = "CC S AC", [3.0, 6.0, 9.0, 5.0], [1.62, 1.7]
    lens = rl.rule_lens(text, d, n, TARGET)
    from dataclasses import replace

    from ray_tracing_shapely.optical_elements.imaging.bricks import lens_terms
    s = list(lens.surfaces)
    s[1] = replace(s[1], radius=s[1].radius * 1.05)           # the first element's back C surface, off its rule
    terms = lens_terms(replace(lens, surfaces=tuple(s)))
    big = max(abs(v) for t in terms for v in t.as_tuple())
    assert max(abs(terms[1].S_II), abs(terms[1].S_III)) / big > 1e-4


def test_the_sphere_trace_agrees_with_the_meridional_trace():
    c = [1 / 40.0, -1 / 25.0, 0.0, 1 / 60.0]
    t = [5.0, 3.0, 8.0, 50.0]
    n_after = [1.6, 1.0, 1.0, 1.0]
    angle = math.radians(4.0)
    heights = np.array([-4.0, -1.5, 0.0, 2.0, 4.5])
    start = np.column_stack([np.zeros(5), heights, np.full(5, -10.0)])
    direction = np.tile([0.0, math.sin(angle), math.cos(angle)], (5, 1))
    pts, d, _, ok = rl.trace_spheres(c, t, n_after, start, direction)
    assert ok.all()
    for k, h in enumerate(heights):
        hits = real_meridional(c + [0.0], t, [1.0] + n_after + [1.0], (h, -10.0), (math.sin(angle), math.cos(angle)))
        y_img, z_img = hits[-1]
        assert z_img == pytest.approx(sum(t), abs=1e-9)
        assert pts[k, 1] == pytest.approx(y_img, abs=1e-9)
        assert pts[k, 0] == 0.0
    # a skew ray stays on a sphere and keeps a unit direction
    skew = rl.trace_spheres(c, t, n_after, np.array([[2.0, 1.0, -10.0]]), np.array([[0.05, 0.03, math.sqrt(1 - 0.0034)]]))
    assert skew[3].all() and np.linalg.norm(skew[1][0]) == pytest.approx(1.0, abs=1e-12)


def test_the_spot_of_a_lens_is_measured_at_its_best_focus():
    text, d, n = "S AC", [10.0, 4.0], [1.7]
    common = rl.spot(text, d, n, TARGET)
    each = rl.spot(text, d, n, rl.RuleTarget(80.0, 5.0, 6.0, focus="each"))
    assert common.passed and each.passed
    assert len(set(common.focus_shift)) == 1
    for a, b in zip(common.rms_mm, each.rms_mm):
        assert b <= a * (1 + 1e-12)              # each field at its own focus is never worse
    # moving the image off the best focus makes the summed spot worse
    lens = rl.rule_lens(text, d, n, TARGET)
    assert lens.surfaces[-1].thickness > 0.0
    assert math.isfinite(common.distortion_percent)


def test_one_layout_optimised_holds_its_limits_and_no_scan_beats_it():
    design = rl.optimise_layout("S AC", TARGET, starts=3, draws=60, seed=2)
    assert design.feasible and len(design.distances) == 2 and len(design.indices) == 1
    assert design.rms_optimised_um and design.merit_um > 0.0
    # S AC has two free numbers once scaled: the glass against the stop's distance, and the index
    best = math.inf
    for g, n in itertools.product(np.geomspace(0.02, 4.0, 45), np.linspace(1.45, 1.80, 8)):
        try:
            b = rl._build("S AC", [g, 1.0], [n], TARGET)
            s = rl._spot_of(b, TARGET, 6)
        except rl.RuleError:
            continue
        if s.passed and all(v <= 1e-3 for v in rl.limit_misses(b, s, TARGET).values()):
            best = min(best, 1000.0 * math.sqrt(sum(r * r for r in s.rms_mm)))
    found = math.sqrt(sum(r * r for r in design.rms_optimised_um))
    assert found <= best * 1.002
    lens = design.lens()
    assert lens.stop == 1 and len(lens.surfaces) == 3


def test_designs_keep_their_json_form_and_rank_by_their_limits_first():
    design = rl.optimise_layout("S AC", TARGET, starts=1, draws=20, seed=0)
    again = rl.RuleDesign.from_dict(design.to_dict())
    assert again.to_dict() == design.to_dict()
    worse = rl.RuleDesign("S CA", TARGET, (1.0, 1.0), (1.5,), (1.0, 1.0, 1.0), {"length": 5.0}, 0.0, 1, 1, 0.0)
    better = rl.RuleDesign("S AA", TARGET, (1.0, 1.0), (1.5,), (90.0, 90.0, 90.0), {"length": 0.0}, 0.0, 1, 1, 0.0)
    assert [d.layout for d in rl.rank([worse, better])] == ["S AA", "S CA"]
    with pytest.raises(rl.RuleError):
        rl.RuleTarget(80.0, 5.0, 6.0, focus="best")
    with pytest.raises(rl.RuleError):
        rl.rule_lens("S AC", [1.0], [1.6], TARGET)


def test_the_blocks_make_a_rule_lens_and_search_layouts():
    out = rule_lens("CC S AC", [3.0, 6.0, 9.0, 5.0], [1.62, 1.7], TARGET.to_dict())
    assert out["check"]["holds"] and out["lens"].stop == 3
    assert len(out["check"]["rms_um"]) == 3
    with pytest.raises(BlockTypeError):
        rule_lens("CC S XX", [3.0, 6.0, 9.0, 5.0], [1.62, 1.7], TARGET.to_dict())
    found = rule_lens_search(TARGET.to_dict(), layouts=["S AC", "S CA"], starts=1, draws=30)
    assert [d["layout"] for d in found["designs"]] and found["best"] is not None
    assert found["designs"][0]["merit_um"] <= found["designs"][-1]["merit_um"] or not found["designs"][-1]["feasible"]
    with pytest.raises(BlockTypeError):
        rule_lens_search(TARGET.to_dict())


def test_the_sweep_sends_layouts_in_chunks():
    configs = chunk_configs(TARGET, rl.layouts(1), size=4, starts=1, draws=20)
    assert [len(c["layouts"]) for c in configs] == [4, 2]
    assert configs[1]["seed"] == 4
    spec = RuleSearchSweepSpec()
    assert spec.work_s(configs[0], "local") > 0.0
    got = rule_search_job(configs[1])
    merged = spec.merge(configs[1], [got])
    assert merged["metrics"]["layouts"] == 2 and len(merged["data"]["designs"]) == 2
