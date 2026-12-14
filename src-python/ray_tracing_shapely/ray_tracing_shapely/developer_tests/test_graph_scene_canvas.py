"""
Python-specific module: tests of the graph editor's scene canvas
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

The scene a graph makes, drawn as the scene builder draws it, and edited there: a drag becomes the node's own
inputs, so the graph stays the one record (`graph.scene_canvas`).
"""

import math

import pytest

pytest.importorskip("pint")

from ray_tracing_shapely.graph import GraphEditor  # noqa: E402

FAR = 1e3          # a press where nothing is drawn: the object is the one the page names (its drawing was hit)


def _cpc():
    e = GraphEditor(preview=True)
    for m in ({"type": "template", "name": "raytrace_2d"}, {"type": "choose", "id": "optic", "block": "CPC"},
              {"type": "choose", "id": "light", "block": "Beam"},
              {"type": "set", "id": "optic", "input": "receiver_width", "value": "2 mm"},
              {"type": "set", "id": "optic", "input": "half_angle_deg", "value": "30 deg"}):
        assert e.handle(m)["error"] is None
    return e


def _free():
    """A graph with no axis: a point source, a blocker and a detector placed by their positions."""
    e = GraphEditor(preview=True)
    for m in ({"type": "add", "block": "PointSource", "id": "lamp"},
              {"type": "set", "id": "lamp", "input": "position", "value": [0, 0]},
              {"type": "add", "block": "Blocker", "id": "stop"},
              {"type": "set", "id": "stop", "input": "p1", "value": [5, -1]},
              {"type": "set", "id": "stop", "input": "p2", "value": [5, 1]},
              {"type": "add", "block": "Detector", "id": "det"},
              {"type": "set", "id": "det", "input": "p1", "value": [10, -3]},
              {"type": "set", "id": "det", "input": "p2", "value": [10, 3]}):
        assert e.handle(m)["error"] is None, m
    return e


def _entry(e, nid):
    return e.preview.runner.outputs(nid)["entry"]


def _drag(e, x0, y0, x1, y1, **more):
    return e.handle({"type": "scene_drag", "x0": x0, "y0": y0, "x1": x1, "y1": y1, **more})


def test_the_scene_is_drawn_as_the_builder_draws_it_each_object_with_its_node():
    s = _cpc().state()
    scene = s["preview"]["scene"]
    assert "data-uuid" in scene["svg"] and scene["view"]["scale"] > 0
    nodes = {o["name"]: o["node"] for o in scene["objects"]}
    assert nodes == {"optic": "optic", "optic_left": "optic", "optic_right": "optic", "light": "light", "screen": "screen"}
    assert scene["axes"] == {"axis": "axis"}
    ends = {o["name"]: [h["key"] for h in o.get("handles", [])] for o in scene["objects"]}
    assert ends["screen"] == ["p1", "p2"] and ends["optic"] == []
    assert GraphEditor(preview=True).state()["preview"]["scene"] is None          # nothing to draw yet


def test_an_element_on_an_axis_dragged_moves_by_along_and_off_axis_in_one_undo():
    e = _cpc()
    doc, was = e.document(), _entry(e, "optic")["placement"]
    s = _drag(e, FAR, FAR, FAR + 0.3, FAR + 0.5, target="optic_right")
    assert s["error"] is None and s["selected"] == "optic"
    given = e.document()["nodes"]
    optic = next(n for n in given if n["id"] == "optic")["inputs"]
    assert optic["along"] == "0.3 mm" and optic["off_axis"] == "-0.5 mm"      # off_axis is to the right of the light
    now = _entry(e, "optic")["placement"]
    assert math.isclose(now["dx"] - was["dx"], 0.3) and math.isclose(now["dy"] - was["dy"], 0.5)
    assert "optic.along = 0.3 mm" in s["notice"]
    e.handle({"type": "undo"})
    assert e.document() == doc                                                 # one drag, one undo


def test_a_light_at_a_place_is_moved_along_from_it():
    e = _cpc()
    p1 = _entry(e, "light")["object"]["p1"]
    s = _drag(e, FAR, FAR, FAR - 0.5, FAR, target="light")
    assert s["error"] is None
    assert next(n for n in e.document()["nodes"] if n["id"] == "light")["inputs"]["along"] == "-0.49 mm"
    assert math.isclose(_entry(e, "light")["object"]["p1"]["x"], p1["x"] - 0.5)


