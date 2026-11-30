"""
Python-specific module: test generators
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
Generators: how a section becomes a solid, declared, saved, exported, and what
it makes the 2D trace exact for (C-SYM-07)
===============================================================================
- the generators check their arguments; a glass is revolved by a full turn;
- an element offers what its design allows (the RR lens a revolve about its
  mirror line, the singlet about its optical axis; every one an extrusion and
  free), and nothing is declared until the user declares it; a part answers
  for its element;
- a declared generator is saved with the scene and read back; an unreadable
  one is refused by name;
- the profile export reads it; given a symmetry, the argument overrides it;
  with neither, the export is refused, naming the offers;
- the groups: an extrusion's translation and p3 with its mirror planes, a
  revolve's rotation and h, free's nothing; the scene's shared group, and the
  light's;
- C-SYM-07, the hand cases: an extrusion of mirrors is exact for all rays,
  one with a glass at p3 = 0 (the apparent ratio 1.50, 1.63, 1.86 for n = 1.5
  at p3 = 0, 0.5, 0.7), a revolve for meridional rays, and for all rays when
  its only source is a point on the axis; free, undeclared, or a mix: none;
- the editor's message and the three tools.
===============================================================================
"""

import json

import pytest

from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.builder import SceneEditor
from ray_tracing_shapely.builder import agentic as tools
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.point_source import PointSource
from ray_tracing_shapely.core.scene_objs.other.detector import Detector
from ray_tracing_shapely.optical_elements import generators as gn
from ray_tracing_shapely.optical_elements.flowline import CPC
from ray_tracing_shapely.optical_elements.lenses.singlet import SingletLens
from ray_tracing_shapely.optical_elements.prisms.profile_export import export_profile
from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens

AXIS = gn.Revolve((0.0, 0.0), (0.0, 1.0))


def _rr(source_x=0.0):
    s = Scene()
    s.ray_density = 2.0
    s.add_object(RRLens(s, (-1.0, 2.0), (1.0, 2.0), (-0.5, -2.0), (0.5, -2.0),
                        seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, name="lens"))
    src = PointSource(s, {"x": source_x, "y": 2.0, "brightness": 0.5})
    src.name = "LED"
    s.add_object(src)
    det = Detector(s, {"p1": {"x": -0.6, "y": -2.0}, "p2": {"x": 0.6, "y": -2.0}})
    det.name = "R"
    s.add_object(det)
    return s


def _singlet(scene):
    lens = SingletLens(scene, radius_front=60.0, radius_back=-20.0, thickness=5.0, semi_diameter=10.0, n=1.5)
    lens.name = "singlet"
    scene.add_object(lens)
    return lens


def _cpc():
    s = Scene()
    cpc = CPC(s, 1.0, 20.0, name="cpc")
    for o in cpc.objects():
        s.add_object(o)
    return s, cpc


def test_the_generators_check_their_arguments():
    for bad, words in ((lambda: gn.Extrude(0), "positive"), (lambda: gn.Extrude(1, ("x", "x")), "plane_axes"),
                       (lambda: gn.Extrude(1, extrude_axis="x"), "extrude_axis"),
                       (lambda: gn.Extrude(1, ends="leaky"), "ends"),
                       (lambda: gn.Revolve((0, 0), (0, 0)), "non-zero direction"),
                       (lambda: gn.Revolve((0, 0), (0, 1), (10, 90)), "0 inside"),
                       (lambda: gn.generator_from_dict({"kind": "twist"}), "no generator kind"),
                       (lambda: gn.generator_from_dict({"kind": "extrude"}), "needs a length")):
        with pytest.raises(gn.GeneratorError, match=words):
            bad()
    assert gn.Revolve((1, 2), (0, 3)).direction == (0.0, 1.0)
    assert gn.generator_from_dict(gn.Extrude(2.0, ends="mirror").as_dict()) == gn.Extrude(2.0, ends="mirror")
    with pytest.raises(gn.GeneratorError, match="full turn"):
        gn.declare(_rr().objs[0], gn.Revolve((0, 0), (0, 1), (-90, 90)))


def test_an_element_offers_and_the_user_declares():
    lens = _rr().objs[0]
    assert gn.generator_of(lens) is None
    offered = gn.offers(lens)
    assert [o["kind"] for o in offered] == ["revolve", "extrude", "free"]
    assert offered[0]["axis"] == {"point": [0.0, 0.0], "direction": [0.0, 1.0]} and "mirror line" in offered[0]["why"]
    singlet = SingletLens(Scene(), radius_front=60.0, radius_back=-20.0, thickness=5.0, semi_diameter=10.0, n=1.5)
    first = gn.offers(singlet)[0]
    assert first["kind"] == "revolve" and first["axis"] == singlet.revolve_axis() and "optical axis" in first["why"]
    gn.declare(lens, gn.Extrude(4.0))
    assert gn.generator_of(lens) == gn.Extrude(4.0)
    _, cpc = _cpc()
    gn.declare(cpc.mirrors[0], gn.Extrude(5.0))                 # a part declares for its element
    assert gn.generator_of(cpc) == gn.generator_of(cpc.mirrors[1]) == gn.Extrude(5.0)
    gn.declare(lens, None)
    assert gn.generator_of(lens) is None


