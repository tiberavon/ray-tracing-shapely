"""
Python-specific module: test symmetry attach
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
An element placed: moved, turned, attached to an axis (KW-SYM-02, C-SYM-09, C-SYM-10)
===============================================================================
- the placement: composed, inverted by its own steps, read from a file;
- every designed element that declares its symmetry, moved, turned and
  scaled, still holds it, its line placed with it; its parts move with it
  (KW-SYM-02);
- a placed element saves and comes back, and its edge bundles aim where it is;
- attach: its offsets read back as its decenter and tilt (C-SYM-09); moving
  or turning the axis moves every attached element and leaves their offsets
  and residuals as they were (C-SYM-10), an RR lens and a CPC together;
- the builder: attach, a drag changes the offsets, the axis moved carries
  the element, undo; the tool attaches, sweeps and detaches.
===============================================================================
"""

import math

import pytest

from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.analysis.edge_bundles import rr_bundles
from ray_tracing_shapely.builder import SceneEditor, starters
from ray_tracing_shapely.builder import agentic as tools
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements import symmetry as sym
from ray_tracing_shapely.optical_elements.flowline import CPC
from ray_tracing_shapely.optical_elements.placement import IDENTITY, Placement, parts, placement_of
from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens

DECLARING = ["CEC", "CPC", "DTIRCPrism", "RRLens", "RXConcentrator", "DomeOverMirror", "RXIOpticDirect", "Trumpet",
             "XRConcentrator"]


def _lens(scene, x0=0.0, name="lens"):
    return RRLens(scene, (x0 - 1.0, 2.0), (x0 + 1.0, 2.0), (x0 - 0.5, -2.0), (x0 + 0.5, -2.0),
                  seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, name=name)


def _element(scene, recipe):
    cls = sf.recipe_class(recipe)
    obj = cls(scene, **sf._decode_args(cls, starters.suggested_args(recipe, [-10, -10, 20, 20])))
    obj.name = "el"
    scene.add_object(obj)
    for k, part in enumerate(parts(obj)):
        part.name = part.name or f"part{k}"
        scene.add_object(part)
    return obj


def _points(obj):
    kind, g = sym._geometry(type("S", (), {"objs": [obj] + parts(obj)})(), sym.ObjectRef(obj.name))
    if kind == "glass":
        return [(p["x"], p["y"]) for p in g.path]
    return [g] if kind == "point" else list(g)


def _flat(points):
    return [float(v) for q in points for v in q]


def test_a_placement_composes_and_reads_back():
    a = Placement.turned(30.0, (1.0, 2.0))
    assert a.apply((1.0, 2.0)) == pytest.approx((1.0, 2.0))
    b = a.then(Placement.moved(0.5, -1.0)).then(Placement.scaled(2.0, (0.0, 0.0)))
    p = (0.3, -0.7)
    q = a.apply(p)
    assert b.apply(p) == pytest.approx((2 * (q[0] + 0.5), 2 * (q[1] - 1.0)))
    assert Placement.from_dict(b.as_dict()) == b and IDENTITY.is_identity
    assert Placement.turned(270.0).angle_deg == -90.0
    for bad in ({"scale": 0.0}, {"dx": math.inf}, {"spin": 1}):
        with pytest.raises(ValueError):
            Placement.from_dict(bad)


@pytest.mark.parametrize("recipe", DECLARING)
def test_every_declaring_element_moved_and_turned_still_holds_its_symmetry(recipe):
    """KW-SYM-02: the line is declared where the element was built, and placed where it is."""
    scene = Scene()
    obj = _element(scene, recipe)
    before = sym.symmetry_report(scene, sym.declared(obj), tol=1e-7)
    assert before.all_hold, before.worst
    line0 = sym.own_line(obj)
    pts0 = _points(obj)
    obj.move(0.7, -0.3)
    obj.rotate(math.radians(11.0))
    rep = sym.symmetry_report(scene, sym.declared(obj), tol=1e-7)
    assert rep.all_hold, rep.worst
    p = placement_of(obj)
    assert p.angle_deg == pytest.approx(11.0)
    line = sym.own_line(obj)
    assert sym.offsets(line, sym.MirrorLine("x", p.apply(line0.point), p.apply_vector(line0.direction)),
                       line.point) == pytest.approx((0.0, 0.0), abs=1e-9)
    assert _flat([p.apply(q) for q in pts0]) == pytest.approx(_flat(_points(obj)), abs=1e-9)   # parts moved too


def test_the_rr_lens_scaled_still_holds_and_its_parts_follow():
    scene = Scene()
    lens = _lens(scene, 0.0)
    lens.scale(1.5)
    assert sym.report_of(lens, tol=1e-9).all_hold and placement_of(lens).scale == 1.5


