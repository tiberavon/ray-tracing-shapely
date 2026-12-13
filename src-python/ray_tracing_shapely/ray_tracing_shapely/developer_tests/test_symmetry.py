"""
Python-specific module: test symmetry constraints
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
Mirror symmetry as constraints with residuals, on the Example 9.1 RR lens and by hand
===============================================================================
- the RR lens's Hermite points i and 51 - i are mirror images about its axis,
  their tangents too (reversed): residual 0 to round-off; its two halves, its
  outline as a whole, likewise;
- hand cases with a known answer: a point moved by delta along its normal
  reads delta; a tangent turned by alpha reads alpha; a point source off the
  axis by delta reads delta; a detector moved along itself by delta reads
  2 delta (its mirror image moves the other way); a normal's angle to the axis
  is the tangent's to the horizontal;
- C-SYM-05: a residual is always a number: a reference that does not resolve
  reads infinity, ``unresolved``, with the reason, and the report never raises;
  the report is worst first and keeps the light apart from the optics;
- the set and the report round-trip through JSON;
- the export's check, refactored: `mirror_gap` gives the worst gap and where.
===============================================================================
"""

import json
import math

import pytest

from ray_tracing_shapely.analysis.sculpted_glass import SculptedGlass
from ray_tracing_shapely.core.glass_spans import glass_spans
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.point_source import PointSource
from ray_tracing_shapely.core.scene_objs.other.detector import Detector
from ray_tracing_shapely.optical_elements.prisms.profile_export import mirror_gap
from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens
from ray_tracing_shapely.optical_elements.symmetry import (
    MirrorLine, NormalAlong, ObjectRef, OnLine, PointRef, Symmetric, SymmetricEdges, SymmetrySet, symmetry_report,
)

RR = {"e1": [-1.0, 2.0], "e2": [1.0, 2.0], "r1": [-0.5, -2.0], "r2": [0.5, -2.0],
      "seed_n_angle_deg": 303.3, "seed_x_angle_deg": 42.7}
AXIS = MirrorLine("axis", (0.0, 0.0), (0.0, 1.0))


def lens_scene(edits=()):
    scene = Scene()
    if edits:
        lens = SculptedGlass(scene, {"recipe": "RRLens", "args": RR}, list(edits))
    else:
        lens = RRLens(scene, tuple(RR["e1"]), tuple(RR["e2"]), tuple(RR["r1"]), tuple(RR["r2"]),
                      seed_n_angle_deg=303.3, seed_x_angle_deg=42.7)
    lens.name = "lens"
    scene.add_object(lens)
    return scene, lens


def pairs(edge):
    return [Symmetric(PointRef("lens", edge, i), PointRef("lens", edge, 51 - i), "axis") for i in range(26)]


def test_the_rr_lens_is_symmetric_to_round_off():
    scene, _ = lens_scene()
    sym = SymmetrySet().add_line(AXIS)
    for c in pairs("N") + pairs("X"):
        sym.add(c)
    sym.add(SymmetricEdges(("lens", "N"), ("lens", "N"), "axis"))
    sym.add(SymmetricEdges(("lens", "X"), ("lens", "X"), "axis"))
    sym.add(Symmetric(ObjectRef("lens"), ObjectRef("lens"), "axis"))
    report = symmetry_report(scene, sym)
    assert report.all_hold and report.broken == report.unresolved == 0
    assert len(report.entries) == 55
    assert max(e.distance for e in report.entries) < 1e-12
    assert max(e.angle_deg for e in report.entries) < 1e-9


def test_a_moved_point_reads_its_move_and_a_turned_tangent_its_turn():
    delta, alpha = 0.002, 0.3
    scene, _ = lens_scene([{"edge": "N", "index": 10, "kind": "position", "delta": delta},
                           {"edge": "X", "index": 20, "kind": "normal", "delta": alpha}])
    sym = SymmetrySet().add_line(AXIS)
    for c in pairs("N") + pairs("X"):
        sym.add(c)
    report = symmetry_report(scene, sym)
    assert report.broken == 2 and report.holds == 50
    moved = next(e for e in report.entries if e.refs == ("lens/N/10", "lens/N/41"))
    turned = next(e for e in report.entries if e.refs == ("lens/X/20", "lens/X/31"))
    assert moved.distance == pytest.approx(delta, rel=1e-9) and moved.angle_deg < 1e-9
    assert turned.angle_deg == pytest.approx(alpha, rel=1e-9) and turned.distance < 1e-12
    # Worst first, by residual over its tolerance.
    assert {report.entries[0].id, report.entries[1].id} == {moved.id, turned.id}
    assert report.holds_for("optics") is False


