"""
Python-specific module: test imaging chromatic -- colour and temperature constructions, and the thin doublet: functional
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
Achromat, apochromat, athermal, the aplanatic and the cemented thin doublet: they work
===============================================================================
Functional tests only: each construction meets the conditions that define
it, two paths agree, and impossible requests are refused. The book's numbers
(Sasián, ch. 7 and §8.1–8.2) are checked in the notebooks
`notebooks/45_imaging_lens_design/` (`45_p3_achromat`, `45_p3_secondary_spectrum`,
`45_p3_temperature`, `45_p4_thin_doublet`); Kidger's doublets in
`notebooks/48_kidger_fundamental_optical_design/48_p4_achromatic_doublets`.
===============================================================================
"""
import numpy as np
import pytest

from ray_tracing_shapely.optical_elements.imaging import (
    achromat_powers, achromatic_athermal_powers, axial_colour_blur, band_abbe, aplanatic_doublets, apochromat_rescale, athermal_focal_ratio,
    cemented_doublet, cemented_partner, chromatic_focal_shift, conjugate_factor_from_slopes, doublet_curvatures, doublet_opto_thermal,
    doublet_petzval_radius, element_conjugates, opto_thermal_coefficient, petzval_radius, secondary_spectrum,
    thin_doublet, zero_spherical_crown_indices, indices_from_partial, normal_line, apochromat_triplet_powers,
    separated_colour_quadratic, partial_dispersion)

BK7, F2 = (1.5168, 64.17), (1.62004, 36.37)


def test_an_achromat_adds_up_cancels_its_colour_and_its_petzval_radius_is_its_elements():
    p1, p2 = achromat_powers(0.01, BK7[1], F2[1])
    assert p1 + p2 == pytest.approx(0.01, rel=1e-15) and p1 / BK7[1] + p2 / F2[1] == pytest.approx(0.0, abs=1e-18)
    assert doublet_petzval_radius(0.01, BK7[1], F2[1], BK7[0], F2[0]) == pytest.approx(
        petzval_radius([p1, p2], [BK7[0], F2[0]]), rel=1e-12)
    # It brings F and C to one focus (two made-up glasses at F, d, C).
    nF, nd, nC = (1.5224, 1.6321), (1.5168, 1.6200), (1.5143, 1.6150)
    v = [(d - 1) / (f - c) for f, d, c in zip(nF, nd, nC)]
    q = achromat_powers(0.01, *v)
    assert chromatic_focal_shift(q, nd, nF) == pytest.approx(chromatic_focal_shift(q, nd, nC), abs=1e-12)
    assert secondary_spectrum(100.0, 60.0, 35.0, 0.5, 0.5) == 0.0
    with pytest.raises(ValueError, match="equal Abbe numbers"):
        achromat_powers(0.01, 50.0, 50.0)


def test_the_apochromat_rescale_cancels_the_two_sags():
    # A doublet's sag scales with its focal length: B at f_B' has sag_B f_B'/f_B, and in contact the system's
    # secondary spectrum goes as Σ sag_i / f_i², zero at the rescaled f_B'.
    f_A, sag_A, f_B, sag_B = 100.0, -16.6e-3, 100.0, -89e-3
    fB2 = apochromat_rescale(f_A, sag_A, f_B, sag_B)
    assert sag_A / f_A ** 2 + (sag_B * fB2 / f_B) / fB2 ** 2 == pytest.approx(0.0, abs=1e-18)
    with pytest.raises(ValueError, match="no secondary spectrum"):
        apochromat_rescale(100.0, 0.0, 100.0, -89e-3)


