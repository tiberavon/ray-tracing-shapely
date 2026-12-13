"""
Python-specific module: test blocks placing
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
Placing along an axis: the blocks axis, on_axis, across_axis, places_of
===============================================================================
- a line across an axis: a detector there counts light going along it, and a
  beam shines along it, whichever way the axis points; ``against`` reverses;
- a place follows its element where it is put; a lens's focus is the
  thick-lens formula's, and a lens that does not converge has none;
- an element set down on an axis takes its light along it: a CPC delivers
  the same turned any way;
- each refusal says what is wrong, and an unknown place, which there are;
- an element repeated round a point or in a row: where each copy is, what
  they are named, a designed element as a primitive; a group goes into a
  scene by one wire, beside single elements, in a graph too;
- an axis survives its JSON form and the scene file, and changes no trace.
===============================================================================
"""

import math
import re

import pytest

pytest.importorskip("pint")

from ray_tracing_shapely.analysis import scene_file as sf  # noqa: E402
from ray_tracing_shapely.analysis.axis_layer import draw_axis_layer  # noqa: E402
from ray_tracing_shapely.blocks import BlockTypeError, call_block, get_block, run_block  # noqa: E402
from ray_tracing_shapely.blocks.types import AXIS  # noqa: E402
from ray_tracing_shapely.core.svg_renderer import SVGRenderer  # noqa: E402
from ray_tracing_shapely.optical_elements.symmetry import across_lines, scene_axes  # noqa: E402

LENS = {"radius_front": "50 mm", "radius_back": "-50 mm", "thickness": "6 mm", "semi_diameter": "10 mm"}
CPC = {"receiver_width": "2 mm", "half_angle_deg": "30 deg", "name": "cpc"}
DIRECTIONS = [(1, 0), (0, -1), (-1, 0), (3, 4)]


def _axis(direction=(1, 0), point=(0, 0)):
    return run_block("axis", {"point": list(point), "direction": list(direction)})["axis"]


def _across(axis, **inputs):
    return run_block("across_axis", {"axis": axis, **inputs})


def _line(kind, ends, name, **inputs):
    return run_block(kind, {"p1": ends["p1"], "p2": ends["p2"], "name": name, **inputs})["entry"]


def _reading(entries, detector="screen", density=1.0):
    scene = call_block("assemble", {"entries": entries, "settings": {"ray_mode_density": density}})["scene"]
    return call_block("trace", {"scene": scene, "max_rays": 20000})["trace"].readings[detector]


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_a_detector_and_a_beam_across_an_axis_face_along_it(direction):
    axis = _axis(direction, point=(2, 1))
    beam = _line("Beam", _across(axis, width="2 mm"), "light")
    for facing, sign in (("along", 1), ("against", -1)):
        screen = _line("Detector", _across(axis, along="5 mm", width="4 mm", facing=facing), "screen")
        assert _reading([beam, screen])["share"] == pytest.approx(sign)


def test_the_distances_and_the_middle():
    ends = _across(_axis((0, -1), point=(1, 2)), along="3 mm", width="2 mm", off_axis="0.5 mm")
    assert ends["middle"] == pytest.approx([0.5, -1.0])            # to the right of light going down: -x
    assert ends["p1"] == pytest.approx([-0.5, -1.0]) and ends["p2"] == pytest.approx([1.5, -1.0])


def test_the_line_across_is_drawn_and_changes_no_trace():
    axis = _axis((0, -1), point=(1, 2))
    ends = _across(axis, along="3 mm", width="2 mm", off_axis="0.5 mm")
    line = ends["line"]
    assert line["point"] == pytest.approx([1, -1])                 # on the axis, though the line is off it
    assert (line["p1"], line["p2"]) == (ends["p1"], ends["p2"])
    entries = [_line("Beam", _across(axis, width="2 mm"), "light"), _line("Detector", ends, "screen")]
    bare = call_block("assemble", {"entries": entries})["scene"]
    drawn = call_block("assemble", {"entries": entries, "lines": [line]})["scene"]
    again = sf.scene_from_dict(sf.scene_to_dict(drawn))
    assert across_lines(bare) == [] and [a.as_dict() for a in across_lines(again)] == [line]
    assert "across_lines" not in sf.scene_to_dict(bare)
    readings = [call_block("trace", {"scene": s})["trace"].readings for s in (bare, drawn)]
    assert readings[0] == readings[1]
    svgs = [call_block("scene_view", {"scene": s})["picture"].svg for s in (bare, drawn)]
    assert [s.count('class="across-line"') for s in svgs] == [s.count('class="across-point"') for s in svgs] == [0, 1]
    with pytest.raises(sf.SceneFileError, match="across_lines"):
        sf.scene_from_dict({**sf.scene_to_dict(bare), "across_lines": [{"point": [0, 0]}]})
    with pytest.raises(BlockTypeError, match="one point"):
        call_block("assemble", {"entries": entries, "lines": [{**line, "p1": line["p2"]}]})


