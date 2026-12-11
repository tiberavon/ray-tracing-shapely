"""
Python-specific module: test ground glass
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
`GroundGlass` scatters the light that meets it
===============================================================================
- the rays that leave: how many, where to, and how bright; nothing is lost;
- the light sent back leaves at the mirror's angle;
- one-sided, the other side is clear;
- a share of the light outside 0 to 1 is refused.
===============================================================================
"""

import math

import pytest

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.single_ray import SingleRay
from ray_tracing_shapely.core.simulator import Simulator
from ray_tracing_shapely.optical_elements.ground_glass import GroundGlass


def _leaving(heading_deg=0.0, **glass):
    """A ray to the origin of a glass on the y axis: (angle in degrees, brightness) of those leaving."""
    scene = Scene()
    scene.min_brightness_exp = 6
    c, s = math.cos(math.radians(heading_deg)), math.sin(math.radians(heading_deg))
    scene.add_object(SingleRay(scene, {"p1": {"x": -10 * c, "y": -10 * s}, "p2": {"x": 0, "y": 0}, "brightness": 1}))
    scene.add_object(GroundGlass(scene, {"p1": {"x": 0, "y": -5}, "p2": {"x": 0, "y": 5}, **glass}))
    first, *rest = Simulator(scene, max_rays=100).run()
    assert abs(first.p2["x"]) < 1e-9 and abs(first.p2["y"]) < 1e-9
    return first.total_brightness, sorted(
        (math.degrees(math.atan2(r.p2["y"] - r.p1["y"], r.p2["x"] - r.p1["x"])) % 360, r.total_brightness)
        for r in rest)


def test_the_light_is_shared_evenly_over_the_cone_and_none_is_lost():
    whole, rays = _leaving(100.0 - 90, scatter_rays=5, scatter_angle=30)
    assert [a for a, _ in rays] == pytest.approx([10, 25, 40, 340, 355])
    assert [b for _, b in rays] == pytest.approx([whole / 5] * 5)


@pytest.mark.parametrize("heading", [20.0, 200.0])
def test_the_light_sent_back_leaves_at_the_mirror_s_angle(heading):
    whole, rays = _leaving(heading, scatter_rays=1, reflection_fraction=0.3)
    assert dict((round(a, 6), round(b / whole, 6)) for a, b in rays) == {heading: 0.7, 180 - heading + (
        360 if heading > 180 else 0): 0.3}


def test_pseudorandom_rays_stay_in_the_cone_and_are_the_same_every_time():
    whole, rays = _leaving(180.0, scatter_rays=20, scatter_angle=15, scatter_mode="pseudorandom")
    assert len(rays) == 20 and all(165 <= a <= 195 for a, _ in rays)
    assert sum(b for _, b in rays) == pytest.approx(whole)
    assert _leaving(180.0, scatter_rays=20, scatter_angle=15, scatter_mode="pseudorandom")[1] == rays


def test_one_sided_the_other_side_is_clear():
    counts = [len(_leaving(h, scatter_rays=5, two_sided=False)[1]) for h in (0.0, 180.0)]
    assert sorted(counts) == [1, 5]


@pytest.mark.parametrize("share", [-0.1, 1.5])
def test_a_share_sent_back_outside_0_to_1_is_refused(share):
    with pytest.raises(ValueError, match="from 0 to 1"):
        GroundGlass(Scene(), {"reflection_fraction": share})
