"""
Python-specific module: test vertex hits -- a ray meeting a glass outline at a vertex is traced where the outline is smooth or nearly so, and counted where it is a corner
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
KW-CORE-06: rays at outline vertices
===============================================================================
Upstream absorbs every hit within EDGE_DETECTION_THRESHOLD of a glass vertex,
and the translation dropped the flag saying so: designed rays aimed at the
points where edges join vanished without a count.

- a flat face split in two at the hit is the unsplit face;
- a polyline lens (a curve sampled at 41 points) traces every ray aimed at its
  vertices, each between its neighbours shifted to either side;
- two arcs joined smoothly trace a ray through the joint (upstream's arc test
  excluded an arc's own ends, so that ray crossed the glass untouched);
- a true corner still absorbs, and the absorption is counted, recorded with
  where and why, flagged on the segment, warned and set as the scene's warning.
===============================================================================
"""

import math
import warnings

import pytest

from ray_tracing_shapely.core.constants import VERTEX_KINK_MAX_DEG
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.glass.glass import Glass
from ray_tracing_shapely.core.scene_objs.light_source.single_ray import SingleRay
from ray_tracing_shapely.core.simulator import Simulator


def _glass(scene, path, n=1.5, name=None):
    g = Glass(scene)
    g.path = [dict(p, arc=p.get("arc", False)) for p in path]
    g.refIndex = n
    if name:
        g.name = name
    scene.add_object(g)
    return g


def _ray(scene, x, y, dx, dy):
    r = SingleRay(scene)
    r.p1 = {"x": x, "y": y}
    r.p2 = {"x": x + dx, "y": y + dy}
    scene.add_object(r)


def _run(scene):
    sim = Simulator(scene, max_rays=10000)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        segs = sim.run()
    return sim, segs, [w for w in caught if issubclass(w.category, RuntimeWarning)]


def _square(split):
    top = [{"x": 1, "y": 1}, {"x": 0, "y": 1}, {"x": -1, "y": 1}] if split else [{"x": 1, "y": 1}, {"x": -1, "y": 1}]
    return top + [{"x": -1, "y": -1}, {"x": 1, "y": -1}]


def test_a_flat_face_split_at_the_hit_is_the_unsplit_face():
    """The KW file's reproduction: a 2 x 2 square, one ray meeting its top at (0, 1)."""
    got = {}
    for split in (False, True):
        s = Scene()
        _glass(s, _square(split))
        _ray(s, -0.4, 3.0, 0.2, -1.0)
        sim, segs, warned = _run(s)
        got[split] = [(round(g.p1["x"], 9), round(g.p1["y"], 9)) for g in segs]
        assert sim.total_undefined_behavior == 0 and not warned
    assert got[True] == got[False] and len(got[True]) == 6
    assert sim.total_vertex_hits == 1


def _polyline_lens(scene):
    n, f, half = 1.5, 200, 50
    R = f * (n - 1)
    x0, yc, edge = 100, 150, 5
    sag = R - math.sqrt(R ** 2 - half ** 2)
    ys = [yc - half + i * (2 * half) / 40 for i in range(41)]
    curve = [{"x": x0 + R - math.sqrt(R ** 2 - (y - yc) ** 2), "y": y} for y in ys]
    xflat = x0 + sag + edge
    _glass(scene, curve + [{"x": xflat, "y": yc + half}, {"x": xflat, "y": yc - half}])
    return xflat


def _exit_direction(y, shift=0.0):
    s = Scene()
    xflat = _polyline_lens(s)
    _ray(s, 20.0, y + shift, 10.0, 0.0)
    sim, segs, warned = _run(s)
    out = [g for g in segs if g.p1["x"] > xflat - 1e-6 and g.p2["x"] > g.p1["x"]]     # not the reflection
    assert out, f"the ray at y = {y + shift} did not leave the lens"
    g = out[0]
    return math.atan2(g.p2["y"] - g.p1["y"], g.p2["x"] - g.p1["x"]), sim, warned


def test_a_polyline_lens_traces_the_rays_aimed_at_its_vertices():
    """The lens of the report: a plano-convex lens whose curved face is 41 sampled points; the rays
    parallel to the axis at y = 110, 130, 150, 170 meet it exactly at vertices (a kink of 1.4 degrees)."""
    for y in (110.0, 130.0, 150.0, 170.0):
        at, sim, warned = _exit_direction(y)
        assert sim.total_undefined_behavior == 0 and not warned and sim.total_vertex_hits >= 1
        below, above = _exit_direction(y, -1e-4)[0], _exit_direction(y, 1e-4)[0]
        assert min(below, above) - 1e-12 <= at <= max(below, above) + 1e-12    # between its neighbours'
        assert abs(at - 0.5 * (below + above)) < 0.1 * abs(above - below) + 1e-12


@pytest.mark.validation
def test_two_arcs_joined_smoothly_trace_a_ray_through_the_joint():
    """A disc of radius 1 drawn as two arcs joined at (-1, 0) and (1, 0): a ray along the axis meets both
    joints and goes straight through, its normal there continuous."""
    s = Scene()
    _glass(s, [{"x": 1, "y": 0}, {"x": 0, "y": 1, "arc": True}, {"x": -1, "y": 0}, {"x": 0, "y": -1, "arc": True}])
    _ray(s, -3.0, 0.0, 1.0, 0.0)
    sim, segs, warned = _run(s)
    assert sim.total_undefined_behavior == 0 and not warned
    kinks = [g.hit_vertex_kink_deg for g in segs if getattr(g, "hit_vertex_kink_deg", None) is not None]
    assert len(kinks) >= 2 and max(kinks) < 1e-3
    far = [g for g in segs if g.p1["x"] > 0.999]
    assert far and abs(far[0].p2["y"] - far[0].p1["y"]) < 1e-9          # straight on, along the axis


def test_a_corner_still_absorbs_and_is_counted_recorded_and_warned():
    s = Scene()
    _glass(s, _square(False), name="box")
    _ray(s, -2.0, 2.0, 1.0, -1.0)                                  # aimed at the corner (-1, 1)
    sim, segs, warned = _run(s)
    assert len(segs) == 1 and sim.total_undefined_behavior == 1 and sim.total_vertex_hits == 0
    ev = sim.undefined_behavior_events[0]
    assert ev["object"] == "box" and ev["object_type"] == "Glass"
    assert ev["point"] == pytest.approx((-1.0, 1.0), abs=1e-9)
    assert "corner" in ev["reason"] and ev["brightness"] > 0
    assert segs[0].caused_undefined_behavior
    assert len(warned) == 1 and "1 ray(s) absorbed" in str(warned[0].message) and "box (1)" in str(warned[0].message)
    assert s.warning and "corner" in s.warning
    assert VERTEX_KINK_MAX_DEG < 90.0


def test_the_counter_reaches_the_simulation_result():
    s = Scene()
    _glass(s, _square(False), name="box")
    _ray(s, -2.0, 2.0, 1.0, -1.0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        result = Simulator(s, max_rays=100).run_with_result(name="corner")
    assert result.undefined_behavior_count == 1 and result.undefined_behavior_events[0]["object"] == "box"
    assert result.vertex_hit_count == 0 and any("box" in w for w in result.warnings)
    from ray_tracing_shapely.analysis.simulation_result import describe_simulation_result
    for fmt in ("xml", "text"):
        assert "corner" in describe_simulation_result(result, format=fmt)