def test_a_lens_s_places_follow_it():
    entry = run_block("SingletLens", LENS)["entry"]
    f = 1 / (0.5 * (2 / 50 - 0.5 * 6 / (1.5 * 2500)))
    bfd = f * (1 - 0.5 * 6 / (1.5 * 50))
    places = run_block("places_of", {"entry": entry})["places"]
    assert places["focus"]["point"] == pytest.approx([6 + bfd, 0]) and places["focus"]["width"] is None
    assert places["front_focus"]["point"] == pytest.approx([-bfd, 0])
    assert places["front"]["width"] == 20.0

    axis = _axis((0, 1), point=(1, 1))
    placed = run_block("on_axis", {"entry": entry, "axis": axis, "along": "10 mm"})["entry"]
    there = run_block("places_of", {"entry": placed})["places"]
    assert there["front"]["point"] == pytest.approx([1, 11]) and there["focus"]["point"] == pytest.approx([1, 17 + bfd])
    again = run_block("on_axis", {"entry": placed, "axis": _axis(), "place": "focus"})["entry"]
    assert run_block("places_of", {"entry": again})["places"]["focus"]["point"] == pytest.approx([0, 0])
    second = run_block("on_axis", {"entry": entry, "axis": axis, "along": "5 mm", "from_element": placed,
                                   "from_place": "focus"})["entry"]
    assert run_block("places_of", {"entry": second})["places"]["front"]["point"] == pytest.approx([1, 22 + bfd])
    tilted = run_block("on_axis", {"entry": entry, "axis": axis, "tilt": "10 deg"})["entry"]
    assert run_block("places_of", {"entry": tilted})["places"]["front"]["direction"] == pytest.approx(
        [-math.sin(math.radians(10)), math.cos(math.radians(10))])


@pytest.mark.parametrize("kind, inputs, faces", [
    ("EquilateralPrism", {"side_length": "20 mm"}, {"entrance face": (20, 150), "exit face": (20, 30),
                                                   "base": (20, -90)}),
    ("RightAnglePrism", {"leg_length": "20 mm"}, {"entrance face": (20, -90), "hypotenuse": (math.sqrt(800), 45),
                                                 "exit face": (20, 180)}),
    ("RefractometerPrism", {"n_prism": 1.72, "n_sample_range": [1.3, 1.5], "measuring_surface_length": "20 mm"},
     {"measuring surface": (20, 90)})])
@pytest.mark.parametrize("turn", [0, 35])
def test_a_prism_s_places_are_its_faces(kind, inputs, faces, turn):
    entry = run_block(kind, {**inputs, "rotation": f"{turn} deg"})["entry"]
    found = run_block("places_of", {"entry": entry})["places"]
    assert next(iter(found)) == "entrance face"
    for name, (width, outward) in faces.items():          # outward: the way the face looks, degrees
        a = math.radians(outward + turn + (0 if name == "exit face" else 180))
        assert found[name]["width"] == pytest.approx(width)
        assert found[name]["direction"] == pytest.approx([math.cos(a), math.sin(a)], abs=1e-9)


@pytest.mark.parametrize("turn", [0, 40])
def test_an_axis_at_a_place_goes_as_the_light_does_there(turn):
    entry = run_block("RightAnglePrism", {"leg_length": "20 mm", "position": [3, 4], "rotation": "25 deg"})["entry"]
    place = run_block("places_of", {"entry": entry})["places"]["exit face"]
    axis = run_block("axis_at", {"entry": entry, "place": "exit face", "turn": f"{turn} deg"})["axis"]
    a = math.atan2(place["direction"][1], place["direction"][0]) + math.radians(turn)
    assert axis["point"] == pytest.approx(place["point"])
    assert axis["direction"] == pytest.approx([math.cos(a), math.sin(a)])
    with pytest.raises(BlockTypeError, match="no place 'nose'; its places: entrance face"):
        run_block("axis_at", {"entry": entry, "place": "nose"})


