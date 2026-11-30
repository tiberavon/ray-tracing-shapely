"""
Python-specific module: test symmetry builder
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
Symmetry seen and asked for: the drawing, the builder's messages, the tools,
and the user's constraints saved with the scene (Example 9.1 RR lens, Chaves)
===============================================================================
- the drawing: the mirror line dashed, a link for every pair of points the
  lens declares and none for its edges or itself, each with its constraint id
  and residual (KB6), coloured on the fixed scale (0, tolerance, 10x);
- the builder's messages, with no browser: a handle's partner in the state; a
  preview moves both and names the partner; an apply writes ``symmetric``
  true, a declared break false; the break reads broken, worst first, and its
  link turns red; undo brings it back;
- the user's constraints: declared through the editor (undoable), saved in the
  scene file under ``symmetry`` (version 1.2), read back the same; a 1.1 file
  has none; an unreadable one is refused; a constraint that does not resolve,
  or names a line nobody declared, is refused;
- the four tools: lists, the report filtered, declare, infer proposed and
  accepted; errors are values and say where the names are listed (KA2, KA4).
===============================================================================
"""

import json
import re

import pytest

from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.analysis.sculpt_layer import residual_color
from ray_tracing_shapely.builder import SceneEditor
from ray_tracing_shapely.builder import agentic as tools
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.point_source import PointSource
from ray_tracing_shapely.core.scene_objs.other.detector import Detector
from ray_tracing_shapely.optical_elements import symmetry as sym
from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens


def _scene(two_sources=False):
    scene = Scene()
    scene.ray_density = 2.0
    scene.add_object(RRLens(scene, (-1.0, 2.0), (1.0, 2.0), (-0.5, -2.0), (0.5, -2.0),
                            seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, name="lens"))
    for name, x in (("E1", -1.0), ("E2", 1.0))[:2 if two_sources else 1]:
        src = PointSource(scene, {"x": x, "y": 2.0, "brightness": 0.5})
        src.name = name
        scene.add_object(src)
    det = Detector(scene, {"p1": {"x": -0.6, "y": -2.0}, "p2": {"x": 0.6, "y": -2.0}})
    det.name = "R"
    scene.add_object(det)
    return scene


def _ok(e, message, draw=False):
    s = e.handle(message, draw=draw)
    assert s["error"] is None, s["error"]
    return s


def _elements(svg, cls):
    return [m.group(0) for m in re.finditer(rf'<(?:line|circle)[^>]*class="{cls}"[^>]*>', svg)]


def _attr(el, name):
    return re.search(rf'{name}="([^"]*)"', el).group(1)


@pytest.fixture(scope="module")
def sculpting():
    e = SceneEditor(_scene(), quick_max_rays=0)
    _ok(e, {"type": "sculpt_start", "glass": "lens"})
    return e


def test_the_drawing_has_the_line_and_every_pair_with_its_id(sculpting):
    svg = sculpting.state(draw=True)["svg"]
    lines = _elements(svg, "sculpt-mirror-line")
    assert len(lines) == 1 and _attr(lines[0], "data-line") == "axis" and _attr(lines[0], "data-owner") == "lens"
    assert "stroke-dasharray" in lines[0]
    own = sym.declared(sculpting._obj("lens"))
    pairs = {c.id for c in own.constraints if isinstance(c, sym.Symmetric)
             and isinstance(c.a, (sym.PointRef, sym.VertexRef))}
    drawn = _elements(svg, "sculpt-symmetry-pair")
    assert {_attr(el, "data-constraint-id") for el in drawn} == pairs and len(drawn) == len(pairs) == 54
    assert all(_attr(el, "data-status") == "holds" and float(_attr(el, "data-distance")) < 1e-9 for el in drawn)
    group = re.search(r'<g[^>]*id="sculpt-symmetry"[^>]*>', svg).group(0)
    assert _attr(group, "data-not-drawn") == "3"            # the two edge constraints and the lens itself


def test_the_residual_scale_is_fixed():
    green, amber, red = residual_color(0.0), residual_color(1.0), residual_color(10.0)
    assert (green, amber, red) == ("#38a169", "#d69e2e", "#c53030")
    assert residual_color(50.0) == red and residual_color(float("inf")) == "#a0aec0"
    assert residual_color(0.5) not in (green, amber)


