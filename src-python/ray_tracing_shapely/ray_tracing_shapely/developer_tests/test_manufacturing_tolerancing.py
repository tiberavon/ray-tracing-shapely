"""
Python-specific module: test tolerances as optical errors, the Monte Carlo, the yield and its cost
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
Tolerances as optical errors (`manufacturing`, `C-MFG-10`, `C-MFG-15`)
===============================================================================
- The tables: Pfeffer's Table 2.3 in its four grades and Mäkinen's Table 8.5
  in its three sets, cell by cell, beside Schaub's Table 4.2; a span's loose
  and tight ends.
- The draws are Optiland's: the same generator gives the same deviations.
- The perturbations on Chaves Example 9.1's RR lens: a scaled face's vertex
  radius is R(1 + v) and its aperture kept; a circle becomes the conic with
  K = (1 + v)² - 1; a shift, a decenter, a wedge move the vertex as asked;
  the design is untouched; the refusals.
- The sensitivity ranks a face decenter above a radius on the RR; the Monte
  Carlo names its distributions, refuses a run without end_point and
  parabolic, keeps the first parts' patterns and the worst's, and repeats.
- ``SPEC_TOO_TIGHT`` from a sensitivity; not checked without one.
- §8.9's yield-to-cost: 90, 98 and 100 % give 0.92, 0.84 and 0.83 €.
- The 2D and 3D decenter sensitivities: the chief ray of the 2D twin is
  Optiland's (the same lens), the design's within the fit's effect, the
  centroids the same order of magnitude.
===============================================================================
"""

import json
import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis.tolerance_mc import (REQUIRED_DISTRIBUTIONS, Spec, ToleranceError, tolerance_mc,
                                                       tolerance_sensitivity)
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.optical_elements import manufacturing as mfg
from ray_tracing_shapely.optical_elements.generators import Revolve, declare
from ray_tracing_shapely.optical_elements.manufacturing import (ManufacturingError, Perturbation, cost_inputs,
                                                                dfm_check, faces_of, perturb, tolerance_axes,
                                                                tolerance_set, yield_costs)
from ray_tracing_shapely.optical_elements.manufacturing.perturb import _descriptor, _Map
from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens

E1, E2, R1, R2 = (-1.0, 2.0), (1.0, 2.0), (-0.5, -2.0), (0.5, -2.0)
RECEIVER = [[0.5, -2.0], [-0.5, -2.0]]
MM = 5.0                               # mm per scene unit: a lens 7 mm wide


def _rr(scene=None):
    r = RRLens(scene or Scene(), E1, E2, R1, R2, seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, name="rr")
    declare(r, Revolve((0, 0), (0, 1)))
    return r


def _scene(density=1.0):
    """The RR with a Lambertian emitter on E1-E2, emitting down onto R1-R2."""
    s = Scene()
    s.add_object(_rr(s))
    b = Beam(s, {"p1": {"x": E1[0], "y": E1[1]}, "p2": {"x": E2[0], "y": E2[1]}, "emisAngle": 179.0, "lambert": True})
    b.name = "led"
    s.add_object(b)
    s.ray_density = density
    return s


@pytest.fixture(scope="module")
def rr():
    return _rr()


@pytest.fixture(scope="module")
def sens():
    return tolerance_sensitivity(_scene(), "rr", RECEIVER, "moulded_prism_set_1", MM,
                                 spec=Spec(min_power=0.99, max_shape=0.2))


# --- the tables ---------------------------------------------------------------------------------


def test_pfeffer_table_2_3_cells():
    com = tolerance_set("plastic_commercial")
    assert com.source == "Pfeffer, Handbook of Plastic Optics, Table 2.3"
    r = com.get("radius")
    assert (r.cell, r.kind, r.limit(), r.limit("tight")) == ("±2–3", "plus_minus_range", 3.0, 2.0)
    assert com.get("thickness").limit() == 0.05 and com.get("thickness").unit == "mm"
    assert com.get("centration").limit() == 2.0 and com.get("centration").unit == "arcmin"
    assert com.get("radial_displacement").kind == "limit" and com.get("radial_displacement").limit() == 0.05
    assert tolerance_set("plastic_low_cost").get("radius").cell == "±3–5"
    assert tolerance_set("plastic_state_of_the_art").get("radius").limit() == 1.5
    tight = tolerance_set("plastic_extremely_tight")
    assert tight.get("radius").limit() == 0.3 and tight.get("thickness").limit() == 0.015
    with pytest.raises(ManufacturingError, match="has no 'centration'"):
        tight.get("centration")                                  # an empty cell is no entry


