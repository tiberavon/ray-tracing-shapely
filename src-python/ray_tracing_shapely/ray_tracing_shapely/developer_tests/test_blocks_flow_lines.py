"""
Python-specific module: test block flow lines -- the light's vectors and flow lines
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

from ray_tracing_shapely.analysis.vector_flux import LambertianSegments, vector_flux
from ray_tracing_shapely.blocks import BlockTypeError, BlockWarning, call_block

AXIS = call_block("axis", {"point": [0, 0], "direction": [0, 1]})["axis"]


def _trace(kind, width, density, *more, **inputs):
    light = call_block(kind, {"width": f"{width} mm", "name": "light", **inputs}, {"axis": AXIS})["entry"]
    scene = call_block("assemble", {"entries": [light, *more], "ray_density": density})["scene"]
    return call_block("trace", {"scene": scene})["trace"]


def _field(trace, **inputs):
    return call_block("flow_lines", {"trace": trace, "start": "0 mm", "end": "10 mm", "width": "12 mm", **inputs}, {"axis": AXIS})


@pytest.mark.validation
def test_a_parallel_beam_s_lines_are_straight_and_evenly_spaced():
    found = _field(_trace("Beam", 10, 20), lines=5)
    assert found["between"] == pytest.approx(0.2)                                      # a fifth of the light
    assert sorted(line[0][1] for line in found["lines"]) == pytest.approx([-4, -2, 0, 2, 4], abs=0.1)
    for line in found["lines"]:
        assert all(t == pytest.approx(line[0][1]) for _, t in line) and line[-1][0] == pytest.approx(10)
    inside = [v for v in found["vectors"] if abs(v["across"]) < 4]
    assert inside and all((v["forward"], v["left"]) == pytest.approx((0.1, 0.0), abs=0.006) for v in inside)      # 1 over 10 mm


@pytest.mark.validation
def test_a_lamp_s_lines_are_hyperbolas_about_its_ends():
    """A flat Lambertian lamp's flow lines are the hyperbolas with its ends as foci (Chaves 4.5)."""
    found = _field(_trace("FlatLamp", 2, 6, power="100 mW"), lines=10, end="5 mm", width="8 mm")
    assert found["between"] == pytest.approx(10.0)
    for line in found["lines"]:
        off = [abs(math.hypot(s, t - 1) - math.hypot(s, t + 1)) for s, t in line if s > 0.5]
        assert off and off == pytest.approx([off[0]] * len(off), abs=0.06)


@pytest.mark.validation
def test_the_vectors_are_the_lamp_s_vector_flux():
    lamp = LambertianSegments([((-1.0, 0.0), (1.0, 0.0))])
    found = _field(_trace("FlatLamp", 2, 7), lines=0, vectors=10, end="5 mm", width="4 mm")
    assert found["lines"] == []
    there = [v for v in found["vectors"] if v["along"] > 2]
    assert len(there) > 20
    for v in there:                                                                  # all the light is 4, the lamp's etendue
        jx, jy = vector_flux(lamp, (-v["across"], v["along"]))
        assert (v["forward"], -v["left"]) == pytest.approx((jy / 4.0, jx / 4.0), abs=0.02)


@pytest.mark.validation
def test_lines_stop_where_the_light_is_taken_out():
    stop = call_block("Blocker", {"width": "20 mm", "along": "6 mm", "name": "stop"}, {"axis": AXIS})["entry"]
    found = _field(_trace("Beam", 10, 20, stop), lines=5)
    assert len(found["lines"]) == 5 and all(5.9 < line[-1][0] <= 6.0 for line in found["lines"])


def test_the_picture_s_layers_come_and_go():
    trace = _trace("Beam", 10, 5)
    full, bare = (_field(trace, **k)["picture"].svg for k in ({}, {"lines": 0, "vectors": 0, "strength": False}))
    for layer in ("field-strength", "field-lines", "field-arrows"):
        assert layer in full and layer not in bare


def test_what_it_refuses_and_warns_of():
    trace = _trace("Beam", 10, 5)
    for inputs, why in (({"end": "0 mm"}, "further along"), ({"width": "0 mm"}, "width"), ({"lines": 200}, "lines is from 0"),
                        ({"size": 10}, "50 pixels")):
        with pytest.raises(BlockTypeError, match=why):
            _field(trace, **inputs)
    with pytest.warns(BlockWarning, match="no light goes along the axis"):
        _field(trace, start="-10 mm", end="-1 mm")
