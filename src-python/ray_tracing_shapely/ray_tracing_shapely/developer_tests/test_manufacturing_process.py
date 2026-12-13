"""
Python-specific module: test process and environment errors as optical errors, and mould compensation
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
Process and environment errors (`manufacturing`, `C-MFG-04`)
===============================================================================
- A uniform scale keeps every face's kind: a spline's points, a circle's
  radius, an asphere's sag at the scaled height.
- Each named step carries its constants with their marks: dn/dT cited, the
  expansion and swelling coefficients assumed, an override marked so; the
  index and the scale it applies.
- A sink is as deep as asked at its centre, (1 - (s/a)^2)^2 around it, and
  zero at the face's ends; on a flat face too, centred by the cooling wall.
- The design is not touched; the refusals.
- Mould compensation: a 50 µm sink measured, the insert corrected, the part
  moulded again within 2 % of the first deviation; a scan moved into the
  design's frame.
- A prediction is never reported without its re-trace; a uniform scale's
  predicted pattern change is within the trace noise of its re-trace, on a
  PC collimator lens (a 1 % shrink: a change well above the noise).
===============================================================================
"""

import math
from types import SimpleNamespace

import numpy as np
import pytest

from ray_tracing_shapely.analysis.process_effect import ProcessEffectError, process_effect
from ray_tracing_shapely.analysis.sculpted_glass import SculptedGlass
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.optical_elements.generators import Revolve, declare
from ray_tracing_shapely.optical_elements.lenses.singlet import SingletLens
from ray_tracing_shapely.optical_elements.manufacturing import (EXPANSION_COEFFICIENT, SWELLING_COEFFICIENT,
                                                                ManufacturingError, Override, PhysicalScale,
                                                                ProcessError, apply_process, face_points, faces_of,
                                                                insert_correction, material, molded_glass_index,
                                                                profile_of, scan_to_design, shrink, sink,
                                                                sink_at_cooling_wall, temperature_change,
                                                                water_uptake)
from ray_tracing_shapely.optical_elements.manufacturing.process import _scaled
from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens

E1, E2, R1, R2 = (-1.0, 2.0), (1.0, 2.0), (-0.5, -2.0), (0.5, -2.0)
RECEIVER = [[0.5, -2.0], [-0.5, -2.0]]
MM = 5.0                               # mm per scene unit: a lens 7 mm wide
BASE = {"recipe": "RRLens", "args": {"e1": list(E1), "e2": list(E2), "r1": list(R1), "r2": list(R2),
                                     "seed_n_angle_deg": 303.3, "seed_x_angle_deg": 42.7}}


def _rr(scene=None):
    r = RRLens(scene or Scene(), E1, E2, R1, R2, seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, name="rr")
    declare(r, Revolve((0, 0), (0, 1)))
    return r


def _pc(scene=None):
    """A PC plano-convex lens 16.5 mm thick, 40 mm across (the diameter and the radius assumed)."""
    lens = SingletLens(scene or Scene(), radius_front=None, radius_back=-21.6, thickness=16.5, semi_diameter=20.0,
                       n=1.586, position=(0.0, 0.0), rotation=0.0)
    lens.name = "pc"
    declare(lens, Revolve(lens.front_vertex, lens.axis_direction))
    return lens


def _scene(density):
    s = Scene()
    s.add_object(_rr(s))
    b = Beam(s, {"p1": {"x": E1[0], "y": E1[1]}, "p2": {"x": E2[0], "y": E2[1]}, "emisAngle": 179.0, "lambert": True})
    b.name = "led"
    s.add_object(b)
    s.ray_density = density
    return s


def _face_points(glass, label, count=401):
    return face_points(glass, label, count)


# --- the changes ----------------------------------------------------------------------------------


