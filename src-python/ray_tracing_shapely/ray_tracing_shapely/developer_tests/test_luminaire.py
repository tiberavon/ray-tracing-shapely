"""
Python-specific module: test the edge-ray luminaires of Chaves ch. 8 (Examples 8.1-8.3)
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

The book's printed numbers; each mirror's normals square to its curve; a 2D
trace that gives the designed intensity s / cos²θ within ±θ_m and the share
tan θ_m; the tube emitter; the refusals.
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis.common_setups import (IlluminatorSetup, SetupError, trace_setup_2d,
                                                        tube_arrivals_2d)
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements.flowline import EdgeRayLuminaire, TubularLuminaire

#: Example 8.2's start, from its printed φ0 and r0 about the near edge (the printed R0 = (0.77, 0.5324) does not
#: give them; these do, and its θ_m to the printed digits).
NEAR_R0 = (0.5 + 0.579957 * math.cos(math.radians(153.109 - 90.0)),
           0.579957 * math.sin(math.radians(153.109 - 90.0)))


def _scene(el):
    sc = el.scene
    for o in el.objects():
        sc.add_object(o)
    return sc


def test_lum_01_far_edge_converging_to_the_books_digits():
    el = EdgeRayLuminaire(Scene(), 1.0, (1.82, 1.3), "far")
    assert math.radians(el.phi0_deg) == pytest.approx(2.08155, abs=1e-5)
    assert el.r0 == pytest.approx(2.6594, abs=1e-4)
    assert el.design.p(0.0) == pytest.approx(2.32, abs=1e-9)
    assert el.design.P(0.0) == pytest.approx(-1.3, abs=1e-9)
    assert el.C_m == pytest.approx(-2.6594, abs=1e-4)
    assert el.theta_m_deg == pytest.approx(-29.3588, abs=1e-4)
    assert el.x_m == pytest.approx(0.13299, abs=1e-5)


def test_lum_02_near_edge_diverging_to_the_books_digits():
    el = EdgeRayLuminaire(Scene(), 1.0, NEAR_R0, "near")
    assert el.design.p(0.0) == pytest.approx(0.262314, abs=1e-5)
    assert el.design.P(0.0) == pytest.approx(-0.517244, abs=1e-5)
    assert el.C_m == pytest.approx(-0.579957, abs=1e-6)
    assert math.radians(el.theta_m_deg) == pytest.approx(0.462083, abs=1e-6)
    assert el.end[1] == pytest.approx(0.0, abs=1e-9)                 # it ends on the source's line


@pytest.mark.validation
def test_lum_03_tubular_to_the_books_digits():
    el = TubularLuminaire(Scene(), 1.0, (10.4, 6.5))
    assert el.Q == pytest.approx((3.04049, 0.22058), abs=1e-5)
    assert el.source_width == pytest.approx(6.08097, abs=1e-5)
    assert el.design1.r0 == pytest.approx(14.835, abs=1e-3)
    assert el.C_m1 == pytest.approx(-14.835, abs=1e-3)
    assert el.theta1_deg == pytest.approx(-23.5297, abs=1e-4)
    assert el.d1 == pytest.approx(10.4278, abs=1e-4)
    assert el.P0 == pytest.approx((-0.45909, 0.88839), abs=1e-5)
    assert el.design2.r0 == pytest.approx(12.2233, abs=1e-4)
    assert el.C_m2 == pytest.approx(-13.2642, abs=1e-4)
    d = el.design2
    for deg, alpha in ((-31, 0.94981), (-30, 0.997741), (-27, 1.08113), (-24, 1.11822)):
        assert d.alpha(math.radians(deg)) == pytest.approx(alpha, abs=1e-5)
    assert d.point(math.radians(el.theta1_deg)) == pytest.approx(el.R1, abs=1e-9)   # the parts join at R1


@pytest.mark.parametrize("make, degs", [
    (lambda: EdgeRayLuminaire(Scene(), 1.0, (1.82, 1.3), "far").design, (-5, -15, -25)),
    (lambda: EdgeRayLuminaire(Scene(), 1.0, NEAR_R0, "near").design, (5, 15, 25)),
    (lambda: TubularLuminaire(Scene(), 1.0, (10.4, 6.5)).design1, (-5, -15, -20)),
    (lambda: TubularLuminaire(Scene(), 1.0, (10.4, 6.5)).design2, (-30, -27, -25)),
])
def test_lum_04_the_normals_are_square_to_the_curve(make, degs):
    d = make()
    for deg in degs:
        t, h = math.radians(deg), 1e-6
        a, b = np.array(d.point(t + h)), np.array(d.point(t - h))
        tangent = (a - b) / np.linalg.norm(a - b)
        n = np.array(d.normal(t))
        assert abs(tangent @ n) / np.linalg.norm(n) < 1e-6


def _intensity(el, rays):
    p, d, f = trace_setup_2d(_scene(el), rays)
    th = np.degrees(np.arctan2(-d[:, 0], d[:, 1]))     # the book's θ, positive to the left
    return th, f


@pytest.mark.validation
@pytest.mark.parametrize("edge, start", [("far", (1.82, 1.3)), ("near", NEAR_R0)])
def test_lum_05_a_trace_gives_the_designed_intensity_and_share(edge, start):
    el = EdgeRayLuminaire(Scene(), 1.0, start, edge, samples=61)
    rays = IlluminatorSetup(emitter_mm=1.0).rays((0.0, 0.0), 90.0, n_rays=20000, dim=2, seed=1)
    th, f = _intensity(el, rays)
    inside = np.abs(th) <= abs(el.theta_m_deg)
    assert f[inside].sum() / rays.power_w == pytest.approx(el.designed_share(), abs=0.015)
    # within ±θ_m, in 6° bins: the luminance 1 / (2 s) of a 1 W source; the intensity s / cos²θ
    L = rays.power_w / (2 * el.source_width)
    edges = np.arange(-24.0, 24.1, 6.0)
    h, _ = np.histogram(th, edges, weights=f)
    centres = 0.5 * (edges[1:] + edges[:-1])
    got = h / math.radians(6.0) / L
    want = np.array([el.intensity(c) for c in centres])
    assert np.all(np.abs(got / want - 1.0) < 0.06), (got, want)


@pytest.mark.validation
def test_lum_06_the_tube_luminaire_gives_the_designed_share_none_back_on_the_tube():
    el = TubularLuminaire(Scene(), 1.0, (10.4, 6.5), samples=61)
    rays = IlluminatorSetup().tube_rays((0.0, 0.0), 2.0, n_rays=1500, dim=2, seed=2)
    th, f = _intensity(el, rays)
    assert f[np.abs(th) <= 31.0].sum() / rays.power_w == pytest.approx(el.designed_share(), abs=0.04)      # 3 sigma of 1500 rays
    assert tube_arrivals_2d(el.scene, rays, (0.0, 0.0), 2.0).fraction < 0.01


@pytest.mark.validation
def test_lum_07_the_tube_emitter():
    r = IlluminatorSetup().tube_rays((5.0, 1.0), 3.0, length_mm=60.0, n_rays=4000, seed=3)
    assert r.power_w == pytest.approx(1.0) and r.flux.sum() == pytest.approx(1.0)
    radial = r.positions[:, :2] - [5.0, 1.0]
    assert np.allclose(np.linalg.norm(radial, axis=1), 1.5, atol=1e-5)
    assert np.all(np.abs(r.positions[:, 2]) <= 30.0)
    cos_t = np.sum(radial / 1.5 * r.directions[:, :2], axis=1)
    assert np.all(cos_t > 0.0)                                       # all outwards
    assert np.mean(cos_t) == pytest.approx(2.0 / 3.0, abs=0.02)      # Lambertian: <cos θ> = 2/3
    with pytest.raises(SetupError):
        IlluminatorSetup().tube_rays((0.0, 0.0), 3.0, n_rays=10)     # 3D needs its length


def test_lum_08_a_start_for_a_half_angle():
    x, h = EdgeRayLuminaire.start_for_half_angle(3.0, 7.125, 30.0)
    el = EdgeRayLuminaire(Scene(), 3.0, (x, h), "far")
    assert el.theta_m_deg == pytest.approx(-7.125, abs=1e-6)


def test_lum_09_refusals():
    with pytest.raises(ValueError, match="edge"):
        EdgeRayLuminaire(Scene(), 1.0, (1.82, 1.3), "middle")
    with pytest.raises(ValueError, match="right of the source"):
        EdgeRayLuminaire(Scene(), 1.0, (0.4, 1.3))
    with pytest.raises(ValueError, match="mu_deg"):
        TubularLuminaire(Scene(), 1.0, (10.4, 6.5), mu_deg=95.0)
    with pytest.raises(ValueError, match="theta_m_deg"):
        TubularLuminaire(Scene(), 1.0, (10.4, 6.5), theta_m_deg=-10.0)