def test_objects_on_and_about_the_line():
    scene = Scene()
    delta = 0.01
    for name, x in (("led", delta), ("left", -1.0), ("right", 1.0 + delta)):
        src = PointSource(scene, {"x": x, "y": 0.0})
        src.name = name
        scene.add_object(src)
    det = Detector(scene, {"p1": {"x": -1.0 + delta, "y": 5.0}, "p2": {"x": 1.0 + delta, "y": 5.0}})
    det.name = "screen"
    scene.add_object(det)
    sym = SymmetrySet().add_line(AXIS)
    sym.add(OnLine(ObjectRef("led"), "axis")).add(Symmetric(ObjectRef("left"), ObjectRef("right"), "axis"))
    sym.add(Symmetric(ObjectRef("screen"), ObjectRef("screen"), "axis"))
    report = symmetry_report(scene, sym)
    by_kind = {e.refs: e for e in report.entries}
    assert by_kind[("led",)].distance == pytest.approx(delta, abs=1e-15)
    assert by_kind[("left", "right")].distance == pytest.approx(delta, abs=1e-12)
    assert by_kind[("screen", "screen")].distance == pytest.approx(2 * delta, abs=1e-12)
    assert all(e.scope == "light" for e in report.entries)
    assert report.holds_for("light") is False and report.holds_for("optics") is True


def test_a_normal_s_angle_to_the_axis():
    scene, lens = lens_scene()
    tx, ty = lens.path[0]["curve"]["tangents"][25]
    expected = math.degrees(math.atan2(abs(ty), abs(tx)))
    r = symmetry_report(scene, SymmetrySet().add_line(AXIS).add(NormalAlong(PointRef("lens", "N", 25), "axis")))
    assert r.entries[0].angle_deg == pytest.approx(expected, abs=1e-9)
    assert r.entries[0].status == ("holds" if expected < 1e-6 else "broken")


def test_a_residual_is_always_a_number():
    scene, _ = lens_scene()
    sym = SymmetrySet().add_line(AXIS)
    sym.add(Symmetric(PointRef("lens", "N", 3), PointRef("lens", "N", 48), "axis"))
    sym.add(Symmetric(PointRef("nope", "N", 3), PointRef("lens", "N", 48), "axis"))
    sym.add(Symmetric(PointRef("lens", "Q", 3), PointRef("lens", "N", 48), "axis"))
    sym.add(Symmetric(PointRef("lens", "N", 99), PointRef("lens", "N", 48), "axis"))
    sym.add(OnLine(ObjectRef("lens"), "elsewhere"))
    report = symmetry_report(scene, sym)
    assert report.unresolved == 4 and report.holds == 1
    reasons = [e.detail for e in report.entries[:4]]
    assert all(e.status == "unresolved" and e.distance == math.inf for e in report.entries[:4])
    assert any("no object named 'nope'" in d for d in reasons)
    assert any("no edge labelled 'Q'" in d for d in reasons)
    assert any("has no point 99" in d for d in reasons)
    assert any("no mirror line 'elsewhere'" in d for d in reasons)


def test_the_set_and_the_report_round_trip_through_json():
    scene, _ = lens_scene()
    sym = SymmetrySet().add_line(AXIS)
    sym.add(Symmetric(PointRef("lens", "N", 3), PointRef("lens", "N", 48), "axis"))
    sym.add(OnLine(ObjectRef("lens"), "axis")).add(SymmetricEdges(("lens", "N"), ("lens", 0), "axis"))
    sym.add(NormalAlong(PointRef("lens", "X", 25), "axis")).add(OnLine(ObjectRef("ghost"), "axis"))
    again = SymmetrySet.from_dict(json.loads(json.dumps(sym.as_dict())))
    assert again.as_dict() == sym.as_dict()
    assert [c.id for c in again.constraints] == [c.id for c in sym.constraints]
    data = json.loads(json.dumps(symmetry_report(scene, again).as_dict(top=3)))
    assert data["total"] == 5 and len(data["entries"]) == 3 and data["unresolved"] == 1
    assert data["entries"][0]["distance"] is None                    # the unresolved one, first


