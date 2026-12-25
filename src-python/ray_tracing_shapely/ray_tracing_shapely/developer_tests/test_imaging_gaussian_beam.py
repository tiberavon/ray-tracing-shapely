"""
Python-specific module: test imaging gaussian beam -- a Gaussian beam's parameters, its q through a paraxial system and the 1/e² aperture rule: functional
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
Gaussian beams: they work
===============================================================================
Free space by the ABCD law gives the closed forms; a thin lens images a waist
by the beam's own lens law; a telescope of magnification m multiplies the
waist by m and divides the divergence by m; an aperture of radius w passes
1 − e⁻². A textbook's beam expanders are traced in the notebook
`notebooks/49_kidger_intermediate_optical_design/49_p5_laser_optics`.
===============================================================================
"""
import math

import numpy as np
import pytest

from ray_tracing_shapely.optical_elements.imaging import (abcd_matrix, aperture_transmission, beam_from_q,
                                                          beam_radius, divergence, q_parameter, rayleigh_range,
                                                          transform_q, wavefront_radius)

LAM = 0.0006


def test_free_space_and_the_closed_forms():
    w0 = 0.5
    zr = rayleigh_range(w0, LAM)
    assert zr == pytest.approx(math.pi * 0.25 / LAM)
    assert beam_radius(w0, zr, LAM) == pytest.approx(w0 * math.sqrt(2.0))
    assert wavefront_radius(w0, zr, LAM) == pytest.approx(2 * zr) and wavefront_radius(w0, 0.0, LAM) == math.inf
    assert divergence(w0, LAM) * zr == pytest.approx(w0)
    assert rayleigh_range(w0, LAM, 1.5) == pytest.approx(1.5 * zr)
    q = transform_q(q_parameter(w0, 0.0, LAM), [[1.0, 300.0], [0.0, 1.0]])
    b = beam_from_q(q, LAM)
    assert b.w == pytest.approx(beam_radius(w0, 300.0, LAM)) and b.R == pytest.approx(wavefront_radius(w0, 300.0, LAM))
    assert b.w0 == pytest.approx(w0) and b.to_waist == pytest.approx(-300.0) and b.z_r == pytest.approx(zr)
    # a slab of glass of thickness t delays the beam's growth as a reduced thickness t/n
    slab = abcd_matrix([0.0, 0.0], [150.0], [1.0, 1.5, 1.0])
    assert beam_from_q(transform_q(q_parameter(w0, 0.0, LAM), slab), LAM).w == pytest.approx(
        beam_radius(w0, 100.0, LAM))
    with pytest.raises(ValueError, match="positive"):
        rayleigh_range(0.0, LAM)
    with pytest.raises(ValueError, match="imaginary"):
        beam_from_q(complex(10.0, -1.0), LAM)
    with pytest.raises(ValueError, match="one thickness fewer"):
        abcd_matrix([0.01], [5.0], [1.0, 1.5])


def test_a_lens_a_telescope_and_an_aperture():
    w0, f, d = 0.3, 100.0, 400.0
    lens = np.array([[1.0, 0.0], [-1.0 / f, 1.0]])
    q = transform_q(q_parameter(w0, d, LAM), lens)
    b = beam_from_q(q, LAM)
    # the beam's lens law (Self, 1983): the new waist's distance and size
    zr = rayleigh_range(w0, LAM)
    s_out = f * (1 + (d / f - 1) / ((d / f - 1) ** 2 + (zr / f) ** 2))
    m = 1.0 / math.sqrt((1 - d / f) ** 2 + (zr / f) ** 2)
    assert b.to_waist == pytest.approx(s_out, rel=1e-9) and b.w0 == pytest.approx(m * w0, rel=1e-9)
    # a Galilean telescope -20 / +80 mm, 60 mm apart, expands a collimated waist four times
    thin = np.array([[1.0, 0.0], [1.0 / 20.0, 1.0]])
    tel = np.array([[1.0, 0.0], [-1.0 / 80.0, 1.0]]) @ np.array([[1.0, 60.0], [0.0, 1.0]]) @ thin
    assert tel[1, 0] == pytest.approx(0.0, abs=1e-15)
    out = beam_from_q(transform_q(q_parameter(2.5, 0.0, LAM), tel), LAM)
    assert out.w0 == pytest.approx(10.0, rel=1e-6)
    assert divergence(out.w0, LAM) == pytest.approx(divergence(2.5, LAM) / 4, rel=1e-6)
    assert aperture_transmission(1.0, 1.0) == pytest.approx(1 - math.exp(-2.0))
    assert aperture_transmission(0.0, 1.0) == 0.0