def test_each_element_with_places_names_them_in_its_text():
    from ray_tracing_shapely.analysis import scene_file as sf
    from ray_tracing_shapely.blocks.explanations import PLACES
    has = {r for r in sf.list_recipes() if callable(getattr(sf.recipe_class(r), "places", None))}
    assert has == set(PLACES)
    for kind, inputs in (("CPC", {"receiver_width": "2 mm", "half_angle_deg": "30 deg"}), ("SingletLens", LENS),
                         ("RightAnglePrism", {"leg_length": "20 mm"}), ("EquilateralPrism", {"side_length": "20 mm"}),
                         ("CMPC", {"receiver_diameter": "2 mm", "half_angle_deg": "30 deg"}),
                         ("RefractometerPrism", {"n_prism": 1.72, "n_sample_range": [1.3, 1.5],
                                                 "measuring_surface_length": "20 mm"})):
        found = run_block("places_of", {"entry": run_block(kind, inputs)["entry"]})["places"]
        assert tuple(found) == PLACES[kind]
        assert ", ".join(found) in get_block(kind).describe()["outputs"][0]["doc"]


@pytest.mark.parametrize("kind", ["CEC", "Trumpet", "SteppedFlowLine", "AngleRotator", "CECSecondary",
                                  "TrumpetSecondary", "TERC", "EdgeRayLuminaire", "TubularLuminaire", "DTIRCPrism",
                                  "TIRCollimator", "FresnelLens", "DomeOverMirror"])
def test_an_element_s_places_go_with_it(kind):
    from ray_tracing_shapely.builder.starters import EXAMPLES
    from ray_tracing_shapely.blocks.explanations import PLACES
    from ray_tracing_shapely.blocks.placing import _places
    from ray_tracing_shapely.optical_elements.placement import Placement
    entry = {"recipe": kind, "args": EXAMPLES[kind].args, "name": "it"}
    step = Placement(30.0, 1.0, 5.0, -3.0)
    was, now = _places(entry, "x"), _places({**entry, "placement": step.as_dict()}, "x")
    assert was and list(was) == list(now) == list(PLACES[kind])
    for name, p in was.items():
        assert math.hypot(*p.direction) == pytest.approx(1.0)
        assert now[name].point == pytest.approx(step.apply(p.point))
        assert now[name].direction == pytest.approx(step.apply_vector(p.direction))
        assert now[name].width == (None if p.width is None else pytest.approx(p.width))


def test_a_placement_s_inverse_undoes_it():
    from ray_tracing_shapely.optical_elements.placement import Placement
    p = Placement(40.0, 2.5, 3.0, -7.0)
    assert p.inverse().apply(p.apply((1.5, -2.0))) == pytest.approx((1.5, -2.0))
    assert p.then(p.inverse()).apply((4.0, 5.0)) == pytest.approx((4.0, 5.0))


@pytest.mark.validation
def test_light_meets_at_a_lens_s_focus():
    axis = _axis()
    lens = run_block("on_axis", {"entry": run_block("SingletLens", LENS)["entry"], "axis": axis, "along": "20 mm"})
    beam = _line("Beam", _across(axis, width="4 mm"), "light")
    at = {"from_element": lens["entry"], "from_place": "focus", "width": "0.2 mm"}
    assert _reading([beam, lens["entry"], _line("Detector", _across(axis, **at), "screen")], density=20)["share"] == (
        pytest.approx(0.96 ** 2, abs=2e-3))


@pytest.mark.validation
@pytest.mark.parametrize("direction", DIRECTIONS)
def test_a_cpc_delivers_the_same_turned_any_way(direction):
    axis = _axis(direction, point=(1, 2))
    cpc = run_block("on_axis", {"entry": run_block("CPC", CPC)["entry"], "axis": axis, "place": "receiver"})["entry"]
    light = _line("Beam", _across(axis, from_element=cpc, from_place="opening", along="0.01 mm"), "light",
                  emisAngle="60 deg")
    screen = _line("Detector", _across(axis, from_element=cpc, from_place="receiver", along="0.001 mm"), "screen")
    assert _reading([cpc, light, screen])["share"] == pytest.approx(1.0, abs=2e-3)


