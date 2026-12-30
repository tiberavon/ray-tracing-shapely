"""
Python-specific module: test imaging zoom -- two-group zooms, the Donders afocal, object shifting: functional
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
Zoom lenses to first order: they work
===============================================================================
Functional tests in closed form and by a paraxial trace made here: eq. 18.2;
a thick lens's principal planes; two groups placed for a focal length, thin
and thick, the whole system's matrix giving that focal length and the image
at the back distance; the Donders afocal's gaps; Table A1.5's object shift
against the Seidel sums of the mixed rays, colour rows included; eq. 18.6's
condition; the refusals. A zoom listing with positions on made-up lenses: eq.
9.2 thin and, with the principal planes' gap, thick; the symmetric
variator; a position's spaces, EFL, back focus and a group's conjugates
against closed forms; the Petzval sum the same at each position. The book's zoom (Table 18.1) is in
`notebooks/46_lens_evaluation_and_systems/46_p6_zoom_and_configurations`.
===============================================================================
"""
import math
from dataclasses import replace

import pytest

from ray_tracing_shapely.optical_elements.imaging import ParaxialSurface
from ray_tracing_shapely.optical_elements.imaging.pupils import (lagrange_invariant, pupil_chromatic,
                                                                 pupil_coefficients_mm, seidel_sums, slopes, ubar_prime)
from ray_tracing_shapely.optical_elements.imaging.two_group import separation_for_focal_length
from ray_tracing_shapely.optical_elements.imaging.gaussian_beam import abcd_matrix
from ray_tracing_shapely.optical_elements.imaging.zoom import (Group, ListingPosition, ZoomListing,
                                                               astigmatism_shift_free, cam, combined_power,
                                                               conjugate_length, conjugate_travel, conjugates,
                                                               donders, object_shift, symmetric_variator,
                                                               two_group_position)

N = 1.5168


def _matrix(curvatures, thicknesses, indices):
    """(A, B, C, D) on (y, nu) from the first vertex to the last."""
    n = [1.0] + list(indices) + [1.0]
    a, b, c, d = 1.0, 0.0, 0.0, 1.0
    for s, cv in enumerate(curvatures):
        phi = cv * (n[s + 1] - n[s])
        c, d = c - phi * a, d - phi * b
        if s < len(curvatures) - 1:
            t = thicknesses[s] / n[s + 1]
            a, b = a + t * c, b + t * d
    return a, b, c, d


def test_eq_18_2_and_thin_groups():
    assert combined_power(0.01, -0.01, 50.0) == pytest.approx(0.005)
    a, b = Group.thin(-100.0), Group.thin(100.0)
    for f in (25.0, 100.0, 225.0):
        p = two_group_position(a, b, f)
        assert p.gap == pytest.approx(separation_for_focal_length(-100.0, 100.0, f))
        assert combined_power(a.power, b.power, p.gap) == pytest.approx(1.0 / f)
        assert p.back == pytest.approx(f * (1.0 - p.gap * a.power))
        assert p.track == pytest.approx(p.gap + p.back) and p.b_from_image == pytest.approx(-p.back)
    near = cam(a, b, [25.0, 225.0])
    assert near[0].gap > near[1].gap and near[0].back < near[1].back   # the NP zoom: longer f, groups closer


def test_a_thick_lens_principal_planes():
    r1, r2, t = 50.0, -80.0, 8.0
    g = Group.from_surfaces([1 / r1, 1 / r2], [t], [N])
    phi = (N - 1) * (1 / r1 - 1 / r2 + (N - 1) * t / (N * r1 * r2))
    f = 1 / phi
    assert g.power == pytest.approx(phi)
    assert g.front == pytest.approx(-f * (N - 1) * t / (N * r2))
    assert g.rear == pytest.approx(-f * (N - 1) * t / (N * r1))
    assert g.length == t


def test_two_thick_groups_placed_for_a_focal_length():
    ca, ta, na = [0.0, 1 / 48.0], [2.0], [1.73]
    cb, tb, nb = [1 / 47.0, -1 / 45.0, 1 / 44.7, -1 / 37.4], [15.0, 30.0, 5.0], [1.75, 1.0, 1.61]
    a, b = Group.from_surfaces(ca, ta, na), Group.from_surfaces(cb, tb, nb)
    for f in (36.0, 54.0, 72.0):
        p = two_group_position(a, b, f)
        A, _, C, _ = _matrix(ca + cb, ta + [p.gap] + tb, na + [1.0] + nb)
        assert -1.0 / C == pytest.approx(f, rel=1e-12)
        assert A / -C == pytest.approx(p.back, rel=1e-12)             # the parallel ray crosses the axis there


