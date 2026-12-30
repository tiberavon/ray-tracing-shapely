"""
Python-specific module: test imaging structural -- structural coefficients, stop shifts and field curves: functional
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
The thin-lens algebra works: round trips, conventions, two paths that agree
===============================================================================
Functional tests only: each holds a round trip, a convention, a refusal, or
two code paths that must give the same numbers. The book's numbers (Sasián,
*Introduction to Lens Design*: §4.1, Table 4.3, §4.2, Table A3.4, §4.7) are
checked in the notebooks `notebooks/45_imaging_lens_design/45_p2_thin_lens`,
`45_p2_stop_shift_and_mirrors`, `45_p2_field_curves` and `45_p2_two_routes`,
which show them.
===============================================================================
"""
import math

import pytest

from ray_tracing_shapely.optical_elements.imaging import (
    Component, SeidelSums, Structural, aplanatic_thin_lens, combine, conjugate_factor, conjugate_factor_from_slopes,
    field_curvatures, flattening_astigmatism, mean_square_spot, min_spherical_shape, petzval_radius,
    pupil_from_stop_shift, reflecting_surface, shape_factor, stop_shift_for_zero_coma, stop_shift_from_pupil,
    stop_shift_parameter, thin_lens, thin_lens_curvatures, thin_lens_power, wavefront_variance, wavelength_mm,
    zero_coma_shape)


def test_curvatures_and_shape_factor_round_trip():
    n, phi = 1.6, 0.01
    for X in (-3.0, 0.0, 0.7, 2.5):
        c1, c2 = thin_lens_curvatures(phi, n, X)
        r1, r2 = (math.inf if c == 0 else 1 / c for c in (c1, c2))
        assert thin_lens_power(n, r1, r2) == pytest.approx(phi, rel=1e-12)
        assert shape_factor(r1, r2) == pytest.approx(X, abs=1e-12)
    assert conjugate_factor(0.0) == 1.0 and conjugate_factor(-1.0) == 0.0
    assert conjugate_factor_from_slopes(0.02, -0.06) == pytest.approx(conjugate_factor(0.02 / -0.06), rel=1e-15)
    with pytest.raises(ValueError, match="equal curvatures"):
        shape_factor(50.0, 50.0)


def test_the_special_shapes_meet_their_definitions():
    for n, Y in ((1.5, 1.0), (1.7, -0.5)):
        X = min_spherical_shape(n, Y)
        assert thin_lens(n, X + 0.01, Y).sigma_I > thin_lens(n, X, Y).sigma_I < thin_lens(n, X - 0.01, Y).sigma_I
        assert thin_lens(n, zero_coma_shape(n, Y), Y).sigma_II == pytest.approx(0.0, abs=1e-12)
        for Xa, Ya in aplanatic_thin_lens(n):
            s = thin_lens(n, Xa, Ya)
            assert s.sigma_I == pytest.approx(0.0, abs=1e-12) and s.sigma_II == pytest.approx(0.0, abs=1e-12)


def test_the_stop_shift_for_no_coma_and_its_refusal():
    s = thin_lens(1.5, -1.0, 1.0)
    assert s.stop_shifted(stop_shift_for_zero_coma(s)).sigma_II == pytest.approx(0.0, abs=1e-12)
    with pytest.raises(ValueError, match="no spherical aberration"):
        stop_shift_for_zero_coma(Structural(0.0, 1.0, 0.0, 0.7, 0.0))


def test_pupil_and_stop_shift_are_inverse():
    for Y in (1.0, 0.0, -2.0):
        for S in (-0.3, 0.25):
            assert stop_shift_from_pupil(0.02, pupil_from_stop_shift(0.02, S, Y), Y) == pytest.approx(S, rel=1e-12)
    # From the rays: a stop d in front, object at infinity: y_P = y, ȳ_P = −ū d, K = ū y.
    y, ubar, d = 5.0, 0.1, 30.0
    assert stop_shift_parameter(y, -ubar * d, 0.01, ubar * y) == pytest.approx(stop_shift_from_pupil(0.01, d, 1.0))