@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("turn", [90, -90, 60, 180])
def test_a_fold_sends_the_light_along_its_new_axis(direction, turn):
    axis = _axis(direction, point=(1, 2))
    out = run_block("fold", {"axis": axis, "along": "10 mm", "turn": f"{turn} deg", "width": "3 mm"})
    after, (ux, uy) = out["axis"], axis["direction"]
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    assert after["point"] == pytest.approx([1 + 10 * ux, 2 + 10 * uy])
    assert after["direction"] == pytest.approx([c * ux - s * uy, s * ux + c * uy]) and after["after"] == axis["name"]
    ends = out["entry"]["object"]
    assert math.dist(*[(ends[k]["x"], ends[k]["y"]) for k in ("p1", "p2")]) == pytest.approx(
        3 / abs(math.sin(math.radians(turn / 2))))
    beam = _line("Beam", _across(axis, along="1 mm", width="2.9 mm"), "light")          # 180: the screen is behind it
    screen = _line("Detector", _across(after, along="20 mm", width="2.95 mm"), "screen")
    assert _reading([beam, out["entry"], screen], density=10)["share"] == pytest.approx(1.0)


def test_folds_follow_one_another_and_the_axes_are_drawn_as_one_path():
    first = run_block("fold", {"axis": _axis(), "along": "10 mm", "width": "2 mm", "name": "a"})
    second = run_block("fold", {"axis": first["axis"], "along": "5 mm", "turn": "-90 deg", "width": "2 mm", "name": "b"})
    assert second["axis"]["point"] == pytest.approx([10, 5]) and second["axis"]["direction"] == pytest.approx([1, 0])
    axes = [_axis(), first["axis"], second["axis"]]
    scene = call_block("assemble", {"entries": [first["entry"], second["entry"]], "axes": axes})["scene"]
    again = sf.scene_from_dict(sf.scene_to_dict(scene))
    assert [a.as_dict() for a in scene_axes(again).values()] == axes
    r = SVGRenderer(width=400, height=400, viewbox=(-5, -5, 20, 20))
    draw_axis_layer(r, again)
    ends = [[tuple(float(v) for v in re.search(f' {x}="([^"]*)".* {y}="([^"]*)"', tag).groups())
             for x, y in (("x1", "y1"), ("x2", "y2"))]
            for tag in (" " + " ".join(sorted(t.split())) for t in re.findall('<line class="axis-line"([^>]*)>', r.to_string()))]
    assert ends[0][1] == ends[1][0] == (10, 0) and ends[1][1] == ends[2][0] == (10, 5)
    assert ends[0][0][0] < -5 and ends[2][1][0] > 15
    assert r.to_string().count('class="axis-fold"') == 2


def test_the_refusals():
    axis, lens = _axis(), run_block("SingletLens", LENS)["entry"]
    concave = run_block("SingletLens", {**LENS, "radius_front": "-50 mm", "radius_back": "50 mm"})["entry"]
    mirror = run_block("Mirror", {"p1": [0, 0], "p2": [1, 0]})["entry"]
    for inputs, words in (({}, "give a width"), ({"width": "0 mm"}, "positive"),
                          ({"from_element": lens, "from_place": "focus"}, "a focus has none"),
                          ({"from_element": lens}, "front, back, focus"),
                          ({"from_place": "focus"}, "needs from_element"),
                          ({"from_element": concave, "from_place": "focus"}, "no place 'focus'.*front, back"),
                          ({"from_element": mirror, "from_place": "focus"}, "a Mirror does not say")):
        with pytest.raises(BlockTypeError, match=words):
            _across(axis, **inputs)
    with pytest.raises(BlockTypeError, match="a Mirror does not say"):
        run_block("on_axis", {"entry": mirror, "axis": axis})
    with pytest.raises(BlockTypeError, match="no place 'receiver'"):
        run_block("on_axis", {"entry": lens, "axis": axis, "place": "receiver"})
    for turn in ("0 deg", "360 deg"):
        with pytest.raises(BlockTypeError, match="leaves the light as it was"):
            run_block("fold", {"axis": axis, "turn": turn, "width": "1 mm"})
    with pytest.raises(BlockTypeError, match="fold: give a width"):
        run_block("fold", {"axis": axis})


def test_an_axis_in_json_and_in_the_scene():
    axis = _axis((0, 2), point=(1, 1))
    assert AXIS.format(AXIS.parse(axis)) == axis and axis["direction"] == [0.0, 1.0]
    with pytest.raises(BlockTypeError):
        AXIS.parse({"name": "axis"})
    source = run_block("PointSource", {"position": [0, 0]})["entry"]
    scene = call_block("assemble", {"entries": [source], "axes": [axis]})["scene"]
    assert [a["name"] for a in sf.scene_to_dict(scene)["symmetry_axes"]] == ["axis"]
    with pytest.raises(BlockTypeError, match="share a name"):
        call_block("assemble", {"entries": [source], "axes": [axis, axis]})