def test_a_drag_moves_both_unless_it_is_a_declared_break():
    e = SceneEditor(_scene(), quick_max_rays=0)
    s = _ok(e, {"type": "sculpt_start", "glass": "lens"})
    handles = {h["handle_id"]: h for h in s["sculpt"]["handles"]}
    assert handles["lens/X/20"]["partner"] == "lens/X/31" and handles["lens/X/31"]["partner"] == "lens/X/20"
    assert s["symmetry"]["broken"] == 0 and s["symmetry"]["total"] == 57

    alone = _ok(e, {"type": "sculpt_preview", "handle_id": "lens/X/20", "delta": 1e-4, "symmetric": False})
    both = _ok(e, {"type": "sculpt_preview", "handle_id": "lens/X/20", "delta": 1e-4})
    assert alone["sculpt"]["preview"]["partner"] is None and both["sculpt"]["preview"]["partner"] == "lens/X/31"
    a, b = alone["sculpt"]["preview"]["bundles"], both["sculpt"]["preview"]["bundles"]
    assert any(a[k]["spread_after"] != b[k]["spread_after"] for k in a)   # the partner's move counted

    _ok(e, {"type": "sculpt_apply", "handle_id": "lens/X/20", "delta": 1e-4})
    s = _ok(e, {"type": "sculpt_apply", "handle_id": "lens/N/14", "delta": -5e-5, "symmetric": False}, draw=True)
    assert [x.get("symmetric") for x in e._obj("lens")._construction_args["edits"]] == [True, False]
    rows = s["symmetry"]["entries"]
    assert s["symmetry"]["broken"] >= 1 and rows[0]["status"] == "broken"
    assert rows[0]["id"] in ("symmetric:lens/N/14~lens/N/37@axis", "symmetric_edges:lens/N~lens/N@axis")
    pair = next(el for el in _elements(s["svg"], "sculpt-symmetry-pair")
                if _attr(el, "data-constraint-id") == "symmetric:lens/N/14~lens/N/37@axis")
    assert _attr(pair, "data-status") == "broken" and float(_attr(pair, "data-distance")) == pytest.approx(5e-5)
    assert 'stroke="#c53030"' in pair                        # 5e-5 is far past ten times the tolerance
    held = next(el for el in _elements(s["svg"], "sculpt-symmetry-pair")
                if _attr(el, "data-constraint-id") == "symmetric:lens/X/20~lens/X/31@axis")
    assert _attr(held, "data-status") == "holds"            # the symmetric move kept its pair

    s = _ok(e, {"type": "sculpt_undo"})
    assert s["symmetry"]["broken"] == 0
    refused = e.handle({"type": "sculpt_preview", "handle_id": "lens/X/20", "delta": 1e-4, "symmetric": "yes"})
    assert "symmetric is true or false" in refused["error"]


def test_user_constraints_are_saved_with_the_scene_and_read_back(tmp_path):
    e = SceneEditor(_scene(two_sources=True), quick_max_rays=0)
    s = _ok(e, {"type": "symmetry_declare", "constraints": [
        {"kind": "symmetric", "a": {"object": "E1"}, "b": {"object": "E2"}, "about": "axis"},   # the lens's line
        {"kind": "symmetric", "a": {"object": "R"}, "b": {"object": "R"}, "about": "axis"}]})
    assert s["symmetry"]["total"] == 59                     # the rows: the worst 50; the counts: all
    user = sym.scene_report(e.scene, owner=sym.USER).report.entries
    assert len(user) == 2 and all(r.status == "holds" and r.scope == "light" for r in user)
    data = sf.scene_to_dict(e.scene)
    assert data["version"] == "1.2" and [c["kind"] for c in data["symmetry"]["constraints"]] == ["symmetric"] * 2
    assert data["symmetry"]["lines"] == [{"name": "axis", "point": [0.0, 0.0], "direction": [0.0, 1.0]}]
    path = sf.save_scene(e.scene, tmp_path / "lens.scene.json")
    again = sf.load_scene(path)
    assert sym.user_symmetry(again).as_dict() == sym.user_symmetry(e.scene).as_dict()
    assert sf.scene_to_dict(again) == data
    assert sym.scene_report(again).report.all_hold

    # a declared constraint is a change like any other: undone, the scene has none, and saves none
    s = _ok(e, {"type": "undo"})
    assert sym.user_symmetry(e.scene) is None and "symmetry" not in sf.scene_to_dict(e.scene)
    assert all(r["owner"] == "lens" for r in s["symmetry"]["entries"])

    # a 1.1 file has no user constraints; an unreadable symmetry is refused, naming it
    old = dict(data, version="1.1")
    old.pop("symmetry")
    assert sym.user_symmetry(sf.scene_from_dict(old)) is None
    with pytest.raises(sf.SceneFileError, match="symmetry cannot be read"):
        sf.scene_from_dict(dict(data, symmetry={"constraints": [{"kind": "spiral"}]}))