def test_the_donders_afocal():
    f1, f2, f3 = 100.0, -30.0, 100.0
    for m in (0.5, 1.0, 2.0):
        t1, t2 = donders(f1, f2, f3, m)
        y, u = 1.0, 0.0
        for p, t in ((1 / f1, t1), (1 / f2, t2), (1 / f3, None)):
            u -= y * p
            if t is not None:
                y += t * u
        assert u == pytest.approx(0.0, abs=1e-12) and y == pytest.approx(1.0 / m)   # afocal, the beam 1/m wide


def _surfaces():
    lens = [(40.0, 5.0, N), (-120.0, 8.0, 1.0), (math.inf, 8.0, 1.0), (60.0, 4.0, N), (-60.0, 50.0, 1.0)]

    def trace(y, u):
        out, n = [], 1.0
        for r, t, n2 in lens:
            c = 0.0 if math.isinf(r) else 1.0 / r
            u2 = (n * u - y * c * (n2 - n)) / n2
            out.append((y, u, u2, n, n2, c))
            y, u, n = y + t * u2, u2, n2
        return out
    ybar0 = -trace(0.0, 1.0)[2][0] * 0.1 / trace(1.0, 0.0)[2][0]     # the chief ray through the stop, surface 3
    return [ParaxialSurface(c=m[5], n=m[3], n_prime=m[4], y=m[0], u=m[1], u_prime=m[2], ybar=ch[0], ubar=ch[1])
            for m, ch in zip(trace(5.0, 0.0), trace(ybar0, 0.1))]


def test_table_a1_5_is_the_mixed_rays_sums():
    s = _surfaces()
    dn, dnp = [0.0, 0.008, 0.0, 0.0, 0.008], [0.008, 0.0, 0.0, 0.008, 0.0]
    W = seidel_sums(s, dn=dn, dn_prime=dnp).wave_coefficients_mm()
    pc = pupil_chromatic(s, dn, dnp)
    K, sl, Wb = lagrange_invariant(s), slopes(s), pupil_coefficients_mm(s)
    for S in (0.4, -0.9):
        mixed = [replace(x, y=x.y + S * x.ybar, u=x.u + S * x.ubar, u_prime=x.u_prime + S * ubar_prime(x)) for x in s]
        want = seidel_sums(mixed, dn=dn, dn_prime=dnp).wave_coefficients_mm()
        got = object_shift(W, Wb["W040"], K, S, **sl, dW_bar={"dW020": pc["dW020"], "dW111": pc["dW111"]})
        for k in ("W040", "W131", "W222", "W220", "W220P", "W311", "dW020", "dW111"):
            assert got[k] == pytest.approx(want[k], rel=1e-9, abs=1e-15), (S, k)


def test_eq_18_6_no_change_of_astigmatism():
    W = {"W040": 0.3, "W131": 0.2, "W222": 0.5, "W220P": 0.1, "W311": 0.0}
    got = object_shift(W, 0.0, 2.0, 0.7, u=0.0, ubar=0.1, u_prime=-0.2, ubar_prime=0.1)
    assert got["W222"] == pytest.approx(0.5) and astigmatism_shift_free(0.0, 0.0, 2.0, 0.1, 0.1)
    assert not astigmatism_shift_free(0.0, 0.0, 2.0, 0.1, 0.2)


def test_refusals():
    with pytest.raises(ValueError, match="2 surfaces need 1 thicknesses and 1 indices"):
        Group.from_surfaces([0.01, -0.01], [], [N])
    with pytest.raises(ValueError, match="afocal group"):
        Group.from_surfaces([0.0, 0.0], [5.0], [N])
    with pytest.raises(ValueError, match="each group of a two-group zoom has power"):
        two_group_position(Group(0.0), Group.thin(50.0), 50.0)
    with pytest.raises(ValueError, match="magnification is not zero"):
        donders(100.0, -30.0, 100.0, 0.0)


def test_eq_9_2_and_the_symmetric_variator():
    # a thin lens of f = 50 at m = -2: object 75, image 150, conjugate 225
    thin = abcd_matrix([1.0 / 50.0, -1.0 / 50.0], [0.0], [1.0, 1.5, 1.0])
    m, image = conjugates(thin, 75.0)
    assert m == pytest.approx(-2.0, abs=1e-12) and image == pytest.approx(150.0, abs=1e-9)
    assert conjugate_length(50.0, -2.0) == pytest.approx(225.0, abs=1e-12)
    assert conjugate_length(50.0, -0.5) == pytest.approx(225.0, abs=1e-12)
    assert conjugate_length(50.0, -1.0) == pytest.approx(200.0, abs=1e-12)
    assert symmetric_variator(4.0) == pytest.approx((-0.5, -2.0), abs=1e-12)
    assert conjugate_travel(50.0, -0.5, -2.0) == pytest.approx(25.0, abs=1e-12)     # 225 down to 200 at -1
    assert conjugate_travel(50.0, -0.25, -0.5) == pytest.approx(
        conjugate_length(50.0, -0.25) - conjugate_length(50.0, -0.5), abs=1e-12)
    assert conjugates(thin, math.inf) == pytest.approx((0.0, 50.0), abs=1e-12)