def _ends(entry):
    o = entry["object"]
    return [(o[k]["x"], o[k]["y"]) for k in ("p1", "p2")]


def test_a_ring_and_a_row():
    side = run_block("Blocker", {"p1": [1, 2], "p2": [1, 4], "name": "t"})["entry"]
    ring = run_block("array_of", {"entry": side, "count": 4, "about": [0, 2]})["entries"]
    assert [e["name"] for e in ring] == ["t_1", "t_2", "t_3", "t_4"]
    for e, (p1, p2) in zip(ring, [((1, 2), (1, 4)), ((0, 3), (-2, 3)), ((-1, 2), (-1, 0)), ((0, 1), (2, 1))]):
        assert _ends(e)[0] == pytest.approx(p1) and _ends(e)[1] == pytest.approx(p2)
    turned = run_block("array_of", {"entry": side, "count": 2, "about": [0, 2], "turn": "180 deg"})["entries"]
    assert _ends(turned[1])[0] == pytest.approx((-1, 2))
    row = run_block("array_of", {"entry": side, "count": 3, "step": [10, -1]})["entries"]
    assert [_ends(e)[0] for e in row] == [(1, 2), (11, 1), (21, 0)]


def test_a_designed_element_repeated():
    lens = run_block("SingletLens", {**LENS, "name": "lens"})["entry"]
    copies = run_block("array_of", {"entry": lens, "count": 2, "about": [0, 0], "turn": "90 deg"})["entries"]
    assert run_block("places_of", {"entry": copies[1]})["places"]["back"]["point"] == pytest.approx([0, 6])
    scene = call_block("assemble", {"entries": [copies]})["scene"]
    assert [o.name for o in scene.objs] == ["lens_1", "lens_2"]


def test_the_array_s_refusals():
    side = run_block("Blocker", {"p1": [1, 0], "p2": [1, 1]})["entry"]
    for inputs, words in (({"count": 0, "step": [1, 0]}, "1 or more"), ({"count": 2}, "laid out"),
                          ({"count": 2, "step": [1, 0], "turn": "9 deg"}, "needs about")):
        with pytest.raises(BlockTypeError, match=words):
            run_block("array_of", {"entry": side, **inputs})


def test_a_group_goes_in_by_one_wire():
    from ray_tracing_shapely.graph import GraphEditor, GraphError, check_graph
    doc = {"graph_version": 1, "nodes": [
        {"id": "led", "block": "PointSource", "inputs": {"position": [0, 0], "name": "led"}},
        {"id": "side", "block": "Blocker", "inputs": {"p1": [1, -1], "p2": [1, 1], "name": "side"}},
        {"id": "ring", "block": "array_of", "inputs": {"entry": {"from": "side.entry"}, "count": 4, "about": [0, 0]}},
        {"id": "both", "block": "list_of", "inputs": {"entries": [{"from": "led.entry"}, {"from": "ring.entries"}]}},
        {"id": "setup", "block": "assemble", "inputs": {"entries": [{"from": "both.entries"}]}},
        {"id": "apart", "block": "assemble",
         "inputs": {"entries": [{"from": "led.entry"}, {"from": "ring.entries"}]}}]}
    editor = GraphEditor(doc)
    targets = {o["name"]: o["targets"] for n in editor.state()["nodes"] if n["id"] == "ring" for o in n["outputs"]}
    assert {"both.entries", "setup.entries", "apart.entries"} <= set(targets["entries"])
    assert editor.handle({"type": "run"})["error"] is None
    names = ["led", "side_1", "side_2", "side_3", "side_4"]
    for node in ("setup", "apart"):
        assert [o.name for o in editor.runner.outputs(node)["scene"].objs] == names
    doc["nodes"][5]["inputs"]["entries"] = [{"from": "setup.scene"}]
    with pytest.raises(GraphError, match="cannot feed"):
        check_graph(doc)


# --- an element that takes an axis itself ----------------------------------------