def test_a_placed_element_saves_comes_back_and_aims_its_bundles_where_it_is(tmp_path):
    scene = Scene()
    scene.add_object(_lens(scene))
    lens = scene.objs[0]
    lens.move(0.25, 1.0)
    lens.rotate(math.radians(-4.0), {"x": 0.0, "y": 0.0})
    back = sf.load_scene(sf.save_scene(scene, tmp_path / "p.scene.json"))
    again = back.objs[0]
    assert placement_of(again) == placement_of(lens)
    assert _flat((q["x"], q["y"]) for q in again.path) == pytest.approx(_flat((q["x"], q["y"]) for q in lens.path),
                                                                         abs=1e-12)
    assert sym.report_of(again, tol=1e-9).all_hold
    spec = rr_bundles(lens)[0]
    assert spec.source == pytest.approx(placement_of(lens).apply(lens.e1))


def test_attached_offsets_read_back_as_the_decenter_and_tilt():
    """C-SYM-09 in attach mode: zero offsets read zero, others read themselves."""
    scene = Scene()
    scene.add_object(_lens(scene, 0.4))
    sym.add_axis(scene, point=(0.0, 0.0), direction=(0.2, 1.0))
    a = sym.attach(scene, "lens", "axis")
    assert sym.coaxial_offsets(scene, "lens") == pytest.approx((0.0, 0.0), abs=1e-12)
    assert sym.report_of(scene.objs[0], tol=1e-9).all_hold
    for dec, tilt in ((0.05, 0.0), (-0.1, 0.3), (0.0, -2.5)):
        sym.set_attachment(scene, "lens", decenter=dec, tilt_deg=tilt)
        assert sym.coaxial_offsets(scene, "lens") == pytest.approx((dec, tilt), abs=1e-12)
    assert sym.misalignment(scene)[0].element == "lens"
    assert sym.attachment_of(scene.objs[0]).along == pytest.approx(a.along)
    with pytest.raises(sym.SymmetryError, match="tilt"):
        sym.set_attachment(scene, "lens", tilt_deg=95.0)
    with pytest.raises(sym.SymmetryError, match="offsets are"):
        sym.set_attachment(scene, "lens", roll=1.0)


def test_attach_keeps_where_the_element_is_along_the_axis_unless_told():
    scene = Scene()
    scene.add_object(_lens(scene, 0.3))
    centre = sym._centre(scene, "lens")
    sym.add_axis(scene, point=(0.0, -10.0))
    a = sym.attach(scene, "lens")
    assert a.along == pytest.approx(centre[1] + 10.0)
    assert sym._centre(scene, "lens") == pytest.approx((0.0, centre[1]))
    sym.set_attachment(scene, "lens", along=3.0)
    assert sym._centre(scene, "lens")[1] == pytest.approx(-7.0)


def test_moving_or_turning_the_axis_moves_every_attached_element_rigidly():
    """C-SYM-10: an RR lens and a CPC on one axis follow it; their offsets and residuals do not change."""
    scene = Scene()
    scene.add_object(_lens(scene, 0.0))
    cpc = CPC(scene, 1.0, 20.0, position=(0.3, 4.0), name="cpc")
    scene.add_object(cpc)
    for m in cpc.mirrors:
        scene.add_object(m)
    sym.add_axis(scene, point=(0.0, 0.0))
    sym.attach(scene, "lens", decenter=0.02)
    sym.attach(scene, "cpc", tilt_deg=0.5)
    before = {r.element: [r.decenter, r.tilt_deg] for r in sym.misalignment(scene)}
    held = sym.scene_report(scene, tol=1e-7).report.holds
    gap = math.dist(sym._centre(scene, "lens"), sym._centre(scene, "cpc"))
    axis = sym.scene_axes(scene)["axis"]
    sym.set_axis(scene, axis.moved(1.5, -0.5).turned(25.0, center=(0.0, 0.0)))
    after = {r.element: [r.decenter, r.tilt_deg] for r in sym.misalignment(scene)}
    assert sorted(after) == sorted(before)
    for k in before:
        assert after[k] == pytest.approx(before[k], abs=1e-9)
    assert sym.scene_report(scene, tol=1e-7).report.holds == held
    assert math.dist(sym._centre(scene, "lens"), sym._centre(scene, "cpc")) == pytest.approx(gap, abs=1e-9)
    assert placement_of(scene.objs[0]).angle_deg == pytest.approx(25.0)