def test_a_declared_generator_is_saved_with_the_scene():
    scene = _rr()
    gn.declare(scene.objs[0], gn.Extrude(3.0, ends="mirror"))
    data = sf.scene_to_dict(scene)
    assert data["objects"][0]["generator"] == {"kind": "extrude", "plane_axes": ["x", "z"], "extrude_axis": "y",
                                               "length": 3.0, "ends": "mirror"}
    again = sf.scene_from_dict(json.loads(json.dumps(data)))
    assert gn.generator_of(again.objs[0]) == gn.Extrude(3.0, ends="mirror")
    assert "generator" not in sf.scene_to_dict(_rr())["objects"][0]
    data["objects"][0]["generator"] = {"kind": "extrude", "length": -1}
    with pytest.raises(sf.SceneFileError, match="'lens': its generator cannot be read"):
        sf.scene_from_dict(data)


def test_the_export_reads_the_declared_generator():
    lens = _rr().objs[0]
    with pytest.raises(ValueError, match="declares no generator.*offers revolve, extrude, free"):
        export_profile(lens, physical_params={}, numerical_params={})
    gn.declare(lens, AXIS)
    assert export_profile(lens, physical_params={}, numerical_params={})["symmetry"] == AXIS.to_profile()
    given = export_profile(lens, symmetry={"kind": "free"}, physical_params={}, numerical_params={})
    assert given["symmetry"] == {"kind": "free"}                # the argument overrides the declaration
    gn.declare(lens, gn.Extrude(2.5, ends="absorb"))
    assert export_profile(lens, physical_params={}, numerical_params={})["symmetry"] == {
        "kind": "extrude", "plane_axes": ["x", "z"], "extrude_axis": "y", "length": 2.5}


def test_the_groups():
    scene = _rr()
    lens = scene.objs[0]
    assert gn.symmetry_group(lens) is None
    gn.declare(lens, gn.Extrude(2.0))
    g = gn.symmetry_group(lens)
    assert (g.continuous, g.invariant) == ("translation", "p3")
    assert g.mirrors == ("the plane through mirror line 'axis' and y", "the mid-plane between the end faces, normal to y")
    gn.declare(lens, AXIS)
    g = gn.symmetry_group(lens)
    assert (g.continuous, g.invariant, g.rotations, g.axis) == ("rotation", "h", 0, ((0.0, 0.0), (0.0, 1.0)))
    gn.declare(lens, gn.Free())
    assert gn.symmetry_group(lens).continuous is None

    gn.declare(lens, AXIS)
    assert gn.scene_group(scene).continuous == "rotation"
    assert gn.scene_group(scene, include_light=True).continuous == "rotation"
    off = _rr(source_x=0.01)
    gn.declare(off.objs[0], AXIS)
    light = gn.scene_group(off, include_light=True)
    assert light.continuous is None and "LED is 0.02 from its mirror image" in light.notes[0]
    two = _rr()
    other = _singlet(two)
    gn.declare(two.objs[0], AXIS)
    assert "'singlet' declares no generator" in gn.scene_group(two).notes[0]
    gn.declare(other, gn.Revolve(other.revolve_axis()["point"], other.revolve_axis()["direction"]))
    assert "revolve about different axes" in gn.scene_group(two).notes[0]
    gn.declare(other, gn.Extrude(1.0))
    assert "do not share a continuous symmetry" in gn.scene_group(two).notes[0]


def test_the_reduction_report_claims_only_what_the_generator_gives():
    """C-SYM-07, the hand cases."""
    s, cpc = _cpc()
    assert gn.reduction_report(s).exact_for == "none"            # nothing declared, nothing claimed
    gn.declare(cpc, gn.Extrude(5.0))
    rep = gn.reduction_report(s)
    assert rep.exact_for == "all rays" and rep.optics[0].refractive is False and "mirrors only" in rep.optics[0].note

    scene = _rr(source_x=0.01)
    lens = scene.objs[0]
    gn.declare(lens, gn.Extrude(5.0))
    row = gn.reduce_one(lens)
    assert row.refractive and row.exact_for == "p3 = 0" and "1.50, 1.63, 1.86" in row.note
    assert [round(gn._ratio(1.5, p), 2) for p in (0.0, 0.5, 0.7)] == [1.5, 1.63, 1.86]
    assert gn.reduction_report(scene).exact_for == "p3 = 0"
    gn.declare(lens, AXIS)
    assert gn.reduction_report(scene).exact_for == "meridional rays"      # the LED is off the axis
    on = _rr()
    gn.declare(on.objs[0], AXIS)
    rep = gn.reduction_report(on)
    assert rep.exact_for == "all rays" and "point on the axis" in rep.note   # every ray from it is meridional
    gn.declare(lens, gn.Free())
    assert gn.reduction_report(scene).exact_for == "none"
    mixed = _rr()
    _singlet(mixed)
    gn.declare(mixed.objs[0], AXIS)
    gn.declare(mixed.objs[-1], gn.Extrude(1.0))
    rep = gn.reduction_report(mixed)
    assert rep.exact_for == "none" and "nothing is claimed" in rep.note
    assert {r.exact_for for r in rep.optics} == {"meridional rays", "p3 = 0"}