@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("kind", ["Beam", "Detector", "Photodetector", "Blocker", "Mirror", "IdealLens"])
def test_a_line_on_an_axis_is_across_axis_s(kind, direction):
    """The one block, and the two it replaces, give the same entry."""
    axis, lens = _axis(direction, (1, 2)), run_block("SingletLens", LENS)["entry"]
    for where in ({"along": "7 mm", "width": "4 mm", "off_axis": "1 mm"}, {"width": "4 mm", "turn": "30 deg"},
                  {"from_element": lens, "from_place": "focus", "along": "-2 mm", "width": "3 mm"}):
        ends = _across(axis, **where)
        assert run_block(kind, {"axis": axis, **where}) == run_block(kind, {"p1": ends["p1"], "p2": ends["p2"]})
    half_round = _across(axis, width="4 mm", turn="180 deg")
    against = _across(axis, width="4 mm", facing="against")
    assert (half_round["p1"], half_round["p2"]) == (against["p1"], against["p2"])


def test_a_light_is_turned_and_aimed():
    down = _axis((0, -1), (0, 10))
    beam = run_block("Beam", {"axis": down, "width": "2 mm", "turn": "90 deg"})["entry"]["object"]      # it shines to the right
    assert (beam["p1"]["x"], beam["p2"]["x"]) == pytest.approx((0, 0)) and beam["p1"]["y"] < beam["p2"]["y"]
    for kind in ("SingleRay", "AngleSource"):
        ray = run_block(kind, {"axis": down, "along": "3 mm", "turn": "90 deg"})["entry"]["object"]
        assert (ray["p1"]["x"], ray["p1"]["y"]) == pytest.approx((0, 7))
        assert (ray["p2"]["x"], ray["p2"]["y"]) == pytest.approx((1, 7))
    point = run_block("PointSource", {"axis": down, "along": "3 mm", "off_axis": "2 mm"})["entry"]["object"]
    assert (point["x"], point["y"]) == pytest.approx((-2, 7))


def test_a_designed_element_on_an_axis_is_on_axis_s():
    axis, entry = _axis((0, -1), (3, 4)), run_block("CPC", CPC)["entry"]
    for where in ({}, {"along": "5 mm", "place": "receiver"}, {"off_axis": "1 mm"}):
        want = run_block("on_axis", {"entry": entry, "axis": axis, **where})["entry"]
        assert run_block("CPC", {**CPC, "axis": axis, **where})["entry"] == want
    assert run_block("CPC", {**CPC, "axis": axis, "turn": "10 deg"})["entry"] == run_block(
        "on_axis", {"entry": entry, "axis": axis, "tilt": "10 deg"})["entry"]
    assert run_block("CPC", CPC)["entry"] == entry and "placement" not in entry


@pytest.mark.parametrize("block,inputs,says", [
    ("Detector", {}, "say where it stands: give it an axis, or p1 and p2"),
    ("Detector", {"p1": [0, 0]}, "an axis, or p2"),
    ("Detector", {"p1": [0, 0], "axis": "AXIS"}, "an axis or p1, not both"),
    ("Detector", {"axis": "AXIS"}, "give a width"),
    ("Beam", {"p1": [0, 0], "p2": [1, 0], "along": "3 mm"}, "along places it on an axis: wire one to its axis"),
    ("PointSource", {}, "an axis, or position"),
    ("CPC", {**CPC, "turn": "5 deg"}, "turn places it on an axis"),
    ("CPC", {**CPC, "axis": "AXIS", "place": "door"}, "no place 'door'"),
])
def test_a_place_that_cannot_be_is_refused(block, inputs, says):
    with pytest.raises(BlockTypeError, match=re.escape(says)):
        run_block(block, {k: _axis() if v == "AXIS" else v for k, v in inputs.items()})


def test_what_is_still_to_be_given_is_one_way_or_the_other():
    b = get_block("Detector")
    assert b.needed({}) == ["p1", "p2"] and b.needed({"p1": [0, 0]}) == ["p2"] and b.needed({"axis": {}}) == []
    assert {"axis", "along"} <= set(b.idle({"p1": [0, 0], "p2": [1, 0]})) and {"p1", "p2"} <= set(b.idle({"axis": {}}))
    assert b.describe()["either"] == [["p1", "p2"], ["axis"]]


# --- a pair of plates --------------------------------------------------------------------

NEAR = {"e1": [-0.4, 2], "e2": [0.4, 2], "r1": [-0.5, -2.5], "r2": [0.5, -2.5], "p0": [0, 0.6], "q0": [0, -0.6],
        "faces": ["0.1 mm", "-0.1 mm"], "blend_width": "0.02 mm"}
