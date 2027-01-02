"""
Python-specific module: test the light at a plane between two optics (C-LIGHT-01, C-LIGHT-02, C-LIGHT-03)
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

What is checked here, small and exact: an ideal gate is read back as it was made (radius, F-number, tilt, the
étendue (π R sin θ)²); a tilted gate's pupil; the étendue measured from the rays within a few per cent of the
formula; stray rays leave the reading unmoved; rays carried to a plane; a section said so; the refusals.

What the notebook `52_p2_plane_light` asserts: the TIR cup's light read in one call, and the specification it
asks for.
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis.plane_light import Gate, PlaneLight, PlaneLightError, enclosing

F2_8 = math.degrees(math.asin(1 / 5.6))  # the cone of F/2.8


def test_an_ideal_gate_is_read_back_as_it_was_made():
    light = PlaneLight.ideal_gate(5.622, F2_8, rays=20_000)
    gate = light.to_gate()
    assert gate.radius_mm == pytest.approx(5.622, rel=0.01)
    assert gate.f_number == pytest.approx(2.8, rel=0.01)
    assert gate.telecentric and gate.pupil_mm == math.inf
    assert gate.etendue == pytest.approx((math.pi * 5.622 / 5.6) ** 2, rel=0.02)
    words = gate.lens_words(8.0)
    assert words["focal_length_mm"] == pytest.approx(gate.radius_mm / math.tan(math.radians(8.0)))


@pytest.mark.parametrize("tilt", [-0.01, 0.02])
def test_a_tilted_gates_pupil(tilt):
    light = PlaneLight.ideal_gate(5.622, F2_8, tilt_per_mm=tilt, rays=40_000)
    d = light.describe()
    assert d.tilt_per_mm == pytest.approx(tilt, rel=0.02)
    assert d.pupil_mm == pytest.approx(-1 / tilt, rel=0.02)
    assert light.to_gate().f_number == pytest.approx(2.8, rel=0.01)   # the cone about its centre, not the axis


def test_the_measured_etendue_reads_the_formula_within_a_few_per_cent():
    light = PlaneLight.ideal_gate(10.0, 5.0, rays=20_000)
    formula = (math.pi * 10.0 * math.sin(math.radians(5.0))) ** 2
    assert light.etendue(16) == pytest.approx(formula, rel=0.03)
    assert light.etendue(16) <= formula * 1.001                      # covered reads low, never high


def test_stray_rays_leave_the_reading_unmoved():
    clean = PlaneLight.ideal_gate(5.0, 5.0, rays=20_000)
    g = np.random.default_rng(2)
    k = 100                                                            # 1 % of the power, wide and outward
    pts = g.uniform(3.0, 5.0, (k, 2))
    d = np.c_[0.5 * pts / np.linalg.norm(pts, axis=1)[:, None], np.zeros(k)]
    d[:, 2] = np.sqrt(1 - (d[:, :2] ** 2).sum(1))
    noisy = PlaneLight(np.r_[clean.points, pts], np.r_[clean.directions, d], np.r_[clean.power, np.full(k, 1e-4)])
    centres = abs(noisy.tilt() - clean.tilt())                         # within the clean gate's own noise
    assert centres < 5e-4
    assert abs(noisy.tilt(centres=False) - clean.tilt(centres=False)) > 4 * centres   # the mean slope follows them
    assert noisy.to_gate().telecentric
    assert noisy.to_gate().f_number == pytest.approx(clean.to_gate().f_number, rel=0.01)


def test_rays_carried_to_a_plane_and_a_section_said_so():
    pos = np.array([[0.0, 0.0, -10.0], [1.0, 0.0, -10.0], [0.0, 0.0, -10.0]])
    d = np.array([[0.0, 0.0, 1.0], [0.1, 0.0, math.sqrt(0.99)], [0.0, 0.0, -1.0]])
    light = PlaneLight.from_rays(pos, d, np.ones(3), axis=(0, 0, 1))
    assert len(light.points) == 2                                      # the backward ray left out
    assert light.points[1, 0] == pytest.approx(1.0 + 10.0 * 0.1 / math.sqrt(0.99))
    assert light.from_section and light.describe().notes
    up = PlaneLight.from_rays(pos[:2, [0, 2, 1]], d[:2, [0, 2, 1]], np.ones(2), axis=(0, 1, 0))
    assert up.directions[:, 2] == pytest.approx(light.directions[:, 2])
    assert light.carried(5.0).points[1, 0] == pytest.approx(light.points[1, 0] + 5.0 * 0.1 / math.sqrt(0.99))


def test_refusals():
    with pytest.raises(PlaneLightError):
        PlaneLight(np.zeros((1, 2)), np.array([[0.0, 0.0, -1.0]]), np.ones(1))
    with pytest.raises(PlaneLightError):
        PlaneLight(np.zeros((0, 2)), np.zeros((0, 3)), np.zeros(0))
    with pytest.raises(PlaneLightError):
        Gate(0.0, 0.1)
    with pytest.raises(PlaneLightError):
        Gate(1.0, 1.5)
    with pytest.raises(PlaneLightError):
        enclosing([1.0], [1.0], 0.0)
    with pytest.raises(PlaneLightError):
        PlaneLight.ideal_gate(5.0, 5.0).etendue(0)


def test_a_rayfile_s_unit_is_kept_and_a_mixed_comparison_refused(tmp_path):
    """The light of a file in lumens is in lumens, through carried and within; set beside watts it is refused."""
    from ray_tracing_shapely.optical_elements.sources.rayfile import read_rayfile, write_tm25

    rng = np.random.default_rng(2)
    n = 2000
    cos_t = np.sqrt(rng.random(n))
    phi = 2 * np.pi * rng.random(n)
    dirs = np.c_[np.sqrt(1 - cos_t ** 2) * np.cos(phi), np.sqrt(1 - cos_t ** 2) * np.sin(phi), cos_t]
    pos = np.c_[rng.random(n) - 0.5, rng.random(n) - 0.5, np.zeros(n)]
    lm = read_rayfile(write_tm25(tmp_path / "lm.TM25RAY", pos, dirs, np.full(n, 0.1), flux_unit="lm"))
    light = PlaneLight.from_rayfile(lm, at=1.0)
    assert light.unit == "lm" and light.carried(2.0).unit == "lm" and light.within(1.0).unit == "lm"
    assert light.describe().unit == "lm" and PlaneLight.from_rays(pos, dirs, np.ones(n)).unit is None
    with pytest.raises(PlaneLightError, match="in W and the light's in lm"):
        light.describe(source_power=1.0, source_etendue=3.0, source_unit="W")