def test_stop_shift_on_coefficients_and_on_sums_agree():
    s = thin_lens(1.7, 0.9, 1.0, v=50.0)
    y_p, phi, K = 6.0, 0.01, 0.4
    for S in (-0.4, 0.2):
        direct = s.stop_shifted(S).seidel_sums(y_p=y_p, phi=phi, K=K)
        via_sums = s.seidel_sums(y_p=y_p, phi=phi, K=K).stop_shifted(S * 2 * K / (y_p * y_p * phi))
        assert direct.as_tuple() == pytest.approx(via_sums.as_tuple(), rel=1e-12, abs=1e-15)


def test_wave_coefficients_from_the_sums():
    sums = SeidelSums(8.0, 2.0, 4.0, 4.0, 6.0, 2.0, 3.0)
    W = sums.wave_coefficients_mm()
    assert W == {"W040": 1.0, "W131": 1.0, "W222": 2.0, "W220": 2.0, "W311": 3.0, "W220P": 1.0, "dW020": 1.0,
                 "dW111": 3.0}
    waves = sums.wave_coefficients(0.5)                        # 0.5 um is 0.0005 mm
    assert waves == pytest.approx({k: v / 0.0005 for k, v in W.items()}, rel=1e-12)


@pytest.mark.parametrize("wrong", [587.6, 0.0005876, 0.0, -0.5, 25.0])
def test_a_wavelength_that_is_not_light_in_um_is_refused(wrong):
    with pytest.raises(ValueError, match="wavelength_um is in µm"):
        SeidelSums(8.0, 2.0, 4.0, 4.0, 6.0).wave_coefficients(wrong)
    with pytest.raises(TypeError):
        SeidelSums(8.0, 2.0, 4.0, 4.0, 6.0).wave_coefficients()       # no default: the unit is never assumed
    assert wavelength_mm(0.5876) == pytest.approx(0.0005876)


def test_a_mirror_built_with_its_stop_shift_is_the_mirror_stop_shifted():
    for K, Y, S in ((0.0, 1.0, 0.3), (-0.5, 0.4, 0.7)):
        assert reflecting_surface(K, Y, S).as_tuple() == pytest.approx(
            reflecting_surface(K, Y).stop_shifted(S).as_tuple(), abs=1e-15)


def test_combining_one_component_at_the_stop_gives_it_back_and_two_in_contact_add():
    s = thin_lens(1.6, 0.5, 1.0, v=40.0)
    one = combine([Component(s, 0.01, 5.0, 0.0)], phi=0.01, y_p=5.0, K=0.3)
    assert one.as_tuple() == pytest.approx(s.as_tuple(), abs=1e-15)
    two = combine([Component(s, 0.005, 5.0, 0.0)] * 2, phi=0.01, y_p=5.0, K=0.3)
    assert two.sigma_I == pytest.approx(s.sigma_I / 4) and two.sigma_II == pytest.approx(s.sigma_II / 2)
    assert two.sigma_IV == pytest.approx(s.sigma_IV) and two.sigma_L == pytest.approx(s.sigma_L)


def test_field_curves_and_flattening_agree_and_refuse():
    c = field_curvatures(thin_lens(1.5, 0.0, 1.0), 0.01)
    assert 1 / c["petzval"] == pytest.approx(petzval_radius([0.01], [1.5]), rel=1e-12)
    # Each criterion is the minimum of its own measure: three values place a quadratic's minimum exactly.
    P = 1.3
    for criterion, fn in (("variance", wavefront_variance), ("spot", mean_square_spot)):
        m, z, p = (fn({"W222": w, "W220": P + w / 2}, 1.0) for w in (-1.0, 0.0, 1.0))
        assert (m - p) / (2 * (m - 2 * z + p)) == pytest.approx(flattening_astigmatism(P, criterion), rel=1e-12)
    with pytest.raises(ValueError, match="flat"):
        petzval_radius([0.01, -0.01], [1.5, 1.5])
    with pytest.raises(ValueError, match="'variance' or 'spot'"):
        flattening_astigmatism(1.0, "rms")