def test_a_declaration_that_does_not_resolve_is_refused():
    e = SceneEditor(_scene(), quick_max_rays=0)
    s = e.handle({"type": "symmetry_declare", "constraints": [
        {"kind": "on_line", "a": {"object": "ghost"}, "line": "axis"}]})
    assert "does not resolve" in s["error"] and "ghost" in s["error"]
    s = e.handle({"type": "symmetry_declare", "constraints": [
        {"kind": "on_line", "a": {"object": "E1"}, "line": "tilted"}]})
    assert "no mirror line 'tilted'" in s["error"] and "declared: axis" in s["error"]
    s = e.handle({"type": "symmetry_clear"})
    assert "no declared constraints" in s["error"]
    assert sym.user_symmetry(e.scene) is None and not e._undo


def _tool(out, ok=True):
    json.dumps(out)                                          # KA3
    assert out["status"] == ("ok" if ok else "error"), out
    return out["data"] if ok else out["message"]


def test_the_symmetry_tools():
    tools.attach(_scene(two_sources=True))
    try:
        listed = _tool(tools.list_symmetry_constraints(max_items=5))
        assert listed["owners"] == ["lens"] and listed["total"] == 57 and listed["truncated"]
        assert listed["lines"] == [{"owner": "lens", "name": "axis", "point": [0.0, 0.0], "direction": [0.0, 1.0]}]
        rep = _tool(tools.symmetry_report(top=3))
        assert rep["holds"] == 57 and rep["shown"] == 3 and rep["optics_hold"]

        found = _tool(tools.infer_symmetry([0, 0], [0, 1], name="axis", max_items=200))
        ids = {r["id"] for r in found["proposed"]}
        assert "symmetric:E1~E2@axis" in ids and "symmetric:lens/N/0~lens/N/51@axis" in ids
        lens_own = {r["id"] for r in found["proposed"] if r["already_declared"]}
        assert len(lens_own) >= 50 and found["new"] == found["total"] - len(lens_own)
        accepted = _tool(tools.infer_symmetry([0, 0], [0, 1], name="axis", accept=True))
        assert accepted["accepted"] == found["new"]
        user = _tool(tools.symmetry_report(owner="user", top=100))
        assert user["total"] == found["new"] and user["broken"] == 0
        assert any(r["id"] == "symmetric:E1~E2@axis" for r in user["entries"])

        again = _tool(tools.declare_symmetry([{"kind": "on_line", "a": {"object": "E1"}, "line": "axis"}]))
        assert again["added"] == 1 and again["broken"] == 1 and again["worst"]["id"] == "on_line:E1@axis"
        broken = _tool(tools.symmetry_report(status="broken"))
        assert [r["id"] for r in broken["entries"]] == ["on_line:E1@axis"] and broken["matching"] == 1

        assert "owners: lens, user" in _tool(tools.symmetry_report(owner="nope"), ok=False)
        assert "list_symmetry_constraints" in _tool(tools.list_symmetry_constraints(owner="nope"), ok=False)
        assert "status is" in _tool(tools.symmetry_report(status="maybe"), ok=False)
        assert "non-empty list" in _tool(tools.declare_symmetry([]), ok=False)
        assert "no constraint kind" in _tool(tools.declare_symmetry([{"kind": "spiral"}]), ok=False)
        assert "point and direction" in _tool(tools.infer_symmetry([0], [0, 1]), ok=False)
        assert "non-zero" in _tool(tools.infer_symmetry([0, 0], [0, 0]), ok=False)
        assert "max_items" in _tool(tools.list_symmetry_constraints(max_items=0), ok=False)
    finally:
        tools.detach()
