"""
Python-specific module: test blocks view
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
A scene and a graph of blocks, seen: `scene_view` and `draw_block_graph`
===============================================================================
- the scene's picture holds each object's name and, unless none are asked
  for, rays; the scene is not changed; the trace's rays are the ones drawn,
  and another scene's trace is refused, as are a tiny size and a negative
  number of rays;
- of a trace's rays, those kept are whole: each with its parent;
- a picture's JSON form is its SVG text;
- the graph's picture holds each node and each wire, finished or not;
- a compiled cell ends with its picture, and a fresh node on the canvas
  carries it.
===============================================================================
"""

import json
import re

import pytest

pytest.importorskip("pint")

from ray_tracing_shapely.analysis import scene_file as sf  # noqa: E402
from ray_tracing_shapely.blocks import BlockTypeError, call_block, run_block  # noqa: E402
from ray_tracing_shapely.blocks.types import PICTURE, Picture  # noqa: E402
from ray_tracing_shapely.blocks.view import _in_sight, _some_rays  # noqa: E402
from ray_tracing_shapely.graph import GraphEditor, GraphError, draw_block_graph, node_source  # noqa: E402

SOURCE = {"position": [0, 0], "name": "led"}
DETECTOR = {"p1": [5, 10], "p2": [-5, 10], "name": "screen"}


def _scene():
    return call_block("assemble", {"entries": [run_block("PointSource", SOURCE)["entry"],
                                               run_block("Detector", DETECTOR)["entry"]]})["scene"]


def _view(scene, **inputs):
    return call_block("scene_view", inputs, wired={"scene": scene})["picture"].svg


def graph():
    return {"graph_version": 1, "nodes": [
        {"id": "led", "block": "PointSource", "inputs": SOURCE},
        {"id": "screen", "block": "Detector", "inputs": DETECTOR},
        {"id": "setup", "block": "assemble",
         "inputs": {"entries": [{"from": "led.entry"}, {"from": "screen.entry"}]}},
        {"id": "look", "block": "scene_view", "inputs": {"scene": {"from": "setup.scene"}, "rays": 4}}]}


def test_the_scene_s_picture():
    scene = _scene()
    before = json.dumps(sf.scene_to_dict(scene), sort_keys=True)
    with_rays, without = _view(scene, rays=10), _view(scene, rays=0)
    for svg in (with_rays, without):
        assert "led" in svg and "screen" in svg
    assert with_rays.count("<line") > without.count("<line")
    assert json.dumps(sf.scene_to_dict(scene), sort_keys=True) == before
    assert 'width="300' in _view(scene, width=300, height=200)


def test_the_trace_s_rays_and_the_refusals():
    scene = _scene()
    trace = call_block("trace", {"max_rays": 5000}, wired={"scene": scene})["trace"]
    seen = call_block("scene_view", {"rays": 5}, wired={"scene": scene, "trace": trace})["picture"].svg
    assert seen.count("<line") > _view(scene, rays=0).count("<line")
    other = call_block("assemble", {"entries": [run_block("PointSource", SOURCE)["entry"]]})["scene"]
    with pytest.raises(BlockTypeError, match="another scene"):
        call_block("scene_view", {}, wired={"scene": other, "trace": trace})
    with pytest.raises(BlockTypeError, match="50 pixels"):
        _view(scene, width=10)
    with pytest.raises(BlockTypeError, match="0 or more"):
        _view(scene, rays=-1)


def test_the_rays_kept_are_whole():
    class Seg:
        p1 = p2 = {"x": 0.0, "y": 0.0}

        def __init__(self, uuid, parent_uuid=None):
            self.uuid, self.parent_uuid = uuid, parent_uuid

    segments = []
    for k in range(10):                               # each ray: launched, then reflected and refracted
        segments += [Seg(f"{k}"), Seg(f"{k}r", f"{k}"), Seg(f"{k}t", f"{k}"), Seg(f"{k}tt", f"{k}t")]
    kept = {s.uuid for s in _some_rays(segments, 2)}
    assert kept == {f"{k}{t}" for k in (2, 7) for t in ("", "r", "t", "tt")}
    assert len(_some_rays(segments, 99)) == 40 and _some_rays(segments, 0) == []


