"""
Python-specific module: test imaging image quality -- focus per wave, peak to RMS, Strehl forms, pupil transfer functions, bars, pixels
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
optical_elements/imaging/image_quality.py
===============================================================================
Exact cases:
- one wave is 8λF² of focus and 2λF of shift;
- each peak-to-RMS ratio is the RMS of its form over the pupil;
- the closed-form transfer functions (open and obscured) are the pupil's
  autocorrelation;
- the exact defocus Strehl is the pupil's;
- a perfect MTF passes bars and square waves untouched;
- a pixel at Nyquist transfers 2/π;
- 83.8 % of a perfect point image lies within its first dark ring, and the
  radius for a fraction inverts the encircled energy.
===============================================================================
"""
import math

import numpy as np
import pytest

from ray_tracing_shapely.optical_elements.imaging import image_quality as iq
from ray_tracing_shapely.optical_elements.imaging.evaluation import airy_encircled_energy, airy_zero


def test_one_wave_of_focus_and_of_tilt():
    assert iq.focus_per_wave_mm(0.5, 4.0) == pytest.approx(8 * 0.5e-3 * 16)
    assert iq.lateral_shift_per_wave_mm(0.5, 4.0) == pytest.approx(2 * 0.5e-3 * 4)
    assert iq.focus_per_wave_mm(0.5, 4.0, n=1.5) == pytest.approx(8 * 0.5e-3 * 16 / 1.5)
    assert iq.defocus_waves(iq.focus_per_wave_mm(0.6, 3.0) * 0.25, 0.6, 3.0) == pytest.approx(0.25)
    with pytest.raises(ValueError, match="f_number"):
        iq.focus_per_wave_mm(0.5, 0.0)


FORMS = {   # each term's form with its best focus and tilt, its coefficient 1
    "defocus": lambda x, y: x * x + y * y,
    "spherical3": lambda x, y: (x * x + y * y) ** 2 - (x * x + y * y),
    "coma3": lambda x, y: (x * x + y * y) * y - 2.0 / 3.0 * y,
    "astigmatism3": lambda x, y: y * y - 0.5 * (x * x + y * y),
    "spherical5": lambda x, y: (x * x + y * y) ** 3 - 1.5 * (x * x + y * y) ** 2 + 0.6 * (x * x + y * y),
}


@pytest.mark.parametrize("term", sorted(FORMS))
def test_each_peak_to_rms_ratio_is_the_rms_of_its_form(term):
    g = (np.arange(1200) + 0.5) / 1200 * 2 - 1
    x, y = np.meshgrid(g, g)
    w = FORMS[term](x, y)[x * x + y * y <= 1]
    assert 1.0 / np.std(w) == pytest.approx(iq.peak_to_rms(term), rel=2e-3)
    with pytest.raises(ValueError, match="unknown term"):
        iq.peak_to_rms("trefoil")


def test_strehl_forms_and_the_exact_defocus_strehl():
    assert iq.strehl_marechal(0.07) == pytest.approx(1 - (2 * math.pi * 0.07) ** 2)
    assert iq.strehl_empirical(0.148) == pytest.approx(math.exp(-1))
    assert iq.defocus_strehl(1.0) == pytest.approx(0.0, abs=1e-15)
    for w in (0.2, 0.5, 0.8):
        got = iq.pupil_strehl(wavefront=lambda x, y, w=w: w * (x * x + y * y), samples=512)
        assert got == pytest.approx(iq.defocus_strehl(w), abs=2e-4)


def test_the_closed_form_transfer_functions_are_the_pupils_autocorrelation():
    om = np.linspace(0.0, 0.98, 25)
    assert np.max(np.abs(iq.pupil_mtf(om, samples=512) - [iq.diffraction_transfer(o) for o in om])) < 2e-4
    for e in (0.25, 0.5, 0.7):
        num = iq.pupil_mtf(om, obscuration=e, samples=512)
        assert np.max(np.abs(num - [iq.obscured_transfer(o, e) for o in om])) < 1e-3, e
    assert iq.obscured_transfer(0.3, 0.0) == iq.diffraction_transfer(0.3)
    assert iq.obscured_transfer(1.2, 0.5) == 0.0 and iq.pupil_mtf([1.0])[0] == 0.0
    with pytest.raises(ValueError, match="obscuration"):
        iq.obscured_transfer(0.3, 1.0)


