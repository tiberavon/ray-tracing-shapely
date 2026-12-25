"""
Python-specific module: test imaging miniature -- a sensor's specification, plastics, moulding guidelines: functional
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
miniature
===============================================================================
The specification arithmetic, the MTF targets, the sag and thickness of an aspheric element, the moulding
guidelines at their limits, the thermal defocus of a thin lens, and the refusals.
"""
import math

import pytest

from ray_tracing_shapely.optical_elements.imaging.evaluation import cutoff_frequency, nyquist_frequency
from ray_tracing_shapely.optical_elements.imaging.miniature import (
    TABLE_17_1, TABLE_17_2, TABLE_17_4, SensorFormat, ThicknessProfile, conic_sag, focus_shift_from_w020,
    half_field_deg, image_circle, implied_expansion, moulding_findings, moulding_material, mtf_targets,
    pixel_for_nyquist, plastic, telephoto_ratio, thermal_w020, thickness_profile, tolerance_grade, typical_rows)
from ray_tracing_shapely.optical_elements.manufacturing.rules import rule
from ray_tracing_shapely.optical_elements.manufacturing.sourced import ManufacturingError, Override


def test_the_sensor_sets_the_field_the_nyquist_frequency_and_the_cut_off():
    s = SensorFormat("made up", 4.8, 3.6, 1.5)
    assert s.diagonal == pytest.approx(6.0)
    assert half_field_deg(4.8, s.diagonal) == pytest.approx(32.0, abs=0.01)
    assert image_circle(4.8, half_field_deg(4.8, 6.0)) == pytest.approx(6.0)
    assert s.nyquist == pytest.approx(333.33, abs=0.01) == nyquist_frequency(1.5)
    assert pixel_for_nyquist(s.nyquist) == pytest.approx(1.5)
    assert cutoff_frequency(0.5, 2.2) == pytest.approx(909.09, abs=0.01)
    assert telephoto_ratio(6.0, 5.0) == pytest.approx(1.2)
    with pytest.raises(ValueError, match="no pixel"):
        SensorFormat("no pixel", 4.0, 3.0).nyquist


def test_table_17_2_in_lp_mm_and_its_order():
    cells = mtf_targets(400.0)
    assert len(cells) == len(TABLE_17_2) == 15
    assert {(f, q) for f, q, _, _ in cells} == {(f, k * 400.0) for f in (0.0, 0.7, 1.0) for k in (1.0, 0.5, 0.25)}
    for f in (0.0, 0.7, 1.0):  # the lower the frequency, the more is asked
        for d in {d for g, _, d, _ in cells if g == f}:
            limits = [lim for g, q, dd, lim in sorted(cells, key=lambda c: c[1]) if g == f and dd == d]
            assert limits == sorted(limits, reverse=True)
    for f in (0.7, 1.0):  # sagittal asks more than tangential, field by field
        s = {q: lim for g, q, d, lim in cells if g == f and d == "S"}
        t = {q: lim for g, q, d, lim in cells if g == f and d == "T"}
        assert all(s[q] > t[q] for q in s)


def test_a_lens_beside_a_typical_specification():
    rows = {r["item"]: r["ok"] for r in typical_rows(2018, focal_length=4.0, full_field_deg=80.0, f_number=1.8,
                                                      total_track=6.5, distortion_pct=-1.5, cra_deg=34.0, ri=0.4,
                                                      elements=6)}
    assert rows["focal length (mm)"] and rows["F-number"] and rows["distortion (%)"] and rows["elements"]
    assert rows["relative illumination"]
    assert not rows["total track (mm)"] and not rows["CRA (°)"]
    assert rows["field (full, °)"] is None
    assert TABLE_17_1[2006].cra_max_deg < TABLE_17_1[2012].cra_max_deg < TABLE_17_1[2018].cra_max_deg
    with pytest.raises(ValueError, match="2006"):
        typical_rows(2010, focal_length=4.0, full_field_deg=70.0, f_number=2.0, total_track=5.0, distortion_pct=1.0,
                     cra_deg=25.0, ri=0.5, elements=4)


def test_the_sag_of_a_sphere_a_paraboloid_and_a_fourth_order_term():
    R, h = 3.7, 1.3
    assert conic_sag(1 / R, 0.0, h) == pytest.approx(R - math.sqrt(R * R - h * h), rel=1e-14)
    assert conic_sag(1 / R, -1.0, h) == pytest.approx(h * h / (2 * R), rel=1e-14)
    assert conic_sag(1 / R, -1.0, h, 2e-3) - conic_sag(1 / R, -1.0, h) == pytest.approx(2e-3 * h ** 4, rel=1e-12)
    with pytest.raises(ValueError, match="reach"):
        conic_sag(1 / R, 0.0, R * 1.01)


