"""
Python-specific module: test imaging pupils -- the pupil's Seidel sums, Table A2.1's identities and eq. 13.6: functional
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
Pupil aberrations: they work
===============================================================================
Functional tests on a lens traced here by hand (two thick singlets in air, the
stop between them): the pupil coefficients from the exchanged rays equal Table
A2.1's from the image ones; exchanging twice gives the rays back; one surface's
image sums are the closed forms; the pupil's chromatic sums are the image ones
of the exchanged rays; eq. 13.6 at the axis and its refusal. The book's lenses
are in `notebooks/46_lens_evaluation_and_systems/46_p4_pupils_and_systems`.
===============================================================================
"""
import math

import pytest

from ray_tracing_shapely.optical_elements.imaging import ParaxialSurface
from ray_tracing_shapely.optical_elements.imaging.pupils import (exchanged, lagrange_invariant, pupil_chromatic,
                                                                 pupil_coefficients, pupil_coefficients_mm, pupil_from_image,
                                                                 relative_illumination, seidel_sums, slopes,
                                                                 ubar_prime)

N = 1.5168
# (radius, thickness after, index after); the stop is a plane in air, surface 2
LENS = [(40.0, 5.0, N), (-120.0, 8.0, 1.0), (math.inf, 8.0, 1.0), (60.0, 4.0, N), (-60.0, 50.0, 1.0)]
STOP = 2


def _trace(y, u, start=0, n0=1.0):
    """A paraxial ray from surface ``start``: (height, slope before) per surface."""
    out, n = [], n0
    for r, t, n2 in LENS[start:]:
        c = 0.0 if math.isinf(r) else 1.0 / r
        u2 = (n * u - y * c * (n2 - n)) / n2
        out.append((y, u, u2, n, n2, c))
        y, u, n = y + t * u2, u2, n2
    return out


def _surfaces(field=0.1):
    # the chief ray: through the stop's centre at the slope that gives ``field`` in object space
    m0 = _trace(1.0, 0.0)
    probe = _trace(0.0, 1.0)                       # a ray from the first vertex: heights linear in (y0, u0)
    y_stop_from_y, y_stop_from_u = m0[STOP][0], probe[STOP][0]
    ybar0 = -y_stop_from_u * field / y_stop_from_y
    marg = _trace(5.0, 0.0)
    chief = _trace(ybar0, field)
    return [ParaxialSurface(c=m[5], n=m[3], n_prime=m[4], y=m[0], u=m[1], u_prime=m[2], ybar=ch[0], ubar=ch[1])
            for m, ch in zip(marg, chief)]


def test_the_exchanged_rays_give_table_a2_1():
    s = _surfaces()
    assert abs(s[STOP].ybar) < 1e-12                          # the chief ray crosses the stop's centre
    image = seidel_sums(s).wave_coefficients_mm()
    got = pupil_coefficients_mm(s)
    want = pupil_from_image(image, lagrange_invariant(s), **slopes(s))
    for k, v in want.items():
        assert got[k] == pytest.approx(v, rel=1e-10, abs=1e-14)
    assert abs(got["W131"]) > 1e-6 and abs(got["W311"]) > 1e-6   # not a trivial zero
    # the same in waves of 0.55 um: the image coefficients, the pupil ones and Table A2.1 all divided by 0.00055 mm
    waves = pupil_coefficients(s, 0.55)
    want_w = pupil_from_image(seidel_sums(s).wave_coefficients(0.55), lagrange_invariant(s), **slopes(s),
                              wavelength_um=0.55)
    for k, v in want_w.items():
        assert waves[k] == pytest.approx(v, rel=1e-10, abs=1e-10)
        assert waves[k] == pytest.approx(got[k] / 0.00055, rel=1e-10, abs=1e-10)
    with pytest.raises(ValueError, match="wavelength_um is in µm"):
        pupil_coefficients(s, 550.0)


def test_exchanging_twice_gives_the_rays_back():
    s = _surfaces()
    back = exchanged(exchanged(s))
    for a, b in zip(s, back):
        assert (b.y, b.u, b.ybar, b.ubar) == pytest.approx((a.y, a.u, a.ybar, a.ubar), rel=1e-12, abs=1e-15)
        assert b.u_prime == pytest.approx(a.u_prime, rel=1e-12, abs=1e-15)
    assert lagrange_invariant(exchanged(s)) == pytest.approx(-lagrange_invariant(s), rel=1e-12)
    assert ubar_prime(s[-1]) == pytest.approx(exchanged(s)[-1].u_prime, rel=1e-12)


def test_one_surface_in_closed_form():
    # a sphere of radius 50 into glass, the stop at its vertex: S_I = -A^2 y d(u/n), S_II = S_III = 0 at ybar = 0
    y, c, n2 = 5.0, 1.0 / 50.0, N
    s = ParaxialSurface(c=c, n=1.0, n_prime=n2, y=y, u=0.0, u_prime=-y * c * (n2 - 1.0) / n2, ybar=0.0, ubar=0.1)
    S = seidel_sums([s])
    A = y * c
    assert S.S_I == pytest.approx(-A * A * y * (s.u_prime / n2), rel=1e-12)
    K = lagrange_invariant([s])
    assert K == pytest.approx(0.1 * y, rel=1e-12)
    assert S.S_IV == pytest.approx(-K * K * c * (1.0 / n2 - 1.0), rel=1e-12)


def test_the_pupils_colour_is_the_exchanged_rays_image_colour():
    s = _surfaces()
    dn = [0.0, 0.008, 0.0, 0.0, 0.008]
    dnp = [0.008, 0.0, 0.0, 0.008, 0.0]
    p = pupil_chromatic(s, dn, dnp)
    image_of_exchanged = seidel_sums(exchanged(s), dn=dn, dn_prime=dnp)
    assert (p["C_L"], p["C_T"]) == pytest.approx((image_of_exchanged.C_L, image_of_exchanged.C_T), rel=1e-12)
    assert p["dW020"] == pytest.approx(p["C_L"] / 2)
    with pytest.raises(ValueError, match="both dn and dn_prime"):
        seidel_sums(s, dn=dn)
    with pytest.raises(ValueError, match="one dn and one dn_prime per surface"):
        seidel_sums(s, dn=dn[:2], dn_prime=dnp[:2])


def test_relative_illumination_eq_13_6():
    assert relative_illumination(0.0, 0.2, 0.01, 1.0) == 1.0
    assert relative_illumination(1.0, 0.1, 0.0, 1.0) == pytest.approx(0.98)
    assert relative_illumination(1.0, 0.1, 0.005, 1.0) == pytest.approx(1.0 - (0.02 - 0.02))
    with pytest.raises(ValueError, match="no field"):
        relative_illumination(1.0, 0.1, 0.0, 0.0)
    with pytest.raises(ValueError, match="no surfaces"):
        lagrange_invariant([])
