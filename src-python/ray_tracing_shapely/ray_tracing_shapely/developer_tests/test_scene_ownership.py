"""
Python-specific module: test that an object added to a scene belongs to it, and traces with its settings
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
KW-CORE-07: an object built in one scene and added to another
===============================================================================
An object reads its scene's settings while it traces: a glass keeps a partially reflected ray only above
its scene's brightness threshold. A glass built in one scene and added to another used the first scene's
threshold, so a trace that lowered the threshold on the scene it traced (`measured_field`'s traces keep
every ray) lost the dim rays at that glass: a singlet's power on a receiver 3.2e-4 low. `Scene.add_object`
now makes the object the scene's.
"""

from ray_tracing_shapely.analysis.measured_field import crossing_profile
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.optical_elements.lenses.singlet import SingletLens


def _power(own: bool) -> float:
    s = Scene()
    lens = SingletLens(s if own else Scene(), radius_front=60.0, radius_back=-60.0, thickness=8.0,
                       semi_diameter=12.0)
    s.add_object(lens)
    s.add_object(Beam(s, {"p1": {"x": -5.0, "y": -10.0}, "p2": {"x": -5.0, "y": 10.0}, "emisAngle": 0.0}))
    s.ray_density = 1.0
    assert lens.scene is s
    _, e = crossing_profile(s, (100.0, 20.0), (100.0, -20.0), 8, copy_scene=False)
    return float(e.sum())


def test_an_object_added_to_a_scene_traces_with_its_settings():
    assert _power(own=False) == _power(own=True)
