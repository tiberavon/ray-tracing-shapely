"""
Python-specific module: test the ideal mirror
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
The ideal mirror (`IdealMirror`): a thin mirror of focal length f
===============================================================================
- a ray parallel to the axis leaves through the focus (f > 0), or as if from
  the virtual focus behind the mirror (f < 0), from either side;
- a ray at the centre leaves as from a flat mirror;
- traced in a scene, it records its hit; scaled, its focal length scales;
- a wavelength filter lets through what it does not reflect.
===============================================================================
"""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from ray_tracing_shapely.core import geometry
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.single_ray import SingleRay
from ray_tracing_shapely.core.scene_objs.mirror.ideal_mirror import IdealMirror
from ray_tracing_shapely.core.simulator import Simulator


def _mirror(f, scene=None):
    """Along the x axis from -10 to 10: its axis is y, its centre the origin."""
    return IdealMirror(scene or Scene(), {"p1": {"x": -10.0, "y": 0.0}, "p2": {"x": 10.0, "y": 0.0},
                                          "focalLength": f})


def _out(mirror, start, hit):
    """The direction a ray from ``start`` to ``hit`` (on the mirror) leaves in, normalised."""
    ray = SimpleNamespace(p1=dict(zip("xy", start)), p2=dict(zip("xy", hit)))
    mirror.on_ray_incident(ray, 0, dict(zip("xy", hit)))
    assert (ray.p1["x"], ray.p1["y"]) == pytest.approx(hit, abs=1e-12)
    dx, dy = ray.p2["x"] - ray.p1["x"], ray.p2["y"] - ray.p1["y"]
    return dx / math.hypot(dx, dy), dy / math.hypot(dx, dy)


def _towards(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    return pytest.approx((dx / math.hypot(dx, dy), dy / math.hypot(dx, dy)), abs=1e-12)


@pytest.mark.parametrize("side", [1.0, -1.0])
def test_a_ray_parallel_to_the_axis_leaves_through_the_focus(side):
    m = _mirror(5.0)
    for x in (2.0, -3.0, 0.5):
        assert _out(m, (x, 10.0 * side), (x, 0.0)) == _towards((x, 0.0), (0.0, 5.0 * side))


@pytest.mark.parametrize("side", [1.0, -1.0])
def test_a_diverging_mirror_s_rays_seem_to_come_from_the_focus_behind_it(side):
    m = _mirror(-5.0)
    for x in (2.0, -3.0):
        assert _out(m, (x, 10.0 * side), (x, 0.0)) == _towards((0.0, -5.0 * side), (x, 0.0))


def test_a_ray_at_the_centre_leaves_as_from_a_flat_mirror():
    for f in (5.0, -5.0):
        assert _out(_mirror(f), (3.0, 10.0), (0.0, 0.0)) == _towards((0.0, 0.0), (-3.0, 10.0))


def test_traced_it_records_its_hit_and_scaled_its_focal_length_scales():
    scene = Scene()
    m = _mirror(5.0, scene)
    scene.add_object(m)
    scene.add_object(SingleRay(scene, {"p1": {"x": 2.0, "y": 10.0}, "p2": {"x": 2.0, "y": 9.0}}))
    sim = Simulator(scene, max_rays=10, record_surface_hits=True)
    sim.run()
    hit = next(s for s in sim.ray_segments if s.hit_surface_uuid == m._uuid)
    assert (hit.hit_point["x"], hit.hit_point["y"]) == pytest.approx((2.0, 0.0), abs=1e-12)
    assert abs(hit.hit_normal["y"]) == pytest.approx(1.0) and hit.incident_angle == pytest.approx(0.0, abs=1e-12)
    after = [s for s in sim.ray_segments if s.p1 == {"x": 2.0, "y": 0.0}]
    assert after and all(_towards((2.0, 0.0), (0.0, 5.0)) == (
        (s.p2["x"] - s.p1["x"]) / math.dist((s.p1["x"], s.p1["y"]), (s.p2["x"], s.p2["y"])),
        (s.p2["y"] - s.p1["y"]) / math.dist((s.p1["x"], s.p1["y"]), (s.p2["x"], s.p2["y"]))) for s in after)
    assert m.scale(2.0, geometry.point(0.0, 0.0)) and m.focalLength == 10.0 and m.p2["x"] == 20.0


def test_a_filter_lets_through_what_it_does_not_reflect():
    scene = Scene()
    scene.simulate_colors = True
    m = IdealMirror(scene, {"p1": {"x": -10.0, "y": 0.0}, "p2": {"x": 10.0, "y": 0.0}, "focalLength": 5.0,
                            "filter": True, "wavelength": 532, "bandwidth": 10})
    ray = SimpleNamespace(p1={"x": 2.0, "y": 10.0}, p2={"x": 2.0, "y": 9.0}, wavelength=532)
    assert m.check_ray_intersects(ray) is not None
    ray.wavelength = 650
    assert m.check_ray_intersects(ray) is None