def test_athermal_constructions_meet_their_conditions():
    assert opto_thermal_coefficient(1.5168, 2.82e-6, 7.1e-6) == pytest.approx(2.82e-6 / 0.5168 - 7.1e-6, rel=1e-15)
    v1, v2, g1 = 64.0, 36.0, -1.2e-6
    assert doublet_opto_thermal(v1, g1, v2, v1 * g1 / v2) == pytest.approx(0.0, abs=1e-20)
    assert athermal_focal_ratio(2e-6, -4e-6) == pytest.approx(0.5)
    v, g = [64.17, 36.43, 61.19], [-1.21e-6, -2.36e-6, 9.24e-6]
    p = achromatic_athermal_powers(0.01, v, g)
    assert sum(p) == pytest.approx(0.01, rel=1e-12)
    assert sum(x / y for x, y in zip(p, v)) == pytest.approx(0.0, abs=1e-15)
    assert sum(x * y for x, y in zip(p, g)) == pytest.approx(0.0, abs=1e-20)
    with pytest.raises(ValueError, match="three lenses"):
        achromatic_athermal_powers(0.01, v[:2], g[:2])


def test_the_elements_conjugate_factors_follow_the_marginal_ray():
    rho1, rho2 = achromat_powers(1.0, BK7[1], F2[1])
    for Y in (1.0, -0.6):
        u0 = (1 - Y) / 2
        u1, u2 = u0 - rho1, u0 - rho1 - rho2
        Y1, Y2 = element_conjugates(Y, rho1, rho2)
        assert Y1 == pytest.approx(conjugate_factor_from_slopes(u0, u1), rel=1e-12)
        assert Y2 == pytest.approx(conjugate_factor_from_slopes(u1, u2), rel=1e-12)


def test_aplanatic_doublets_are_aplanatic_and_their_curvatures_their_powers():
    found = aplanatic_doublets(BK7[0], BK7[1], F2[0], F2[1])
    assert len(found) == 2
    for d in found:
        s = d.structural()
        assert s.sigma_I == pytest.approx(0.0, abs=1e-10) and s.sigma_II == pytest.approx(0.0, abs=1e-10)
        assert thin_doublet(d.n1, d.v1, d.X1, d.n2, d.v2, d.X2).as_tuple() == pytest.approx(s.as_tuple(), abs=1e-12)
        c = doublet_curvatures(0.01, d)
        assert (d.n1 - 1) * (c[0] - c[1]) == pytest.approx(d.rho[0] * 0.01, rel=1e-12)
        assert (d.n2 - 1) * (c[2] - c[3]) == pytest.approx(d.rho[1] * 0.01, rel=1e-12)
    with pytest.raises(ValueError, match="equal Abbe numbers"):
        aplanatic_doublets(1.5168, 64.17, 1.6, 64.17)


def test_the_cemented_doublet_is_coma_free_and_cemented():
    for g1, g2 in ((BK7, F2), (F2, BK7)):                   # crown first and flint first
        d = cemented_doublet(*g1, *g2)
        assert d.structural().sigma_II == pytest.approx(0.0, abs=1e-12)
        c = doublet_curvatures(0.01, d)
        assert c[1] == pytest.approx(c[2], rel=1e-12)
        assert (d.n1 - 1) * (c[0] - c[1]) + (d.n2 - 1) * (c[2] - c[3]) == pytest.approx(0.01, rel=1e-12)
    # the partner of any first shape cements, and bending the pair moves sigma_I as a quadratic
    xs = [-1.0, 0.0, 1.0, 2.0]
    s1 = [thin_doublet(*BK7, x, *F2, cemented_partner(*BK7, *F2, x)).sigma_I for x in xs]
    third_difference = s1[3] - 3 * s1[2] + 3 * s1[1] - s1[0]
    assert third_difference == pytest.approx(0.0, abs=1e-9)


