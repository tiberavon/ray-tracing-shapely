"""
Python-specific module: tests of seems_from, where the light seems to come from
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
"""

import pytest

pytest.importorskip("pint")

from ray_tracing_shapely.blocks import BlockTypeError, BlockWarning, call_block
from ray_tracing_shapely.blocks.types import Trace


def _traced(*entries, density=20):
    made = [call_block(kind, inputs)["entry"] for kind, inputs in entries]
    return call_block("trace", {"scene": call_block("assemble", {"entries": made, "ray_density": density})["scene"]})["trace"]


def _seen(trace, **inputs):
    axis = call_block("axis", {"point": [0, 0], "direction": [0, 1]})["axis"]
    return call_block("seems_from", {"trace": trace, "axis": axis, "seen_from": "9 mm", "width": "1 mm", **inputs})


def _point(x=0.0):
    return ("PointSource", {"position": [x, 0.001], "name": "point"})


@pytest.mark.validation
def test_a_bare_point_seems_to_be_where_it_is():
    read = _seen(_traced(_point(0.3)))
    assert read["middle"] == pytest.approx(0.3, abs=1e-6) and read["wide"] < 0.01 and read["nearest"] == pytest.approx(0.001, abs=1e-6)
    assert read["inside"] == 1.0 and read["seen"] == pytest.approx(120 / 360, abs=0.005)
    assert sum(p["light"] for p in read["parts"][7:9]) == pytest.approx(10)       # at the edge of two of the ten


@pytest.mark.validation
def test_plus_is_to_the_right_of_the_light_whichever_way_it_goes():
    axis = call_block("axis", {"point": [0, 0], "direction": [0, -1]})["axis"]      # down: its right is -x
    read = call_block("seems_from", {"trace": _traced(_point(0.3)), "axis": axis, "seen_from": "9 mm", "width": "1 mm"})
    assert read["middle"] == pytest.approx(-0.3, abs=1e-3)


@pytest.mark.validation
def test_behind_a_lens_it_seems_to_be_at_the_lens_s_picture_of_it():
    lens = ("IdealLens", {"p1": [-9, 4], "p2": [9, 4], "focalLength": "8 mm"})      # 4 mm from it: 8 mm back, twice as big
    read = _seen(_traced(_point(0.3), lens), angle="30 deg")
    assert read["nearest"] == pytest.approx(-4.0, abs=0.01)
    assert _seen(_traced(_point(0.3), lens), angle="30 deg", at="-4 mm")["middle"] == pytest.approx(0.6, abs=0.01)


@pytest.mark.validation
def test_parallel_light_seems_to_come_from_far_away_and_an_eye_sees_what_passes_it():
    trace = _traced(("Beam", {"p1": [2, 0], "p2": [-2, 0]}))
    read = _seen(trace, width="4 mm")
    assert read["nearest"] is None and read["wide"] == pytest.approx(4.0, abs=0.02) and read["seen"] == pytest.approx(1.0)
    assert _seen(trace, width="4 mm", eye="1 mm")["seen"] == pytest.approx(0.25, abs=0.02)


@pytest.mark.validation
def test_through_a_shell_mixer_a_point_seems_as_wide_as_the_lamp():
    shell = ("ShellMixer", {"e1": [-0.5, 0], "e2": [0.5, 0], "p0": [0, 2], "q0": [0, 2.6], "blend_width": "0.01 mm", "partial_reflect": False})
    read = _seen(_traced(_point(0.3), shell))
    assert read["inside"] > 0.9 and abs(read["middle"]) < 0.06 and read["wide"] == pytest.approx(1.0, abs=0.15)


def test_what_cannot_be_seen_is_said():
    trace = _traced(_point())
    for inputs, why in (({"at": "9 mm"}, "further along"), ({"width": "0 mm"}, "width is positive"), ({"eye": "0 mm"}, "eye is positive"),
                        ({"angle": "90 deg"}, "between 0 and 90"), ({"parts": 0}, "from 1 to")):
        with pytest.raises(BlockTypeError, match=why):
            _seen(trace, **inputs)
    with pytest.raises(BlockTypeError, match="keeps no rays"):
        _seen(Trace(trace.scene, trace.readings, None, trace.folder))
    with pytest.warns(BlockWarning, match="no light passes the eye"):
        none = _seen(_traced(("Beam", {"p1": [-2, 0], "p2": [2, 0]})))
    assert none["inside"] == none["seen"] == 0.0 and none["middle"] is None
