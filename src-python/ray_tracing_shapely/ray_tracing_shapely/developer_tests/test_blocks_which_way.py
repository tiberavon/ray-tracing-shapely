"""
Python-specific module: tests of which_way, the light sorted by what it met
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

import math

import pytest

pytest.importorskip("pint")

from ray_tracing_shapely.blocks import BlockTypeError, call_block
from ray_tracing_shapely.blocks.types import Trace

BEAM = {"p1": [-5, -1], "p2": [-5, 1], "name": "beam"}
SLAB = {"path": [{"x": x, "y": y} for x, y in ((0, -5), (4, -5), (4, 5), (0, 5))], "refIndex": 1.5, "name": "slab"}


def _traced(*entries, floor=8):
    made = [call_block(kind, inputs)["entry"] for kind, inputs in entries]
    return call_block("trace", {"scene": call_block("assemble", {"entries": made, "ray_density": 10, "settings": {"min_brightness_exp": floor}})["scene"]})["trace"]


def _ways(trace, **inputs):
    return call_block("which_way", {"trace": trace, "rays": 2, **inputs})


def _screen(x):
    return ("Detector", {"p1": [x, -5], "p2": [x, 5], "name": "screen"})


def test_the_light_through_a_slab_is_sorted_by_its_reflections():
    trace = _traced(("Beam", BEAM), ("Glass", SLAB), _screen(8))
    read = _ways(trace, detector="screen")
    first, second = read["ways"][:2]
    assert first["way"] == "through slab ×2" and second["way"] == "through slab → weak reflection at slab ×2 → through slab"
    assert first["share"] == pytest.approx(0.96 ** 2) and second["share"] == pytest.approx(0.96 ** 2 * 0.04 ** 2)
    assert read["arrives"] == pytest.approx(trace.readings["screen"]["share"])
    assert sum(w["share"] for w in read["ways"]) == pytest.approx(read["arrives"])
    assert read["by_weak"] == pytest.approx(1 - 0.96 ** 2 / read["arrives"]) and read["by_mirror"] == 0.0


def test_total_reflection_and_mirrors_are_told_apart():
    prism = ("Glass", {"path": [{"x": x, "y": y} for x, y in ((-5, -5), (5, -5), (5, 5))], "refIndex": 1.5, "name": "prism"})
    ray = ("SingleRay", {"p1": [8, 0], "p2": [0, 0], "name": "ray"})
    below = ("Detector", {"p1": [-5, -8], "p2": [5, -8], "name": "screen"})
    read = _ways(_traced(ray, prism, below), detector="screen")
    assert read["ways"][0]["way"] == "through prism → total reflection at prism → through prism" and read["totally_reflected"] == 1.0
    mirror = ("Mirror", {"p1": [0, -5], "p2": [5, 5], "name": "mirror"})
    read = _ways(_traced(ray, mirror))
    assert read["ways"][0]["way"] == "mirror mirror → away" and read["by_mirror"] == 1.0 and read["totally_reflected"] == 0.0


def test_what_is_passed_through_is_named_and_a_detector_crossed_is_not():
    lens = ("IdealLens", {"p1": [2, -5], "p2": [2, 5], "focalLength": "50 mm", "name": "lens"})
    splitter = ("BeamSplitter", {"p1": [4, -5], "p2": [6, 5], "name": "half"})
    read = _ways(_traced(("Beam", BEAM), ("Detector", {"p1": [0, -5], "p2": [0, 5], "name": "first"}), lens, splitter, _screen(8)),
                 detector="screen")
    assert [w["way"] for w in read["ways"]] == ["through lens → through half"]
    assert read["ways"][0]["met"] == [{"kind": "through", "name": "lens"}, {"kind": "through", "name": "half"}]
    assert read["ways"][0]["share"] == pytest.approx(0.5)


@pytest.mark.validation
def test_without_a_detector_all_the_light_is_told_to_where_it_ends():
    read = _ways(_traced(("Beam", BEAM), ("Glass", SLAB), ("Blocker", {"p1": [8, -5], "p2": [8, 5], "name": "wall"})))
    by = {w["way"]: w["share"] for w in read["ways"]}
    assert by["through slab ×2 → ends at wall"] == pytest.approx(0.96 ** 2) and by["weak reflection at slab → away"] == pytest.approx(0.04)
    assert 0.98 < read["arrives"] <= 1.0 + 1e-9


def test_a_face_with_a_name_is_told_and_many_ways_are_told_together():
    rxi = ("RXIOpticDirect", {"r1": [-1, 0], "r2": [1, 0], "theta_deg": "7.8 deg", "name": "rxi"})
    trace = _traced(rxi, ("Beam", {"p1": [-7.6, 4.8], "p2": [7.6, 4.8]}), ("Photodetector", {"p1": [-1, 0], "p2": [1, 0], "name": "screen"}), floor=2)
    read = _ways(trace, detector="screen")
    assert [w["way"] for w in read["ways"][:2]] == [f"through rxi TOP → mirror rxi MB → {x} → through rxi CAV"
                                                for x in ("total reflection at rxi TOP", "mirror rxi MT")]
    assert _ways(trace, detector="screen", faces=False)["ways"][1]["way"] == "through rxi → mirror rxi ×2 → through rxi"
    one = _ways(trace, detector="screen", ways=1, rays=0)
    assert one["ways"][1]["way"] == "1 other way" and "<svg y=" not in one["picture"].svg
    assert "<svg y=" in read["picture"].svg


def test_light_straight_from_a_source_and_what_is_refused():
    trace = _traced(("Beam", BEAM), _screen(8))
    read = _ways(trace, detector="screen")
    assert read["ways"][0]["way"] == "straight" and math.isclose(read["arrives"], 1.0)
    for inputs, why in (({"detector": "nothing"}, "no detector named"), ({"ways": 0}, "from 1 to"), ({"rays": -1}, "0 or more"),
                        ({"height": 10}, "at least 50")):
        with pytest.raises(BlockTypeError, match=why):
            _ways(trace, **inputs)
    with pytest.raises(BlockTypeError, match="keeps no rays"):
        _ways(Trace(trace.scene, trace.readings, None, trace.folder))
