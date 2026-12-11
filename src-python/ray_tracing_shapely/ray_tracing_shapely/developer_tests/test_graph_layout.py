"""
Python-specific module: test graph layout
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
A layout keeps a graph's nodes in its table
===============================================================================
- every block of the catalogue has a column, and an axis row 1;
- a graph of a concentrator goes to the cells the table says, whatever order
  its document lists it in;
- lights stand above detectors, and readings above pictures;
- two scenes are two groups of rows, and no two nodes share a cell;
- a node dragged comes back to its column, and changes the order in it;
- laid out again, a graph stays as it is; without a layout it stays put;
- a wire passes behind no node, on the canvas and in the picture;
- the layout changes nothing that is computed;
- an unknown layout is refused.
===============================================================================
"""

import copy
import json
import random
import re
import shutil
import subprocess

import pytest

pytest.importorskip("pint")

from ray_tracing_shapely.blocks import catalogue  # noqa: E402
from ray_tracing_shapely.graph import (  # noqa: E402
    GraphEditor, GraphError, compile_script, draw_block_graph,
)
from ray_tracing_shapely.graph.editor import NODE_HEAD, NODE_WIDTH, PORT_ROW, node_height  # noqa: E402
from ray_tracing_shapely.graph.layout import LAYOUTS, column_of, is_axis  # noqa: E402


def _w(end):
    return {"from": end}


def _n(nid, block, **inputs):
    return {"id": nid, "block": block, "inputs": inputs}


def _doc(*nodes, layout="raytrace_2d"):
    return {"graph_version": 1, "layout": layout, "nodes": copy.deepcopy(list(nodes))}


def _across(nid, place, along):
    return _n(nid, "across_axis", axis=_w("axis.axis"), from_element=_w("placed.entry"), from_place=place, along=along)


CPC = [
    _n("axis", "axis", point=[0, 0], direction=[0, -1]),
    _n("cpc", "CPC", receiver_width="2 mm", half_angle_deg="30 deg"),
    _n("placed", "on_axis", entry=_w("cpc.entry"), axis=_w("axis.axis"), place="receiver"),
    _n("side", "Blocker", p1=[3, 0], p2=[4, 0]),
    _n("tube", "array_of", entry=_w("side.entry"), count=2, step=[1, 0]),
    _across("at_light", "opening", "0.01 mm"), _across("at_screen", "receiver", "0.001 mm"),
    _n("light", "Beam", p1=_w("at_light.p1"), p2=_w("at_light.p2"), emisAngle="60 deg", name="light"),
    _n("screen", "Detector", p1=_w("at_screen.p1"), p2=_w("at_screen.p2"), name="screen"),
    _n("setup", "assemble", entries=[_w("placed.entry"), _w("light.entry"), _w("screen.entry"), _w("tube.entries")],
       axes=[_w("axis.axis")]),
    _n("traced", "trace", scene=_w("setup.scene"), max_rays=3000),
    _n("reading", "detector_reading", trace=_w("traced.trace"), detector="screen"),
    _n("view", "scene_view", scene=_w("setup.scene"), trace=_w("traced.trace")),
]
#: (row, column) from 1, as the table is told.
CELLS = {"axis": (1, 1), "cpc": (2, 1), "side": (3, 1), "placed": (2, 2), "tube": (3, 2), "at_light": (2, 3),
         "at_screen": (3, 3), "light": (2, 4), "screen": (3, 4), "setup": (2, 5), "traced": (2, 6),
         "reading": (2, 7), "view": (3, 7)}

#: Two scenes, lit and read by the same things.
TWO = [
    _n("lens", "SingletLens", radius_front="50 mm", radius_back="-50 mm", thickness="6 mm", semi_diameter="10 mm"),
    _n("other", "CPC", receiver_width="2 mm", half_angle_deg="30 deg"),
    _n("lamp", "PointSource", position=[0, 0]), _n("eye", "Detector", p1=[0, 0], p2=[0, 5], name="eye"),
    *(n for k, optic in (("a", "lens"), ("b", "other")) for n in (
        _n(f"{k}_setup", "assemble", entries=[_w(f"{optic}.entry"), _w("lamp.entry"), _w("eye.entry")]),
        _n(f"{k}_traced", "trace", scene=_w(f"{k}_setup.scene")),
        _n(f"{k}_view", "scene_view", scene=_w(f"{k}_setup.scene"), trace=_w(f"{k}_traced.trace")))),
]


def _cells(editor):
    return {n: (r + 1, c + 1) for n, (r, c) in editor.table().cell.items()}


