"""
Python-specific module: test imaging eccentricity -- the chief ray from E, the stop and conjugate shifts, Wynne's relations, the classical lens forms: functional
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
Eccentricity and the classical lens forms: it works
===============================================================================
Functional tests on made-up lenses:
- the chief ray made from the eccentricity is the traced one, and the stop
  shift to each surface is the traced stop's sums;
- Wynne's pupil sums are the exchanged rays' sums;
- the conjugate-shift polynomial is the moved rays' sums and the sums
  retraced at the new object distance;
- the transverse forms are the real rays' aberrations as the lens shrinks;
- the angular forms are the transverse ones behind a perfect lens, divided by
  its focal length, and the vergence's sign puts a diverging beam in front;
- the thick lens's principal points are the paraxial trace's; an aplanatic
  surface images every ray to one point; the axicon's conic is the cone;
- bad inputs are refused.
Textbook values are read in the notebook
`notebooks/48_kidger_fundamental_optical_design/48_p2_paraxial_and_third_order`.
===============================================================================
"""
import math

import pytest

from ray_tracing_shapely.optical_elements.imaging.eccentricity import (chief_from_eccentricity,
                                                                       conjugate_shift_for_object,
                                                                       conjugate_shifted, eccentricity,
                                                                       shift_marginal, stop_shift_to,
                                                                       wynne_pupil_sums)
from ray_tracing_shapely.optical_elements.imaging.lens_forms import (angular_aberrations, aplanatic_conjugates, axicon_conic,
                                                                     shape_conjugate_from_kidger,
                                                                     shape_conjugate_to_kidger, thick_lens,
                                                                     transverse_aberrations, vergence_diopters)
from ray_tracing_shapely.optical_elements.imaging.mirrors import trace
from ray_tracing_shapely.optical_elements.imaging.pupils import (lagrange_invariant, pupil_seidel_sums,
                                                                 seidel_sums)
from ray_tracing_shapely.optical_elements.imaging.seidel_tables import real_meridional
from ray_tracing_shapely.optical_elements.imaging.structural import SeidelSums, min_spherical_shape

# a made-up air-spaced triplet, the stop behind the middle lens
C = [1 / 40.0, -1 / 300.0, -1 / 35.0, 1 / 42.0, 0.0, 1 / 600.0, -1 / 32.0]
T = [4.0, 9.0, 2.0, 1.5, 7.5, 4.5]
N = [1.0, 1.62, 1.0, 1.60, 1.0, 1.0, 1.62, 1.0]
STOP, ANGLE, EPD = 4, math.tan(math.radians(18.0)), 20.0


def _close(a, b, tol):
    return max(abs(x - y) for x, y in zip(a.as_tuple(), b.as_tuple())) <= tol


def test_the_chief_ray_from_the_eccentricity_and_the_stop_shift():
    s = trace(C, T, N, STOP, field=ANGLE, epd=EPD)
    K = lagrange_invariant(s)
    made = chief_from_eccentricity(s, T, STOP, K)
    assert max(abs(a.ybar - b.ybar) + abs(a.ubar - b.ubar) for a, b in zip(s, made)) < 1e-12
    E = eccentricity(s)
    assert E[STOP] == 0.0
    for i in range(len(C) - 1):                      # the step depends on the marginal ray alone
        assert E[i + 1] - E[i] == pytest.approx(T[i] / (s[i].n_prime * s[i].y * s[i + 1].y), rel=1e-10)
    for stop in range(len(C)):
        moved = seidel_sums(s).stop_shifted(stop_shift_to(s, stop))
        assert _close(moved, seidel_sums(trace(C, T, N, stop, field=ANGLE, epd=EPD)), 1e-13)


def test_wynnes_pupil_sums_are_the_exchanged_rays_sums():
    s = trace(C, T, N, STOP, field=ANGLE, epd=EPD)
    assert _close(wynne_pupil_sums(s), pupil_seidel_sums(s), 1e-13)


def test_the_conjugate_shift_is_the_moved_rays_and_a_retrace():
    s = trace(C, T, N, STOP, field=ANGLE, epd=EPD)
    for kappa in (-1.5, 0.2, 2.0):
        a, b = conjugate_shifted(s, kappa), seidel_sums(shift_marginal(s, kappa))
        assert max(abs(x - y) for x, y in zip(a.as_tuple()[:5], b.as_tuple()[:5])) < 1e-12
        assert a.S_IV == pytest.approx(seidel_sums(s).S_IV, rel=1e-14)
    L = 400.0
    kappa = conjugate_shift_for_object(s, L)
    moved = shift_marginal(s, kappa)
    assert moved[0].y - L * moved[0].u == pytest.approx(0.0, abs=1e-12)
    retraced = trace(C, T, N, STOP, field=s[0].ybar - L * s[0].ubar, object_distance=L, object_slope=moved[0].u)
    got = conjugate_shifted(s, kappa).as_tuple()[:5]
    assert max(abs(x - y) for x, y in zip(got, seidel_sums(retraced).as_tuple()[:5])) < 1e-13
    assert conjugate_shift_for_object(s, math.inf) == pytest.approx(0.0, abs=1e-15)


