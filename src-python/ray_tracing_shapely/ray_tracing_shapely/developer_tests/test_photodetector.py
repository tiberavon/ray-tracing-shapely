"""
Python-specific module: test photodetector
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
A Detector is a flux probe; a Photodetector reads the power it absorbs
===============================================================================
A Detector's power keeps the crossing's sign: one absorbing from its -1 side
reads light crossing that way as negative, which is how a line in a design tells
which way the light goes. A Photodetector, built on it, reads the light absorbed
on its front face as positive whichever way its line is drawn, ignores the other
face, refuses twoSided, and is found wherever detectors are. One that absorbs,
flat or round (RoundDetector), ends the light too.
===============================================================================
"""
import math

import pytest

from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.analysis.simulation_result import detector_hits_of
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.point_source import PointSource
from ray_tracing_shapely.core.scene_objs.light_source.single_ray import SingleRay
from ray_tracing_shapely.core.scene_objs.other.detector import Detector
from ray_tracing_shapely.optical_elements.sensors.photodetector import Photodetector
from ray_tracing_shapely.optical_elements.sensors.round_detector import RoundDetector
from ray_tracing_shapely.core.simulator import Simulator

# A ray along +x crosses a vertical line drawn downwards (p1 above p2): sign -1.
DOWN = {"p1": {"x": 100, "y": 50}, "p2": {"x": 100, "y": -50}, "irradMap": True, "binSize": 10}


def _trace(cls, brightness=0.7, **kw):
    scene = Scene()
    scene.add_object(SingleRay(scene, {"p1": {"x": 0, "y": 0}, "p2": {"x": 10, "y": 0}, "brightness": brightness}))
    det = cls(scene, {**DOWN, **kw})
    scene.add_object(det)
    Simulator(scene).run()
    return det


def test_a_detector_reads_the_crossing_direction_as_the_sign_of_its_power():
    det = _trace(Detector)                                  # two-sided, the default: signed flux
    assert det.power == pytest.approx(-0.7)
    assert det.get_hit_records()[0]["sign"] == -1
    assert sum(det.bin_data) == pytest.approx(-0.7)


def test_a_photodetector_reads_absorbed_power_whichever_way_its_line_is_drawn():
    det = _trace(Photodetector, absorbingSide=-1)
    assert det.power == pytest.approx(0.7)
    assert sum(det.bin_data) == pytest.approx(0.7) and min(det.bin_data) >= 0
    assert det.get_hit_records()[0]["sign"] == -1          # the record still says which way it crossed


def test_a_photodetector_ignores_light_on_its_back_face():
    det = _trace(Photodetector)                             # front +1; the ray crosses -1
    assert det.power == 0.0 and det.get_hit_records() == []


def test_a_photodetector_is_one_sided():
    with pytest.raises(ValueError, match="twoSided"):
        Photodetector(Scene(), {**DOWN, "twoSided": True})
    with pytest.raises(ValueError, match="absorbingSide"):
        Photodetector(Scene(), {**DOWN, "absorbingSide": 0})


def test_a_photodetector_is_found_where_detectors_are_and_saved_as_itself(tmp_path):
    scene = Scene()
    scene.add_object(SingleRay(scene, {"p1": {"x": 0, "y": 0}, "p2": {"x": 10, "y": 0}}))
    det = Photodetector(scene, {**DOWN, "absorbingSide": -1})
    det.name = "sensor"
    scene.add_object(det)
    Simulator(scene).run()
    assert len(detector_hits_of(scene)[det.uuid]) == 1
    loaded = sf.load_scene(sf.save_scene(scene, tmp_path / "s.scene.json"))
    again = loaded.get_object_by_name("sensor")
    assert type(again) is Photodetector and again.absorbingSide == -1


