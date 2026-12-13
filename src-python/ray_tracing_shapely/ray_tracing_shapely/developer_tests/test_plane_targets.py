"""
Python-specific module: test plane targets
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
A plane lit by a small source, and the field of a Lambertian polygon
(C-PLANE-02, C-PLANE-03)
===============================================================================
- the laws (Chaves §20.6): a Lambertian source gives cos^4 in 3D, cos^3 in
  2D; a uniform plane needs 1/cos^3 in 3D, 1/cos^2 in 2D; E from I and I
  from E invert each other, at any D;
- C-PLANE-02: a 2D fan weighted by I0/cos^2 lights a line uniformly, E =
  I0/D, traced; given the 3D law instead the line is 1/cos bright, and the
  check flags the other dimension's law (both ways);
- C-PLANE-03: a polygon's J (Field Theory eq. 3.32) tends to the disk's
  (Chaves eq. 5.51-5.52) with many sides, on and off the axis; a square's
  on its axis is the closed-form view factor; behind it and in its plane 0;
  the vertex order says which side it lights.
===============================================================================
"""

import math
import warnings

import numpy as np
import pytest

from ray_tracing_shapely.analysis import field_3d as f3
from ray_tracing_shapely.analysis.measured_field import crossing_profile
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements import targets as tg
from ray_tracing_shapely.optical_elements.sources.ray_set_source import RaySetSource

THETA = np.radians([0.0, 10.0, 25.0, 40.0, 55.0, 70.0])


# --- the laws -----------------------------------------------------------------------------------

def test_the_laws_and_their_inverses():
    c = np.cos(THETA)
    assert np.allclose(tg.irradiance_from_lambertian(THETA), c ** 4, rtol=1e-15)
    assert np.allclose(tg.irradiance_from_lambertian(THETA, dim=2), c ** 3, rtol=1e-15)
    assert np.allclose(tg.intensity_for_uniform_plane(THETA), c ** -3, rtol=1e-15)
    assert np.allclose(tg.intensity_for_uniform_plane(THETA, dim=2), c ** -2, rtol=1e-15)
    assert tg.intensity_for_uniform_plane(0.3) == pytest.approx(math.cos(0.3) ** -3)
    for dim in (2, 3):
        for D in (0.5, 10.0, 1e4):
            x = D * np.tan(THETA)
            E = tg.irradiance_from_intensity(lambda t, d=dim: 7.0 * tg.intensity_for_uniform_plane(t, d), x, D, dim)
            assert np.allclose(E, 7.0 / D ** (dim - 1), rtol=1e-13)                  # uniform, I0 / D^(dim-1)
            lam = tg.irradiance_from_intensity(lambda t: 7.0 * np.cos(t), x, D, dim)
            assert np.allclose(lam / lam[0], tg.irradiance_from_lambertian(THETA, dim), rtol=1e-13)
            want = lambda s: 1.0 + (s / D) ** 2 - 0.3 * (s / D)              # any target, round in 3D
            I = tg.target_from_irradiance(want, D, dim)
            assert np.allclose(tg.irradiance_from_intensity(I, x, D, dim), want(x), rtol=1e-13)
            assert np.allclose(tg.target_from_irradiance(lambda s: 2.0 + 0.0 * s, D, dim)(THETA),
                               2.0 * D ** (dim - 1) * tg.intensity_for_uniform_plane(THETA, dim), rtol=1e-13)


def test_the_check_names_the_law_and_flags_the_other_dimensions():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for dim in (2, 3):
            ok = tg.check_uniform_plane(THETA, 3.0 * tg.intensity_for_uniform_plane(THETA, dim), dim)
            assert ok.uniform and not ok.wrong_dimension and ok.spread < 1e-13
            assert ok.exponent == pytest.approx(dim, abs=1e-12)
    with pytest.warns(tg.PlaneLawWarning, match="the 3D law; a 2D design needs 1/cos"):
        bad = tg.check_uniform_plane(THETA, tg.intensity_for_uniform_plane(THETA, 3), 2)
    assert bad.wrong_dimension and not bad.uniform
    assert bad.spread == pytest.approx(1.0 / math.cos(math.radians(70.0)) - 1.0, rel=1e-12)    # E ∝ 1/cos
    with pytest.warns(tg.PlaneLawWarning, match="the 2D law; a 3D design"):
        assert tg.check_uniform_plane(THETA, tg.intensity_for_uniform_plane(THETA, 2), 3).wrong_dimension
    lam = tg.check_uniform_plane(THETA, np.cos(THETA), 3)
    assert not lam.uniform and not lam.wrong_dimension and "neither law" in lam.message
    for args in [(THETA, np.cos(THETA), 4), ([0.0, 0.0], [1.0, 1.0], 3), (THETA, -np.cos(THETA), 3),
                 ([1.6], [1.0], 3)]:
        with pytest.raises(tg.TargetError):
            tg.check_uniform_plane(*args)


def test_the_rays_of_an_intensity():
    tm = math.radians(40.0)
    for dim in (2, 3):
        for seed in (None, 3):
            dirs, flux = tg.rays_for_intensity(lambda t: np.cos(t) ** -3, tm, 2000, dim, total_flux=2.5, seed=seed)
            assert dirs.shape == (2000, dim) and flux.sum() == pytest.approx(2.5, rel=1e-13)
            assert np.allclose(np.linalg.norm(dirs, axis=1), 1.0)
            axial = dirs[:, -1] if dim == 3 else dirs[:, 1]
            assert axial.min() >= math.cos(tm) - 1e-12
            assert np.allclose(flux / flux.max(), (axial.min() / axial) ** 3)
    for bad in [dict(theta_max=0.0), dict(theta_max=2.0), dict(n=0), dict(total_flux=0.0)]:
        kw = dict(intensity=np.cos, theta_max=0.5, n=10) | bad
        with pytest.raises(tg.TargetError):
            tg.rays_for_intensity(**kw)