def _singlet_by_real_rays(scale):
    c, t, n = [0.0, 1 / 60.0, -1 / 250.0], [20.0, 5.0], [1.0, 1.0, 1.5168, 1.0]     # the stop 20 before
    epd, th = 20.0 * scale, math.radians(8.0 * scale)
    s = trace(c, t, n, 0, field=math.tan(th), epd=epd)
    last = s[-1]
    bfl = -last.y / last.u_prime
    ub = (last.n * last.ubar - last.ybar * last.c * (last.n_prime - last.n)) / last.n_prime
    image = last.ybar + bfl * ub
    cc, tt, nn = c + [0.0], t + [bfl], n + [1.0]

    def ray(rho, a):
        return real_meridional(cc, tt, nn, (rho * epd / 2, 0.0), (math.sin(a), math.cos(a)))[-1][0]

    forms = transverse_aberrations(seidel_sums(s), n_prime=1.0, u_prime=last.u_prime,
                                   invariant=lagrange_invariant(s))
    sa, up, lo, ch = ray(1, 0.0), ray(1, th) - image, ray(-1, th) - image, ray(0, th) - image
    real = {"spherical": sa, "distortion": ch, "coma": (up + lo) / 2 - ch, "tangential": (up - lo) / 2 - sa,
            "distortion_fraction": ch / image}
    return real, forms


def test_the_transverse_forms_are_the_real_rays_as_the_lens_shrinks():
    real, forms = _singlet_by_real_rays(0.1)
    for key, value in real.items():
        assert value == pytest.approx(forms[key], rel=3e-3), key
    assert forms["spherical"] < 0.0                  # a positive lens: undercorrected
    real1, forms1 = _singlet_by_real_rays(1.0)
    assert abs(real1["coma"] / forms1["coma"] - 1) > abs(real["coma"] / forms["coma"] - 1)


def test_the_thick_lens_aplanatic_surface_and_axicon():
    n, c1, c2, d = 1.6, 1 / 30.0, -1 / 80.0, 6.0
    lens = thick_lens(n, c1, c2, d)
    s = trace([c1, c2], [d], [1.0, n, 1.0], 0, field=0.01, epd=2.0)
    assert lens["power"] == pytest.approx(-s[-1].u_prime / s[0].y, rel=1e-12)
    bfl = -s[-1].y / s[-1].u_prime
    assert lens["delta_prime"] == pytest.approx(bfl - 1.0 / lens["power"], rel=1e-10)
    flat = thick_lens(1.5, 1 / 0.5, 0.0, 0.3)        # plano-convex: P at the vertex, PP' = d/3
    assert flat["delta"] == 0.0 and flat["principal_separation"] == pytest.approx(0.1, rel=1e-12)
    R, ng = -10.0, 1.7                               # glass to air, the object inside
    lo, li = aplanatic_conjugates(R, ng, 1.0)
    assert lo * li > 0
    for h in (0.5, 3.0, 6.0):                        # every ray meets the axis at one point
        a = math.atan2(h, -lo)
        pts = real_meridional([1 / R, 0.0], [li], [ng, 1.0, 1.0], (0.0, lo), (math.sin(a), math.cos(a)))
        (y1, z1), (y2, z2) = pts
        assert z1 - y1 * (z2 - z1) / (y2 - y1) == pytest.approx(li, abs=1e-9)
    k, cv, r = axicon_conic(30.0), 1e6, 5.0
    z = cv * r * r / (1 + math.sqrt(1 - (1 + k) * cv * cv * r * r))
    assert k == pytest.approx(-4.0 / 3.0, rel=1e-14)
    assert r / z == pytest.approx(math.tan(math.radians(30.0)), rel=1e-5)
    X, Y = shape_conjugate_from_kidger(0.7, -1.0)    # Kidger's B, C; C = -1 at infinity
    assert (X, Y) == (0.7, 1.0) and shape_conjugate_to_kidger(X, Y) == (0.7, -1.0)
    for ni in (1.5, 2.0, 3.0):                       # his least-spherical shape, 2(1 - n^2)C/(n + 2)
        C_k = -0.5
        assert min_spherical_shape(ni, -C_k) == pytest.approx(2 * (1 - ni * ni) * C_k / (ni + 2), rel=1e-14)


def test_the_angular_forms_are_the_transverse_behind_a_perfect_lens():
    sums = SeidelSums(0.004, -0.0015, 0.0009, 0.021, -0.07, 0.0012, -0.0021)
    y, K = 2.5, -0.8
    a = angular_aberrations(sums, pupil_height=y, u_prime=-0.0011)
    for F in (100.0, 2500.0):
        t = transverse_aberrations(sums, n_prime=1.0, u_prime=-y / F, invariant=K)
        for key in ("spherical", "coma", "tangential", "sagittal", "distortion", "axial_colour", "lateral_colour"):
            assert a[key] == pytest.approx(t[key] / F, rel=1e-12)
    assert a["defocus"] == -0.0011
    assert vergence_diopters(-0.002, 2.0) == pytest.approx(1.0)      # converging: behind the eye
    assert vergence_diopters(0.002, 2.0) == pytest.approx(-1.0)      # diverging from 1 m in front
    with pytest.raises(ValueError):
        angular_aberrations(sums, pupil_height=0.0)
    with pytest.raises(ValueError):
        vergence_diopters(0.001, 0.0)


def test_refusals():
    s = trace(C, T, N, STOP, field=ANGLE, epd=EPD)
    with pytest.raises(ValueError):
        chief_from_eccentricity(s, T[:-1], STOP, 1.0)
    with pytest.raises(ValueError):
        chief_from_eccentricity(s, T, 9, 1.0)
    with pytest.raises(ValueError):
        stop_shift_to(s, -1)
    with pytest.raises(ValueError):
        eccentricity(trace(C, T, N, STOP, field=0.0, epd=EPD))
    with pytest.raises(ValueError):
        conjugate_shifted([], 0.1)
    with pytest.raises(ValueError):
        transverse_aberrations(seidel_sums(s), n_prime=1.0, u_prime=0.0, invariant=1.0)
    with pytest.raises(ValueError):
        thick_lens(1.0, 0.1, -0.1, 1.0)
    with pytest.raises(ValueError):
        aplanatic_conjugates(math.inf, 1.5, 1.0)
    with pytest.raises(ValueError):
        axicon_conic(90.0)
