"""
Python-specific module: test the light pipe built from a centre line, a diameter and a tip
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

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements.generators import Revolve
from ray_tracing_shapely.optical_elements.light_pipe import LightPipe
from ray_tracing_shapely.optical_elements.roles import Role


def _pts(pipe):
    return [(round(e["x"], 9), round(e["y"], 9), e["arc"]) for e in pipe.path]


def _labels(pipe):
    return [pipe.get_functional_label(s.index)[0] for s in pipe.spans]


def test_a_straight_flat_pipe_is_a_rectangle_and_revolves():
    pipe = LightPipe(Scene(), centre_line=[("line", 60)], diameter=10)
    assert _pts(pipe) == [(0, -5, False), (60, -5, False), (60, 5, False), (0, 5, False)]
    assert _labels(pipe) == ["W1", "TIP", "W1", "IN"]
    assert isinstance(pipe.generator, Revolve)
    assert pipe.revolve_axis() == {"point": [0.0, 0.0], "direction": [1.0, 0.0]}
    assert pipe.get_edge_role(pipe.spans[1].path_indices[0]) == Role.EXIT


def test_a_bend_has_exact_arc_walls_and_turns_the_tip():
    R, a = 30.0, 5.0
    pipe = LightPipe(Scene(), centre_line=[("line", 60), ("arc", R, 90), ("line", 10)], diameter=10,
                     tip="concave", tip_params={"sag": 2})
    centre = (60.0, R)                                  # the bend turns left about (60, R)
    p = pipe.path
    for i, radius in ((1, R + a), (2, R + a), (3, R + a)):   # the right (outer) wall's arc
        assert math.hypot(p[i]["x"] - centre[0], p[i]["y"] - centre[1]) == pytest.approx(radius)
    assert p[2]["arc"] and not p[3]["arc"]
    assert pipe.end_centre == pytest.approx((60 + R, R + 10))
    assert pipe.end_direction == pytest.approx((0.0, 1.0), abs=1e-12)
    dimple = [e for e in p if e["arc"]][-2]            # the tip's through-point, 2 below the end plane
    assert (dimple["x"], dimple["y"]) == pytest.approx((60 + R, R + 8))
    assert pipe.length == pytest.approx(70 + R * math.pi / 2)
    assert getattr(pipe, "generator", None) is None
    with pytest.raises(ValueError, match="sweep its section"):
        pipe.revolve_axis()


@pytest.mark.parametrize("tip, params, inside", [
    ("notch", {"w": 3, "h": 3}, [(60, -3), (57, 0), (60, 3)]),
    ("cone", {"h": 8}, [(68, 0)]),
    ("convex", {"sag": 2}, [(62, 0)]),
])
def test_the_tips_points(tip, params, inside):
    pipe = LightPipe(Scene(), centre_line=[("line", 60)], diameter=10, tip=tip, tip_params=params)
    pts = [(round(e["x"], 9), round(e["y"], 9)) for e in pipe.path]
    assert pts[:2] == [(0, -5), (60, -5)] and pts[-2:] == [(60, 5), (0, 5)]
    assert pts[2:-2] == inside


def test_a_flare_widens_the_last_run_and_labels_a_notchs_rim():
    pipe = LightPipe(Scene(), centre_line=[("line", 60), ("line", 20)], diameter=10, end_diameter=20,
                     tip="notch", tip_params={"w": 3, "h": 3})
    assert (pipe.path[2]["x"], pipe.path[2]["y"]) == pytest.approx((80, -10))
    assert _labels(pipe) == ["W1", "W2", "TIP_RIM", "TIP", "TIP", "TIP_RIM", "W2", "W1", "IN"]


@pytest.mark.parametrize("kw, match", [
    ({"centre_line": []}, "at least one"),
    ({"centre_line": [("line", -1)]}, "positive"),
    ({"centre_line": [("arc", 4, 90)]}, "exceed"),
    ({"centre_line": [("spline", 3)]}, "'line' or 'arc'"),
    ({"centre_line": [("line", 9), ("arc", 30, 45)], "end_diameter": 12}, "flare"),
    ({"centre_line": [("line", 9)], "tip": "dome"}, "not one of"),
    ({"centre_line": [("line", 9)], "tip": "cone", "tip_params": {"sag": 2}}, "takes"),
    ({"centre_line": [("line", 9)], "tip": "notch", "tip_params": {"w": 7}}, "notch"),
    ({"centre_line": [("line", 9)], "entry": "dome"}, "entry 'dome' is not one of"),
    ({"centre_line": [("line", 9)], "entry": "flat", "entry_params": {"sag": 2}}, "flat entry takes"),
    ({"centre_line": [("line", 9)], "entry": "convex", "entry_params": {"sag": 6}}, "sag"),
])
def test_refusals(kw, match):
    with pytest.raises(ValueError, match=match):
        LightPipe(Scene(), diameter=10, **kw)


def test_a_bent_pipe_exports_as_a_sweep():
    from ray_tracing_shapely.optical_elements.prisms.profile_export import export_profile

    pipe = LightPipe(Scene(), centre_line=[("line", 60), ("arc", 30, -45), ("line", 10)], diameter=10,
                     tip="notch", tip_params={"w": 3, "h": 3})
    sym = pipe.sweep_symmetry()
    prof = export_profile(pipe, symmetry=sym, physical_params={}, numerical_params={})
    assert prof["symmetry"] == {"kind": "sweep", "section": "circle", "diameter": 10.0, "end_diameter": None,
                                "centre_line": {"start": [0.0, 0.0], "direction": [1.0, 0.0],
                                                "segments": [["line", 60.0], ["arc", 30.0, -45.0], ["line", 10.0]]},
                                "walls": ["W1", "W2", "W3"], "input": "IN", "tip": ["TIP", "TIP_RIM"]}
    assert len(prof["spans"]) == len(pipe.spans) and prof["unset_mechanisms"] == []   # the whole outline
    for bad, match in (({"walls": ["W1", "W2"]}, "one wall per segment"), ({"tip": ["NOSE"]}, "outline's"),
                       ({"section": "square"}, "circle"), ({"diameter": 70.0}, "exceed")):
        with pytest.raises(ValueError, match=match):
            export_profile(pipe, symmetry={**sym, **bad}, physical_params={}, numerical_params={})


@pytest.mark.parametrize("kind, params", [("convex", {"sag": 1.3}), ("concave", {"sag": 1.3}),
                                          ("notch", {"w": 1.0, "h": 1.5}), ("cone", {"h": 3.0})])
def test_an_entry_is_the_tip_mirrored(kind, params):
    # A straight pipe with a shaped entry and a flat tip is, point for point, the pipe built from its other end
    # with that shape as its tip; its labels swap IN and TIP.
    pipe = LightPipe(Scene(), centre_line=[("line", 12)], diameter=4, entry=kind, entry_params=params)
    back = LightPipe(Scene(), centre_line=[("line", 12)], diameter=4, tip=kind, tip_params=params,
                     position=(12, 0), rotation=180)
    pts = lambda p: sorted((round(q["x"], 9) + 0.0, round(q["y"], 9) + 0.0, q["arc"]) for q in p.path)  # noqa: E731
    assert pts(pipe) == pts(back)
    swap = {"IN": "TIP", "IN_RIM": "TIP_RIM", "TIP": "IN", "TIP_RIM": "IN_RIM", "W1": "W1"}
    assert sorted(pipe.get_functional_label(s.index)[0] for s in pipe.spans) == sorted(
        swap[back.get_functional_label(s.index)[0]] for s in back.spans)
    roles = {pipe.get_functional_label(s.index)[0]: pipe.get_edge_role(s.path_indices[0]) for s in pipe.spans}
    assert roles["IN"] == Role.ENTRANCE and roles.get("IN_RIM", Role.ENTRANCE) == Role.ENTRANCE
    depth = params["sag"] if "sag" in params else params["h"]      # out of the pipe (dome, cone) or into it
    on_axis = [q["x"] for q in pipe.path if abs(q["y"]) < 1e-12]
    assert on_axis == [pytest.approx(-depth if kind in ("convex", "cone") else depth, abs=1e-12)]
    assert isinstance(pipe.generator, Revolve)


def test_a_bent_pipe_with_a_shaped_entry_is_not_swept():
    pipe = LightPipe(Scene(), centre_line=[("line", 30), ("arc", 20, 45)], diameter=4, entry="convex",
                     entry_params={"sag": 1.0})
    with pytest.raises(ValueError, match="flat input face"):
        pipe.sweep_symmetry()


def test_the_block_offers_the_tips_and_a_scene_file_keeps_the_pipe():
    from ray_tracing_shapely.analysis.scene_file import scene_from_dict, scene_to_dict
    from ray_tracing_shapely.blocks import get_block
    from ray_tracing_shapely.optical_elements.light_pipe import TIPS

    inputs = {p.name: p for p in get_block("LightPipe").inputs}
    assert list(inputs["tip"].type.options) == list(TIPS) and list(inputs["entry"].type.options) == list(TIPS)
    scene = Scene()
    pipe = LightPipe(scene, centre_line=[("line", 60), ("arc", 30, 45), ("line", 10)], diameter=10, tip="cone",
                     tip_params={"h": 8}, n=1.5, position=(2, 1), rotation=10)
    straight = LightPipe(scene, centre_line=[("line", 12)], diameter=4, entry="concave", entry_params={"sag": 1.3},
                         position=(0, 30))
    scene.add_object(pipe)
    scene.add_object(straight)
    again = [o for o in scene_from_dict(scene_to_dict(scene)).objs if isinstance(o, LightPipe)]
    assert again[0].path == pipe.path and again[0].tip == "cone" and again[0].refIndex == 1.5
    assert again[1].path == straight.path and again[1].entry == "concave" and again[1].entry_params == {"sag": 1.3}


def test_a_pipe_s_places_are_its_input_and_its_tip_and_on_axis_sets_it_down():
    from ray_tracing_shapely.blocks import call_block

    bent = LightPipe(Scene(), centre_line=[("line", 60), ("arc", 30, 90), ("line", 10)], diameter=10,
                     end_diameter=6, position=(2, 1))
    got = {k: v.as_dict() for k, v in bent.places().items()}
    assert got["input"] == {"point": [2.0, 1.0], "direction": [1.0, 0.0], "width": 10.0}
    assert got["tip"]["point"] == pytest.approx([92.0, 41.0]) and got["tip"]["direction"] == pytest.approx([0, 1])
    assert got["tip"]["width"] == 6.0
    # A dome entry's place is its rim's plane, not the dome's apex: a source 1.5 mm from the rim is 0.2 mm
    # from a 1.3 mm dome.
    made = call_block("LightPipe", {"centre_line": [["line", 12.0]], "diameter": "4 mm", "entry": "convex",
                                    "entry_params": {"sag": 1.3}, "name": "pipe"}, {})["entry"]
    axis = call_block("axis", {"point": [98.5, 0.0], "direction": [0.0, 1.0]}, {})["axis"]
    placed = call_block("on_axis", {"along": "1.5 mm"}, {"entry": made, "axis": axis})["entry"]
    places = call_block("places_of", {}, {"entry": placed})["places"]
    assert places["input"]["point"] == pytest.approx([98.5, 1.5]) and places["input"]["direction"] == pytest.approx([0, 1])
    assert places["tip"]["point"] == pytest.approx([98.5, 13.5])
