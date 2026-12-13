"""
Python-specific module: test a designed face exported as an even asphere, read back, and its metrology plan (C-MFG-05)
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

What is checked, on faces whose asphere is known (an RR lens's faces exported, re-imported and traced
against the design is the export notebook's):
- A sphere exports as itself, in mm at the scale, its residuals at rounding, and is reported as one that
  should be a sphere; a parabola exports with K = -1 and is not.
- Above its tolerance an export is refused, with the sag and the normal it missed by; accepted, it is
  marked; the normal is checked as well as the sag; a straight face, a label not found once, and a check
  on fewer points than the fit are refused.
- The descriptor is the asphere in the design's units; the face read back through `scanned_face`, as
  fitted or as measured, is the design's face again.
- The best-fit sphere of a circle's points is the circle. A run-out is the decenter TIR R / (2 h); the
  metrology plan's two traces are along and across the gate, its budgets what the export leaves.
"""

import dataclasses
import json
import math

import numpy as np
import pytest

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements import manufacturing as mfg
from ray_tracing_shapely.optical_elements.lenses import profile_scan as ps
from ray_tracing_shapely.optical_elements.lenses.singlet import SingletLens
from ray_tracing_shapely.optical_elements.manufacturing.perturb import profile_of, replace_faces
from ray_tracing_shapely.optical_elements.prisms.base_prism import BasePrism

R = 60.0
SCALE = mfg.PhysicalScale.from_lengths("aperture", "48 mm", 24.0)        # 2 mm per design unit


def _singlet(front=R):
    return SingletLens(Scene(), radius_front=front, radius_back=-R, thickness=8.0, semi_diameter=12.0)


def _parabola(scene=None):
    """The singlet with its front face a parabola of vertex radius R."""
    prof = profile_of(_singlet())
    z = 12.0 ** 2 / (2 * R)
    replace_faces(prof, {0: ((z, 12.0), (z, -12.0), {"type": "conic", "vertex": [0.0, 0.0], "axis": [1.0, 0.0],
                                                     "radius": R, "conic": -1.0})})
    return BasePrism.from_profile(scene or Scene(), prof, n=1.5, normal_tol=1e-4, sag_tol=1e-6)


def test_a_sphere_exports_as_itself_and_should_stay_one():
    for face in ("S1", "S2"):
        e = ps.export_surface(_singlet(), face, SCALE)
        assert e.mm_per_unit == 2.0 and abs(e.radius_mm) == pytest.approx(2 * R, rel=1e-9)
        assert abs(e.conic) < 1e-6 and all(abs(a) < 1e-12 for a in e.coefficients)
        assert e.within and e.sag_max_um < 1e-6 and e.slope_max_urad < 1e-6
        assert e.bfs_radius_mm == pytest.approx(2 * R, rel=1e-9) and e.nearly_spherical
        assert "should be a sphere" in e.describe() and json.dumps(e.as_dict())


def test_a_parabola_exports_with_k_minus_one():
    e = ps.export_surface(_parabola(), "S1", SCALE)
    assert e.radius_mm == pytest.approx(2 * R, rel=1e-9) and e.conic == pytest.approx(-1.0, abs=1e-9)
    assert e.within and e.sag_max_um < 1e-6 and e.slope_max_urad < 1e-6
    assert e.bfs_departure_um > 1.0 and not e.nearly_spherical
    assert e.fit_points == 41 and e.check_points == 401


def test_above_tolerance_it_is_refused_with_what_it_missed_by():
    g = _parabola()
    with pytest.raises(ps.ExportError, match=r"departs from the design by 4\.\d+ µm .* normal by"):
        ps.export_surface(g, "S1", SCALE, terms=0, conic=0.0)                 # a parabola as a sphere
    e = ps.export_surface(g, "S1", SCALE, terms=0, conic=0.0, accept=True)
    assert not e.within and "OUTSIDE" in e.describe()
    assert e.slope_max_urad > 1e3                                               # the normal is checked too
    with pytest.raises(ps.ExportError, match="normal"):                         # the sag holds, the normal not
        ps.export_surface(g, "S1", SCALE, terms=0, conic=0.0, sag_tolerance_um=10.0)
    with pytest.raises(ps.ExportError, match="straight"):
        ps.export_surface(_singlet(front=None), "S1", SCALE)
    with pytest.raises(ps.ExportError, match="2 faces labelled 'RIM'"):
        ps.export_surface(g, "RIM", SCALE)
    with pytest.raises(ps.ExportError, match="0 faces"):
        ps.export_surface(g, "Q", SCALE)
    with pytest.raises(ps.ExportError, match="at least as many"):
        ps.export_surface(g, "S1", SCALE, fit_points=41, check_points=21)