def _at(editor):
    return {n["id"]: n["at"] for n in editor.doc["nodes"]}


def test_every_block_has_a_column():
    for b in catalogue():
        if is_axis(b["name"]):
            continue
        col, rank = column_of(b["name"])
        assert 0 <= col <= len(LAYOUTS["raytrace_2d"].columns) and rank in (0, 1), b["name"]
    assert {n for n in (b["name"] for b in catalogue()) if is_axis(n)} == {"axis", "axis_at", "fold", "split"}
    assert [column_of(n) for n in ("PointSource", "Detector", "CPC", "Mirror", "assemble", "trace", "scene_view")] == [
        (3, 0), (3, 1), (0, 0), (0, 0), (4, 0), (5, 0), (6, 1)]


@pytest.mark.parametrize("seed", [None, 1, 2, 3])
def test_a_graph_goes_to_its_cells(seed):
    nodes = list(CPC)
    if seed is not None:                                # but the optics, whose order is the document's
        random.Random(seed).shuffle(nodes)
        if nodes.index(CPC[3]) < nodes.index(CPC[1]):
            i, j = nodes.index(CPC[3]), nodes.index(CPC[1])
            nodes[i], nodes[j] = nodes[j], nodes[i]
        if nodes.index(CPC[4]) < nodes.index(CPC[2]):
            i, j = nodes.index(CPC[4]), nodes.index(CPC[2])
            nodes[i], nodes[j] = nodes[j], nodes[i]
    e = GraphEditor(_doc(*nodes))
    assert _cells(e) == CELLS
    table = e.table()
    for nid, (r, c) in table.cell.items():
        assert _at(e)[nid] == [table.columns[c]["x"], table.rows[r]["y"]]


def test_the_columns_are_where_they_are_in_every_graph():
    """The same place with few nodes as with many, with an axis or without."""
    small = GraphEditor(_doc(_n("lamp", "PointSource"), _n("setup", "assemble", entries=[_w("lamp.entry")])))
    large = GraphEditor(_doc(*CPC))
    assert _at(small)["lamp"] == _at(large)["light"] and _at(small)["setup"] == _at(large)["setup"]


def test_two_scenes_are_two_groups_of_rows():
    cells = _cells(GraphEditor(_doc(*TWO)))
    assert cells["a_setup"] == (2, 5) and cells["lamp"] == (2, 4) and cells["eye"] == (3, 4)
    assert cells["a_view"][0] < cells["b_setup"][0] == cells["other"][0] == cells["b_traced"][0]
    assert len(set(cells.values())) == len(cells)


def test_a_dragged_node_comes_back_to_its_column():
    e = GraphEditor(_doc(*CPC))
    before = _at(e)
    e.handle({"type": "move", "id": "light", "at": [0, 0]})
    assert _at(e) == before
    e.handle({"type": "move", "id": "screen", "at": [900, 0]})          # above the light: lights stay above
    assert _at(e) == before
    e.handle({"type": "move", "id": "side", "at": [0, 5000]})
    assert _at(e) == before


def test_dragging_up_or_down_changes_the_order():
    e = GraphEditor(_doc(_n("one", "PointSource"), _n("two", "PointSource")))
    e.handle({"type": "add", "block": "PointSource", "id": "three", "at": [0, 0]})
    assert [n for n, _ in sorted(_cells(e).items(), key=lambda x: x[1])] == ["one", "two", "three"]
    e.handle({"type": "move", "id": "three", "at": [700, 10]})
    assert [n for n, _ in sorted(_cells(e).items(), key=lambda x: x[1])] == ["three", "one", "two"]
    e.handle({"type": "undo"})
    assert [n for n, _ in sorted(_cells(e).items(), key=lambda x: x[1])] == ["one", "two", "three"]


def test_laid_out_again_it_stays(tmp_path):
    for nodes in (CPC, TWO):
        e = GraphEditor(_doc(*nodes))
        path = str(tmp_path / "g.graph.json")
        e.handle({"type": "save", "path": path})
        assert GraphEditor(path=path).doc == e.doc


def test_a_layout_taken_and_left():
    e = GraphEditor(_doc(*CPC, layout=None))
    free = _at(e)
    assert e.state()["table"] is None and all("via" not in w for w in e.state()["wires"])
    s = e.handle({"type": "layout", "name": "raytrace_2d"})
    assert s["layout"] == "raytrace_2d" and _cells(e) == CELLS and s["table"]["pages"][0][4]["title"] == "scene"
    kept = _at(e)
    e.handle({"type": "layout", "name": None})
    assert "layout" not in e.doc and _at(e) == kept                     # drawn freely again, from where it stands
    e.handle({"type": "undo"}), e.handle({"type": "undo"})
    assert _at(e) == free