def test_makinen_table_8_5_sets():
    rows = {"set_1": (25, 50, 50, 0.5), "set_2": (10, 20, 40, 0.4), "set_3": (5, 10, 40, 0.2)}
    for name, (radius, ct, dec, tilt) in rows.items():
        s = tolerance_set(f"moulded_prism_{name}")
        assert s.source == "Mäkinen, Handbook of Plastic Optics, Table 8.5"
        got = [s.get(e).limit() for e in ("radius", "thickness", "surface_decenter", "surface_tilt", "index")]
        assert got == [radius, ct, dec, tilt, 0.001]
        assert s.get("radius").unit == "µm" and s.get("abbe").modes == ("dispersion",)


def test_sasian_table_10_1_grades():
    got = {g: [tolerance_set(f"glass_lens_{g}").get(e).limit() for e in ("thickness", "radius", "figure_wavefront")]
           for g in mfg.GLASS_LENS_GRADES}
    assert got == {"low_precision": [0.12, 5.0, 0.5], "precise": [0.05, 1.0, 0.07],
                   "high_precision": [0.012, 0.1, 0.04], "special_process": [0.002, 0.01, 0.02]}
    precise = tolerance_set("glass_lens_precise")
    rings, diameter = precise.get("radius_rings"), precise.get("diameter")
    assert (rings.kind, rings.low, rings.high) == ("range", 3.0, 5.0)
    assert (diameter.low, diameter.high) == (-0.1, 0.0)


def test_shannon_table_6_2_grades():
    commercial, high = tolerance_set("fabrication_commercial"), tolerance_set("fabrication_high_precision")
    assert commercial.get("tilt").limit() == 60.0 and commercial.get("tilt").unit == "arcsec"
    assert high.get("irregularity").cell == "< 0.1" and high.get("irregularity").limit() == 0.1
    assert high.get("decenter").modes == ("element_decenter",)
    assert {"fabrication_commercial", "fabrication_precision", "fabrication_high_precision"} <= set(
        mfg.tolerance_set_names())


def test_schaub_table_4_2_kept_and_the_names():
    assert tolerance_set("molded_standard").get("radius").limit() == 0.5
    names = mfg.tolerance_set_names()
    assert {"plastic_commercial", "moulded_prism_set_3", "molded_glass_precision"} <= set(names)
    with pytest.raises(ManufacturingError, match="loose' or 'tight"):
        tolerance_set("plastic_commercial").get("radius").limit("middle")


# --- the draws are Optiland's --------------------------------------------------------------------


@pytest.mark.validation
@pytest.mark.parametrize("name", ["normal", "uniform", "parabolic", "end_point"])
def test_draws_are_optilands(name):
    dist = pytest.importorskip("optiland.tolerancing.distributions")
    a, b = np.random.default_rng(7), np.random.default_rng(7)
    ours = [mfg.draw(name, a, -0.3, 0.5) for _ in range(200)]
    theirs = [dist.get_distribution(name).sample(b, -0.3, 0.5) for _ in range(200)]
    assert ours == pytest.approx(theirs, abs=0, rel=1e-15)
    assert all(-0.3 <= x <= 0.5 for x in ours)


@pytest.mark.validation
def test_draw_shapes_and_refusals():
    rng = np.random.default_rng(1)
    ends = {mfg.draw("end_point", rng, -1.0, 1.0) for _ in range(50)}
    assert ends == {-1.0, 1.0}
    para = np.abs([mfg.draw("parabolic", rng, -1.0, 1.0) for _ in range(4000)])
    assert para.mean() == pytest.approx(0.75, abs=0.02)          # density ∝ x²: E|x| = 3/4
    with pytest.raises(ManufacturingError, match="no distribution 'triangle'"):
        mfg.draw("triangle", rng, -1, 1)


# --- the perturbations ----------------------------------------------------------------------------


def test_rr_faces(rr):
    fs = faces_of(rr)
    assert [f.name for f in fs] == ["N", "X"]
    assert all(f.radius > 0 for f in fs)                         # both convex
    assert fs[0].vertex[1] == pytest.approx(-0.2849, abs=1e-4) and fs[0].outward[1] == pytest.approx(1.0)


