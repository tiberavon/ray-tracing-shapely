"""
Python-specific module: tests of the blocks that take an element two ways, and refuse or warn of what makes none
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
import warnings

import pytest

pytest.importorskip("pint")

from ray_tracing_shapely.blocks import BlockTypeError, BlockWarning, call_block, get_block

ENDS = {"p1": [3, -10], "p2": [3, 10], "thickness": "6 mm"}


def _lens(**inputs):
    return call_block("SphericalLens", {**ENDS, **inputs})["entry"]["object"]["path"]


def test_a_spherical_lens_from_its_radii_is_the_one_from_its_points():
    sag = 50 - math.sqrt(50 ** 2 - 10 ** 2)
    points = [[sag, -10], [6 - sag, -10], [6, 0], [6 - sag, 10], [sag, 10], [0, 0]]
    made = _lens(radius_front="50 mm", radius_back="-50 mm")
    given = call_block("SphericalLens", {f"path_{k}": p for k, p in enumerate(points)})["entry"]["object"]["path"]
    for a, b in zip(made, given):
        assert (a["x"], a["y"], a.get("arc", False)) == (pytest.approx(b["x"]), pytest.approx(b["y"]), b.get("arc", False))


def test_a_face_with_no_radius_is_flat_and_ends_turned_round_turn_the_lens():
    flat = _lens(radius_front="50 mm")
    assert [flat[k]["x"] for k in (1, 2, 3)] == pytest.approx([6, 6, 6])
    turned = call_block("SphericalLens", {"p1": [3, 10], "p2": [3, -10], "thickness": "6 mm", "radius_front": "50 mm"})
    assert [turned["entry"]["object"]["path"][k]["x"] for k in (1, 2, 3)] == pytest.approx([0, 0, 0])


@pytest.mark.parametrize("inputs, why", [
    ({"radius_front": "5 mm"}, "less than half the lens's height"), ({"p2": [3, -10]}, "are one point"), ({"thickness": "0 mm"}, "above 0"),
    ({"thickness": "1 mm", "radius_front": "50 mm", "radius_back": "-50 mm"}, "thicker than 2.02 mm"),
    ({"path_0": [0, 0]}, "not both"), ({"thickness": None}, "thickness must be given")])
def test_a_spherical_lens_that_is_none_is_refused(inputs, why):
    with pytest.raises(BlockTypeError, match=why):
        _lens(**inputs)


def test_a_lens_half_said_and_the_two_ways_told():
    with pytest.raises(BlockTypeError, match="path_1.* must be given too"):
        call_block("SphericalLens", {"path_0": [0, 0]})
    block = get_block("SphericalLens")
    assert block.needed({}) == ["p1", "p2", "thickness"] and not block.needed({f"path_{k}": [0, k] for k in range(6)})


def test_a_periodic_koehler_lens_for_an_angle_is_the_one_of_far_points():
    common = {"p0": [1, 2], "pitch": "0.5 mm", "count": 4, "blend_width": "0.01 mm"}
    by_angle = call_block("PeriodicKohlerLens", {**common, "half_angle_deg": "10 deg"})["entry"]["args"]
    wide = 10000 * math.tan(math.radians(10))
    assert by_angle["e2"] == pytest.approx([1 + wide, 10002]) and by_angle["r1"] == pytest.approx([1 - wide, -9998])
    assert "half_angle_deg" not in by_angle
    for angle, why in (("95 deg", "between 0 and 90"), (None, "half_angle_deg must be given")):
        with pytest.raises(BlockTypeError, match=why):
            call_block("PeriodicKohlerLens", {**common, "half_angle_deg": angle})


@pytest.mark.parametrize("kind", ["IdealLens", "IdealMirror"])
def test_a_focal_length_of_zero_is_refused(kind):
    with pytest.raises(BlockTypeError, match="focalLength 0"):
        call_block(kind, {"p1": [0, 0], "p2": [0, 1], "focalLength": "0 mm"})


def test_a_mount_narrower_than_the_cavity_is_refused_by_name():
    with pytest.raises(BlockTypeError, match="mount_radius must be over 19.71"):
        call_block("TIRCollimator", {"mount_radius": "15 mm"})


def test_an_outline_that_crosses_itself_is_warned_of():
    bow = [{"x": x, "y": y} for x, y in ((0, 0), (10, 10), (10, 0), (0, 10))]
    with pytest.warns(BlockWarning, match="crosses itself near x = 5, y = 5 mm"):
        call_block("Glass", {"path": bow})
    rxi = {"r1": [-1, 0], "r2": [1, 0], "n_points": 3}                     # coarse: crosses at 7.5, not 7.8
    with pytest.warns(BlockWarning, match="RXIOpticDirect: its outline crosses itself"):
        call_block("RXIOpticDirect", {**rxi, "theta_deg": "7.5 deg"})
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        call_block("RXIOpticDirect", {**rxi, "theta_deg": "7.8 deg"})