@pytest.mark.validation
def test_a_scale_keeps_every_face_kind():
    rr = _rr()
    p0 = profile_of(rr)
    k = 0.99
    p1 = _scaled(p0, k, (0.0, 0.0))
    for a, b in zip(p0["spans"][0]["curve"]["points"], p1["spans"][0]["curve"]["points"]):
        assert b == pytest.approx([k * a[0], k * a[1]], abs=1e-12)
    glass = apply_process(rr, shrink(0.01, source="test", at=(0.0, 0.0)), Scene())
    for f0, f1 in zip(faces_of(rr), faces_of(glass, axis=((0, 0), (0, 1)))):
        assert f1.radius == pytest.approx(k * f0.radius, rel=1e-3)
        assert f1.vertex[1] == pytest.approx(k * f0.vertex[1], abs=1e-9)
    pc = _pc()
    circle = profile_of(apply_process(pc, shrink(0.01, source="test"), Scene()))["spans"][2]["curve"]
    assert circle["type"] == "circle" and circle["radius"] == pytest.approx(0.99 * 21.6, rel=1e-9)
    # an asphere's sag at the scaled height is the scaled sag
    asph = {"spans": [{"curve": {"type": "asphere", "vertex": [0.0, 0.0], "axis": [1.0, 0.0], "radius": 10.0,
                                 "conic": -0.5, "coefficients": [0.0, 1e-4, -2e-6]}}], "points": [[0.0, 0.0]]}
    out = _scaled(asph, 1.2, (0.0, 0.0))["spans"][0]["curve"]

    def sag(c, s):
        cv = 1.0 / c["radius"]
        z = cv * s * s / (1 + math.sqrt(1 - (1 + c["conic"]) * cv * cv * s * s))
        return z + sum(a * s ** (2 * (j + 1)) for j, a in enumerate(c["coefficients"]))
    for s in (0.5, 2.0, 4.0):
        assert sag(out, 1.2 * s) == pytest.approx(1.2 * sag(asph["spans"][0]["curve"], s), rel=1e-12)


def test_each_step_carries_its_constants():
    pc = material("PC")
    t = temperature_change(pc, 40.0)
    marks = {c.name: c.mark for c in t.constants}
    assert marks == {"dn_dt": "cited", "expansion_coefficient": "assumed"}
    assert [e.mode for e in t.errors] == ["index_shift", "scale"]
    assert t.errors[0].value == pytest.approx(pc.dn_dt_ppm * 1e-6 * 40.0)
    assert t.errors[1].value == pytest.approx(EXPANSION_COEFFICIENT.value * 1e-6 * 40.0)
    t2 = temperature_change(pc, 40.0, expansion=Override(65.0, "ppm/°C", "datasheet"))
    assert t2.constants[1].mark == "override" and t2.errors[1].value == pytest.approx(65e-6 * 40.0)
    with pytest.raises(ManufacturingError, match="ppm/°C"):
        temperature_change(pc, 40.0, expansion=Override(6.5e-5, "1/K", "datasheet"))
    w = water_uptake(material("PMMA"))
    assert [c.mark for c in w.constants] == ["cited", "assumed"] and w.constants[1] is SWELLING_COEFFICIENT
    assert w.errors[0].value == pytest.approx(0.5 * material("PMMA").water_absorption_pct.high / 100.0)
    g = molded_glass_index()
    assert g.errors[0].value == pytest.approx(-0.0035) and g.constants[0].mark == "cited"
    s = shrink(0.004, source="a moulder's measurement")
    assert s.constants[0].mark == "override" and s.errors[0].value == pytest.approx(-0.004)
    assert s.times(2.0).errors[0].value == pytest.approx(-0.008) and s.times(2.0).amount == 2.0
    lens = apply_process(_rr(), t, Scene())
    assert lens.refIndex == pytest.approx(_rr().refIndex + t.errors[0].value)