@pytest.mark.validation
def test_a_scaled_face_keeps_its_aperture(rr):
    before = faces_of(rr)
    g = perturb(rr, [Perturbation("each_face_scale", 0.02, "N")], Scene())
    after = faces_of(g, axis=((0, 0), (0, 1)))
    assert after[0].radius / before[0].radius == pytest.approx(1.02, abs=2e-4)
    assert after[0].half_width == pytest.approx(before[0].half_width, abs=1e-12)
    assert after[1].radius == pytest.approx(before[1].radius, rel=1e-9)        # the other face kept
    both = faces_of(perturb(rr, [Perturbation("both_faces_scale", -0.01)], Scene()), axis=((0, 0), (0, 1)))
    assert [a.radius / b.radius for a, b in zip(both, before)] == pytest.approx([0.99, 0.99], abs=2e-4)


@pytest.mark.validation
def test_shift_decenter_wedge_move_the_vertex(rr):
    fs = faces_of(rr)
    ax = ((0, 0), (0, 1))
    thick = lambda faces: faces[0].vertex[1] - faces[1].vertex[1]  # noqa: E731
    g = perturb(rr, [Perturbation("face_shift", 0.02, "X")], Scene())
    assert thick(faces_of(g, axis=ax)) - thick(fs) == pytest.approx(0.02, abs=1e-12)
    g = perturb(rr, [Perturbation("face_decenter", 0.01, "X")], Scene())
    moved = faces_of(g, axis=((-0.01, 0), (0, 1)))[1]             # left of +y is -x
    assert moved.vertex[1] == pytest.approx(fs[1].vertex[1], abs=1e-9)
    g = perturb(rr, [Perturbation("face_wedge", 1.0, "N")], Scene())
    n = faces_of(g, axis=ax)[0].outward
    assert math.degrees(math.atan2(-n[0], n[1])) == pytest.approx(1.0, abs=0.05)
    g = perturb(rr, [Perturbation("index_shift", 0.01)], Scene())
    assert g.refIndex == pytest.approx(rr.refIndex + 0.01)
    assert faces_of(rr) == fs                                     # the design untouched


@pytest.mark.validation
@pytest.mark.parametrize("mode", ["face_shift", "face_decenter", "face_wedge"])
def test_a_spherical_face_moved_is_still_the_sphere(mode):
    from ray_tracing_shapely.optical_elements.lenses import SingletLens
    lens = SingletLens(Scene(), radius_front=40.0, radius_back=-40.0, thickness=6.0, semi_diameter=10.0)
    declare(lens, Revolve((0, 0), (1, 0)))
    v = 0.5
    moved = perturb(lens, [Perturbation(mode, v, faces_of(lens)[0].name)], Scene())
    a = math.radians(v)
    centre = {"face_shift": (40.0 - v, 0.0), "face_decenter": (40.0, v),
              "face_wedge": (40.0 * math.cos(a), 40.0 * math.sin(a))}[mode]
    from ray_tracing_shapely.analysis.glass_geometry import outline_coords
    front = [p for p in outline_coords(moved.path) if p[0] < 1.5]
    assert len(front) > 10
    assert max(abs(math.dist(p, centre) - 40.0) for p in front) < 1e-3


def test_a_circle_scaled_becomes_its_conic():
    m = _Map(np.array([0.0, 0.0]), sag=1.05, normal=(0.0, -1.0))
    d = _descriptor({"type": "circle", "center": [0.0, -2.0], "radius": 2.0}, np.array([0.0, 0.0]), m, "f")
    assert d["type"] == "conic" and d["radius"] == pytest.approx(2.1) and d["conic"] == pytest.approx(1.05 ** 2 - 1)
    c = _descriptor({"type": "conic", "vertex": [0, 0], "axis": [0, -1], "radius": 2.0, "conic": -1.0},
                    np.array([0.0, 0.0]), m, "f")
    assert c["conic"] == pytest.approx(-1.0) and c["radius"] == pytest.approx(2.1)   # a paraboloid stays one


def test_perturbation_refusals(rr):
    with pytest.raises(ManufacturingError, match="is not traced: the trace is at one wavelength"):
        Perturbation("dispersion", 0.01)
    with pytest.raises(ManufacturingError, match="name it"):
        Perturbation("face_shift", 0.01)
    with pytest.raises(ManufacturingError, match="no face 'S'"):
        perturb(rr, [Perturbation("face_shift", 0.01, "S")], Scene())
    with pytest.raises(ManufacturingError, match="declares no revolve axis"):
        faces_of(RRLens(Scene(), E1, E2, R1, R2, seed_n_angle_deg=303.3, seed_x_angle_deg=42.7))


