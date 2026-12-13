"""
Python-specific module: test graph templates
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
A template is a graph begun, its choices left blank
===============================================================================
- it has nothing missing but its blanks;
- added to a graph, its names give way to those there, and what it takes is wired from there;
- every block a blank takes fills it, and is wired to the rest;
- a lens chosen has the detector at its focus, a concentrator is lit through
  its opening and read at its receiver: each gives the share it should;
- a graph with a blank is neither run nor compiled, but is saved and reopened;
- a blank is moved, deleted, and follows a node renamed; undo brings it back;
- a block a blank does not take, and a blank that cannot be read, are refused;
- each SMS optic's template is whole, and gives the share its notes say.
===============================================================================
"""

import json

import pytest

pytest.importorskip("pint")

from ray_tracing_shapely.graph import (  # noqa: E402
    TEMPLATES, GraphEditor, GraphError, check_graph, compile_script, draw_block_graph, template,
)
from ray_tracing_shapely.graph.layout import column_of  # noqa: E402
from ray_tracing_shapely.graph.server import GraphServer  # noqa: E402
from ray_tracing_shapely.graph.templates import blocks_for  # noqa: E402


def _begun():
    e = GraphEditor()
    _ok(e, "template", name="raytrace_2d")
    return e


def _ok(e, kind, **fields):
    s = e.handle({"type": kind, **fields})
    assert s["error"] is None, s["error"]
    return s


def _input(e, nid):
    return next(n for n in e.doc["nodes"] if n["id"] == nid).get("inputs", {})


def _reading(e):
    _ok(e, "run")
    return e.runner.outputs("reading")["reading"]


def test_a_template_lacks_only_its_blanks():
    for name in ["raytrace_2d"]:
        doc = template(name)
        check_graph(doc, complete=False)
        assert GraphEditor(doc).missing() == [f"{s['id']}: choose {s['title']}" for s in doc["slots"]]
    e = _begun()
    s = e.state()
    assert [x["id"] for x in s["slots"]] == ["optic", "light"] and s["layout"] == "raytrace_2d" and s["order"] is None
    assert GraphEditor().handle({"type": "template", "name": "x"})["error"].startswith(
        "no template 'x'; templates: raytrace_2d")


def test_two_graphs_of_a_template_are_apart():
    one, two = template("raytrace_2d"), template("raytrace_2d")
    one["nodes"][0]["id"] = "changed"
    one["slots"][0]["options"][0]["inputs"]["name"] = "changed"
    assert two == template("raytrace_2d")


def test_every_block_a_blank_takes_fills_it():
    for slot in template("raytrace_2d")["slots"]:
        names = blocks_for(slot)
        assert len(set(names)) == len(names)
        for block in names:
            e = _begun()
            _ok(e, "choose", id=slot["id"], block=block)
            assert e.selected == slot["id"] and slot["id"] not in {x["id"] for x in e.state()["slots"]}
            entries = {w["from"].split(".")[0] for w in _input(e, "setup")["entries"]}
            assert entries - {"screen"} <= {slot["id"]} and len(entries) == 2, block
    assert {"CPC", "SingletLens", "Mirror", "TIRCollimator"} <= set(blocks_for(template("raytrace_2d")["slots"][0]))


def test_each_fills_its_cell():
    e = _begun()
    cells = {k: e.table().cell[k] for k in ("optic", "light")}
    _ok(e, "choose", id="optic", block="CPC")
    _ok(e, "choose", id="light", block="Beam")
    assert {k: e.table().cell[k] for k in cells} == cells == {"optic": (1, 0), "light": (1, column_of("Beam")[0])}


@pytest.mark.validation
def test_a_lens_has_the_detector_at_its_focus():
    e = _begun()
    _ok(e, "choose", id="optic", block="SingletLens")
    _ok(e, "choose", id="light", block="Beam")
    for name, value in (("radius_front", "50 mm"), ("radius_back", "-50 mm"), ("thickness", "6 mm"),
                        ("semi_diameter", "10 mm"), ("n", 1.5)):
        _ok(e, "set", id="optic", input=name, value=value)
    assert _input(e, "screen")["from_place"] == "focus" and "along" not in _input(e, "screen")
    assert _reading(e)["share"] == pytest.approx(0.96 ** 2, abs=2e-3)          # 4 % lost at each face