def test_a_wavefront_rotated_with_the_frequency_gives_the_same_transfer():
    om = [0.2, 0.5]
    along_y = iq.pupil_mtf(om, wavefront=lambda x, y: 0.4 * y * y, azimuth_deg=90.0, samples=256)
    along_x = iq.pupil_mtf(om, wavefront=lambda x, y: 0.4 * x * x, azimuth_deg=0.0, samples=256)
    assert np.allclose(along_y, along_x, atol=1e-12)
    wf = iq.primary_wavefront({"W131": 0.5}, H=1.0)
    assert wf(np.array(0.0), np.array(1.0)) == pytest.approx(0.5)
    with pytest.raises(ValueError, match="unknown wave coefficient"):
        iq.primary_wavefront({"W040x": 1.0})


def test_the_empirical_mtf_and_the_rms_it_allows():
    for o in (0.1, 0.5, 0.9):
        assert iq.approximate_mtf(o, 0.0) == pytest.approx(iq.diffraction_transfer(o))
    m = iq.approximate_mtf(0.4, 0.1)
    assert iq.rms_for_mtf(0.4, m) == pytest.approx(0.1)
    assert iq.approximate_mtf(0.5, 0.3) == 0.0
    with pytest.raises(ValueError, match="aberration-free lens gives"):
        iq.rms_for_mtf(0.5, 0.5)


def test_a_gaussian_amplitude_has_its_edge_intensity():
    a = iq.gaussian_amplitude(0.01)
    assert a(np.array(1.0), np.array(0.0)) ** 2 == pytest.approx(0.01)
    with pytest.raises(ValueError, match="edge intensity"):
        iq.gaussian_amplitude(0.0)


def test_a_perfect_transfer_passes_bars_and_square_waves():
    assert iq.square_wave_response(lambda v: 1.0, 10.0, terms=20000) == pytest.approx(1.0, abs=1e-4)
    dtf = lambda v: iq.diffraction_transfer(v / 100.0)                     # cut-off at 100
    assert iq.square_wave_response(dtf, 40.0) == pytest.approx(4 / math.pi * dtf(40.0))
    p = 0.1
    assert iq.bar_target_spectrum(0.0, p) == pytest.approx(1.0)
    assert iq.bar_target_spectrum(1 / (3 * p), p) == pytest.approx(0.0, abs=1e-12)
    assert iq.bar_target_spectrum(1 / p, p) == pytest.approx(2 / math.pi)
    x, obj, img = iq.bar_target_image(lambda v: np.ones_like(v), p)
    assert np.allclose(img, obj, atol=1e-9) and obj.sum() > 0


def test_a_pixel_and_an_energy_specification():
    assert iq.pixel_mtf(1 / (2 * 0.005), 5.0) == pytest.approx(2 / math.pi)
    ring = airy_encircled_energy(airy_zero(1))                              # 0.838 within the first dark ring
    assert ring == pytest.approx(0.838, abs=1e-3)
    assert iq.airy_radius_for_energy(airy_encircled_energy(0.7)) == pytest.approx(0.7, abs=1e-9)
    f = iq.largest_f_number_for_energy(0.7, 20.0, 0.5)
    assert iq.airy_radius_for_energy(0.7) * 0.5 * f == pytest.approx(10.0)
    with pytest.raises(ValueError, match="fraction"):
        iq.airy_radius_for_energy(0.99)


def test_large_defocus_approaches_the_geometrical_mtf_at_low_frequency():
    om = np.array([0.01, 0.02, 0.03])
    exact = iq.pupil_mtf(om, wavefront=lambda x, y: 4.0 * (x * x + y * y), samples=512)
    geo = np.array([iq.geometric_defocus_mtf(o, 4.0) for o in om])
    assert np.max(np.abs(exact - geo)) < 0.03
