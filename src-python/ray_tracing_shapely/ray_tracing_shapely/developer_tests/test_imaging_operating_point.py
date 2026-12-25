"""
Python-specific module: test imaging operating point -- depth at a contrast, the diffraction-limited F-number, the best aperture, a finite-conjugate lens's track: functional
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
A finished lens's operating point: it works
===============================================================================
Functional tests on made-up curves and a made-up thick lens: the depth is
the worst curve's window, found exactly where the curves are straight
between samples; the F-number from which a lens stays diffraction limited
ignores an early dip; a parabolic contrast's peak is found exactly; a thick
lens's principal points from its first-order numbers are the matrix
method's; the track of a lens at m = -10 is f(2 - m - 1/m); bad inputs are
refused; the working F-number with unequal pupils. The book's lenses (Shannon, §7.1.3) are read in the notebook
`notebooks/47_shannon_art_and_science/47_p8_double_gauss_and_finite_conjugate`.
===============================================================================
"""
import math

import pytest

from ray_tracing_shapely.optical_elements.imaging.operating_point import (best_aperture, conjugate_track,
                                                                          depth_at_contrast,
                                                                          diffraction_limited_from,
                                                                          principal_separation)
from ray_tracing_shapely.optical_elements.imaging.layout import working_f_number


def test_the_depth_is_the_worst_curves_window_and_its_best_focus():
    shifts = [-0.2, -0.1, 0.0, 0.1, 0.2]
    a = [0.0, 0.3, 0.5, 0.3, 0.0]        # peaks at 0
    b = [0.1, 0.4, 0.4, 0.2, 0.0]        # peaks earlier: the worst of the two sets the window
    d = depth_at_contrast(shifts, [a, b], 0.25)
    assert d["best"] == 0.0 and d["best_value"] == pytest.approx(0.4)
    # the worst curve is (0, 0.3, 0.4, 0.2, 0): it crosses 0.25 between the first two and the middle two samples
    assert d["low"] == pytest.approx(-0.2 + 0.25 / 0.3 * 0.1)
    assert d["high"] == pytest.approx(0.0 + 0.15 / 0.2 * 0.1)
    assert d["depth"] == pytest.approx(d["high"] - d["low"])
    # a lower threshold widens it; one no sample reaches gives no depth
    assert depth_at_contrast(shifts, [a, b], 0.1)["depth"] > d["depth"]
    none = depth_at_contrast(shifts, [a, b], 0.6)
    assert none["depth"] == 0.0 and none["low"] is None and none["high"] is None
    # a window reaching the sweep's end stops there
    edge = depth_at_contrast(shifts, [[0.5, 0.5, 0.4, 0.1, 0.0]], 0.25)
    assert edge["low"] == -0.2 and edge["high"] == pytest.approx(0.0 + 0.15 / 0.3 * 0.1)


def test_the_stopped_down_readings_ignore_an_early_dip_and_find_a_parabolas_peak():
    f = [2.0, 2.8, 4.0, 5.6, 8.0, 11.0]
    rms = [0.30, 0.06, 0.09, 0.07, 0.05, 0.04]       # under the limit at F/2.8, over it again at F/4
    limit = 1.0 / 14.0
    got = diffraction_limited_from(f, rms)
    assert 4.0 < got < 5.6
    assert got == pytest.approx(4.0 + (limit - 0.09) / (0.07 - 0.09) * 1.6)
    assert diffraction_limited_from(f, [0.01] * 6) == 2.0
    assert diffraction_limited_from(f, rms[:-1] + [0.2]) is None
    # a contrast c(F) = 0.4 - 0.01 (F - 6.3)^2 peaks at F/6.3, wherever the samples fall
    fs = [3.5, 4.0, 5.6, 6.0, 7.1, 8.0, 11.0]
    best = best_aperture(fs, [0.4 - 0.01 * (x - 6.3) ** 2 for x in fs])
    assert best["interior"] and best["f_number"] == pytest.approx(6.3) and best["contrast"] == pytest.approx(0.4)
    end = best_aperture(fs, [1.0 / x for x in fs])
    assert not end["interior"] and end["f_number"] == 3.5


def _thick_lens(n, r1, r2, t):
    """A made-up thick lens's efl, front focus from S1, back focus from S2, by the paraxial matrices."""
    c1, c2 = 1.0 / r1, 1.0 / r2
    p1, p2 = (n - 1.0) * c1, (1.0 - n) * c2
    a, b, c, d = 1.0, 0.0, -p1, 1.0                          # refraction at S1 (reduced angles)
    a, b = a + t / n * c, b + t / n * d                      # transfer
    c, d = c - p2 * a, d - p2 * b                            # refraction at S2
    efl = -1.0 / c
    return efl, d / c, -a / c                                # efl, ffl, bfl


def test_the_principal_points_and_the_track_of_a_finite_conjugate_lens():
    n, r1, r2, t = 1.6, 60.0, -40.0, 12.0
    efl, ffl, bfl = _thick_lens(n, r1, r2, t)
    # principal points by the textbook thick-lens formulae, from S1 and from S2
    h1 = -efl * (n - 1.0) * t / (r2 * n)
    h2 = -efl * (n - 1.0) * t / (r1 * n)
    assert principal_separation(efl, ffl, bfl, t) == pytest.approx(t + h2 - h1, abs=1e-12)
    # a thin lens at m = -10: s = 1.1 f, s' = 11 f, the track 12.1 f; the separation adds
    f = 1000.0 / 12.1
    tr = conjugate_track(f, -10.0)
    assert tr["object_distance"] == pytest.approx(1.1 * f) and tr["image_distance"] == pytest.approx(11.0 * f)
    assert tr["track"] == pytest.approx(1000.0)
    assert conjugate_track(f, -10.0, 2.5)["track"] == pytest.approx(1002.5)
    # the working F-number: F(1 + |m|) with equal pupils, larger when the exit pupil is smaller
    assert working_f_number(3.0, -10.0) == pytest.approx(33.0)
    assert working_f_number(3.0, -10.0, pupil_magnification=0.5) == pytest.approx(63.0)
    # the object side: the image side's over |m| (the Lagrange invariant), 1.1 F for a thin lens at m = -10
    assert working_f_number(3.0, -10.0, side="object") == pytest.approx(3.3)
    assert working_f_number(3.0, -10.0, side="object", pupil_magnification=0.5) == pytest.approx(63.0 / 10.0)
    assert working_f_number(3.0, 0.0) == 3.0
    for call in (lambda: conjugate_track(0.0, -1.0), lambda: conjugate_track(50.0, 0.0),
                 lambda: principal_separation(math.inf, 0, 0, 0),
                 lambda: working_f_number(3.0, -1.0, pupil_magnification=0.0),
                 lambda: depth_at_contrast([0.0], [[1.0]], 0.5),
                 lambda: depth_at_contrast([0.0, 0.1], [[1.0]], 0.5), lambda: depth_at_contrast([0.1, 0.0], [[1, 1]], 0.5),
                 lambda: diffraction_limited_from([2.0, 4.0], [0.1]), lambda: best_aperture([4.0, 2.0], [0.1, 0.2])):
        with pytest.raises(ValueError):
            call()