def _listing():
    # a made-up minus-plus zoom: a negative meniscus, a gap that moves, a positive lens, the image distance that
    # moves; the object at infinity, the stop on the positive lens
    return ZoomListing(radii=(80.0, 20.0, 30.0, -60.0), thicknesses=(2.0, 30.0, 4.0, 40.0),
                       indices=(1.6, 1.0, 1.5, 1.0), stop=3,
                       positions=(ListingPosition({2: 30.0}), ListingPosition({2: 10.0, 4: 55.0})), name="made up")


def test_a_listing_with_positions():
    z = _listing()
    assert z.spaces(1) == [2.0, 10.0, 4.0, 55.0]
    for k in range(2):
        t = z.spaces(k)
        M = abcd_matrix([1 / 80.0, 1 / 20.0, 1 / 30.0, -1 / 60.0], t[:3], [1.0, 1.6, 1.0, 1.5, 1.0])
        assert z.efl(k) == pytest.approx(-1.0 / M[1, 0], rel=1e-12)
        assert z.back_focus(k) == pytest.approx(-M[0, 0] / M[1, 0], rel=1e-12)
        front, rear = z.principal_planes(k)
        assert z.back_focus(k) - rear == pytest.approx(z.efl(k), rel=1e-12)
        # the two groups' powers combined across their principal planes' gap (18.2)
        g1, g2 = z.efl(k, 1, 2), z.efl(k, 3, 4)
        r1, f2 = z.principal_planes(k, 1, 2)[1], z.principal_planes(k, 3, 4)[0]
        assert 1.0 / z.efl(k) == pytest.approx(combined_power(1 / g1, 1 / g2, t[1] - r1 + f2), rel=1e-12)
        # the positive group images the negative group's focus: Newton's xx' = -f^2 about its own foci
        m, s, image = z.group_conjugates(k, 3, 4)
        assert image == pytest.approx(z.back_focus(k), rel=1e-12)
        assert m == pytest.approx(z.efl(k) / g1, rel=1e-12)
        # eq. 9.2 for a thick group: the conjugate is f(2 - m - 1/m) plus the principal planes' gap
        fr, rr = z.principal_planes(k, 3, 4)
        assert s + 4.0 + image == pytest.approx(conjugate_length(g2, m) + (4.0 + rr - fr), rel=1e-12)
    assert z.petzval() == pytest.approx(-(1 / 80.0) * (1 / 1.6 - 1) - (1 / 20.0) * (1 - 1 / 1.6)
                                        - (1 / 30.0) * (1 / 1.5 - 1) + (1 / 60.0) * (1 - 1 / 1.5), rel=1e-12)


def test_a_finite_object_position_and_the_refusals():
    z = ZoomListing(radii=(50.0, -50.0), thicknesses=(5.0, 100.0), indices=(1.5, 1.0), stop=1,
                    positions=(ListingPosition({0: 120.0}), ListingPosition({0: 200.0})))
    for k, s0 in enumerate((120.0, 200.0)):
        m, s, image = z.group_conjugates(k)
        assert s == s0 and image == pytest.approx(z.back_focus(k), rel=1e-12)
        front, rear = z.principal_planes(k)
        f = z.efl(k)
        assert 1.0 / (image - rear) + 1.0 / (s + front) == pytest.approx(1.0 / f, rel=1e-12)
        assert m == pytest.approx(-(image - rear) / (s + front), rel=1e-12)
    with pytest.raises(ValueError):
        ZoomListing(radii=(50.0,), thicknesses=(5.0, 1.0), indices=(1.5,), stop=1, positions=())
    with pytest.raises(ValueError):
        ZoomListing(radii=(50.0,), thicknesses=(5.0,), indices=(1.5,), stop=2, positions=())
    with pytest.raises(ValueError):
        ZoomListing(radii=(50.0,), thicknesses=(5.0,), indices=(1.5,), stop=1, positions=(ListingPosition({3: 1.0}),))
    with pytest.raises(ValueError):
        _listing().group_conjugates(0)
    with pytest.raises(ValueError):
        conjugate_length(10.0, 0.0)
    with pytest.raises(ValueError):
        symmetric_variator(0.5)
    with pytest.raises(ValueError):
        conjugates(abcd_matrix([0.0], [], [1.0, 1.0]), math.inf)