def test_free_objects_move_by_their_positions_and_an_end_by_itself():
    e = _free()
    assert {o["name"]: o["node"] for o in e.state()["preview"]["scene"]["objects"]} == {   # named after their nodes
        "lamp": "lamp", "stop": "stop", "det": "det"}
    assert _drag(e, FAR, FAR, FAR + 1, FAR + 2, target="stop")["error"] is None
    stop = next(n for n in e.document()["nodes"] if n["id"] == "stop")["inputs"]
    assert stop["p1"] == [6, 1] and stop["p2"] == [6, 3]
    assert _drag(e, FAR, FAR, FAR - 0.25, FAR, target="lamp")["error"] is None
    assert next(n for n in e.document()["nodes"] if n["id"] == "lamp")["inputs"]["position"] == [-0.25, 0]
    s = _drag(e, 10, 3, 11, 4, target="det")                                   # pressed on its end p2
    assert s["error"] is None and s["selected"] == "det"
    det = next(n for n in e.document()["nodes"] if n["id"] == "det")["inputs"]
    assert det["p1"] == [10, -3] and det["p2"] == [11, 4]
    assert _entry(e, "det")["object"]["p2"] == {"x": 11, "y": 4}


def test_a_drag_is_rounded_to_the_views_pixel():
    e = _free()
    scale = e.state()["preview"]["scene"]["view"]["scale"]
    step = 10.0 ** math.floor(math.log10(1 / scale))
    _drag(e, FAR, FAR, FAR + 1.234567891, FAR, target="stop")
    x = next(n for n in e.document()["nodes"] if n["id"] == "stop")["inputs"]["p1"][0]
    assert math.isclose(x, 5 + round(1.234567891 / step) * step)


def test_an_axis_dragged_moves_its_point_and_what_stands_on_it():
    e = _cpc()
    was = _entry(e, "optic")["placement"]
    s = _drag(e, 0, 0, 0, 0.25, axis="axis")
    assert s["error"] is None and s["selected"] == "axis"
    assert next(n for n in e.document()["nodes"] if n["id"] == "axis")["inputs"]["point"] == [0, 0.25]
    assert math.isclose(_entry(e, "optic")["placement"]["dy"] - was["dy"], 0.25)


def test_a_remade_element_is_moved_through_what_it_was_made_from():
    e = GraphEditor(preview=True)
    for m in ({"type": "template", "name": "sms_rr"}, {"type": "add", "block": "SculptedGlass", "id": "sculpted"},
              {"type": "connect", "from": "optic.entry", "to": "sculpted.base"},
              {"type": "set", "id": "sculpted", "input": "name", "value": "lens"}):
        assert e.handle(m)["error"] is None
    assert "sculpted" in e.state()["preview"]["drawn"]
    s = _drag(e, FAR, FAR, FAR + 0.5, FAR, target="lens")
    assert s["error"] is None and s["selected"] == "optic", s["error"]
    lens = next(n for n in e.document()["nodes"] if n["id"] == "optic")["inputs"]       # placed by its design points
    assert (lens["e1"], lens["e2"], lens["r1"], lens["r2"]) == ([-9.5, 20], [10.5, 20], [-4.5, -20], [5.5, -20])


def test_what_cannot_be_carried_is_refused_with_the_reason_and_the_graph_left_as_it_was():
    e = _cpc()
    doc = e.document()
    p1 = _entry(e, "screen")["object"]["p1"]
    s = _drag(e, p1["x"], p1["y"], p1["x"] + 0.2, p1["y"], target="screen")
    assert "screen stands on the axis" in s["error"] and "width" in s["error"]
    ends = next(o for o in s["preview"]["scene"]["objects"] if o["name"] == "screen")["handles"]
    assert (ends[0]["x"], ends[0]["y"]) == (p1["x"], p1["y"])             # the scene shown is left as it was
    assert "nothing there" in _drag(e, FAR, FAR, FAR + 1, FAR)["error"]
    assert "x0" in _drag(e, "a", 0, 1, 1, target="light")["error"]
    assert e.document() == doc
    e.handle({"type": "preview", "on": False})
    assert "turn Preview on" in _drag(e, 0, 0, 1, 1, target="light")["error"]


def test_the_view_is_kept_across_an_edit_and_fitted_on_ask():
    e = _cpc()
    fitted = e.state()["preview"]["scene"]["view"]
    zoomed = e.handle({"type": "scene_view", "zoom": 2, "x": 0, "y": 0})["preview"]["scene"]["view"]
    assert math.isclose(zoomed["scale"], 2 * fitted["scale"])
    kept = e.handle({"type": "set", "id": "optic", "input": "half_angle_deg", "value": "25 deg"})["preview"]["scene"]["view"]
    assert kept == zoomed
    panned = e.handle({"type": "scene_view", "pan": [1, 0]})["preview"]["scene"]["view"]
    assert math.isclose(panned["viewbox"][0], zoomed["viewbox"][0] + 1)
    again = e.handle({"type": "scene_view", "fit": True})["preview"]["scene"]["view"]
    assert again["scale"] != zoomed["scale"]