def test_tolerance_axes(rr):
    fs = faces_of(rr)
    axes, skipped = tolerance_axes(tolerance_set("moulded_prism_set_1"), fs, MM)
    by = {a.label: a for a in axes}
    r_mm = fs[0].radius * MM
    assert by["radius (each_face_scale, N)"].limit == pytest.approx(0.025 / r_mm)
    assert by["thickness (face_shift, X)"].limit == pytest.approx(0.05 / MM)
    assert by["surface_tilt (face_wedge, N)"].limit == 0.5
    assert dict(skipped) == {"abbe": "the trace is at one wavelength"}
    com, _ = tolerance_axes(tolerance_set("plastic_commercial"), fs, MM, end="tight", radius="both")
    by = {a.label: a for a in com}
    assert by["radius (both_faces_scale)"].limit == pytest.approx(0.02)
    assert by["centration (face_wedge, X)"].limit == pytest.approx(2 / 60)


# --- sensitivity and Monte Carlo ------------------------------------------------------------------


def test_sensitivity_ranks_decenter_first(sens):
    ranked = sens.ranked()
    assert ranked[0].axis.mode == "face_decenter"
    by = sens.by_entry()
    assert by["surface_decenter"] > by["radius"] > 0
    dec = [r for r in sens.rows if r.axis.mode == "face_decenter"]
    assert all(r.minus.power_ratio == pytest.approx(r.plus.power_ratio, abs=1e-9) for r in dec)   # symmetric
    assert len(sens.springing) == 1 and sens.springing[0].axis.mode == "both_faces_scale"
    assert dict(sens.skipped) == {"abbe": "the trace is at one wavelength"}


def test_mc_requires_end_point_and_parabolic():
    """C-MFG-10: a run without end_point and parabolic is refused, before any trace."""
    with pytest.raises(ToleranceError, match="end_point and parabolic at least"):
        tolerance_mc(_scene(), "rr", RECEIVER, "molded_standard", MM, spec=Spec(min_power=0.99),
                     distributions=("normal", "uniform"))
    with pytest.raises(ToleranceError, match="unknown distributions"):
        tolerance_mc(_scene(), "rr", RECEIVER, "molded_standard", MM, spec=Spec(min_power=0.99),
                     distributions=("end_point", "parabolic", "triangle"))
    assert REQUIRED_DISTRIBUTIONS == ("end_point", "parabolic")


def test_mc_names_its_distributions_and_keeps_patterns():
    spec = Spec(min_power=0.99, max_shape=0.2)
    run = lambda: tolerance_mc(_scene(0.3), "rr", RECEIVER, "molded_standard", MM, spec=spec, n=4,  # noqa: E731
                               keep=2,                                    # a coarse trace: the form, not yields
                               distributions=("end_point", "parabolic", "uniform"))
    mc = run()
    assert mc.distributions == ["end_point", "parabolic", "uniform"]
    assert set(mc.yields()) == {"end_point", "parabolic", "uniform"}
    ep = mc.run("end_point")
    for d in ep.draws:                                           # every axis at one of its limits
        assert all(abs(v) == pytest.approx(a.limit) for v, a in zip(d.values, mc.axes))
    kept = {i for i, _ in ep.kept}
    assert {0, 1} <= kept and ep.worst.index in kept and kept <= {0, 1, ep.worst.index}
    assert [d.values for d in run().run("parabolic").draws] == [d.values for d in mc.run("parabolic").draws]
    assert "end_point: yield" in mc.describe() and mc.as_dict()["distributions"] == mc.distributions


def test_spec_refusals():
    with pytest.raises(ToleranceError, match="min_power, max_shape or both"):
        Spec()
    with pytest.raises(ToleranceError, match="share of the nominal power"):
        Spec(min_power=1.2)
    with pytest.raises(ToleranceError, match="no element 'lens'"):
        tolerance_sensitivity(_scene(), "lens", RECEIVER, "molded_standard", MM, spec=Spec(min_power=0.9))


# --- the rule -------------------------------------------------------------------------------------