@pytest.mark.validation
@pytest.mark.parametrize("first", ["light", "optic"])
def test_a_concentrator_is_lit_through_its_opening_and_read_at_its_receiver(first):
    e = _begun()
    for blank in (first, "optic" if first == "light" else "light"):         # what one sets of the other waits for it
        _ok(e, "choose", id=blank, block={"light": "Beam", "optic": "CPC"}[blank])
    for nid, name, value in (("optic", "receiver_width", "2 mm"), ("optic", "half_angle_deg", "30 deg"),
                             ("light", "emisAngle", "60 deg"), ("setup", "ray_density", 2)):
        _ok(e, "set", id=nid, input=name, value=value)
    assert _reading(e)["share"] == pytest.approx(1.0, abs=2e-3)


def test_a_flat_optic_stands_across_the_axis():
    e = _begun()
    _ok(e, "choose", id="optic", block="IdealLens")
    _ok(e, "choose", id="light", block="Beam")
    _ok(e, "set", id="optic", input="focalLength", value="50 mm")
    _ok(e, "set", id="screen", input="width", value="0.1 mm")
    assert _reading(e)["share"] == pytest.approx(1.0)                           # all of it at 50 mm


@pytest.mark.parametrize("block", ["PointSource", "AngleSource", "SingleRay"])
def test_a_light_stands_on_the_axis_and_aims_along_it(block):
    e = _begun()
    _ok(e, "choose", id="optic", block="IdealLens")
    _ok(e, "set", id="optic", input="focalLength", value="8 mm")
    _ok(e, "choose", id="light", block=block)
    _ok(e, "run")
    entry = e.runner.outputs("light")["entry"]["object"]
    start = entry.get("p1") or entry
    assert (start["x"], start["y"]) == pytest.approx((-10, 0))
    if block != "PointSource":
        assert (entry["p2"]["x"], entry["p2"]["y"]) == pytest.approx((-9, 0))


def test_a_graph_with_a_blank_is_not_finished_but_is_kept(tmp_path):
    e = _begun()
    assert "optic: choose an optic" in e.handle({"type": "run"})["error"]
    with pytest.raises(GraphError, match=r"still to be chosen: optic \(an optic\), light \(a light\)"):
        compile_script(e.document())
    path = str(tmp_path / "g.graph.json")
    _ok(e, "save", path=path)
    again = GraphEditor(path=path)
    assert again.doc == e.doc
    _ok(again, "choose", id="light", block="Beam")
    assert [s["id"] for s in again.state()["slots"]] == ["optic"]


def test_a_blank_is_moved_deleted_and_brought_back():
    e = _begun()
    _ok(e, "select", id="optic")
    _ok(e, "move", id="optic", at=[900, 900])
    assert e.table().cell["optic"] == (1, 0)
    s = _ok(e, "delete", id="optic")
    assert s["selected"] is None and [x["id"] for x in s["slots"]] == ["light"]
    _ok(e, "delete", id="light")
    assert "slots" not in e.doc and e.missing() == []
    assert [x["id"] for x in _ok(e, "undo")["slots"]] == ["light"]
    e.handle({"type": "undo"}), e.handle({"type": "undo"}), e.handle({"type": "undo"})
    assert e.doc["nodes"] == [] and "slots" not in e.doc


def test_a_blank_follows_a_renamed_node_and_does_without_a_deleted_one():
    e = _begun()
    _ok(e, "rename", id="setup", to="bench")
    _ok(e, "rename", id="axis", to="here")
    _ok(e, "delete", id="screen")
    _ok(e, "choose", id="light", block="AngleSource")
    assert _input(e, "light") == {"axis": {"from": "here.axis"}, "along": "-10 mm", "name": "light"}
    _ok(e, "undo")
    _ok(e, "delete", id="here")
    _ok(e, "choose", id="light", block="PointSource")
    assert "axis" not in _input(e, "light")
    assert {"from": "light.entry"} in _input(e, "bench")["entries"]


def test_the_wrong_block_is_refused():
    e = _begun()
    before = e.document()
    assert e.handle({"type": "choose", "id": "light", "block": "Mirror"})["error"] == (
        "light: 'Mirror' is not a light; it takes Beam, FlatLamp, RoundLamp, PointSource, AngleSource, SingleRay")
    assert "no blank 'x'" in e.handle({"type": "choose", "id": "x", "block": "Beam"})["error"]
    assert "the id 'optic' is taken" in e.handle({"type": "add", "block": "CPC", "id": "optic"})["error"]
    assert e.document() == before


@pytest.mark.parametrize("slots,says", [
    ("optic", "slots must be a list"),
    ([{"id": "a b", "title": "x", "options": []}], "a Python name"),
    ([{"id": "screen", "title": "x", "options": []}], "'screen' is taken"),
    ([{"id": "a", "options": []}], "a blank has a title"),
])
def test_a_blank_that_cannot_be_read_is_refused(slots, says):
    with pytest.raises(GraphError, match=says):
        GraphEditor({**template("raytrace_2d"), "slots": slots})