# --- one that absorbs --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("side, counted", [(-1, 0.7), (1, 0.0)])
def test_one_that_absorbs_ends_the_light_on_either_face_and_counts_its_front(side, counted):
    scene = Scene()
    scene.add_object(SingleRay(scene, {"p1": {"x": 0, "y": 0}, "p2": {"x": 10, "y": 0}, "brightness": 0.7}))
    det = Photodetector(scene, {**DOWN, "absorbingSide": side, "absorbs": True})
    beyond = Detector(scene, {"p1": {"x": 200, "y": -50}, "p2": {"x": 200, "y": 50}})
    scene.add_object(det)
    scene.add_object(beyond)
    segments = Simulator(scene, record_surface_hits=True).run()
    assert det.power == pytest.approx(counted) and beyond.power == 0.0
    assert len(segments) == 1 and segments[0].hit_surface_uuid == det.uuid
    assert segments[0].incident_angle == pytest.approx(0.0)


def _round(source, **kw):
    """A ray and a round detector of radius 5 about (100, 0): the detector and the segments."""
    scene = Scene()
    scene.add_object(SingleRay(scene, {**source, "brightness": 0.7}))
    det = RoundDetector(scene, {"center": {"x": 100, "y": 0}, "radius": 5, **kw})
    scene.add_object(det)
    return det, Simulator(scene).run()


DOWN_ON_TOP = {"p1": {"x": 100, "y": 50}, "p2": {"x": 100, "y": 40}}
FROM_INSIDE = {"p1": {"x": 100, "y": 0}, "p2": {"x": 99, "y": 0}}


@pytest.mark.parametrize("source, side, counted", [(DOWN_ON_TOP, 1, 0.7), (DOWN_ON_TOP, -1, 0.0),
                                                   (FROM_INSIDE, 1, 0.0), (FROM_INSIDE, -1, 0.7)])
def test_a_round_one_stops_light_on_either_face_and_counts_its_front(source, side, counted):
    det, segments = _round(source, absorbingSide=side)
    assert det.power == pytest.approx(counted) and len(segments) == 1


def test_a_round_one_is_measured_round_it_from_its_right():
    det, _ = _round(DOWN_ON_TOP, irradMap=True, binSize=1)
    hit, = det.get_hit_records()
    quarter = 0.5 * math.pi * 5
    assert hit["position"] == pytest.approx(quarter) and det.length == pytest.approx(4 * quarter)
    assert hit["incident_angle"] == pytest.approx(0.0, abs=1e-7)
    assert len(det.bin_data) == math.ceil(det.length) and det.bin_data[7] == pytest.approx(0.7)


@pytest.mark.validation
def test_a_round_one_takes_the_share_of_a_lamp_its_angle_is():
    scene = Scene()
    scene.add_object(PointSource(scene, {"x": 0, "y": 0, "brightness": 1.0}))
    det = RoundDetector(scene, {"center": {"x": 10, "y": 0}, "radius": 5})
    scene.add_object(det)
    scene.ray_density = 5.0
    result = Simulator(scene).run_with_result()
    emitted = sum(s.total_brightness for s in result.segments if s.parent_uuid is None)
    assert det.power / emitted == pytest.approx(1 / 6, abs=0.005)     # half-angle asin(1/2)


def test_a_round_one_moves_turns_and_is_saved(tmp_path):
    scene = Scene()
    det = RoundDetector(scene, {"center": {"x": 1, "y": 2}, "radius": 3})
    det.name = "tube"
    scene.add_object(det)
    det.move(1, 0)
    det.rotate(math.pi / 2, {"x": 0, "y": 0})
    assert (det.center["x"], det.center["y"], det.radius) == pytest.approx((-2, 2, 3))
    det.scale(2, {"x": 0, "y": 0})
    again = sf.load_scene(sf.save_scene(scene, tmp_path / "s.scene.json")).get_object_by_name("tube")
    assert type(again) is RoundDetector and again.radius == pytest.approx(6)
    assert (again.center["x"], again.center["y"]) == pytest.approx((-4, 4))
    with pytest.raises(ValueError, match="radius"):
        RoundDetector(scene, {"center": {"x": 0, "y": 0}, "radius": -1})
