"""
Python-specific module: test imaging radiometry -- image irradiance, the T-number, cos^4, the uncoated transmission, the relative illumination from power: functional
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
Image radiometry: it works
===============================================================================
Functional tests on made-up numbers: E = pi t L / (4 F^2) and the T-number
give the same irradiance; unit magnification quarters it; a distortion-free
lens whose pupil foreshortens by cos theta has cos^4 illumination, and an
f-theta lens more; one glass plate in air transmits (1 - R)^2; bad inputs
are refused. A black body's photon emittance peaks where Wien's law for
photons puts it, its signal per kelvin is its derivative in T, and over a
wide band it adds up to the Stefan-Boltzmann law for photons.
Kidger's table at 293 K is read in
`notebooks/48_kidger_fundamental_optical_design/48_p8_thermal_imaging`. A textbook lens is read in the notebook
`notebooks/47_shannon_art_and_science/47_p9_radiometry`.
===============================================================================
"""
import math

import numpy as np
import pytest

from ray_tracing_shapely.optical_elements.imaging.layout import working_f_number
from ray_tracing_shapely.optical_elements.imaging.radiometry import (area_jacobian, band_photons, cos4,
                                                                     illumination_from_power, image_irradiance,
                                                                     photon_emittance, photon_signal, t_number,
                                                                     uncoated_transmission)


def test_the_irradiance_the_t_number_and_the_conjugates():
    assert image_irradiance(1.0, 2.0) == pytest.approx(math.pi / 16.0)
    t = 0.64
    e = image_irradiance(3.0, 2.8, t)
    assert image_irradiance(3.0, t_number(2.8, t)) == pytest.approx(e)       # a perfect lens at the T-number
    assert t_number(2.8, t) == pytest.approx(3.5)
    # the same lens at unit magnification: twice the F-number, a quarter of the irradiance
    f_unit = working_f_number(2.8, -1.0)
    assert image_irradiance(3.0, f_unit, t) == pytest.approx(e / 4.0)
    for call in (lambda: image_irradiance(-1.0, 2.0), lambda: image_irradiance(1.0, 0.0),
                 lambda: image_irradiance(1.0, 2.0, 0.0), lambda: t_number(2.0, 1.5), lambda: cos4(90.0)):
        with pytest.raises(ValueError):
            call()


def test_cos4_from_the_power_and_the_image_scale_and_an_f_theta_lens():
    f = 50.0
    a = np.linspace(0.0, 30.0, 61)
    J = area_jacobian(a, f * np.tan(np.radians(a)))
    assert J[0] == pytest.approx(f * f, rel=3e-4)          # one-sided second-order difference at 0
    assert np.allclose(J, f * f / np.cos(np.radians(a)) ** 3, rtol=1e-3)
    power = np.cos(np.radians(a))                                 # an unvignetted pupil seen obliquely
    ri = illumination_from_power(power, J)
    assert np.allclose(ri, [cos4(x) for x in a], rtol=1e-3)
    # an f-theta lens (y = f theta) spreads the field less at the edge: more light there than cos^4
    ri_ft = illumination_from_power(power, area_jacobian(a, f * np.radians(a)))
    th = np.radians(a[1:])
    assert np.allclose(ri_ft[1:], np.cos(th) * np.sin(th) / th, rtol=1e-3)
    assert all(x > y for x, y in zip(ri_ft[1:], ri[1:]))
    for call in (lambda: area_jacobian([0.0, 1.0], [0.0, 1.0]), lambda: area_jacobian([1.0, 2.0, 3.0], [1, 2, 3]),
                 lambda: area_jacobian([0.0, 1.0, 2.0], [0.0, 1.0]), lambda: illumination_from_power([1.0], [1, 2]),
                 lambda: illumination_from_power([0.0, 1.0], [1.0, 1.0]),
                 lambda: illumination_from_power([1.0, 1.0], [1.0, 0.0])):
        with pytest.raises(ValueError):
            call()


def test_the_uncoated_transmission():
    assert uncoated_transmission([1.0, 1.5, 1.0]) == pytest.approx(0.96 * 0.96)
    assert uncoated_transmission([1.0, 1.5, 1.5, 1.0]) == pytest.approx(0.96 * 0.96)     # one glass cemented to itself
    assert uncoated_transmission([1.0, 1.5, 1.7, 1.0]) < 0.96 * (1 - ((1.7 - 1) / 2.7) ** 2)
    for call in (lambda: uncoated_transmission([1.0]), lambda: uncoated_transmission([1.0, 0.9])):
        with pytest.raises(ValueError):
            call()


def test_photon_emittance_peaks_by_wien_sums_to_stefan_boltzmann_and_its_signal_is_its_derivative():
    T = 500.0
    lam = np.linspace(4.0, 12.0, 8001)
    peak = lam[int(np.argmax([photon_emittance(w, T) for w in lam]))]
    assert peak * T == pytest.approx(3669.7, abs=1.0)           # Wien's law for photons, x = 3.9207
    for w in (3.0, 9.0, 20.0):
        h = 1e-3
        numeric = (photon_emittance(w, T + h) - photon_emittance(w, T - h)) / (2 * h)
        assert photon_signal(w, T) == pytest.approx(numeric, rel=1e-7)
    whole = band_photons(1.0, 2000.0, T, nodes=200001)
    assert whole["total"] == pytest.approx(1.52046e11 * T ** 3, rel=1e-3)   # photons s^-1 cm^-2 K^-3
    b = band_photons(8.0, 12.0, T, nodes=10)                    # an even count is made odd
    assert b["mean"] == pytest.approx(b["total"] / 4e-4, rel=1e-15)
    assert band_photons(8.0, 12.0, T, signal=True)["total"] == pytest.approx(
        (band_photons(8.0, 12.0, T + 0.01)["total"] - band_photons(8.0, 12.0, T - 0.01)["total"]) / 0.02, rel=1e-6)
    for call in (lambda: photon_emittance(0.0, T), lambda: photon_signal(10.0, -1.0),
                 lambda: band_photons(12.0, 8.0, T), lambda: band_photons(8.0, 12.0, T, nodes=2)):
        with pytest.raises(ValueError):
            call()
