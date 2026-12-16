"""
Python-specific module: tests of a graph drawn on pages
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

import copy

import pytest

pytest.importorskip("pint")

from ray_tracing_shapely.graph import GraphEditor  # noqa: E402
from ray_tracing_shapely.graph.compile import compile_script  # noqa: E402
from ray_tracing_shapely.graph.document import GraphError, check_graph  # noqa: E402
from ray_tracing_shapely.graph.layout import PAGE_COLUMNS  # noqa: E402


def _editor(*more):
    e = GraphEditor()
    for m in ({"type": "template", "name": "raytrace_2d"}, {"type": "choose", "id": "optic", "block": "CPC"},
              {"type": "set", "id": "optic", "input": "receiver_width", "value": "2 mm"},
              {"type": "set", "id": "optic", "input": "half_angle_deg", "value": "30 deg"},
              {"type": "choose", "id": "light", "block": "Beam"}, *more):
        assert e.handle(m)["error"] is None, m
    return e


def _pages(s):
    return {n["id"]: n["page"] for n in s["nodes"]}


def test_a_table_that_fits_is_one_page_and_one_past_it_is_cut_design_then_trace():
    s = _editor().state()
    assert len(s["pages"]) == 1 and set(_pages(s).values()) == {1}
    assert len(s["table"]["pages"][0]) <= PAGE_COLUMNS
    s = _editor({"type": "add", "block": "sweep", "id": "sw"}).state()               # one column more: what uses them
    assert [p["title"] for p in s["pages"]] == ["Design", "Trace and read"]
    on = _pages(s)
    assert {k for k, v in on.items() if v == 1} == {"axis", "optic", "light", "screen"}
    assert {k for k, v in on.items() if v == 2} == {"setup", "traced", "reading", "view", "sw"}
    across = [w for w in s["wires"] if w["pages"][0] != w["pages"][1]]
    assert across and all(w["via"] is None for w in across)                        # drawn as flags, not lines
    assert s["pages"][0]["out"] == s["pages"][1]["in"] == len({w["from"] for w in across})
    assert all(len(cols) <= PAGE_COLUMNS for cols in s["table"]["pages"])
    assert min(n["at"][0] for n in s["nodes"] if n["page"] == 2) == min(n["at"][0] for n in s["nodes"])   # each from its left


def test_a_node_put_on_a_page_stays_there_and_goes_back_to_the_layouts():
    e = _editor({"type": "add", "block": "sweep", "id": "sw"})
    s = e.handle({"type": "page", "id": "sw", "page": 3})                           # a new page
    assert _pages(s)["sw"] == 3 and len(s["pages"]) == 3
    assert next(n for n in s["nodes"] if n["id"] == "sw")["page_given"]
    s = e.handle({"type": "page", "id": "optic", "page": 2})
    assert _pages(s)["optic"] == 2
    s = e.handle({"type": "page", "id": "sw", "page": None})
    assert _pages(s)["sw"] == 2 and len(s["pages"]) == 2
    assert "page must be" in e.handle({"type": "page", "id": "sw", "page": 9})["error"]
    s = e.handle({"type": "rename_page", "page": 2, "title": "Light and readings"})
    assert [p["title"] for p in s["pages"]] == ["Design", "Light and readings"] and e.doc["pages"] == ["", "Light and readings"]
    s = e.handle({"type": "rename_page", "page": 2, "title": ""})
    assert s["pages"][1]["title"] == "Trace and read" and "pages" not in e.doc


def test_pages_are_drawing_only_and_checked():
    e = _editor({"type": "add", "block": "sweep", "id": "sw"}, {"type": "delete", "id": "sw"})
    doc = copy.deepcopy(e.doc)
    paged = copy.deepcopy(doc)
    for n in paged["nodes"]:
        n["page"] = 2
    paged["pages"] = ["One", "Two"]
    assert compile_script(paged) == compile_script(doc)
    for bad, said in (({"page": 0}, "page must be"), ({"page": "2"}, "page must be")):
        wrong = copy.deepcopy(doc)
        wrong["nodes"][0].update(bad)
        with pytest.raises(GraphError, match=said):
            check_graph(wrong)
    with pytest.raises(GraphError, match="pages must be"):
        check_graph({**copy.deepcopy(doc), "pages": "Design"})


def test_a_graph_drawn_freely_has_the_pages_its_nodes_are_put_on():
    e = GraphEditor()
    e.handle({"type": "add", "block": "axis", "id": "a"})
    s = e.handle({"type": "add", "block": "fold", "id": "f", "page": 2})
    assert _pages(s) == {"a": 1, "f": 2} and [p["title"] for p in s["pages"]] == ["Page 1", "Page 2"]
    s = e.handle({"type": "connect", "from": "a.axis", "to": "f.axis"})
    assert s["wires"][0]["pages"] == [1, 2] and s["pages"][0]["out"] == 1 and s["pages"][1]["in"] == 1


def test_a_picture_of_two_pages_draws_them_one_below_the_other():
    import re
    from ray_tracing_shapely.graph import draw_block_graph
    from ray_tracing_shapely.graph.editor import NODE_WIDTH
    e = _editor({"type": "add", "block": "sweep", "id": "sw"})
    svg = draw_block_graph(e).svg
    boxes = {m[0]: (float(m[1]), float(m[2]), float(m[3]))
             for m in re.findall(r'<g class="node" data-id="([^"]+)"><rect x="([-\d.e]+)" y="([-\d.e]+)" width="[\d.]+" '
                                 r'height="([\d.]+)"', svg)}
    assert set(boxes) == {n["id"] for n in e.state()["nodes"]}
    for a, (xa, ya, ha) in boxes.items():                      # no node over another
        for b, (xb, yb, hb) in boxes.items():
            if a < b:
                assert abs(xa - xb) >= NODE_WIDTH or ya + ha <= yb or yb + hb <= ya, (a, b)
    page = _pages(e.state())
    assert max(boxes[n][1] + boxes[n][2] for n in page if page[n] == 1) < min(boxes[n][1] for n in page if page[n] == 2)
    assert svg.count('class="page"') == 1 and "page 2: Trace and read" in svg


def test_a_picture_draws_no_line_between_pages_and_a_page_drops_a_column_emptied_onto_another():
    import re
    from ray_tracing_shapely.graph import draw_block_graph
    e = _editor({"type": "add", "block": "sweep", "id": "sw"})
    s = e.state()
    across = {(w["from"], w["to"]) for w in s["wires"] if w["pages"][0] != w["pages"][1]}
    drawn = set(re.findall(r'<path class="wire" data-from="([^"]+)" data-to="([^"]+)"', draw_block_graph(e).svg))
    assert across and not across & drawn and len(drawn) == len(s["wires"]) - len(across)
    columns = lambda: [[c["title"] for c in cols] for cols in e.state()["table"]["pages"]]  # noqa: E731
    assert "readings, pictures" in columns()[1]
    for nid in ("reading", "view"):                                       # the readings' column, all put on page 3
        e.handle({"type": "page", "id": nid, "page": 3})
    pages = columns()
    assert "readings, pictures" not in pages[1] and "readings, pictures" in pages[2]
