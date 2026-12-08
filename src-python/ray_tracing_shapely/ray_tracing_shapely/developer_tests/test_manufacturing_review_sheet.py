"""
Python-specific module: test the review sheet and the prescriptions it prints (C-DRW-04, C-DRW-02)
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

What is checked, on a biconvex singlet (spheres, an edge cylinder) and the TIR collimator (an asphere, cones, a
plane, a spline TIR wall):
- A straight span is exactly a plane, a cylinder or a cone; a curved span's table lies on its exact curve with
  its exact normals, in the axis's frame; `for_span` falls back to the table and says why.
- The surface table prints each face's prescription, its radius tolerance in mm, and every tolerance's source;
  its SVG is well-formed and names every face.
- C-DRW-04: no review, or a review without the required rules, is refused; the sheet shows each required rule's
  verdict, every finding and every rule not checked; the sheet reads a written drawing.json back.
"""

import math
import xml.etree.ElementTree as ET

import numpy as np
import pytest

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements import generators
from ray_tracing_shapely.optical_elements import manufacturing as mfg
from ray_tracing_shapely.optical_elements.lenses.singlet import SingletLens
from ray_tracing_shapely.optical_elements.lenses.tir_collimator import TIRCollimator
from ray_tracing_shapely.optical_elements.manufacturing import drawing_spec as ds
from ray_tracing_shapely.optical_elements.manufacturing import review_sheet as rs
from ray_tracing_shapely.optical_elements.prisms.profile_export import export_profile

R = 60.0
SCALE = mfg.PhysicalScale.from_lengths("aperture", "48 mm", 24.0)        # 2 mm per design unit
TIR_SCALE = mfg.PhysicalScale.from_lengths("lens distance", "25.9 mm", 25.9)


def _profile(element, kind="revolve", **extra):
    sym = next(o for o in generators.offers(element) if o["kind"] == kind)
    return export_profile(element, symmetry=dict(sym, **extra), physical_params={}, numerical_params={})


def _singlet():
    return SingletLens(Scene(), radius_front=R, radius_back=-R, thickness=8.0, semi_diameter=12.0)


def _tir():
    t = TIRCollimator(Scene())
    t.name = "tir"
    return t


def _review(element, **kw):
    part = mfg.MoldedPart(element, "PMMA", index_reason="the test's design index")
    return mfg.dfm_check(mfg.measure(part, kw.pop("scale", SCALE)), **kw)


def _spec(element=None, profile=None, scale=SCALE, review="run", **kw):
    element = element or _singlet()
    profile = profile or _profile(element)
    std = ds.Sourced.from_set
    surfaces = [ds.SurfaceCallout(s["short_label"], ds.Prescription.for_span(element, profile, s["short_label"], scale),
                                  (std("molded_standard", "radius"), std("molded_standard", "surface_quality")))
                for s in ds.optical_spans(profile)]
    return ds.PartDrawingSpec(ds.PartInfo("part", "RTS-0001", "A"), profile, scale,
                              ds.MaterialCallout("PMMA", "Evonik", "Plexiglas 8N"), surfaces,
                              (std("molded_standard", "thickness"),),
                              review=_review(element, scale=scale) if review == "run" else review, **kw)


def test_a_straight_span_is_exactly_a_plane_cylinder_or_cone():
    lens = _singlet()
    rim = ds.Prescription.from_line(_profile(lens), "RIM", SCALE)
    assert rim.kind == "cylinder" and rim.data["diameter_mm"] == pytest.approx(48.0, abs=1e-9)
    t = _tir()
    prof = _profile(t)
    back = ds.Prescription.from_line(prof, "12b", TIR_SCALE)
    assert back.kind == "plane" and back.data["r_mm"][0] == pytest.approx(0.0, abs=1e-9)
    wall = ds.Prescription.from_line(prof, "22b", TIR_SCALE)
    (z1, r1), (z2, r2) = wall.data["ends_mm"]
    assert wall.kind == "cone" and wall.data["half_angle_deg"] == pytest.approx(
        math.degrees(math.atan2(abs(r2 - r1), abs(z2 - z1))), abs=1e-12)
    extruded = _profile(lens, "extrude", length=10.0)
    with pytest.raises(ds.DrawingError, match="2 spans labelled 'RIM'"):       # the whole section: two edges
        ds.Prescription.from_line(extruded, "RIM", SCALE)
    next(sp for sp in extruded["spans"] if sp["short_label"] == "RIM")["short_label"] = "RIM-top"
    flat = ds.Prescription.from_line(extruded, "RIM-top", SCALE)
    assert flat.kind == "plane" and flat.data["frame"] == "section_xy"
    with pytest.raises(ds.DrawingError, match="not a straight span"):
        ds.Prescription.from_line(_profile(lens), "S1", SCALE)


