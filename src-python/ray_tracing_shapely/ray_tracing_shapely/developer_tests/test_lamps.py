"""
Python-specific module: test lamps -- a flat and a round lamp, as scene objects and as blocks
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

import pytest

from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.blocks import BlockTypeError, call_block
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs import Beam
from ray_tracing_shapely.core.simulator import Simulator
from ray_tracing_shapely.optical_elements.sensors import RoundDetector
from ray_tracing_shapely.optical_elements.sources import FlatLamp, RoundLamp

ENDS = {"p1": {"x": 0, "y": -1}, "p2": {"x": 0, "y": 1}}
TUBE = {"center": {"x": 3, "y": 4}, "radius": 2}


def _rays(cls, data, density=1.0):
    scene = Scene()
    scene.ray_density = density
    lamp = cls(scene, data)
    lamp.name = "lamp"
    return lamp, lamp.on_simulation_start()["newRays"]


def _parts(ray):
    """Where a ray starts, its direction, its power."""
    return (ray.p1.x, ray.p1.y), (ray.p2.x - ray.p1.x, ray.p2.y - ray.p1.y), ray.brightness_s + ray.brightness_p


def test_a_flat_lamp_sends_a_lambertian_beam_s_rays():
    _, lamp = _rays(FlatLamp, ENDS)
    _, beam = _rays(Beam, {**ENDS, "emisAngle": 180, "lambert": True})
    assert len(lamp) > 100 and [_parts(r) for r in lamp] == [_parts(r) for r in beam]


@pytest.mark.validation
@pytest.mark.parametrize("random", [False, True])
def test_a_round_lamp_s_rays_start_on_it_go_outward_and_dim_by_the_cosine(random):
    lamp, rays = _rays(RoundLamp, {**TUBE, "random": random})
    full = max(_parts(r)[2] for r in rays)
    sides = set()
    for ray in rays:
        (x, y), (dx, dy), power = _parts(ray)
        ux, uy = (x - 3) / 2, (y - 4) / 2
        assert math.hypot(ux, uy) == pytest.approx(1) and math.hypot(dx, dy) == pytest.approx(1)
        cosine = ux * dx + uy * dy
        assert cosine > -1e-9 and power == pytest.approx(full * cosine, rel=1e-3, abs=1e-9)
        sides.add((ux > 0, uy > 0))
        assert ray.source_uuid == lamp.uuid and ray.source_label == "lamp"
    assert len(sides) == 4


def test_a_round_lamp_gives_the_light_of_a_flat_one_as_long_as_its_circumference():
    _, tube = _rays(RoundLamp, TUBE)
    _, flat = _rays(FlatLamp, {"p1": {"x": 0, "y": 0}, "p2": {"x": 4 * math.pi, "y": 0}})
    assert sum(_parts(r)[2] for r in tube) == pytest.approx(sum(_parts(r)[2] for r in flat))


@pytest.mark.validation
def test_a_round_lamp_shines_the_same_all_round():
    """All its light meets a round wall about it; each quarter takes a quarter."""
    scene = Scene()
    scene.ray_density = 2.0
    scene.add_object(RoundLamp(scene, {"center": {"x": 0, "y": 0}, "radius": 1, "name": "lamp"}))
    wall = RoundDetector(scene, {"center": {"x": 0, "y": 0}, "radius": 10, "absorbingSide": -1, "irradMap": True,
                                 "binSize": 5 * math.pi})
    scene.add_object(wall)
    sent = sum(_parts(r)[2] for r in scene.objs[0].on_simulation_start()["newRays"])
    Simulator(scene, max_rays=20000).run()
    assert wall.power == pytest.approx(sent, rel=1e-6)
    assert list(wall.bin_data)[:4] == pytest.approx([sent / 4] * 4, rel=0.05)


def test_scaled_it_gives_as_much_light():
    lamp = RoundLamp(Scene(), {**TUBE, "brightness": 0.5})
    lamp.scale(2.0)
    assert (lamp.radius, lamp.brightness, lamp.center) == (4.0, 0.25, {"x": 3, "y": 4})
    lamp.move(1, 1)
    assert lamp.center == {"x": 4, "y": 5}


def test_a_radius_below_zero_is_refused_and_of_zero_emits_nothing():
    with pytest.raises(ValueError, match="RoundLamp's radius"):
        RoundLamp(Scene(), {**TUBE, "radius": -1})
    assert _rays(RoundLamp, {**TUBE, "radius": 0})[1] == []


@pytest.mark.parametrize("cls, data", [(FlatLamp, {**ENDS, "emisAngle": 120.0}), (RoundLamp, {**TUBE, "brightness": 0.2})])
def test_it_is_saved_and_read_back(cls, data):
    scene = Scene()
    lamp = cls(scene, data)
    lamp.name = "lamp"
    scene.add_object(lamp)
    back = sf.scene_from_dict(sf.scene_to_dict(scene)).objs[0]
    assert type(back) is cls and back.serialize() == lamp.serialize() and back.lambert


# --- as blocks ----------------------------------------------------------------------------------------------------

def _object(kind, inputs, axis=None):
    return call_block(kind, inputs, {} if axis is None else {"axis": axis})["entry"]["object"]


def test_on_an_axis_a_flat_lamp_shines_along_it_and_a_round_one_s_middle_is_there():
    axis = call_block("axis", {"point": [0, 0], "direction": [0, 1]})["axis"]
    flat = _object("FlatLamp", {"along": "2 mm", "width": "6 mm"}, axis)
    assert flat == {"type": "FlatLamp", "p1": {"x": pytest.approx(3), "y": pytest.approx(2)},
                    "p2": {"x": pytest.approx(-3), "y": pytest.approx(2)}}
    assert _object("Beam", {"along": "2 mm", "width": "6 mm"}, axis) == {**flat, "type": "Beam"}
    tube = _object("RoundLamp", {"along": "2 mm", "radius": "5 mm"}, axis)
    assert tube["center"] == {"x": pytest.approx(0), "y": pytest.approx(2)} and tube["radius"] == 5.0


def test_the_block_s_refusals():
    with pytest.raises(BlockTypeError, match="radius"):
        _object("RoundLamp", {"center": [0, 0], "radius": "-1 mm"})
    with pytest.raises(BlockTypeError, match="say where it stands"):
        _object("FlatLamp", {})
    for angle in ("200 deg", "-10 deg"):
        with pytest.raises(BlockTypeError, match="emisAngle must be from 0 to 180"):
            _object("FlatLamp", {"p1": [0, 0], "p2": [1, 0], "emisAngle": angle})


# --- in milliwatts ------------------------------------------------------------------------------------------------

def _read(*entries, detector="near"):
    scene = call_block("assemble", {"entries": list(entries), "ray_density": 2})["scene"]
    return call_block("detector_reading", {"trace": call_block("trace", {"scene": scene})["trace"], "detector": detector})["reading"]


def _lamp(x, **inputs):
    """A lamp 2 long at x, shining up, and a screen that takes all its light."""
    lamp = call_block("FlatLamp", {"p1": [x - 1, 0], "p2": [x + 1, 0], "emisAngle": "60 deg", "name": f"lamp {x}", **inputs})
    # up: it shines to the right of the way from p1 to p2
    lamp["entry"]["object"].update(p1={"x": x + 1, "y": 0}, p2={"x": x - 1, "y": 0})
    return lamp["entry"]


SCREEN = {"object": {"type": "Detector", "p1": {"x": 5, "y": 1}, "p2": {"x": -5, "y": 1}}, "name": "near"}


def test_a_lamp_s_power_is_what_a_detector_reads():
    got = _read(_lamp(0, power="300 mW"), SCREEN)
    assert got["mW"] == pytest.approx(300.0) and got["share"] == pytest.approx(1.0)
    assert got["power"] == _read(_lamp(0), SCREEN)["power"]                         # its rays are as they were
    assert "mW" not in _read(_lamp(0), SCREEN)


@pytest.mark.parametrize("brightness", [0.5, 0.1])
def test_lamps_share_the_light_by_their_power(brightness):
    got = _read(_lamp(0, power="300 mW"), _lamp(100, power="100 mW", brightness=brightness), SCREEN)
    assert got["mW"] == pytest.approx(300.0) and got["share"] == pytest.approx(0.75)


def test_one_light_without_a_power_and_nothing_is_told_in_milliwatts():
    from ray_tracing_shapely.blocks import BlockWarning
    with pytest.warns(BlockWarning, match="some have none"):
        assert "mW" not in _read(_lamp(0, power="300 mW"), _lamp(100), SCREEN)


def test_a_power_is_saved_and_one_not_above_zero_refused():
    entry = _lamp(0, power="0.3 W")
    assert entry["object"]["power"] == pytest.approx(300.0)
    with pytest.raises(BlockTypeError, match="power must be above 0"):
        _lamp(0, power="0 mW")