def test_the_picture_shows_the_blanks():
    svg = draw_block_graph(template("raytrace_2d")).svg
    assert svg.count('class="blank"') == 2 and "choose an optic" in svg


def test_the_vs_code_editor_takes_a_template():
    server = GraphServer(runner=None)
    server.request({"type": "load_text", "text": "", "path": "g.graph.json"})
    s = server.request({"type": "template", "name": "raytrace_2d"})
    s = s.get("state", s)
    assert s["error"] is None and json.loads(s["text"])["slots"][0]["id"] == "optic"


def test_a_template_added_to_itself_is_a_second_graph():
    e = GraphEditor()
    _ok(e, "template", name="raytrace_2d")
    _ok(e, "template", name="raytrace_2d")
    nodes = {n["id"]: n for n in e.doc["nodes"]}
    assert len(nodes) == 12 and nodes["traced_2"]["inputs"]["scene"] == {"from": "setup_2.scene"}
    for optic, light in (("optic", "light"), ("optic_2", "light_2")):
        _ok(e, "choose", id=optic, block="SingletLens")
        _ok(e, "choose", id=light, block="Beam")
    assert "slots" not in e.doc
    assert _input(e, "setup_2")["entries"] == [{"from": "screen_2.entry"}, {"from": "optic_2.entry"},
                                               {"from": "light_2.entry"}]
    assert _input(e, "optic_2")["axis"] == {"from": "axis_2.axis"}


@pytest.fixture
def follow_on(monkeypatch):
    """A template that takes another's scene, as a satellite's does."""
    monkeypatch.setitem(TEMPLATES, "again", ("again", lambda: {
        "layout": "raytrace_2d", "takes": ["traced.scene"], "notes": "again",
        "nodes": [{"id": "traced", "block": "trace", "inputs": {}}]}))


def test_one_template_feeds_the_next(follow_on):
    e = _begun()
    s = _ok(e, "template", name="again")
    assert s["notice"] == "traced_2.scene is fed by setup.scene" and e.doc["notes"].endswith("\n\nagain")
    assert _input(e, "traced_2") == {"scene": {"from": "setup.scene"}} and "takes" not in e.doc
    _ok(e, "undo")
    assert len(e.doc["nodes"]) == 6


def test_with_several_to_feed_it_the_selected_one_does(follow_on):
    e = _begun()
    _ok(e, "template", name="raytrace_2d")
    assert "setup.scene, setup_2.scene: select the block" in e.handle({"type": "template", "name": "again"})["error"]
    assert len(e.doc["nodes"]) == 12
    _ok(e, "select", id="setup_2")
    _ok(e, "template", name="again")
    assert _input(e, "traced_3") == {"scene": {"from": "setup_2.scene"}}


def test_with_nothing_to_feed_it_it_waits(follow_on):
    e = GraphEditor()
    _ok(e, "template", name="again")
    assert e.state()["missing"] == ["traced needs scene"]
    e = GraphEditor()
    _ok(e, "add", block="axis")
    assert _ok(e, "template", name="again")["notice"] == "nothing here can feed traced.scene: wire it"


def test_a_broken_satellite_is_left_out(monkeypatch):
    import importlib.metadata
    from ray_tracing_shapely.blocks import registry

    class Broken:
        value = "no_such_module"

        def load(self):
            raise ImportError("no such module")
    monkeypatch.setattr(importlib.metadata, "entry_points", lambda group: [Broken()])
    monkeypatch.setattr(registry, "_SATELLITES", False)
    with pytest.warns(UserWarning, match="no_such_module are left out: ImportError"):
        assert registry.get_block("trace").name == "trace"


def test_a_pair_of_plates_fills_the_optic_s_blank_by_one_wire():
    e = GraphEditor(template("raytrace_2d"))
    assert not e.handle({"type": "choose", "id": "optic", "block": "PeriodicKohlerPlatePair"})["error"]
    doc = e.doc
    entries = next(n for n in doc["nodes"] if n["id"] == "setup")["inputs"]["entries"]
    assert {"from": "optic.entries"} in entries and {"from": "optic.entry"} not in entries


@pytest.mark.validation
@pytest.mark.parametrize("name, share", [("sms_rr", 0.91), ("sms_rx", 0.96 * 11 / 12), ("sms_xr", 1 - 14 / 42), ("sms_xx", 1 - 4.27 / 5.9),
                                         ("sms_rxi", None)])
def test_an_sms_optic_s_template_runs_whole(name, share):
    e = GraphEditor()
    _ok(e, "template", name=name)
    assert "slots" not in e.doc
    got = _reading(e)["share"]
    assert got > 0.25 if share is None else got == pytest.approx(share, abs=0.05)