def test_an_unknown_layout_is_refused():
    e = GraphEditor(_doc(*CPC, layout=None))
    assert e.handle({"type": "layout", "name": "hexagons"})["error"].startswith("no layout 'hexagons'; layouts: raytrace_2d")
    assert e.doc["layout"] is None and e.state()["table"] is None
    with pytest.raises(GraphError, match="no layout 'hexagons'"):
        GraphEditor(_doc(*CPC, layout="hexagons"))


def test_a_graph_computes_the_same_with_a_layout():
    assert compile_script(_doc(*CPC)) == compile_script({k: v for k, v in _doc(*CPC).items() if k != "layout"})


# --- the wires -------------------------------------------------------------------

def _inside(points, box):
    x0, y0, x1, y1 = box
    return [p for p in points if x0 < p[0] < x1 and y0 < p[1] < y1]


def _bezier(a, b, n=60):
    dx = max(40.0, abs(b[0] - a[0]) / 2)
    (p, q, r, s) = (a, (a[0] + dx, a[1]), (b[0] - dx, b[1]), b)
    return [tuple((1 - t)**3 * p[i] + 3 * (1 - t)**2 * t * q[i] + 3 * (1 - t) * t * t * r[i] + t**3 * s[i] for i in (0, 1))
            for t in (k / n for k in range(1, n))]


def _along(points, n=60):
    return [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)
            for a, b in zip(points, points[1:]) for k in range(1, n)]


@pytest.mark.parametrize("nodes", [CPC, TWO], ids=["cpc", "two"])
def test_a_wire_passes_behind_no_node(nodes):
    s = GraphEditor(_doc(*nodes)).state()
    by_id = {n["id"]: n for n in s["nodes"]}
    shown = {k: [p for p in n["inputs"] if p["shown"]] for k, n in by_id.items()}
    boxes = {k: (*n["at"], n["at"][0] + NODE_WIDTH, n["at"][1] + node_height(len(shown[k]) + len(n["outputs"])))
             for k, n in by_id.items()}
    for w in s["wires"]:
        (src, out), (dst, inp) = w["from"].split("."), w["to"].split(".")
        a, b = by_id[src], by_id[dst]
        i = [p["name"] for p in a["outputs"]].index(out)
        j = [p["name"] for p in shown[dst]].index(inp) + len(b["outputs"])
        pa = (a["at"][0] + NODE_WIDTH, a["at"][1] + NODE_HEAD + PORT_ROW * (i + 0.5))
        pb = (b["at"][0], b["at"][1] + NODE_HEAD + PORT_ROW * (j + 0.5))
        if w["via"] is None:
            line = _bezier(pa, pb)
        else:
            x1, y, x2 = w["via"]
            line = _along([pa, (x1, pa[1]), (x1, y), (x2, y), (x2, pb[1]), pb])
        for k, box in boxes.items():
            assert not _inside(line, box), (w, k)


def test_the_picture_has_the_table():
    svg = draw_block_graph(_doc(*CPC)).svg
    assert svg.count('class="column"') == 7 and svg.count('class="axes"') == 1 and "lights, detectors" in svg
    tops = {k: float(re.search(rf'data-id="{k}"><rect x="[^"]*" y="([^"]*)"', svg)[1]) for k in CELLS}
    assert tops["cpc"] == tops["setup"] == tops["reading"] and tops["axis"] < tops["cpc"] < tops["view"]
    assert 'class="column"' not in draw_block_graph(_doc(*CPC, layout=None)).svg


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_page_draws_a_routed_wire(tmp_path):
    pytest.importorskip("anywidget")
    from ray_tracing_shapely.graph.widget import _ESM
    (tmp_path / "graph.mjs").write_text(_ESM, encoding="utf-8")
    (tmp_path / "t.mjs").write_text("""
import { viaPath } from "./graph.mjs";
console.log(JSON.stringify(viaPath({x: 0, y: 0}, {x: 100, y: 80}, [20, 40, 80], 8)));
""", encoding="utf-8")
    out = subprocess.run(["node", "t.mjs"], cwd=tmp_path, capture_output=True, text=True, check=True).stdout
    from ray_tracing_shapely.graph.picture import _rounded
    ours = _rounded([(0, 0), (20, 0), (20, 40), (80, 40), (80, 80), (100, 80)])
    assert json.loads(out) == ours                              # the canvas and the picture draw it alike