def test_the_rays_kept_of_a_spread_beam_go_every_way():
    beam = call_block("Beam", {"p1": [0, 0], "p2": [0, 10], "emisAngle": "40 deg", "name": "wide"})["entry"]
    scene = call_block("assemble", {"entries": [beam], "ray_density": 1})["scene"]
    segments = call_block("trace", {"scene": scene})["trace"].result.segments
    kept = _some_rays(segments, 10)
    up = [s.p2["y"] > s.p1["y"] for s in kept]
    assert len(kept) == 10 < len(segments) and 3 <= sum(up) <= 7


def test_a_picture_without_the_names():
    entry = call_block("Mirror", {"p1": [0, 0], "p2": [0, 10], "name": "shiny"})["entry"]
    scene = call_block("assemble", {"entries": [entry]})["scene"]
    assert ">shiny<" in _view(scene) and ">shiny<" not in _view(scene, names=False)


def test_a_picture_of_one_object():
    small = call_block("Mirror", {"p1": [100, 0], "p2": [100, 1], "name": "small"})["entry"]
    wide = call_block("CPC", {"receiver_width": "2 mm", "half_angle_deg": "30 deg", "name": "cone"})["entry"]
    scene = call_block("assemble", {"entries": [small, wide]})["scene"]

    def width(**more):
        return float(re.search(r'viewBox="([^"]*)"', _view(scene, rays=0, **more)).group(1).replace(",", " ").split()[2])
    assert width(show="small") < 3 < width(show="cone") < 20 < width()
    with pytest.raises(BlockTypeError, match="no object is named 'big'; the scene's: small, cone"):
        _view(scene, show="big")


def test_a_picture_s_json_form():
    text = "<svg></svg>"
    assert PICTURE.format(PICTURE.parse(text)) == text and Picture(text)._repr_svg_() == text
    for bad in ("a drawing", 3):
        with pytest.raises(BlockTypeError, match="SVG"):
            PICTURE.parse(bad)


def test_the_graph_s_picture():
    svg = draw_block_graph(graph()).svg
    for nid in ("led", "screen", "setup", "look"):
        assert f'data-id="{nid}"' in svg
    for wire in (("led.entry", "setup.entries"), ("screen.entry", "setup.entries"), ("setup.scene", "look.scene")):
        assert f'data-from="{wire[0]}" data-to="{wire[1]}"' in svg
    assert svg.count('class="wire"') == 3

    unfinished = graph()
    del unfinished["nodes"][3]["inputs"]["scene"]
    svg = draw_block_graph(unfinished).svg
    assert svg.count('class="node"') == 4 and svg.count('class="wire"') == 2
    assert draw_block_graph(GraphEditor(unfinished)).svg.count('class="node"') == 4
    with pytest.raises(GraphError):
        draw_block_graph({"nodes": []})


def test_a_picture_in_the_notebook_and_on_the_canvas():
    nodes = {n["id"]: n for n in graph()["nodes"]}
    assert node_source(nodes["look"]).splitlines()[-1] == "look['picture']"
    assert node_source(nodes["setup"]).splitlines()[-1] == "})"
    editor = GraphEditor(graph())
    pictures = lambda s: {n["id"]: n["picture"] for n in s["nodes"]}  # noqa: E731
    assert set(pictures(editor.state()).values()) == {None}
    state = editor.handle({"type": "run"})
    assert state["error"] is None
    shown = pictures(state)
    assert shown.pop("look").lstrip().startswith(("<svg", "<?xml")) and set(shown.values()) == {None}


def test_the_rays_are_drawn_by_the_brightest_one_launched():
    import copy
    from types import SimpleNamespace

    class S(SimpleNamespace):
        total_brightness = property(lambda self: self.brightness_s + self.brightness_p)

        def copy(self):
            return copy.copy(self)

    launched = S(parent_uuid=None, brightness_s=0.0003, brightness_p=0.0003)
    half, strong = S(parent_uuid="a", brightness_s=0.0003, brightness_p=0.0), S(parent_uuid="a", brightness_s=0.01,
                                                                                brightness_p=0.0)
    assert [round(s.total_brightness, 9) for s in _in_sight([launched, half, strong])] == [1.0, 0.5, 1.0]