def test_removing_the_axis_or_detaching_leaves_the_elements_where_they_are():
    scene = Scene()
    scene.add_object(_lens(scene, 0.3))
    sym.add_axis(scene)
    sym.attach(scene, "lens", decenter=0.1)
    where = sym._centre(scene, "lens")
    sym.detach(scene, "lens")
    sym.set_axis(scene, sym.scene_axes(scene)["axis"].moved(5.0, 0.0))
    assert sym._centre(scene, "lens") == pytest.approx(where)
    sym.attach(scene, "lens")
    sym.remove_axis(scene, "axis")
    assert sym.attachment_of(scene.objs[0]) is None
    with pytest.raises(sym.SymmetryError, match="not attached"):
        sym.detach(scene, "lens")


def test_the_builder_attaches_drags_the_offsets_carries_and_undoes():
    e = SceneEditor(Scene())
    e.scene.add_object(_lens(e.scene, 0.2))

    def ok(m):
        s = e.handle(m, draw=False)
        assert s["error"] is None, s["error"]
        return s
    ok({"type": "axis_set", "name": "axis", "point": [0, 0], "direction": [0, 1]})
    s = ok({"type": "axis_attach", "element": "lens", "decenter": 0.05})
    assert s["axes"]["attached"][0]["decenter"] == 0.05
    along0 = s["axes"]["attached"][0]["along"]
    assert s["axes"]["misalignment"][0]["decenter"] == pytest.approx(0.05)
    e._move_recipe(e.scene.objs[0], 0.1, 2.0)                # a drag: across and along the axis
    att = e.handle({"type": "select", "name": None}, draw=False)["axes"]["attached"][0]
    assert att["decenter"] == pytest.approx(0.15) and att["along"] == pytest.approx(along0 + 2.0, abs=1e-9)
    s = ok({"type": "axis_move", "name": "axis", "dx": -1.0, "dy": 0.0})
    assert s["axes"]["misalignment"][0]["decenter"] == pytest.approx(0.15)
    assert sym._centre(e.scene, "lens")[0] == pytest.approx(-0.85)
    s = ok({"type": "axis_offsets", "element": "lens", "tilt_deg": 1.0})
    assert s["axes"]["misalignment"][0]["tilt_deg"] == pytest.approx(1.0)
    s = ok({"type": "undo"})
    assert s["axes"]["misalignment"][0]["tilt_deg"] == pytest.approx(0.0, abs=1e-12)
    assert sym.attachment_of(e.scene.objs[0]) is not None                # it came back attached
    s = ok({"type": "axis_detach", "element": "lens"})
    assert s["axes"]["attached"] == []
    assert "not attached" in e.handle({"type": "axis_offsets", "element": "lens", "decenter": 1}, draw=False)["error"]


def test_a_placed_element_dragged_in_the_builder_moves_by_the_drag():
    e = SceneEditor(Scene())
    e.scene.add_object(_lens(e.scene, 0.0))
    e.scene.objs[0].rotate(math.radians(30.0))
    e._move_recipe(e.scene.objs[0], 1.0, 0.0)                # added to its placement, not to its arguments
    lens = e.scene.objs[0]
    assert placement_of(lens).angle_deg == pytest.approx(30.0)
    assert sym.report_of(lens, tol=1e-9).all_hold


def test_the_tool_attaches_sweeps_and_detaches():
    scene = Scene()
    scene.add_object(_lens(scene, -0.3))
    tools.attach(SceneEditor(scene))
    try:
        assert tools.attach_to_axis("lens")["status"] == "error"
        tools.set_symmetry_axis("axis", [0, 0], [0, 1])
        out = tools.attach_to_axis("lens")
        assert out["status"] == "ok" and out["data"]["measured"]["decenter"] == pytest.approx(0.0, abs=1e-12)
        for d in (0.01, 0.02):
            out = tools.attach_to_axis("lens", decenter=d)
            assert out["data"]["measured"]["decenter"] == pytest.approx(d)
        assert tools.attach_to_axis("lens", tilt_deg=120.0)["status"] == "error"
        assert tools.attach_to_axis("lens", detach=True)["data"]["attached"] is None
    finally:
        tools.detach()


def test_an_element_moved_away_and_back_still_saves():
    """Its placement composes back to the identity, its numbers to round-off of the built ones."""
    from ray_tracing_shapely.analysis import scene_file as sf
    scene = Scene()
    cpc = CPC(scene, 1.0, 20.0, name="cpc")
    scene.add_object(cpc)
    for m in cpc.mirrors:
        scene.add_object(m)
    sym.add_axis(scene)
    sym.attach(scene, "cpc")
    for v in (-0.08, -0.06, 0.02, 0.0):
        sym.set_attachment(scene, "cpc", decenter=v)
        sf.scene_to_dict(scene)                                   # refused bit for bit before
    assert placement_of(cpc).is_identity