def test_spec_too_tight(sens):
    m = mfg.Measures("geometry", "rr", tolerance=sens)
    res = dfm_check(m, rules=["SPEC_TOO_TIGHT"])
    hits = [f for f in res.findings if f.rule == "SPEC_TOO_TIGHT"]
    by = sens.by_entry()
    loose = {e for e, u in by.items() if u < 0.10}
    assert {f.measured["entry"] for f in hits if "entry" in f.measured and "used" in f.measured} == loose
    assert all(f.severity == "info" for f in hits) and hits[0].threshold.mark == "assumed"
    none = dfm_check(mfg.Measures("geometry", "rr"), rules=["SPEC_TOO_TIGHT"])
    assert "tolerance_sensitivity" in none.not_checked["SPEC_TOO_TIGHT"]


# --- the yield into the cost ----------------------------------------------------------------------


@pytest.mark.validation
def test_section_8_9_yield_to_cost():
    """C-MFG-15: Mäkinen §8.9, yields of 90, 98 and 100 % on Table 8.1's prism (240 s, 1.8 g, 25 €/kg)."""
    rows = yield_costs({"set 1": 0.90, "set 2": 0.98, "set 3": 1.00}, 240.0, 1.8,
                       mfg.Override(25.0, "€/kg", "Mäkinen Table 8.1"), cost_inputs(), parts=500_000)
    assert [round(r.total, 2) for r in rows] == [0.92, 0.84, 0.83]
    assert rows[0].total == pytest.approx(0.9176, abs=5e-5)                   # Table 8.1's own moulding cost
    assert rows[1].saving == pytest.approx((rows[0].total - rows[1].total) * 500_000)
    assert 35_000 < rows[1].saving < 40_000                                   # "€40 000" from rounded costs
    with pytest.raises(ManufacturingError, match="a yield is in"):
        yield_costs({"none": 0.0}, 240.0, 1.8, 25.0)


# --- 2D against Optiland's sequential model --------------------------------------------------------


def test_decenter_comparison_its_twins_and_refusals(rr):
    """A coarse trace: the form of the comparison, and the 2D twin's chief ray equal to Optiland's."""
    pytest.importorskip("optiland")
    from ray_tracing_shapely.analysis.revolved_tolerance import (RevolvedToleranceError, compare_decenter,
                                                                 fit_faces)
    c = compare_decenter(rr, (0.0, 2.0), (0.0, -2.0), face="X", density=0.5, rings=3)
    assert c.face == "X" and [f.face for f in c.fits] == ["N", "X"]
    assert [r.model for r in c.rows] == ["2D, design faces", "2D, fitted faces", "3D Optiland, fitted faces"]
    assert c.ratios()["chief"] == pytest.approx(1.0, abs=1e-9)     # the same lens: the same chief ray
    assert all(len(f.coefficients) == 8 for f in c.fits)
    assert c.fits[0].sag(0.0) == 0.0
    d = json.loads(json.dumps(c.as_dict()))
    assert d["describe"].startswith("image shift per unit decenter of face X") and len(d["notes"]) == 2
    with pytest.raises(KeyError):
        c.row("no such model")
    for points, kw, match in [(((1.0, 2.0), (0.0, -2.0)), {}, "not on the axis"),
                              (((0.0, 2.0), (0.0, 2.0)), {}, "the same point"),
                              (((0.0, 2.0), (0.0, -2.0)), {"face": "nope"}, "no face 'nope'"),
                              (((0.0, 2.0), (0.0, -2.0)), {"face": 2}, "no face 2; the faces in the light's order: N, X")]:
        with pytest.raises(RevolvedToleranceError, match=match):
            compare_decenter(rr, *points, **kw)
    with pytest.raises(RevolvedToleranceError, match="cannot fit 500 terms"):
        fit_faces(rr, (0.0, 2.0), (0.0, -2.0), terms=500)


@pytest.mark.validation
def test_decenter_2d_against_optiland(rr):
    pytest.importorskip("optiland")
    from ray_tracing_shapely.analysis.revolved_tolerance import compare_decenter
    c = compare_decenter(rr, (0.0, 2.0), (0.0, -2.0), face="X", density=2.0, rings=12)
    rt = c.ratios()
    assert rt["chief"] == pytest.approx(1.0, abs=1e-3)           # the 2D twin is Optiland's lens
    design = c.row("2D, design faces").chief
    assert design / c.row("3D Optiland, fitted faces").chief == pytest.approx(1.0, abs=0.2)   # the fit's effect
    assert 0.1 < rt["centroid"] < 10                              # the same order of magnitude
    assert all(f.max < 2e-3 for f in c.fits)