def test_at_the_crown_index_found_the_cemented_doublet_is_aplanatic():
    found = zero_spherical_crown_indices(BK7[1], *F2)
    assert len(found) == 1
    n1 = found[0]
    d = cemented_doublet(n1, BK7[1], *F2)
    assert d.structural().sigma_I == pytest.approx(0.0, abs=1e-9)
    # and it is one of the split solutions of those glasses, the one whose inner faces match
    split = aplanatic_doublets(n1, BK7[1], *F2)
    assert min(abs(s.X1 - d.X1) for s in split) < 1e-6
    # a crown a little higher or lower leaves spherical aberration of opposite signs
    lo = cemented_doublet(n1 - 0.02, BK7[1], *F2).structural().sigma_I
    hi = cemented_doublet(n1 + 0.02, BK7[1], *F2).structural().sigma_I
    assert lo * hi < 0.0
    assert zero_spherical_crown_indices(BK7[1], *F2, bracket=(1.90, 2.0)) == []
    with pytest.raises(ValueError, match="bracket"):
        zero_spherical_crown_indices(BK7[1], *F2, bracket=(1.7, 1.6))


def test_a_band_abbe_number_and_the_axial_colour_blur_of_a_lens_at_the_stop():
    # The visible V of a made-up glass from its d, C, F indices; then any band the same way.
    nd, nC, nF = 1.5168, 1.51432, 1.52238
    assert band_abbe(nd, nC, nF) == pytest.approx(0.5168 / 0.00806, rel=1e-12)
    # A thin lens of focal length f at aperture height h: its focal shift across the band is f/V, so the blur
    # at the focus is that shift times the marginal slope h/f, h/V whatever the focal length.
    v = band_abbe(2.40, 2.39, 2.41)
    for f, h in ((100.0, 35.0), (50.0, 10.0)):
        shift = chromatic_focal_shift([1.0 / f], [2.40], [2.39]) - chromatic_focal_shift([1.0 / f], [2.40], [2.41])
        assert axial_colour_blur(h, v) == pytest.approx(abs(shift) * h / f, rel=2e-2)
    with pytest.raises(ValueError, match="no dispersion"):
        band_abbe(2.4, 2.4, 2.4)
    with pytest.raises(ValueError, match="zero"):
        axial_colour_blur(10.0, 0.0)


def test_a_glass_rebuilt_from_its_partial_dispersion_and_a_triplet_free_of_secondary_spectrum():
    # Indices from (n, V, P) give back V and P.
    nF, nC = indices_from_partial(1.55, 60.0, -0.70)
    assert (1.55 - 1.0) / (nF - nC) == pytest.approx(60.0, rel=1e-12)
    assert partial_dispersion(1.55, nF, nC) == pytest.approx(-0.70, rel=1e-12)
    # The normal line passes through its two glasses; a doublet of two glasses on it has the secondary
    # spectrum of those P values.
    a, b = (60.0, -0.695), (36.0, -0.706)
    assert normal_line(60.0, a, b) == pytest.approx(-0.695) and normal_line(36.0, a, b) == pytest.approx(-0.706)
    assert normal_line(48.0, a, b) == pytest.approx(-0.7005)
    # Three made-up glasses off one line: the powers add up, cancel primary colour and secondary spectrum.
    v, p = (80.0, 45.0, 30.0), (-0.68, -0.69, -0.71)
    phi = apochromat_triplet_powers(0.01, v, p)
    assert sum(phi) == pytest.approx(0.01, rel=1e-12)
    assert sum(f / x for f, x in zip(phi, v)) == pytest.approx(0.0, abs=1e-15)
    assert sum(f * q / x for f, q, x in zip(phi, p, v)) == pytest.approx(0.0, abs=1e-15)
    with pytest.raises(ValueError, match="one line"):
        apochromat_triplet_powers(0.01, (80.0, 45.0, 30.0), [normal_line(x, a, b) for x in (80.0, 45.0, 30.0)])
    # McCarthy's quadratic: the coefficient of lambda^2 in K1 + K2 - d K1 K2.
    av, bv, d, K0 = 0.002, 0.003, 100.0, 0.01
    lam = [0.45, 0.55, 0.65]
    K = [av * x + (K0 - bv * x) - d * av * x * (K0 - bv * x) for x in lam]
    assert np.polyfit(lam, K, 2)[0] == pytest.approx(separated_colour_quadratic(av, bv, d), rel=1e-9)