@pytest.mark.validation
def test_mirror_gap_names_the_worst_point():
    _, lens = lens_scene()
    spans = glass_spans(lens.path)
    assert mirror_gap(spans, spans, (0.0, 0.0), (0.0, 1.0))[0] < 1e-12
    gap, index, fraction = mirror_gap(spans, spans, (0.05, 0.0), (0.0, 1.0))   # about a line off the axis
    assert gap > 0.05 and index is not None and 0.0 <= fraction <= 1.0


# --- what a designed element declares, and what is inferred -------------------------------------

def _point_pairs(sym):
    return {(str(c.a), str(c.b)) for c in sym.constraints if isinstance(c, Symmetric) and isinstance(c.a, PointRef)}


def test_the_rr_lens_declares_its_symmetry_and_it_holds():
    scene, lens = lens_scene()
    sym = lens.symmetry()
    kinds = [type(c).__name__ for c in sym.constraints]
    assert kinds.count("Symmetric") == 26 + 26 + 2 + 1       # Hermite pairs on N and X, rim vertices, outline
    assert kinds.count("SymmetricEdges") == 2 and "OnLine" not in kinds   # 52 points: none on the axis
    report = symmetry_report(scene, sym)
    assert report.all_hold and len(report.entries) == 57                 # C-SYM-01
    assert max(e.distance for e in report.entries) < 1e-12


def test_a_lens_off_the_origin_and_a_polyline_lens():
    scene = Scene()
    shift = 3.25
    lens = RRLens(scene, (-1.0 + shift, 2.0), (1.0 + shift, 2.0), (-0.5 + shift, -2.0), (0.5 + shift, -2.0),
                  seed_n_angle_deg=303.3, seed_x_angle_deg=42.7)
    lens.name = "moved"
    poly = RRLens(scene, (-1.0, 2.0), (1.0, 2.0), (-0.5, -2.0), (0.5, -2.0),
                  seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, edges="polyline")
    poly.name = "poly"
    scene.add_object(lens)
    scene.add_object(poly)
    assert lens.symmetry().lines["axis"].point == (shift, 0.0)
    assert symmetry_report(scene, lens.symmetry()).all_hold
    poly_sym = poly.symmetry()
    assert sum(isinstance(c, Symmetric) for c in poly_sym.constraints) == len(poly.path) // 2 + 1
    assert symmetry_report(scene, poly_sym).all_hold


def test_an_unnamed_lens_cannot_declare():
    lens = RRLens(Scene(), (-1.0, 2.0), (1.0, 2.0), (-0.5, -2.0), (0.5, -2.0),
                  seed_n_angle_deg=303.3, seed_x_angle_deg=42.7)
    with pytest.raises(ValueError, match="name the lens first"):
        lens.symmetry()


def test_inference_finds_what_the_lens_declares_and_on_its_profile_too():
    from ray_tracing_shapely.optical_elements.prisms.base_prism import BasePrism
    from ray_tracing_shapely.optical_elements.prisms.profile_export import export_profile
    from ray_tracing_shapely.optical_elements.symmetry import infer_symmetry

    scene, lens = lens_scene()
    declared = lens.symmetry()
    inferred = infer_symmetry(scene, AXIS)
    assert _point_pairs(inferred) == _point_pairs(declared)
    assert {c.id for c in inferred.constraints} == {c.id for c in declared.constraints}
    # The lens rebuilt from its profile has no recipe and declares nothing: inference finds the same.
    profile = export_profile(lens, symmetry={"kind": "free"}, physical_params={}, numerical_params={})
    plain_scene = Scene()
    plain = BasePrism.from_profile(plain_scene, profile, n=1.5)
    plain.name = "lens"
    plain_scene.add_object(plain)
    again = infer_symmetry(plain_scene, AXIS)
    assert _point_pairs(again) == _point_pairs(declared)
    assert symmetry_report(plain_scene, again).all_hold


def test_inference_leaves_out_a_broken_pair_unless_the_tolerance_takes_it():
    from ray_tracing_shapely.optical_elements.symmetry import infer_symmetry

    scene, _ = lens_scene([{"edge": "N", "index": 10, "kind": "position", "delta": 0.002}])
    strict = _point_pairs(infer_symmetry(scene, AXIS))
    assert ("lens/N/10", "lens/N/41") not in strict and len(strict) == 51
    loose = _point_pairs(infer_symmetry(scene, AXIS, tol=0.003))
    assert ("lens/N/10", "lens/N/41") in loose


