"""
Python-specific module: test symmetry axis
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
A symmetry axis in the scene, and elements measured against it (C-SYM-09)
===============================================================================
- the axis: checked arguments, moved and turned, as a dict and back;
- `Coaxial` in measure mode: an RR lens built about x = x0 against an axis
  at x = 0 reads decenter x0 and tilt 0; against an axis turned by phi
  through its centre, decenter 0 and tilt -phi; on its own axis, it holds;
- never an exception: no such axis, or an element that declares no line,
  reads unresolved with infinite offsets and the reason (C-SYM-05);
- a user's constraint may name a scene axis as its line (a source on it);
- the misalignment table, worst first, and the report about one axis;
- the scene file 1.3 keeps the axes and the bindings; a 1.2 file has none;
- the builder: placed, dragged, turned, bound, removed, undone; drawn with
  data-axis; the tools: placed, bound, the table; errors are values.
===============================================================================
"""

import math
import re

import pytest

from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.analysis.axis_layer import draw_axis_layer
from ray_tracing_shapely.builder import SceneEditor
from ray_tracing_shapely.builder import agentic as tools
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.point_source import PointSource
from ray_tracing_shapely.core.svg_renderer import SVGRenderer
from ray_tracing_shapely.optical_elements import symmetry as sym
from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens


def _lens(scene, x0=0.0, name="lens"):
    return RRLens(scene, (x0 - 1.0, 2.0), (x0 + 1.0, 2.0), (x0 - 0.5, -2.0), (x0 + 0.5, -2.0),
                  seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, name=name)


def _scene(x0=0.0):
    scene = Scene()
    scene.add_object(_lens(scene, x0))
    src = PointSource(scene, {"x": x0, "y": 3.0, "brightness": 0.5})
    src.name = "led"
    scene.add_object(src)
    return scene


def _ok(e, message):
    s = e.handle(message, draw=False)
    assert s["error"] is None, s["error"]
    return s


def test_an_axis_checks_its_arguments_and_moves_and_turns_rigidly():
    a = sym.SymmetryAxis("axis", (1.0, 2.0), (0.0, 3.0))
    assert a.direction == (0.0, 1.0) and a.generator == "revolve"
    assert sym.SymmetryAxis.from_dict(a.as_dict()) == a
    assert a.moved(0.5, -1.0).point == (1.5, 1.0)
    t = a.turned(90.0, center=(0.0, 2.0))
    assert t.point == pytest.approx((0.0, 3.0)) and t.direction == pytest.approx((-1.0, 0.0))
    for bad in ({"generator": "spin"}, {"direction": (0.0, 0.0)}, {"name": ""}):
        args = {**dict(name="axis", point=(0.0, 0.0), direction=(0.0, 1.0)), **bad}
        with pytest.raises(sym.SymmetryError):
            sym.SymmetryAxis(**args)
    scene = Scene()
    sym.add_axis(scene)
    with pytest.raises(sym.SymmetryError, match="already"):
        sym.add_axis(scene)


@pytest.mark.parametrize("x0", [0.3, -0.25, 1.7])
def test_coaxial_reads_the_decenter_of_a_lens_built_off_the_axis(x0):
    scene = _scene(x0)
    sym.add_axis(scene, point=(0.0, -5.0))
    dec, tilt = sym.coaxial_offsets(scene, "lens")
    assert dec == pytest.approx(x0, abs=1e-12) and tilt == 0.0
    r = sym.residual(scene, sym.SymmetrySet(), sym.Coaxial(sym.ObjectRef("lens"), "axis"))
    assert r.status == "broken" and r.distance == pytest.approx(abs(x0), abs=1e-12) and r.angle_deg == 0.0
    sym.set_axis(scene, sym.SymmetryAxis("axis", (x0, 7.0), (0.0, -1.0)))      # its own line, either sense
    r = sym.residual(scene, sym.SymmetrySet(), sym.Coaxial(sym.ObjectRef("lens"), "axis"))
    assert r.status == "holds", r


@pytest.mark.parametrize("phi", [0.5, -2.0, 30.0])
def test_coaxial_reads_the_tilt_against_an_axis_turned_through_the_centre(phi):
    scene = _scene(0.0)
    centre = sym._centre(scene, "lens")
    sym.set_axis(scene, sym.SymmetryAxis("axis", centre, (0.0, 1.0)).turned(phi))
    dec, tilt = sym.coaxial_offsets(scene, "lens")
    assert tilt == pytest.approx(-phi, abs=1e-12) and dec == pytest.approx(0.0, abs=1e-12)


