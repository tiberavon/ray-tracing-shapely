"""
Python-specific module: tests of axis_crossing and the choices the canvas offers for its surface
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

from ray_tracing_shapely.blocks import BlockTypeError, call_block  # noqa: E402
from ray_tracing_shapely.graph import GraphEditor  # noqa: E402

LENS = {"radius_front": "50 mm", "radius_back": "-50 mm", "thickness": "6 mm", "semi_diameter": "10 mm", "name": "lens"}


def _lens_on(axis):
    return call_block("SingletLens", {**LENS, "axis": axis, "along": "20 mm"})["entry"]


def test_the_front_and_back_faces_of_a_lens_are_found_along_the_axis():
    axis = call_block("axis", {"point": [0, 0], "direction": [1, 0]})["axis"]
    lens = _lens_on(axis)
    first = call_block("axis_crossing", {"axis": axis, "entries": [lens]})
    back = call_block("axis_crossing", {"axis": axis, "entries": [lens], "surface": "lens: back"})
    assert [s["name"] for s in first["surfaces"]] == ["lens: front", "lens: back"]
    assert first["along"] == pytest.approx(back["along"] - 6.0)    # the lens is 6 mm thick on its axis
    assert back["point"][1] == pytest.approx(0.0) and back["point"][0] == pytest.approx(back["along"])


def test_a_surface_the_axis_does_not_cross_is_refused_with_those_it_does():
    axis = call_block("axis", {"point": [0, 0], "direction": [1, 0]})["axis"]
    with pytest.raises(BlockTypeError, match="lens: front, lens: back"):
        call_block("axis_crossing", {"axis": axis, "entries": [_lens_on(axis)], "surface": "mirror"})


def _surface_choices(e):
    node = next(n for n in e.handle({"type": "select", "id": "x"})["nodes"] if n["id"] == "x")
    return next(i for i in node["inputs"] if i["name"] == "surface")["choices"]


@pytest.mark.parametrize("preview", [True, False])
def test_the_canvas_offers_the_surfaces_crossed_and_follows_each_change(preview):
    e = GraphEditor(preview=preview)
    msgs = [{"type": "template", "name": "raytrace_2d"}, {"type": "choose", "id": "optic", "block": "SingletLens"},
            *[{"type": "set", "id": "optic", "input": k, "value": v} for k, v in LENS.items() if k != "name"],
            {"type": "add", "block": "axis_crossing", "id": "x"}, {"type": "connect", "from": "axis.axis", "to": "x.axis"},
            {"type": "connect", "from": "optic.entry", "to": "x.entries"}]
    for m in msgs:
        assert e.handle(m)["error"] is None, m
    assert _surface_choices(e) == ["optic: front", "optic: back"]
    e.handle({"type": "connect", "from": "screen.entry", "to": "x.entries"})                  # an element added
    assert _surface_choices(e) == ["optic: front", "optic: back", "screen"]
    e.handle({"type": "set", "id": "optic", "input": "off_axis", "value": "40 mm"})             # an element moved off it
    assert _surface_choices(e) == ["screen"]
    e.handle({"type": "add", "block": "axis", "id": "probe"})                                    # an axis of its own,
    e.handle({"type": "set", "id": "probe", "input": "point", "value": [0, 0]})                  # which nothing follows
    e.handle({"type": "connect", "from": "probe.axis", "to": "x.axis"})
    assert _surface_choices(e) == ["screen"]
    e.handle({"type": "set", "id": "probe", "input": "point", "value": [0, -40]})                # the axis moved onto the lens
    assert _surface_choices(e) == ["optic: front", "optic: back"]
    e.handle({"type": "set", "id": "probe", "input": "direction", "value": [0, 1]})             # and turned across it
    assert _surface_choices(e) == ["optic: front"]


def test_with_nothing_wired_yet_the_canvas_says_why_there_is_no_list():
    e = GraphEditor()
    e.handle({"type": "add", "block": "axis_crossing", "id": "x"})
    assert "error" in _surface_choices(e)


def test_a_wired_element_still_to_be_given_is_named():
    e = GraphEditor()
    for m in ({"type": "template", "name": "raytrace_2d"}, {"type": "choose", "id": "optic", "block": "SingletLens"},
              {"type": "add", "block": "axis_crossing", "id": "x"}, {"type": "connect", "from": "axis.axis", "to": "x.axis"},
              {"type": "connect", "from": "optic.entry", "to": "x.entries"}):
        e.handle(m)
    assert _surface_choices(e) == {"error": "waiting for optic: give it its inputs"}
