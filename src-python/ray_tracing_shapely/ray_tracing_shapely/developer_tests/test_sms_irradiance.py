"""
Python-specific module: test SMS irradiance lens -- a small source lights a wide target evenly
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
Small cases, each with its known answer
===============================================================================
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.blocks import BlockTypeError, call_block
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs import SingleRay
from ray_tracing_shapely.core.simulator import Simulator
from ray_tracing_shapely.optical_elements.prisms import SMSIrradianceLens

ARGS = {"source_width": 2.0, "receiver_width": 200.0, "receiver_distance": 200.0, "diameter": 25.0, "rim_height": 8.0}


def _leaving(x, at):
    """The ray from (x, 0) towards (at, rim_height): where it leaves as if from that height, and where it meets the target."""
    scene = Scene()
    lens = SMSIrradianceLens(scene, **ARGS)
    lens.partialReflect = False
    scene.add_object(lens)
    scene.add_object(SingleRay(scene, {"p1": {"x": x, "y": 0.0}, "p2": {"x": at, "y": 8.0}, "brightness": 1.0}))
    last = Simulator(scene, max_rays=20).run()[-1]
    run = (last.p2["x"] - last.p1["x"]) / (last.p2["y"] - last.p1["y"])
    return tuple(last.p1["x"] + run * (y - last.p1["y"]) for y in (8.0, 200.0))


@pytest.mark.validation
def test_each_target_point_is_lit_from_a_stretch_of_the_lens_as_wide_in_sines():
    """Its irradiance is the sines' difference between the two source edges' rays to it: the etendue over the target's width."""
    fans = [np.array(sorted((_leaving(edge, at) for at in np.linspace(-6, 6, 13)), key=lambda q: q[1])) for edge in (-1.0, 1.0)]
    want = SMSIrradianceLens(Scene(), **ARGS).etendue / 200.0
    for t in (-45.0, -20.0, 0.0, 20.0, 45.0):
        sines = [math.sin(math.atan2(t - np.interp(t, f[:, 1], f[:, 0]), 192.0)) for f in fans]
        assert abs(sines[0] - sines[1]) == pytest.approx(want, rel=0.02)


@pytest.mark.validation
def test_it_takes_the_light_its_width_and_height_say():
    lens = SMSIrradianceLens(Scene(), **ARGS)
    assert lens.light_taken == pytest.approx((math.hypot(13.5, 8.0) - math.hypot(11.5, 8.0)) / 2.0)      # Hottel's strings
    xs = [p["x"] for p in lens.path]
    assert (min(xs), max(xs)) == pytest.approx((-12.5, 12.5), abs=0.01)


def test_it_is_set_down_on_an_axis_by_its_source_and_saved():
    axis = call_block("axis", {"point": [10, 5], "direction": [1, 0]})["axis"]
    entry = call_block("SMSIrradianceLens", {k: f"{v} mm" for k, v in ARGS.items()}, {"axis": axis})["entry"]
    places = call_block("places_of", {"entry": entry})["places"]
    assert list(places) == ["source", "front", "back", "receiver"]
    scene = call_block("assemble", {"entries": [entry]})["scene"]
    lens = sf.scene_from_dict(sf.scene_to_dict(scene)).objs[0]
    assert min(p["x"] for p in lens.path) > 15.0 and (lens.path[0]["y"] + lens.path[-1]["y"]) / 2 < 40.0


def test_what_cannot_be_made_is_refused():
    with pytest.raises(ValueError, match="rim_height"):
        SMSIrradianceLens(Scene(), **{**ARGS, "rim_height": -1.0})
    with pytest.raises(BlockTypeError, match="Try another rim_height"):
        call_block("SMSIrradianceLens", {k: f"{v} mm" for k, v in {**ARGS, "rim_height": 1.0}.items()})