def test_offsets_are_signed_on_the_right_of_the_axis_and_fold_the_lines_sense():
    axis = sym.MirrorLine("a", (0.0, 0.0), (0.0, 1.0))
    assert sym.offsets(sym.MirrorLine("l", (0.2, 0.0), (0.0, 1.0)), axis, (0.0, 0.0)) == (pytest.approx(0.2), 0.0)
    assert sym.offsets(sym.MirrorLine("l", (-0.2, 0.0), (0.0, -1.0)), axis, (0.0, 0.0))[0] == pytest.approx(-0.2)
    _, tilt = sym.offsets(sym.MirrorLine("l", (0.0, 0.0), (-math.sin(0.1), -math.cos(0.1))), axis, (0.0, 0.0))
    assert tilt == pytest.approx(-math.degrees(0.1))                            # clockwise from the axis


def test_a_coaxial_that_cannot_be_measured_is_a_number_never_an_exception():
    scene = _scene()
    c = sym.Coaxial(sym.ObjectRef("lens"), "nowhere")
    r = sym.residual(scene, sym.SymmetrySet(), c)
    assert r.status == "unresolved" and math.isinf(r.distance) and "no scene axis" in r.detail
    sym.add_axis(scene)
    r = sym.residual(scene, sym.SymmetrySet(), sym.Coaxial(sym.ObjectRef("led"), "axis"))
    assert r.status == "unresolved" and "declares no mirror line" in r.detail and r.scope == "light"
    with pytest.raises(sym.SymmetryError):
        sym.coaxial_offsets(scene, "led")
    with pytest.raises(sym.SymmetryError):
        sym.constraint_from_dict({"kind": "coaxial", "a": {"vertex": ["lens", 0]}, "axis": "axis"})


def test_a_users_constraint_may_name_a_scene_axis_as_its_line():
    scene = _scene(0.2)
    sym.add_axis(scene, point=(0.2, 0.0))
    on = sym.residual(scene, sym.SymmetrySet(), sym.OnLine(sym.ObjectRef("led"), "axis"))
    assert on.status == "holds"
    sym.set_axis(scene, sym.SymmetryAxis("axis", (0.0, 0.0), (0.0, 1.0)))
    on = sym.residual(scene, sym.SymmetrySet(), sym.OnLine(sym.ObjectRef("led"), "axis"))
    assert on.status == "broken" and on.distance == pytest.approx(0.2)
    own = sym.SymmetrySet().add_line(sym.MirrorLine("axis", (0.2, 0.0), (0.0, 1.0)))   # a set's own line first
    assert sym.residual(scene, own, sym.OnLine(sym.ObjectRef("led"), "axis")).status == "holds"


def test_the_misalignment_table_is_worst_first_and_the_report_reads_one_axis():
    scene = Scene()
    for x0, name in ((0.05, "near"), (-0.4, "far"), (0.0, "on")):
        scene.add_object(_lens(scene, x0 + 10 * len(scene.objs), name=name))
    sym.add_axis(scene, point=(0.0, 0.0))
    sym.add_axis(scene, name="other", point=(10.05, 0.0))
    for name in ("near", "far", "on"):
        sym.bind(scene, name)
    sym.bind(scene, "far", "other")
    sym.bind(scene, "far", "other")                                             # once
    rows = sym.misalignment(scene, "axis")
    assert [r.element for r in rows] == ["on", "far", "near"]                   # 20, 9.6, 0.05 off
    assert [round(r.decenter, 9) for r in rows] == [20.0, 9.6, 0.05]
    assert len(sym.misalignment(scene)) == 4 and len(sym.user_symmetry(scene).constraints) == 4
    rep = sym.scene_report(scene, about="other").report
    assert [e.id for e in rep.entries] == ["coaxial:far@other"] and rep.entries[0].distance == pytest.approx(0.45)
    assert all(e.line == "axis" for e in sym.scene_report(scene, about="axis").report.entries)


def test_the_scene_file_keeps_the_axes_and_the_bindings_and_a_1_2_file_has_none(tmp_path):
    scene = _scene(0.1)
    sym.add_axis(scene, point=(0.0, 0.0), generator="extrude")
    sym.bind(scene, "lens")
    data = sf.scene_to_dict(scene)
    assert data["version"] == "1.3" and data["symmetry_axes"][0]["generator"] == "extrude"
    assert data["symmetry"]["constraints"] == [{"kind": "coaxial", "a": {"object": "lens"}, "axis": "axis"}]
    back = sf.load_scene(sf.save_scene(scene, tmp_path / "s.scene.json"))
    assert sym.scene_axes(back) == sym.scene_axes(scene)
    assert sym.coaxial_offsets(back, "lens") == pytest.approx((0.1, 0.0))
    old = dict(data, version="1.2")
    old.pop("symmetry_axes")
    old.pop("symmetry")
    assert sym.scene_axes(sf.scene_from_dict(old)) == {}
    with pytest.raises(sf.SceneFileError, match="axes"):
        sf.scene_from_dict(dict(data, symmetry_axes=[{"name": "axis"}]))