def test_inference_on_objects():
    from ray_tracing_shapely.optical_elements.symmetry import infer_symmetry

    scene = Scene()
    for name, x in (("led", 0.0), ("left", -1.0), ("right", 1.0), ("off", 0.3)):
        src = PointSource(scene, {"x": x, "y": 0.0})
        src.name = name
        scene.add_object(src)
    det = Detector(scene, {"p1": {"x": -2.0, "y": 5.0}, "p2": {"x": 2.0, "y": 5.0}})
    det.name = "screen"
    scene.add_object(det)
    ids = {c.id for c in infer_symmetry(scene, AXIS).constraints}
    assert ids == {"on_line:led@axis", "symmetric:left~right@axis", "symmetric:screen~screen@axis"}


# --- the export reads the declared symmetry (C-SYM-03) -------------------------------------------

REVOLVE = {"kind": "revolve", "axis": {"point": [0.0, 0.0], "direction": [0.0, 1.0]}}


def _export(glass, symmetry):
    from ray_tracing_shapely.optical_elements.prisms.profile_export import export_profile
    return export_profile(glass, symmetry=symmetry, physical_params={}, numerical_params={})


def test_a_symmetric_sculpted_glass_is_declared_revolvable_and_exports():
    _, lens = lens_scene()
    assert _export(lens, REVOLVE)["symmetry"]["kind"] == "revolve"
    _, sculpted = lens_scene([{"edge": "N", "index": 10, "kind": "position", "delta": 0.0}])
    assert sculpted.profile_symmetry() == REVOLVE
    profile = _export(sculpted, sculpted.profile_symmetry())
    assert profile["symmetry"]["kind"] == "revolve"
    baked = sculpted.bake()
    assert baked.profile_symmetry == REVOLVE
    assert [(p["x"], p["y"]) for p in baked.path] == [(p["x"], p["y"]) for p in sculpted.path]


def test_a_broken_pair_makes_the_export_refuse_naming_it():
    _, sculpted = lens_scene([{"edge": "N", "index": 10, "kind": "position", "delta": 0.002}])
    declaration = sculpted.profile_symmetry()
    assert declaration["kind"] == "free"
    assert "symmetric:lens/N/10~lens/N/41@axis" in declaration["reason"] and "0.002" in declaration["reason"]
    with pytest.raises(ValueError, match=r"the worst, symmetric:lens/N/10~lens/N/41@axis, is off by 0\.002"):
        _export(sculpted, REVOLVE)
    assert sculpted.bake().profile_symmetry["kind"] == "free"
    # A free export is not a symmetry claim: it goes through.
    assert _export(sculpted, {"kind": "free"})["symmetry"]["kind"] == "free"


def test_an_element_that_declares_nothing_is_left_to_the_outline_check():
    from ray_tracing_shapely.optical_elements.symmetry import declared, report_of

    lens = RRLens(Scene(), (-1.0, 2.0), (1.0, 2.0), (-0.5, -2.0), (0.5, -2.0),
                  seed_n_angle_deg=303.3, seed_x_angle_deg=42.7)      # unnamed: declares nothing
    assert declared(lens) is None and report_of(lens) is None
    assert _export(lens, REVOLVE)["symmetry"]["kind"] == "revolve"


# --- symmetric edits (C-SYM-02) -----------------------------------------------------------------

def _points(glass, k):
    return [tuple(p) for p in glass.path[k]["curve"]["points"]]


def test_a_symmetric_edit_keeps_every_constraint():
    edits = [{"edge": "N", "index": 10, "kind": "position", "delta": 0.002, "symmetric": True},
             {"edge": "X", "index": 20, "kind": "normal", "delta": 0.3, "symmetric": True},
             {"edge": "N", "index": 30, "kind": "normal", "delta": -0.2, "symmetric": True}]
    scene, sculpted = lens_scene(edits)
    _, lens = lens_scene()
    report = symmetry_report(scene, sculpted.symmetry())
    assert report.all_hold and len(report.entries) == 57
    assert max(e.distance for e in report.entries) < 1e-12 and max(e.angle_deg for e in report.entries) < 1e-9
    moved = [i for i, (a, b) in enumerate(zip(_points(sculpted, 0), _points(lens, 0))) if math.dist(a, b) > 0]
    assert moved == [10, 41]
    assert all(math.dist(a, b) == pytest.approx(0.002, rel=1e-9)
               for a, b in zip(_points(sculpted, 0), _points(lens, 0)) if math.dist(a, b) > 0)
    assert [e["symmetric"] for e in sculpted.edits] == [True, True, True]
    assert sculpted.profile_symmetry()["kind"] == "revolve"
    assert _export(sculpted, sculpted.profile_symmetry())["symmetry"]["kind"] == "revolve"


