"""
Python-specific module: test imaging ray measures -- the wavefront from a fan, the ring MTF, Conrady's D - D, partial dispersion: functional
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
Aberrations measured from rays: it works
===============================================================================
Functional tests on made-up data:
- a fan's transverse aberration integrates to its wavefront (a polynomial,
  exact once the fan is fine);
- the equal-area rings hold 2n^2 rays, each for the same area, mirrored;
- the ring MTF of a uniform blur disc is 2J1(x)/x, and a point is perfect;
- Conrady's sum is the path differences times the index changes;
- Kidger's p is minus the partial dispersion at d; the secondary spectrum's
  power change is the focal shift of `chromatic.secondary_spectrum`;
- bad inputs are refused.
Textbook values are read in the notebook
`notebooks/48_kidger_fundamental_optical_design/48_p3_aberrations_measured`.
===============================================================================
"""
import math

import numpy as np
import pytest

from ray_tracing_shapely.optical_elements.imaging.chromatic import partial_dispersion, secondary_spectrum
from ray_tracing_shapely.optical_elements.imaging.evaluation import cutoff_frequency
from ray_tracing_shapely.optical_elements.imaging.image_quality import bessel_j, diffraction_transfer
from ray_tracing_shapely.optical_elements.imaging.ray_measures import (conrady_delta_w, equal_area_rings, geometric_mtf,
                                                                       relative_partial_dispersion,
                                                                       secondary_spectrum_power,
                                                                       wavefront_from_fan)


def test_a_fan_integrates_to_its_wavefront():
    # W = a rho^4 + b rho^3 + c rho^2: delta = W' / n'sinU'
    a, b, c, nsu = 0.003, -0.001, 0.0005, -0.12
    rho = np.linspace(-1.0, 1.0, 2001)
    w = a * rho ** 4 + b * rho ** 3 + c * rho ** 2
    delta = (4 * a * rho ** 3 + 3 * b * rho ** 2 + 2 * c * rho) / nsu
    got = wavefront_from_fan(rho[::-1], delta[::-1], nsu)[::-1]     # any order
    assert np.max(np.abs(got - w)) < 1e-8
    assert got[1000] == 0.0


def test_the_rings_share_the_pupil_equally():
    for n in (1, 3, 8):
        x, y = equal_area_rings(n)
        assert x.size == 2 * n * n
        assert np.allclose(np.sort(x), np.sort(-x))
        r = np.hypot(x, y)
        assert np.all(r < 1.0)
        # each ring's count is in proportion to its area: (2k - 1) / n^2 a half
        for k in range(1, n + 1):
            inside = np.sum((r > (k - 1) / n) & (r < k / n))
            assert inside == 2 * (2 * k - 1)
    # the mean of r^2 over equal areas of a unit disc is 1/2
    x, y = equal_area_rings(20)
    assert math.isclose(np.mean(x ** 2 + y ** 2), 0.5, rel_tol=1e-12)


def test_a_uniform_blur_disc_and_a_point():
    radius = 0.02
    x, y = equal_area_rings(60)
    f = np.array([5.0, 20.0, 40.0])
    got = geometric_mtf(radius * y, f)
    for fi, g in zip(f, got):
        xx = 2 * math.pi * fi * radius
        assert abs(g - abs(2 * bessel_j(1, xx) / xx)) < 2e-3           # the MTF is the modulus
    # a point, centred anywhere: the aberration-free MTF alone
    cut = cutoff_frequency(0.5, 4.0)                           # 2NA/lambda = 1/(lambda N), per mm
    assert math.isclose(cut, 500.0)
    got = geometric_mtf(np.full(10, 0.3), [0.0, 250.0], cutoff=cut)
    assert np.allclose(got, [1.0, diffraction_transfer(0.5)])
    # weights count rays
    assert np.allclose(geometric_mtf([0.0, 0.0, 0.01], [30.0]),
                       geometric_mtf([0.0, 0.01], [30.0], weights=[2.0, 1.0]))


def test_conrady_sums_the_path_differences():
    dn = [0.0, 0.012, 0.0, 0.019, 0.0]
    chief = [10.0, 4.0, 2.0, 1.5, 50.0]
    rays = [[10.2, 3.1, 2.4, 2.0, 49.9], chief]
    got = conrady_delta_w(dn, chief, rays)
    assert np.allclose(got, [0.012 * 0.9 + 0.019 * -0.5, 0.0])
    assert conrady_delta_w(dn, chief, rays[0]).shape == (1,)


def test_partial_dispersion_and_the_secondary_spectrum():
    nd, nF, nC = 1.5168, 1.52238, 1.51432
    p = relative_partial_dispersion(nd, nF, nC)
    assert math.isclose(p, -partial_dispersion(nd, nF, nC))
    # a thin achromat of focal length f: dK = K_F - K_d, so f_d - f_F = f^2 dK
    f, v1, v2, p1, p2 = 200.0, 64.0, 36.0, 0.692, 0.705
    dk = secondary_spectrum_power(1.0 / f, v1, v2, p1, p2)
    # chromatic.secondary_spectrum takes the partial dispersions at d, P = -p
    assert math.isclose(f * f * dk, secondary_spectrum(f, v1, v2, -p1, -p2))


def test_bad_inputs_are_refused():
    with pytest.raises(ValueError):
        wavefront_from_fan([0.0], [0.0], -0.1)
    with pytest.raises(ValueError):
        wavefront_from_fan([0.0, 0.0], [0.0, 1.0], -0.1)
    with pytest.raises(ValueError):
        wavefront_from_fan([0.0, 1.5], [0.0, 1.0], -0.1)
    with pytest.raises(ValueError):
        equal_area_rings(0)
    with pytest.raises(ValueError):
        geometric_mtf([], [1.0])
    with pytest.raises(ValueError):
        geometric_mtf([0.0, 1.0], [1.0], weights=[1.0])
    with pytest.raises(ValueError):
        geometric_mtf([0.0], [1.0], cutoff=0.0)
    with pytest.raises(ValueError):
        conrady_delta_w([0.1, 0.2], [1.0], [[1.0, 2.0]])
    with pytest.raises(ValueError):
        relative_partial_dispersion(1.5, 1.51, 1.51)
    with pytest.raises(ValueError):
        secondary_spectrum_power(0.01, 50.0, 50.0, 0.7, 0.7)