def test_the_layer_draws_each_axis_and_each_binding_with_its_numbers():
    scene = _scene(0.1)
    sym.add_axis(scene)
    sym.bind(scene, "lens")
    r = SVGRenderer(width=400, height=400, viewbox=(-5, -5, 10, 10))
    draw_axis_layer(r, scene)
    svg = r.to_string()
    assert 'data-axis="axis"' in svg and 'class="axis-line"' in svg and "⟳ axis" in svg
    assert re.search(r'data-bound-axis="axis"[^>]*data-decenter="0.1"', svg) or 'data-decenter="0.1"' in svg
    assert 'class="axis-decenter"' in svg
    empty = SVGRenderer(width=10, height=10)
    assert draw_axis_layer(empty, Scene()) is None


def test_the_builder_places_drags_turns_binds_and_undoes_an_axis():
    e = SceneEditor(_scene(0.1))
    s = _ok(e, {"type": "axis_set", "name": "axis", "point": [0, 0], "direction": [0, 1]})
    assert s["axes"]["axes"][0]["point"] == [0.0, 0.0] and s["axes"]["misalignment"] == []
    s = _ok(e, {"type": "axis_bind", "element": "lens"})
    assert s["axes"]["misalignment"][0]["decenter"] == pytest.approx(0.1)
    s = _ok(e, {"type": "axis_move", "name": "axis", "dx": 0.1, "dy": 3.0})
    assert s["axes"]["misalignment"][0]["status"] == "holds"
    assert any(r["id"] == "coaxial:lens@axis" and r["status"] == "holds" for r in s["symmetry"]["entries"])
    s = _ok(e, {"type": "axis_turn", "name": "axis", "angle_deg": 1.0})
    assert s["axes"]["misalignment"][0]["tilt_deg"] == pytest.approx(-1.0)
    s = _ok(e, {"type": "undo"})
    assert s["axes"]["misalignment"][0]["tilt_deg"] == pytest.approx(0.0, abs=1e-12)
    assert 'data-axis="axis"' in e.svg()
    for bad, says in (({"type": "axis_move", "name": "nope"}, "no axis"),
                      ({"type": "axis_bind", "element": "lens", "axis": "nope"}, "no axis"),
                      ({"type": "axis_bind", "element": "led"}, "declares no mirror line"),
                      ({"type": "axis_set", "name": "a"}, "needs"),
                      ({"type": "axis_set", "name": "a", "point": [0, 0], "direction": [0, 1], "generator": "x"},
                       "generator")):
        assert says in e.handle(bad, draw=False)["error"]
    s = _ok(e, {"type": "axis_delete", "name": "axis"})
    assert s["axes"] is None
    r = next(x for x in s["symmetry"]["entries"] if x["id"] == "coaxial:lens@axis")
    assert r["status"] == "unresolved"
    msg = e.handle({"type": "symmetry_declare", "constraints": [
        {"kind": "coaxial", "a": {"object": "lens"}, "axis": "axis"}]}, draw=False)["error"]
    assert "no scene axis" in msg


def test_the_tools_place_bind_and_report_and_errors_are_values():
    tools.attach(SceneEditor(_scene(-0.2)))
    try:
        out = tools.bind_to_axis("lens")
        assert out["status"] == "error" and "set_symmetry_axis" in out["message"]
        assert tools.set_symmetry_axis("axis", [0, 0], [0, 1])["status"] == "ok"
        out = tools.bind_to_axis("lens")
        assert out["status"] == "ok" and out["data"]["decenter"] == pytest.approx(-0.2)
        rep = tools.misalignment_report()
        assert rep["status"] == "ok" and rep["data"]["rows"][0]["status"] == "broken"
        assert tools.misalignment_report(tol=0.5)["data"]["rows"][0]["status"] == "holds"
        assert tools.misalignment_report(axis="nope")["status"] == "error"
        assert tools.set_symmetry_axis("axis", [0, 0], [0, 1], generator="spin")["status"] == "error"
        assert tools.set_symmetry_axis("axis", delete=True)["data"]["axes"] == []
    finally:
        tools.detach()