def test_a_declared_break_is_kept_and_reported_and_refuses_the_revolve():
    edits = [{"edge": "N", "index": 10, "kind": "position", "delta": 0.002, "symmetric": True},
             {"edge": "X", "index": 15, "kind": "position", "delta": -0.001, "symmetric": False}]
    scene, sculpted = lens_scene(edits)
    report = symmetry_report(scene, sculpted.symmetry())
    assert report.broken == 1
    assert report.worst.refs == ("lens/X/15", "lens/X/36")
    assert report.worst.distance == pytest.approx(0.001, rel=1e-9)
    assert sculpted.edits[1]["symmetric"] is False
    with pytest.raises(ValueError, match=r"symmetric:lens/X/15~lens/X/36@axis, is off by 0\.001"):
        _export(sculpted, REVOLVE)


def test_an_edit_without_the_key_moves_one_point_as_it_always_did():
    old = [{"edge": "N", "index": 10, "kind": "position", "delta": 0.002}]
    _, sculpted = lens_scene(old)
    _, alone = lens_scene([dict(old[0], symmetric=False)])
    assert _points(sculpted, 0) == _points(alone, 0)
    assert "symmetric" not in sculpted.edits[0]                        # written back as it was given
    _, lens = lens_scene()
    assert sum(1 for a, b in zip(_points(sculpted, 0), _points(lens, 0)) if a != b) == 1


def test_a_point_on_the_line_moves_once_and_may_not_turn(monkeypatch):
    # No RR lens has a Hermite point on its axis (its counts are even), so the declaration is made to
    # put one there: this checks the rule, not the lens.
    real = RRLens.symmetry

    def with_a_point_on_the_axis(self):
        out = real(self)
        out.constraints = [c for c in out.constraints if not (isinstance(c, Symmetric) and isinstance(c.a, PointRef)
                                                               and c.a.edge == "N" and c.a.index == 25)]
        return out.add(OnLine(PointRef(self.name, "N", 25), "axis"))
    monkeypatch.setattr(RRLens, "symmetry", with_a_point_on_the_axis)
    _, lens = lens_scene()
    _, moved = lens_scene([{"edge": "N", "index": 25, "kind": "position", "delta": 0.001, "symmetric": True}])
    assert sum(1 for a, b in zip(_points(moved, 0), _points(lens, 0)) if a != b) == 1
    from ray_tracing_shapely.analysis.sculpted_glass import SculptError
    with pytest.raises(SculptError, match="on the mirror line; turning its tangent"):
        lens_scene([{"edge": "N", "index": 25, "kind": "normal", "delta": 0.1, "symmetric": True}])
    with pytest.raises(SculptError, match="symmetric is true or false"):
        lens_scene([{"edge": "N", "index": 10, "kind": "position", "delta": 0.1, "symmetric": "yes"}])


def test_handles_carry_their_partners_and_a_pair_is_predicted_as_the_sum():
    from ray_tracing_shapely.analysis import first_order as fo
    from ray_tracing_shapely.analysis import flux_tubes as ft

    scene, _ = lens_scene([{"edge": "N", "index": 10, "kind": "position", "delta": 0.0}])
    src = PointSource(scene, {"x": -1.0, "y": 2.0, "brightness": 0.5})
    src.name = "E1"
    scene.add_object(src)
    det = Detector(scene, {"p1": {"x": -0.6, "y": -2.0}, "p2": {"x": 0.6, "y": -2.0}})
    det.name = "R"
    scene.add_object(det)
    scene.ray_density = 2.0
    hs = {h.handle_id: h for h in fo.handles(scene, "lens", kinds=("position",))}
    assert hs["lens/N/20"].partner == "lens/N/31" and hs["lens/X/3"].partner == "lens/X/48"
    h = hs["lens/N/20"]
    mate = fo.partner_of(scene, h)
    assert (mate.edge, mate.index, mate.partner) == (h.edge, 31, "lens/N/20")
    tubes = ft.partition(scene, "R", ft.TubeSettings(tubes=4))
    one, two = fo.predict(scene, tubes, h, 1e-4), fo.predict(scene, tubes, mate, 1e-4)
    both = fo.predict_pair(scene, tubes, h, mate, 1e-4)
    for tid in both:
        for a, b, c in zip(one[tid], two[tid], both[tid]):
            assert c.dopl == pytest.approx(a.dopl + b.dopl, abs=1e-18)
    assert fo.partner_delta(fo.Handle("lens", 0, 20, "normal"), 0.3) == -0.3
