"""
Python-specific module: test interaction type labels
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
INTERACTION TYPE LABELS -- objects that change a ray in place
===============================================================================

An object that changes the incident ray in place, rather than returning new
rays, is labelled 'reflect' by the simulator unless it names the change
itself. A ray through an ideal lens or across a detector is not a
reflection: code that filters reflections out would lose it.
===============================================================================
"""

import pytest

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.glass.ideal_lens import IdealLens
from ray_tracing_shapely.core.scene_objs.light_source.single_ray import SingleRay
from ray_tracing_shapely.core.scene_objs.mirror.ideal_mirror import IdealMirror
from ray_tracing_shapely.core.scene_objs.mirror.mirror import Mirror
from ray_tracing_shapely.core.scene_objs.other.detector import Detector
from ray_tracing_shapely.core.simulator import Simulator
from ray_tracing_shapely.optical_elements.sensors.photodetector import Photodetector


def _after(cls, **params):
    """One ray along y = 1 onto a vertical object at x = 0: the label and direction of the segment after it."""
    scene = Scene()
    scene.add_object(cls(scene, {"p1": {"x": 0, "y": -3}, "p2": {"x": 0, "y": 3}, **params}))
    scene.add_object(SingleRay(scene, {"p1": {"x": -5, "y": 1}, "p2": {"x": -4, "y": 1}}))
    first, *rest = Simulator(scene, max_rays=20).run()
    assert first.interaction_type == "source" and len(rest) == 1
    after = rest[0]
    return after.interaction_type, after.p2["x"] - after.p1["x"]


@pytest.mark.parametrize("cls, params, label, onward", [
    (IdealLens, {"focalLength": 2}, "refract", True),
    (Detector, {}, "transmit", True),
    (Photodetector, {"absorbs": False}, "transmit", True),
    (IdealMirror, {"focalLength": 2}, "reflect", False),
    (Mirror, {}, "reflect", False),
])
def test_in_place_change_is_labelled_by_what_happened(cls, params, label, onward):
    kind, dx = _after(cls, **params)
    assert kind == label
    assert (dx > 0) == onward