ALIKE = {"half_angle_deg": "10 deg", "beam_half_angle_deg": "6 deg", "p0": [0, 0], "pitch": "0.5 mm", "count": 2,
         "gap": "0.75 mm", "blend_width": "0.01 mm"}


@pytest.mark.parametrize("plate, given", [("KohlerPlate", NEAR), ("PeriodicKohlerPlate", ALIKE)])
def test_a_pair_is_the_two_plates_of_one_design(plate, given):
    pair = run_block(plate + "Pair", {**given, "name": "pair"})
    for which in ("entrance", "exit"):
        assert pair[which] == run_block(plate, {**given, "which": which, "name": f"pair_{which}"})["entry"]
    assert pair["entries"] == [pair["entrance"], pair["exit"]]
    assert "which" not in [p.name for p in get_block(plate + "Pair").inputs]
    with pytest.raises(BlockTypeError, match="KohlerPlate.which: expected one of"):
        run_block(plate, {**given, "which": "middle"})


def test_a_pair_s_second_plate_is_moved_across_the_light_and_along_it():
    def at(pair, which):
        return run_block("places_of", {"entry": pair[which]})["places"]["exit"]["point"]
    still, moved = (run_block("PeriodicKohlerPlatePair", {**ALIKE, **by}) for by in ({}, {"shift": "0.1 mm", "apart": "0.3 mm"}))
    assert moved["entrance"] == still["entrance"]
    x, y = at(still, "exit")
    assert at(moved, "exit") == pytest.approx([x - 0.1, y - 0.3])          # the light goes down: its right is -x
    with pytest.raises(BlockTypeError, match="PeriodicKohlerPlatePair: apart -0.8 mm takes away all the air"):
        run_block("PeriodicKohlerPlatePair", {**ALIKE, "apart": "-0.8 mm"})


def test_a_pair_is_set_down_on_an_axis_as_one():
    axis = call_block("axis", {"point": [5, 3], "direction": [1, 0]})["axis"]
    pair = call_block("PeriodicKohlerPlatePair", {**ALIKE, "along": "2 mm", "shift": "0.1 mm"}, wired={"axis": axis})
    places = {w: run_block("places_of", {"entry": pair[w]})["places"] for w in ("entrance", "exit")}
    assert places["entrance"]["entrance"]["point"] == pytest.approx([7, 3])
    long = call_block("PeriodicKohlerPlatePair", ALIKE)["entrance"]
    thick = -run_block("places_of", {"entry": long})["places"]["exit"]["point"][1]
    assert places["exit"]["exit"]["point"] == pytest.approx([7 + thick, 2.9])          # its right is down


# --- what an element works out -------------------------------------------------------------

def _told(kind, args, **more):
    out = call_block("worked_out", {"entry": {"recipe": kind, "args": args, **more}})
    return {name: row["value"] for name, row in out["numbers"].items()}


def test_every_element_listed_tells_every_number():
    from ray_tracing_shapely.blocks.worked_out import ROWS
    from ray_tracing_shapely.builder.starters import EXAMPLES
    assert set(ROWS) <= set(sf.list_recipes())
    pairs = {"KohlerPlate": call_block("KohlerPlatePair", NEAR)["exit"], "PeriodicKohlerPlate":
             call_block("PeriodicKohlerPlatePair", ALIKE)["exit"]}
    for kind, rows in ROWS.items():
        if kind in EXAMPLES:
            args = EXAMPLES[kind].args
        elif kind in pairs:
            args = pairs[kind]["args"]
        else:
            continue
        told = _told(kind, args)
        assert list(told) == [row.name for row in rows], kind
        assert all(isinstance(v, str) or v >= 0 for v in told.values()), kind
        assert "worked_out tells" in get_block(kind).describe()["outputs"][0]["doc"]


def test_the_numbers_are_the_element_s():
    cpc = {"receiver_width": 2.0, "half_angle_deg": 30.0}
    told = _told("CPC", cpc)
    assert told["opening_width"] == pytest.approx(4.0) and told["concentration"] == told["most_possible"] == pytest.approx(2.0)
    twice = _told("CPC", cpc, placement={"angle_deg": 20.0, "scale": 2.0, "dx": 3.0, "dy": 0.0})
    assert twice["opening_width"] == pytest.approx(8.0) and twice["concentration"] == pytest.approx(2.0)
    lens = _told("SingletLens", {"radius_front": 50.0, "radius_back": None, "thickness": 2.0, "semi_diameter": 5.0, "n": 1.5})
    assert lens["focal_length"] == pytest.approx(100.0)
    prism = _told("RefractometerPrism", {"n_prism": 1.72, "n_sample_range": [1.3, 1.5], "measuring_surface_length": 20.0})
    assert math.sin(math.radians(prism["critical_angle_from"])) * 1.72 == pytest.approx(1.3)
    with pytest.raises(BlockTypeError, match="worked_out: a Detector works nothing out that it can tell; those that do: AplanaticOptic"):
        run_block("worked_out", {"entry": run_block("Detector", {"p1": [0, 0], "p2": [1, 0]})["entry"]})