def test_a_curved_span_table_is_on_its_exact_curve():
    lens = _singlet()
    prof = _profile(lens)
    table = ds.Prescription.from_span_table(prof, "S1", SCALE, sag_um=1.0, slope_urad=200.0, count=101)
    P, N = np.array(table.data["points_mm"]), np.array(table.data["normals"])
    centre = ds.section_frame(np.array([prof["spans"][2]["curve"]["center"]]), prof, 2.0)[0]
    assert np.abs(np.linalg.norm(P - centre, axis=1) - 2 * R).max() < 1e-9
    radial = (P - centre) / (2 * R)
    assert np.abs(np.abs(np.sum(radial * N, axis=1)) - 1.0).max() < 1e-12
    assert table.data["frame"] == "axial_radial" and table.data["curve"] == "circle"
    t = _tir()
    tir = ds.Prescription.for_span(t, _profile(t), "22c", TIR_SCALE)
    assert tir.kind == "table" and "export_surface" in tir.note and tir.data["curve"] == "spline"
    assert np.allclose(np.linalg.norm(np.array(tir.data["normals"]), axis=1), 1.0)
    front = ds.Prescription.for_span(t, _profile(t), "12a", TIR_SCALE)
    assert front.kind == "asphere" and front.residual["sag_max_um"] <= 1.0


def test_the_surface_table_prints_prescriptions_and_sources():
    d = _spec().to_dict()
    heads, rows = rs.surface_table(d)
    assert heads[0].startswith("S2") or heads[0].startswith("S1")
    table = dict(rows)
    assert all("Sphere R" in c and "± 0.6000 mm" in c for c in table["Prescription"])     # 0.5 % of 120 mm
    assert all("molded_standard, cell 40/20" in c for c in table["surface quality"])
    svg = rs.render_table_svg(d)
    root = ET.fromstring(svg)
    texts = " ".join(t.text or "" for t in root.iter("{http://www.w3.org/2000/svg}text"))
    assert "S1" in texts and "S2" in texts and "Prescription" in texts


def test_c_drw_04_no_review_or_a_partial_one_is_refused():
    pytest.importorskip("matplotlib")
    with pytest.raises(ds.DrawingError, match="C-DRW-04"):
        rs.review_sheet(_spec(review=None))
    partial = _review(_singlet(), rules=["COOLING_WALL", "UNDERCUT"])
    with pytest.raises(ds.DrawingError, match="CLEAR_APERTURE_90, EDGE_BREAK, HARD_TO_MOULD, ASPECT_RATIO"):
        _spec(review=partial)


def test_c_drw_04_the_sheet_shows_every_verdict_finding_and_gap(tmp_path):
    pytest.importorskip("matplotlib")
    import matplotlib
    matplotlib.use("Agg")
    t = _tir()
    spec = _spec(t, _profile(t), TIR_SCALE)
    path = spec.write(tmp_path / "tir")
    figs = rs.review_sheet(path, tmp_path / "tir.pdf", views=np.zeros((20, 30, 3)))
    assert len(figs) == 4 and (tmp_path / "tir.pdf").stat().st_size > 10_000
    text = rs.sheet_text(figs)
    review = spec.review
    for rule, verdict in rs.rule_verdicts(review):
        assert rule in text and verdict.split(":")[0] in text
    for f in review["findings"]:
        assert f["message"] in text.replace("\n", " ")
    for rule in review["not_checked"]:
        assert rule in text
    assert dict(rs.rule_verdicts(review))["EDGE_BREAK"].startswith("NOT CHECKED")
    assert rs.PURPOSE in text and "Plexiglas 8N" in text
    import matplotlib.pyplot as plt
    for f in figs:
        plt.close(f)