def test_the_editor_and_the_tools():
    e = SceneEditor(_rr(), quick_max_rays=0)
    s = e.handle({"type": "select", "name": "lens"}, draw=False)
    assert s["selected"]["generator"] is None and len(s["selected"]["generator_offers"]) == 3
    s = e.handle({"type": "generator_declare", "name": "lens", "generator": {"kind": "extrude", "length": 2}},
                 draw=False)
    assert s["error"] is None and s["selected"]["generator"]["length"] == 2.0
    assert "positive" in e.handle({"type": "generator_declare", "name": "lens",
                                   "generator": {"kind": "extrude", "length": -2}}, draw=False)["error"]
    assert e.handle({"type": "undo"}, draw=False)["selected"]["generator"] is None

    tools.attach(_rr())
    try:
        listed = tools.list_generators()
        assert listed["status"] == "ok" and [r["name"] for r in listed["data"]["optics"]] == ["lens"]
        assert listed["data"]["optics"][0]["declared"] is None
        out = tools.declare_generator("lens", {"kind": "revolve", "axis": {"point": [0, 0], "direction": [0, 1]}})
        assert out["status"] == "ok" and out["data"]["exact_for"]["exact_for"] == "meridional rays"
        rep = tools.reduction_report()["data"]
        json.dumps(rep)
        assert rep["exact_for"] == "all rays" and rep["group"]["continuous"] == "rotation"
        assert "optics: lens" in tools.declare_generator("ghost", {"kind": "free"})["message"]
        assert "no generator kind" in tools.declare_generator("lens", {"kind": "twist"})["message"]
        assert "no optic named" in tools.list_generators("ghost")["message"]
        assert tools.declare_generator("lens", None)["data"]["declared"] is None
    finally:
        tools.detach()


def test_the_light_of_a_revolve_from_its_source_specifications():
    axis = ((0.0, 0.0), (0.0, 1.0))
    die = {"name": "die", "kind": "patch", "position": [0.0, 2.2], "direction_deg": -90, "emission": "lambertian",
           "size": [0.4, 0.4]}
    point = {"name": "p", "kind": "point", "position": [0.0, 2.2], "direction_deg": -90, "emission": "lambertian"}
    assert gn.light_group([point], axis).continuous == "rotation"
    square = gn.light_group([die], axis)
    assert (square.continuous, square.rotations, square.mirrors) == (None, 4, ("4 meridian mirror planes",))
    assert gn.light_group([dict(die, size=[0.4, 0.2])], axis).rotations == 2
    assert gn.light_group([die, dict(die, name="d2", size=[0.4, 0.2])], axis).rotations == 2
    assert gn.light_group([dict(die, direction_deg=-80)], axis).notes == ("die does not emit along the axis",)
    assert "no source specifications" in gn.light_group([], axis).notes[0]
    # the skew share falls as the offset allowed grows, and a point on the axis has none
    shares = [gn.skew_share(die, axis, m, samples=12)["skew_share"] for m in (0.01, 0.05, 0.1, 0.2, 0.3)]
    assert all(a > b for a, b in zip(shares, shares[1:])) and shares[-1] == 0.0      # |h| <= the die's half-diagonal
    assert gn.skew_share(point, axis, 0.01)["skew_share"] == 0.0
    with pytest.raises(gn.GeneratorError, match="lambertian patch"):
        gn.skew_share(dict(die, emission="uniform", half_angle_deg=30.0), axis, 0.05)
    # the report says what it cannot integrate, and does not raise
    scene = _rr()
    gn.declare(scene.objs[0], AXIS)
    cone = gn.reduction_report(scene, sources=[dict(die, emission="uniform", half_angle_deg=30.0)], max_offset=0.05)
    assert cone.exact_for == "meridional rays" and "integrated for a lambertian patch only" in cone.note


def test_a_conic_mirror_as_a_spline_keeps_its_points_and_normals():
    from ray_tracing_shapely.optical_elements.mirrors.spline import SplineMirror
    _, cpc = _cpc()
    arm = cpc.mirrors[0]
    spline = SplineMirror.from_conic(Scene(), arm, 17)
    s0, s1 = arm.extent
    for k, p in enumerate(spline.points):
        assert p == pytest.approx(arm.point_at(s0 + (s1 - s0) * k / 16), abs=1e-12)
    # between two points the Hermite spline leaves the parabola, at fourth order in the spacing
    off17 = max(arm.on_curve(spline.curve.point(k + 0.5))[0] for k in range(16))
    finer = SplineMirror.from_conic(Scene(), arm, 33)
    off33 = max(arm.on_curve(finer.curve.point(k + 0.5))[0] for k in range(32))
    assert off17 < 3e-6 and off33 < 2e-7 and 12 < off17 / off33 < 20