# --- C-PLANE-02: the 2D library on a line -------------------------------------------------------

def _fan_profile(law_dim, D=10.0, tm=math.radians(40.0), n=4000, bins=20):
    dirs, flux = tg.rays_for_intensity(lambda t: tg.intensity_for_uniform_plane(t, law_dim), tm, n, 2)
    scene = Scene()
    scene.add_object(RaySetSource.from_rays(scene, np.zeros((n, 2)), dirs, flux / flux.max()))
    X = 0.98 * D * math.tan(tm)
    s, E = crossing_profile(scene, (-X, D), (X, D), bins, copy_scene=False)
    I0 = (flux / flux.max())[np.argmin(np.abs(np.arctan2(dirs[:, 0], dirs[:, 1])))] / (2.0 * tm / n)
    return s - X, E, I0


@pytest.mark.validation
def test_c_plane_02_a_fan_with_the_2d_law_lights_a_line_and_the_3d_law_does_not():
    x, E, I0 = _fan_profile(2)
    assert E.max() / E.min() - 1.0 < 0.02                        # 4000 rays in 20 bins: binning only
    assert E.mean() == pytest.approx(I0 / 10.0, rel=5e-3)        # E = I0 / D
    x, E3, _ = _fan_profile(3)
    shape = E3 / E3[len(E3) // 2]
    assert np.allclose(shape, np.hypot(1.0, x / 10.0) / np.hypot(1.0, x[len(x) // 2] / 10.0), atol=0.02)  # 1/cos
    with pytest.warns(tg.PlaneLawWarning):
        assert tg.check_uniform_plane(THETA, tg.intensity_for_uniform_plane(THETA, 3), 2).wrong_dimension


# --- C-PLANE-03: the polygon's field ------------------------------------------------------------

def _ngon(k, r=1.0):
    t = 2.0 * np.pi * np.arange(k) / k
    return np.c_[r * np.cos(t), r * np.sin(t), np.zeros(k)]


def _corner_view_factor(a, b, h):
    """A differential area parallel to an a × b rectangle, on the normal through a corner, at h."""
    A, B = math.hypot(a, h), math.hypot(b, h)
    return (a / A * math.atan(b / A) + b / B * math.atan(a / B)) / (2.0 * math.pi)


def test_c_plane_03_many_sides_tend_to_the_disk():
    pts = [(0.0, 1.0), (0.5, 0.3), (2.0, 1.0), (0.9, 0.05), (3.0, 0.2)]
    for n in (1.0, 1.5):
        errs = []
        for k in (90, 180, 360):
            r = 1.0 / math.sqrt(math.sin(2 * math.pi / k) * k / (2 * math.pi))      # the disk's area
            J = f3.polygon_vector_flux(_ngon(k, r), [[rho, 0.0, h] for rho, h in pts], n)
            want = np.array([f3.disk_vector_flux(1.0, rho, h, n) for rho, h in pts])
            assert np.abs(J[:, 1]).max() < 1e-12
            errs.append(np.abs(J[:, [0, 2]] - want).max() / (math.pi * n * n))
        assert errs[-1] < 5e-9 and errs[0] / errs[-1] > 100.0                       # about 16 per doubling
    on_axis = f3.polygon_vector_flux(_ngon(4096), [0.0, 0.0, 2.0])
    assert on_axis[2] == pytest.approx(math.pi * math.sin(math.atan(0.5)) ** 2, rel=1e-6)


def test_c_plane_03_a_square_is_its_view_factor_and_lights_one_side():
    a = 0.7
    sq = np.array([[a, a, 0.0], [-a, a, 0.0], [-a, -a, 0.0], [a, -a, 0.0]])        # counter-clockwise from +z
    for h in (0.1, 1.3, 20.0):
        J = f3.polygon_vector_flux(sq, [0.0, 0.0, h])
        assert np.allclose(J[:2], 0.0, atol=1e-15)
        assert J[2] == pytest.approx(4.0 * math.pi * _corner_view_factor(a, a, h), rel=1e-13)
        off = f3.polygon_vector_flux(sq, [a, a, h])                                 # over a corner
        assert off[2] == pytest.approx(math.pi * _corner_view_factor(2 * a, 2 * a, h), rel=1e-13)
    assert np.all(f3.polygon_vector_flux(sq, [[0.0, 0.0, -1.0], [3.0, 0.0, 0.0], [0.1, 0.1, 0.0]]) == 0.0)
    back = f3.polygon_vector_flux(sq[::-1], [[0.0, 0.0, -1.3], [0.0, 0.0, 1.3]])
    assert back[0, 2] == pytest.approx(-4.0 * math.pi * _corner_view_factor(a, a, 1.3), rel=1e-13)
    assert np.all(back[1] == 0.0)
    near = f3.polygon_vector_flux(sq, [0.0, 0.0, 1e-7])
    assert near[2] == pytest.approx(math.pi, rel=1e-6)                             # the exitance over L*
    for bad in [sq[:2], np.c_[sq, sq[:, :1]], np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0.0]]),
                np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0.1]])]:
        with pytest.raises(f3.Field3DError):
            f3.polygon_vector_flux(bad, [0.0, 0.0, 1.0])
    with pytest.raises(f3.Field3DError):
        f3.polygon_vector_flux(sq, [0.0, 1.0])