def test_a_thickness_profile_is_the_centre_and_the_two_sags():
    t0, h = 1.1, 1.4
    front, back = (1 / 3.0, -0.6, 0.0), (-1 / 5.0, 0.0, 3e-3)
    p = thickness_profile(t0, front, back, h)
    edge = t0 + conic_sag(*back[:2], h, back[2]) - conic_sag(*front[:2], h, front[2])
    assert p.edge == pytest.approx(edge, rel=1e-14) and p.centre == t0 and p.shape == "positive"
    assert p.thickest == pytest.approx(t0) and p.thinnest == pytest.approx(min(edge, t0))
    neg = thickness_profile(0.4, (-1 / 4.0, 0.0, 0.0), (1 / 6.0, 0.0, 0.0), 1.5)
    assert neg.shape == "negative" and neg.thickest == pytest.approx(neg.edge)
    with pytest.raises(ValueError, match="cross"):
        thickness_profile(0.2, (1 / 2.0, 0.0, 0.0), (-1 / 2.0, 0.0, 0.0), 1.5)


def test_the_moulding_guidelines_at_their_limits_by_the_manufacturing_rules():
    def ok(p, **kw):
        return {r["rule"]: r["ok"] for r in moulding_findings(p, **kw)}
    edge = rule("LENS_POSITIVE_EDGE").threshold.value
    ratio = rule("LENS_POSITIVE_RATIO").threshold.value
    assert (edge, ratio) == (0.32, 3.2)
    assert all(ok(ThicknessProfile(edge * ratio, edge, edge * ratio, edge, 1.0)).values())
    bad = ok(ThicknessProfile(edge * 3.3, edge * 0.99, edge * 3.3, edge * 0.99, 1.0))
    assert bad == {"LENS_POSITIVE_RATIO": False, "LENS_POSITIVE_EDGE": False}
    c = rule("LENS_NEGATIVE_CENTRE").threshold.value
    neg = rule("LENS_NEGATIVE_RATIO").threshold.value
    assert (c, neg) == (0.27, 2.7)
    assert all(ok(ThicknessProfile(c, c * neg, c * neg, c, 1.0)).values())
    thick_rim = ThicknessProfile(c, c * 2.8, c * 2.8, c, 1.0)
    assert ok(thick_rim) == {"LENS_NEGATIVE_RATIO": False, "LENS_NEGATIVE_CENTRE": True}
    moulder = {"LENS_NEGATIVE_RATIO": Override(3.0, "1", "a moulder's quote")}
    assert ok(thick_rim, thresholds=moulder) == {"LENS_NEGATIVE_RATIO": True, "LENS_NEGATIVE_CENTRE": True}
    with pytest.raises(ManufacturingError, match="bare"):
        moulding_findings(thick_rim, thresholds={"LENS_NEGATIVE_RATIO": 3.0})


def test_a_plastic_is_its_familys_material_with_its_own_index():
    m = moulding_material("E48R")
    assert m.key == "COP" and m.glass_code == "531.560" == plastic("E48R").glass_code
    assert m.n_d == pytest.approx(1.531) and m.V_d == pytest.approx(56.0)
    assert "Table 17.4" in m.constant("n_d").source and "Table 4.1" in m.constant("dn_dt").source
    assert m.dn_dt_ppm == -80.0 and moulding_material("OKP4").key == "O-PET"
    # eq. 7.16 with the family's dn/dT: alpha = (dn/dT)/(n - 1) - gamma
    assert implied_expansion("E48R") == pytest.approx(-80e-6 / 0.531 + 2.62e-4)
    assert implied_expansion("480R") < 0.0  # its gamma and its family's dn/dT do not hold together


def test_the_thermal_defocus_of_a_thin_lens_is_minus_f_gamma_delta_t():
    f, y, gamma, dT = 4.0, 0.7, -3e-4, 25.0
    w = thermal_w020([y], [1 / f], [gamma], dT)
    assert w == pytest.approx(0.5 * y * y / f * gamma * dT)
    assert focus_shift_from_w020(w, -y / f) == pytest.approx(-f * gamma * dT, rel=1e-12)  # away from the lens
    with pytest.raises(ValueError, match="afocal"):
        focus_shift_from_w020(w, 0.0)
    with pytest.raises(ValueError, match="one height"):
        thermal_w020([y, y], [1 / f], [gamma])


def test_plastics_and_tolerance_grades():
    assert set(TABLE_17_4) == {"480R", "E48R", "F52R", "OKP4", "OKP4HT"}
    assert plastic("OKP4").v < plastic("E48R").v
    with pytest.raises(ValueError, match="no plastic"):
        plastic("PMMA")
    assert [tolerance_grade(t) for t in (12, 10, 7, 5, 2, 1, 0.5, 0.3)] == [
        "low", "low", "between low and medium", "medium", "medium", "challenging", "challenging", "beyond"]
    with pytest.raises(ValueError):
        tolerance_grade(0.0)
