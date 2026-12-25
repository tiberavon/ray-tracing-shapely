"""
Python-specific module: test imaging evaluation -- the Airy pattern, Strehl, MTF and the sine condition: functional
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
Image evaluation's closed forms: they work
===============================================================================
Functional tests only: the Bessel functions at known values, each closed form
at its own ends, two routes to the wavefront's RMS agreeing, the inverses
inverting, and impossible requests refused. The book's numbers (Sasián,
chapter 9) are checked in the notebook
`notebooks/46_lens_evaluation_and_systems/46_p1_image_evaluation`.
===============================================================================
"""
import math

import pytest

from ray_tracing_shapely.optical_elements.imaging import (
    MARECHAL_RMS, aberration_for_rms, aberration_for_strehl, airy_encircled_energy, airy_intensity, airy_zero,
    cutoff_frequency, depth_of_focus, diffraction_mtf, numerical_aperture, nyquist_frequency, resolving_power,
    rms_for_strehl, sine_condition_offence, strehl_from_rms, wavefront_rms, wavefront_variance)
from ray_tracing_shapely.optical_elements.imaging.evaluation import bessel_j

W = {"W020": -0.1, "W040": 0.3, "W131": 0.2, "W222": 0.1, "W220": 0.05, "W311": 0.02}


def test_the_bessel_functions_at_known_values():
    assert bessel_j(0, 0.0) == pytest.approx(1.0, abs=1e-15)
    assert bessel_j(1, 0.0) == pytest.approx(0.0, abs=1e-15)
    assert bessel_j(1, 1.0) == pytest.approx(0.44005058574493355, abs=1e-14)
    assert bessel_j(0, 2.404825557695773) == pytest.approx(0.0, abs=1e-14)    # J0's first zero
    assert bessel_j(0, 30.0) == pytest.approx(-0.08636798358104, abs=1e-12)    # far out, where a series fails
    with pytest.raises(ValueError, match="whole number"):
        bessel_j(-1, 1.0)


def test_the_airy_pattern_at_its_ends_and_its_rings():
    assert airy_intensity(0.0) == 1.0 and airy_encircled_energy(0.0) == pytest.approx(0.0, abs=1e-15)
    assert airy_encircled_energy(200.0) == pytest.approx(1.0, abs=2e-3)
    for k in (1, 2, 3):
        z = airy_zero(k)
        assert airy_intensity(z) == pytest.approx(0.0, abs=1e-12)                       # dark
        assert airy_encircled_energy(z) == pytest.approx(1.0 - bessel_j(0, math.pi * z) ** 2, abs=1e-12)
    assert airy_zero(1) < airy_zero(2) < airy_zero(3)
    with pytest.raises(ValueError, match="counted from 1"):
        airy_zero(0)


def test_the_wavefront_rms_is_the_variance_and_drops_what_it_removes():
    assert wavefront_rms(W, 0.7, remove_tilt=False) ** 2 == pytest.approx(wavefront_variance(W, 0.7), abs=1e-15)
    full = wavefront_rms(W, 0.7, remove_tilt=False)
    assert wavefront_rms(W, 0.7) < full and wavefront_rms(W, 0.7, remove_focus=True) < wavefront_rms(W, 0.7)
    assert wavefront_rms({"W311": 1.0}, 1.0) == 0.0                     # distortion is all tilt
    assert wavefront_rms({"W020": 1.0}, 0.0, remove_focus=True) == 0.0  # and defocus all focus
    with pytest.raises(ValueError, match="unknown wave terms"):
        wavefront_rms({"W060": 1.0})


def test_strehl_and_its_inverse_and_one_term_alone():
    for R in (0.1, 0.5, 0.8, 1.0):
        assert strehl_from_rms(rms_for_strehl(R)) == pytest.approx(R, abs=1e-14)
    for term in ("W020", "W040", "W131", "W222"):
        a = aberration_for_rms(term, MARECHAL_RMS)
        assert wavefront_rms({term: a}, 1.0) == pytest.approx(MARECHAL_RMS, abs=1e-15)
        assert aberration_for_strehl(term, 0.8) == pytest.approx(aberration_for_rms(term, rms_for_strehl(0.8)))
    with pytest.raises(ValueError, match=r"in \(0, 1\]"):
        rms_for_strehl(1.2)
    with pytest.raises(ValueError, match="leaves no wavefront error"):
        aberration_for_rms("W311")
    with pytest.raises(ValueError, match="term is one of"):
        aberration_for_rms("W060")


def test_the_diffraction_mtf_and_the_first_order_rules():
    assert diffraction_mtf(0.0, 0.5, 4.0) == pytest.approx(1.0, abs=1e-15)
    fc = cutoff_frequency(0.5, 4.0)
    assert diffraction_mtf(fc, 0.5, 4.0) == 0.0 and diffraction_mtf(2 * fc, 0.5, 4.0) == 0.0
    assert diffraction_mtf(0.5 * fc, 0.5, 4.0) == pytest.approx(2 / math.pi * (math.pi / 3 - math.sqrt(3) / 4))
    NA = numerical_aperture(4.0)
    assert cutoff_frequency(0.5, 4.0) == pytest.approx(2 * NA / 0.5e-3)        # 2NA/λ = 1/(λF/#)
    assert resolving_power(0.5, NA) == pytest.approx(0.61 * 0.5 * 8.0)          # 1.22 λF/#
    assert depth_of_focus(0.5, NA) == pytest.approx(0.5 * 0.5 * 64.0)          # 2λ(F/#)²
    assert nyquist_frequency(2.0) == pytest.approx(250.0)
    for bad in (lambda: numerical_aperture(0.0), lambda: nyquist_frequency(0.0)):
        with pytest.raises(ValueError):
            bad()


def test_the_sine_condition_offence():
    assert sine_condition_offence(-0.1, -0.1) == 0.0                     # object at infinity: sin U' = u'
    assert sine_condition_offence(-0.2, -0.1, 0.05, 0.05) == pytest.approx(1.0)
    with pytest.raises(ValueError, match="or neither"):
        sine_condition_offence(-0.1, -0.1, 0.05)
    with pytest.raises(ValueError, match="must not be zero"):
        sine_condition_offence(-0.1, 0.0)
