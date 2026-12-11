"""
Python-specific module: tests of a layer on a face, the points of a curve, a dish by its receiver, and inputs renamed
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

from ray_tracing_shapely.blocks import BlockTypeError, call_block, get_block
from ray_tracing_shapely.graph import check_graph

PRISM = {"n_prism": 1.72, "n_sample_range": [1.30, 1.50], "measuring_surface_length": "20 mm", "name": "prism"}
RR = {"e1": [-10, 20], "e2": [10, 20], "r1": [-5, -20], "r2": [5, -20], "etendue": "10 mm", "seed_n_angle_deg": "303.3 deg",
      "seed_x_angle_deg": "42.7 deg", "name": "lens"}


def _corners(entry):
    return [(v["x"], v["y"]) for v in entry["object"]["path"]]


def test_a_layer_lies_on_the_whole_face_or_on_its_middle():
    prism = call_block("RefractometerPrism", PRISM)["entry"]
    layer = call_block("layer_on", {"entry": prism, "place": "measuring surface", "thickness": "4 mm", "refIndex": 1.33,
                                    "name": "water"})["entry"]
    assert layer["name"] == "water" and layer["object"]["refIndex"] == 1.33
    assert _corners(layer) == [(10, 5), (-10, 5), (-10, 9), (10, 9)]       # the face's own corners, then 4 mm above
    middle = call_block("layer_on", {"entry": prism, "place": "measuring surface", "thickness": "1 mm", "width": "6 mm"})["entry"]
    assert [v for xy in _corners(middle) for v in xy] == pytest.approx([3, 5, -3, 5, -3, 6, 3, 6])


def test_a_layer_follows_its_glass_turned_and_the_light_goes_into_it():
    axis = call_block("axis", {"point": [0, 0], "direction": [0, -1]})["axis"]
    prism = call_block("RefractometerPrism", {**PRISM, "axis": axis, "place": "measuring surface"})["entry"]
    face = call_block("places_of", {"entry": prism})["places"]["measuring surface"]
    layer = call_block("layer_on", {"entry": prism, "place": "measuring surface", "thickness": "2 mm"})["entry"]
    (ax, ay), (bx, by), (cx, cy), _ = _corners(layer)
    assert ((ax + bx) / 2, (ay + by) / 2) == pytest.approx(face["point"], abs=1e-9)
    assert math.dist((ax, ay), (bx, by)) == pytest.approx(face["width"])
    # out of the glass: against the way the light goes through the face, into it
    assert (cx - bx, cy - by) == pytest.approx([-2 * d for d in face["direction"]], abs=1e-9)


def test_a_layer_is_refused_where_there_is_no_flat_face():
    prism = call_block("RefractometerPrism", PRISM)["entry"]
    with pytest.raises(BlockTypeError, match="its places: entrance face"):
        call_block("layer_on", {"entry": prism, "place": "top", "thickness": "1 mm"})
    with pytest.raises(BlockTypeError, match="thickness must be positive"):
        call_block("layer_on", {"entry": prism, "place": "base", "thickness": "0 mm"})
    lens = call_block("SingletLens", {"radius_front": "50 mm", "radius_back": "-50 mm", "thickness": "6 mm",
                                      "semi_diameter": "10 mm"})["entry"]
    with pytest.raises(BlockTypeError, match="front is not a flat face"):
        call_block("layer_on", {"entry": lens, "place": "front", "thickness": "1 mm"})


def test_the_points_listed_are_those_an_edit_moves():
    lens = call_block("RRLens", RR)["entry"]
    listed = call_block("curve_points", {"entry": lens})
    assert {k: v["count"] for k, v in listed["points"].items()} == {"N": 50, "X": 50}
    was = listed["points"]["N"]["points"][27]
    assert was["index"] == 28 and math.hypot(*was["outward"]) == pytest.approx(1.0)
    edited = call_block("SculptedGlass", {"base": lens, "edits": [{"edge": "N", "index": 28, "kind": "position", "delta": 0.3}]})
    now = call_block("curve_points", {"entry": edited["entry"]})["points"]["N"]["points"][27]
    assert now["point"] == pytest.approx([p + 0.3 * n for p, n in zip(was["point"], was["outward"])], abs=1e-9)
    assert "<svg" in listed["picture"].svg and ">28<" in listed["picture"].svg


def test_a_glass_without_curves_has_no_points_to_list():
    with pytest.raises(BlockTypeError, match="no curve through points"):
        call_block("curve_points", {"entry": call_block("RefractometerPrism", PRISM)["entry"]})


@pytest.mark.parametrize("kind, rim", [("CECSecondary", "15 deg"), ("TERC", "30 deg"), ("TrumpetSecondary", "19.5 deg")])
def test_a_dish_is_given_its_receiver_and_works_out_its_angle(kind, rim):
    dish = {"aperture_width": "200 mm", "rim_angle_deg": rim}
    by_angle = call_block(kind, {**dish, "half_angle_deg": "1 deg"})["entry"]
    width = call_block("length_of", {"entry": by_angle, "which": "receiver_width"})["length"]
    by_width = call_block(kind, {**dish, "receiver_width": f"{width!r} mm"})["entry"]
    assert by_width["args"]["half_angle_deg"] == pytest.approx(1.0, abs=1e-12)
    assert call_block("angle_of", {"entry": by_width, "which": "half_angle"})["angle"] == pytest.approx(1.0, abs=1e-12)
    with pytest.raises(BlockTypeError, match="not both"):
        call_block(kind, {**dish, "receiver_width": "2 mm", "half_angle_deg": "1 deg"})
    with pytest.raises(BlockTypeError, match="cannot be made"):
        call_block(kind, {**dish, "receiver_width": "190 mm"})
    assert get_block(kind).needed(dish) == ["half_angle_deg"]


def test_one_name_for_one_thing_and_the_old_names_still_read():
    names = {k: {p.name for p in get_block(k).inputs} for k in ("DTIRCPrism", "RXConcentrator", "Trumpet", "ConicMirror")}
    assert "half_angle_deg" in names["DTIRCPrism"] and "theta_deg" not in names["DTIRCPrism"] | names["RXConcentrator"]
    assert "target_width" in names["Trumpet"] and "axis_direction" in names["ConicMirror"]
    rx = {"r1": [-0.5, 0], "r2": [0.5, 0]}
    new = call_block("RXConcentrator", {**rx, "half_angle_deg": "2 deg"})["entry"]
    assert call_block("RXConcentrator", {**rx, "theta_deg": "2 deg"})["entry"] == new
    assert new["args"]["theta_deg"] == 2.0                           # a scene file says what the constructor does
    with pytest.raises(BlockTypeError, match="are both given"):
        call_block("RXConcentrator", {**rx, "theta_deg": "2 deg", "half_angle_deg": "2 deg"})
    with pytest.raises(BlockTypeError, match="half_angle_deg must be in"):  # the constructor's refusal, in the block's words
        call_block("DTIRCPrism", {"half_angle_deg": "95 deg", "n": 1.5, "size": "30 mm"})
    doc = {"graph_version": 1, "nodes": [{"id": "t", "block": "Trumpet",
                                          "inputs": {"source_width": "20 mm", "receiver_width": "6 mm", "height": "30 mm"}}]}
    check_graph(doc)
    assert doc["nodes"][0]["inputs"] == {"target_width": "20 mm", "receiver_width": "6 mm", "height": "30 mm"}