@pytest.mark.validation
def test_a_sink_has_its_depth_and_shape():
    pc = _pc()
    scale = PhysicalScale.from_lengths("thickness", "16.5 mm", 16.5)
    st = sink_at_cooling_wall(pc, 1.05, "S1", scale, source="[web] the PC study")
    assert st.errors[0].at == pytest.approx((0.0, 0.0), abs=1e-6)    # the flat face, on the axis
    assert "cooling wall" in st.note and st.constants[0].unit == "mm"
    glass = apply_process(pc, st, Scene())
    pts = _face_points(glass, "S1")
    for y, depth in ((0.0, 1.05), (10.0, 1.05 * 0.75 ** 2), (-10.0, 1.05 * 0.75 ** 2), (20.0, 0.0), (-20.0, 0.0)):
        k = int(np.argmin(np.abs(pts[:, 1] - y)))
        assert pts[k, 0] == pytest.approx(depth, abs=2e-3)
    p0, p1 = profile_of(pc), profile_of(glass)
    assert p1["spans"][0]["curve"]["type"] == "spline"
    assert p1["spans"][2]["curve"] == p0["spans"][2]["curve"]       # the other face untouched
    # a curved face: the sink along its normal
    rr = _rr()
    vx = faces_of(rr)[1]
    sunk = apply_process(rr, sink(0.1, "X", MM, source="test"), Scene())
    c = np.array(profile_of(sunk)["spans"][2]["curve"]["points"])
    mid = c[len(c) // 2]
    before = _face_points(rr, "X")[200]
    assert mid[1] - before[1] == pytest.approx(0.1 / MM, rel=1e-6)
    assert vx.outward == pytest.approx((0.0, -1.0), abs=1e-9)


def test_the_design_is_untouched_and_the_refusals():
    rr = _rr()
    before = profile_of(rr)
    apply_process(rr, shrink(0.01, source="t").errors + sink(0.05, "N", MM, source="t").errors, Scene())
    assert profile_of(rr) == before
    with pytest.raises(ManufacturingError, match="not one of"):
        ProcessError("warp", 0.1)
    with pytest.raises(ManufacturingError, match="names its face"):
        ProcessError("sink", 0.1)
    with pytest.raises(ManufacturingError, match="positive"):
        ProcessError("scale", -1.0)
    with pytest.raises(ManufacturingError, match="no face 'Q'"):
        apply_process(rr, sink(0.05, "Q", MM, source="t"), Scene())
    with pytest.raises(ManufacturingError, match="PhysicalScale"):
        sink_at_cooling_wall(_pc(), 1.0, "S1", 1.0, source="t")
    with pytest.raises(ManufacturingError, match="blank|gives no"):
        temperature_change(material("PEI"), 10.0)


# --- mould compensation -----------------------------------------------------------------------------


@pytest.mark.validation
def test_compensation_from_a_measured_sink():
    s = Scene()
    design = SculptedGlass(s, BASE, [], name="rr")
    declare(design, Revolve((0, 0), (0, 1)))
    st = sink(0.05, "X", MM, source="test")
    part = apply_process(design, st, s)
    first = insert_correction(design, "X", _face_points(part, "X") * MM, MM)
    assert first.pv_mm == pytest.approx(0.05, rel=0.02)
    assert min(first.deviation_mm) == pytest.approx(-0.05, rel=0.02)       # inside the design: a sink
    assert all(e["kind"] == "position" and e["delta"] >= -1e-12 for e in first.edits)
    insert = SculptedGlass(s, BASE, list(first.edits), name="rr")
    declare(insert, Revolve((0, 0), (0, 1)))
    again = insert_correction(design, "X", _face_points(apply_process(insert, st, s), "X") * MM, MM)
    assert again.rms_mm < 0.02 * first.rms_mm
    with pytest.raises(ManufacturingError, match="crosses none"):
        insert_correction(design, "X", [[100.0, 100.0], [101.0, 100.0]], MM)
    with pytest.raises(ManufacturingError, match="not a spline"):
        insert_correction(design, "RIM", [[0.0, 0.0], [1.0, 0.0]], MM)


def test_the_process_steps_exactly():
    """The exact parts of the scale, sink and compensation tests (their fitted radii, sampled depths and residual
    shares are the validation tests')."""
    rr, pc = _rr(), _pc()
    p0 = profile_of(rr)
    p1 = _scaled(p0, 0.99, (0.0, 0.0))
    for a, b in zip(p0["spans"][0]["curve"]["points"], p1["spans"][0]["curve"]["points"]):
        assert b == pytest.approx([0.99 * a[0], 0.99 * a[1]], abs=1e-12)
    circle = profile_of(apply_process(pc, shrink(0.01, source="test"), Scene()))["spans"][2]["curve"]
    assert circle["type"] == "circle" and circle["radius"] == pytest.approx(0.99 * 21.6, rel=1e-9)
    asph = {"spans": [{"curve": {"type": "asphere", "vertex": [0.0, 0.0], "axis": [1.0, 0.0], "radius": 10.0,
                                 "conic": -0.5, "coefficients": [0.0, 1e-4, -2e-6]}}], "points": [[0.0, 0.0]]}
    out = _scaled(asph, 1.2, (0.0, 0.0))["spans"][0]["curve"]

    def sag(c, h):
        cv = 1.0 / c["radius"]
        z = cv * h * h / (1 + math.sqrt(1 - (1 + c["conic"]) * cv * cv * h * h))
        return z + sum(a * h ** (2 * (j + 1)) for j, a in enumerate(c["coefficients"]))
    for h in (0.5, 2.0, 4.0):                                # the scaled sag at the scaled height
        assert sag(out, 1.2 * h) == pytest.approx(1.2 * sag(asph["spans"][0]["curve"], h), rel=1e-12)
    scale = PhysicalScale.from_lengths("thickness", "16.5 mm", 16.5)
    st = sink_at_cooling_wall(pc, 1.05, "S1", scale, source="[web] the PC study")
    assert st.errors[0].at == pytest.approx((0.0, 0.0), abs=1e-6) and "cooling wall" in st.note
    glass = apply_process(pc, st, Scene())
    after = profile_of(glass)
    assert after["spans"][0]["curve"]["type"] == "spline" and after["spans"][2]["curve"] == profile_of(pc)["spans"][2]["curve"]
    sunk = apply_process(rr, sink(0.1, "X", MM, source="test"), Scene())
    c = np.array(profile_of(sunk)["spans"][2]["curve"]["points"])
    assert c[len(c) // 2][1] - _face_points(rr, "X")[200][1] == pytest.approx(0.1 / MM, rel=1e-6)
    s = Scene()
    design = SculptedGlass(s, BASE, [], name="rr")
    declare(design, Revolve((0, 0), (0, 1)))
    part = apply_process(design, sink(0.05, "X", MM, source="test"), s)
    first = insert_correction(design, "X", _face_points(part, "X") * MM, MM)
    assert first.pv_mm > 0.0 and first.rms_mm > 0.0 and all(e["kind"] == "position" and e["delta"] >= -1e-12 for e in first.edits)
    with pytest.raises(ManufacturingError, match="crosses none"):
        insert_correction(design, "X", [[100.0, 100.0], [101.0, 100.0]], MM)
    with pytest.raises(ManufacturingError, match="not a spline"):
        insert_correction(design, "RIM", [[0.0, 0.0], [1.0, 0.0]], MM)


def test_a_scan_is_moved_into_the_design_frame():
    fit = SimpleNamespace(vertex=(3.0, 1.0), axis=(1.0, 0.0))              # sag along +x in the scan
    s = np.linspace(-1.0, 1.0, 5)
    scan = np.stack([3.0 + 0.1 * s ** 2, 1.0 + s], axis=1)
    out = scan_to_design(scan, fit, (0.0, -1.0), (0.0, -1.0), MM)          # a face looking down at y = -1
    assert out[2] == pytest.approx([0.0, -MM])
    assert out[:, 1] - (-MM) == pytest.approx(0.1 * s ** 2)                # the sag goes up, into the part


# --- the effect on the light: predicted, and re-traced (C-MFG-04) ---------------------------------


DENSITY = 2.0
PC_RECEIVER = [[100.0, 40.0], [100.0, -40.0]]                         # light crossing toward +x counts


def _pc_scene(density):
    """The PC lens with a 2 mm Lambertian emitter at its front focus: a collimator."""
    s = Scene()
    lens = _pc(s)
    s.add_object(lens)
    f_front = lens.effective_focal_length() - lens.thickness / lens.refIndex
    b = Beam(s, {"p1": {"x": -f_front, "y": -1.0}, "p2": {"x": -f_front, "y": 1.0}, "emisAngle": 90.0,
                 "lambert": True})
    b.name = "led"
    s.add_object(b)
    s.ray_density = density
    return s


@pytest.fixture(scope="module")
def scale_effect():
    return process_effect(_pc_scene(DENSITY), "pc", PC_RECEIVER, shrink(0.01, source="test"), bins=20)


SMALL_DENSITY = 0.5                                                   # the form of a result, not its noise


def test_a_prediction_comes_with_its_retrace():
    d = process_effect(_pc_scene(SMALL_DENSITY), "pc", PC_RECEIVER, shrink(0.01, source="test"), bins=20).as_dict()
    assert d["noise"]["density"] == pytest.approx(SMALL_DENSITY * 1.13)
    for row in d["rows"]:
        assert set(row) >= {"predicted", "retraced", "error", "noise", "within_noise"}
        assert row["predicted"]["pattern"] and row["retraced"]["pattern"]
    assert d["step"]["constants"][0]["source"] == "test"


@pytest.mark.validation
def test_a_uniform_scale_is_predicted_within_the_trace_noise(scale_effect):
    for r in scale_effect.rows:
        assert r.retraced_shape > 3 * r.noise_shape                         # a change the trace can see
        assert 1.0 - r.retraced_power > 3 * r.noise_power
        assert r.error_shape <= r.noise_shape and r.error_power <= r.noise_power
        assert r.within_noise
    assert scale_effect.linear


def test_process_effect_refusals():
    with pytest.raises(ProcessEffectError, match="ProcessStep"):
        process_effect(_scene(1.0), "rr", RECEIVER, [ProcessError("scale", 0.01)])
    with pytest.raises(ProcessEffectError, match="non-zero"):
        process_effect(_scene(1.0), "rr", RECEIVER, shrink(0.01, source="t"), amounts=(0.0,))
    with pytest.raises(ProcessEffectError, match="no face"):
        process_effect(_scene(1.0), "rr", RECEIVER, sink(0.01, "Q", MM, source="t"))