def test_one_number_goes_on_by_a_wire():
    cpc = {"recipe": "CPC", "args": {"receiver_width": 2.0, "half_angle_deg": 30.0}}
    assert call_block("length_of", {"entry": cpc, "which": "opening_width", "times": 1.5})["length"] == pytest.approx(6.0)
    assert run_block("number_of", {"entry": cpc, "which": "concentration"}) == {"number": pytest.approx(2.0)}
    for block, which, why in (
            ("angle_of", "opening_width", "gives 'opening_width' as 4 mm: length_of gives that; its angles: none"),
            ("length_of", "opening", "works out no 'opening'; its lengths: opening_width")):
        with pytest.raises(BlockTypeError, match=f"{block}: a CPC {why}"):
            run_block(block, {"entry": cpc, "which": which})


def test_what_takes_the_number_follows_the_element():
    from ray_tracing_shapely.graph import graph_editor
    canvas = graph_editor({"graph_version": 1, "nodes": [
        {"id": "optic", "block": "CPC", "inputs": {"receiver_width": "2 mm", "half_angle_deg": "30 deg"}},
        {"id": "wide", "block": "length_of", "inputs": {"entry": {"from": "optic.entry"}, "which": "opening_width"}},
        {"id": "axis", "block": "axis", "inputs": {"point": [0, 9], "direction": [0, -1]}},
        {"id": "beam", "block": "Beam", "inputs": {"axis": {"from": "axis.axis"}, "along": "0 mm", "width": {"from": "wide.length"}}}]})

    def width():
        assert canvas.handle({"type": "run"})["error"] is None
        at = canvas.editor.runner.outputs("beam")["entry"]["object"]
        return math.dist((at["p1"]["x"], at["p1"]["y"]), (at["p2"]["x"], at["p2"]["y"]))
    assert width() == pytest.approx(4.0)
    canvas.handle({"type": "set", "id": "optic", "input": "half_angle_deg", "value": "20 deg"})
    assert width() == pytest.approx(2.0 / math.sin(math.radians(20.0)))


def test_the_numbers_as_a_table():
    out = run_block("worked_out", {"entry": {"recipe": "CPC", "args": {"receiver_width": 2.0, "half_angle_deg": 30.0}}})
    assert out["numbers"]["opening_width"]["unit"] == "mm"
    assert "CPC works out" in out["picture"] and ">4 mm<" in out["picture"] and ">2 times<" in out["picture"]


@pytest.mark.validation
def test_what_a_fresnel_lens_wastes_is_what_a_trace_loses():
    entry = {"recipe": "FresnelLens", "args": {"focal_distance": 20.0, "semi_diameter": 15.0, "zones": 5}}
    told = _told("FresnelLens", entry["args"])
    width = 2 * (15 + 2000 * math.tan(math.radians(told["groove_spread"] + 0.05)))            # 2 m on: all that is not wasted
    scene = call_block("assemble", {"ray_density": 20, "entries": [
        entry, call_block("AngleSource", {"p1": [0, 0], "p2": [1, 0], "emisAngle": f"{2 * told['half_angle']} deg"})["entry"],
        call_block("Detector", {"p1": [2000, -width / 2], "p2": [2000, width / 2], "name": "far"})["entry"]]})["scene"]
    scene.objs[0].partialReflect = False
    trace = call_block("trace", {"max_rays": 20000}, wired={"scene": scene})["trace"]
    caught = abs(call_block("detector_reading", {"detector": "far"}, wired={"trace": trace})["reading"]["share"])
    assert caught == pytest.approx(1 - told["wasted"], abs=0.01)
    curved = _told("FresnelLens", {**entry["args"], "facets": "conic"})
    assert curved["groove_spread"] == 0.0 and curved["wasted"] > 0.2
    assert "wasted" not in _told("FresnelLens", {**entry["args"], "grooves": "exit"})