def test_the_descriptor_and_the_fitted_face_read_back_exactly():
    g = _parabola()
    e = ps.export_surface(g, "S1", SCALE)
    d = e.descriptor()
    assert d["type"] == "asphere" and d["radius"] == pytest.approx(R, rel=1e-9)
    assert d["conic"] == pytest.approx(-1.0, abs=1e-9) and np.allclose(d["vertex"], [0.0, 0.0], atol=1e-9)
    design, _ = ps.face_samples(g, "S1", 101)
    fitted = ps.reimported_glass(g, [e], Scene())
    assert [sp["curve"]["type"] for sp in profile_of(fitted)["spans"]] == ["asphere", "line", "circle", "line"]
    assert np.abs(ps.face_samples(fitted, "S1", 101)[0] - design).max() < 1e-9
    measured = ps.reimported_glass(g, [e], Scene(), model="as_measured")
    assert profile_of(measured)["spans"][0]["curve"]["type"] == "spline"
    with pytest.raises(ps.ExportError, match="0 faces labelled"):
        ps.reimported_glass(g, [dataclasses.replace(e, face="Q")], Scene())


@pytest.mark.validation
def test_the_descriptor_and_the_face_read_back():
    g = _parabola()
    e = ps.export_surface(g, "S1", SCALE)
    d = e.descriptor()
    assert d["type"] == "asphere" and d["radius"] == pytest.approx(R, rel=1e-9)
    assert d["conic"] == pytest.approx(-1.0, abs=1e-9) and np.allclose(d["vertex"], [0.0, 0.0], atol=1e-9)
    design, _ = ps.face_samples(g, "S1", 101)
    fitted = ps.reimported_glass(g, [e], Scene())
    assert [sp["curve"]["type"] for sp in profile_of(fitted)["spans"]] == ["asphere", "line", "circle", "line"]
    assert np.abs(ps.face_samples(fitted, "S1", 101)[0] - design).max() < 1e-9
    measured = ps.reimported_glass(g, [e], Scene(), model="as_measured")
    assert profile_of(measured)["spans"][0]["curve"]["type"] == "spline"
    assert np.abs(ps.face_samples(measured, "S1", 101)[0] - design).max() < 1e-3
    with pytest.raises(ps.ExportError, match="0 faces labelled"):
        ps.reimported_glass(g, [dataclasses.replace(e, face="Q")], Scene())


def test_the_best_fit_sphere_the_runout_and_the_plan():
    t = np.linspace(-0.2, 0.2, 31)
    r, dep = ps.best_fit_sphere_departure(np.stack([R * (1 - np.cos(t)), R * np.sin(t)], axis=1))
    assert r == pytest.approx(R, rel=1e-9) and dep < 1e-6
    d = ps.runout_to_decenter(10.0, 50.0, 10.0)
    assert d["decenter_um"] == pytest.approx(25.0) and d["tilt_urad"] == pytest.approx(500.0)
    for h in (0.0, 60.0):
        with pytest.raises(ValueError, match="height"):
            ps.runout_to_decenter(10.0, 50.0, h)
    e = ps.export_surface(_parabola(), "S1", SCALE)
    plan = ps.metrology_plan([e], (0.0, 2.0), runout_um=10.0)
    f = plan["faces"][0]
    assert f["traces"] == {"along_gate": [0.0, 1.0], "across_gate": [-1.0, 0.0]}
    assert f["trace_length_mm"] == pytest.approx(48.0)
    assert f["sag_budget_um"] == pytest.approx(1.0 - e.sag_max_um)
    assert f["slope_budget_urad"] == pytest.approx(200.0 - e.slope_max_urad)
    assert f["runout"]["height_mm"] == pytest.approx(0.8 * 24.0)
    assert f["runout"]["decenter_um"] == pytest.approx(10.0 * 120.0 / (2 * 19.2))
    assert "runout" not in ps.metrology_plan([e], (1.0, 0.0))["faces"][0] and json.dumps(plan)
    with pytest.raises(ValueError, match="no length"):
        ps.metrology_plan([e], (0.0, 0.0))
    assert math.isclose(ps.EXPORT_SAG_UM, 1.0) and math.isclose(ps.EXPORT_SLOPE_URAD, 200.0)


def test_the_face_read_back_traces_as_the_design():
    from ray_tracing_shapely.analysis.misalignment import pattern_sweep
    from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
    g = _parabola()
    e = ps.export_surface(g, "S1", SCALE)

    def scene(which, random=False):
        s = Scene()
        s.add_object(_parabola(s) if which == "design" else ps.reimported_glass(g, [e], s))
        s.add_object(Beam(s, {"p1": {"x": -5.0, "y": -10.0}, "p2": {"x": -5.0, "y": 10.0}, "emisAngle": 0.0,
                              "random": random}))
        s.ray_density = 1.0
        return s

    sw = pattern_sweep(scene, ["design", "read back"], [[100.0, 20.0], [100.0, -20.0]], bins=8, seeds=(1, 2),
                       copy_scene=False)                    # a glass rebuilt from its profile is traced as built
    assert sw.rows[1].power == pytest.approx(sw.rows[0].power, rel=1e-9)
    assert sw.shape_difference(1)["max"] < 1e-9
    noisy = pattern_sweep(lambda w: scene(w, random=True), ["design"], [[100.0, 20.0], [100.0, -20.0]], bins=8,
                          seeds=(1, 2), copy_scene=False)    # built again per seed: each seed its own rays
    assert noisy.rows[0].power_noise > 0.0
