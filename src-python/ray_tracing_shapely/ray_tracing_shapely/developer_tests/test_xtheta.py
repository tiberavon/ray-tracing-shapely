"""
Python-specific module: test xtheta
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
The (x, theta) diagram of a prescribed intensity (Chaves section 10.2)
===============================================================================
- a constant lit area gives the CPC: the rectangle, an aperture exactly the
  optic's for the strings' étendue, c2 the top and right side, w2 flat then a
  circle about the right edge;
- any shape: the region carries the étendue it was given, and its
  intensity is the shape scaled;
- the smallest aperture is the largest lit area, fully lit at theta = 0 when
  a peaks there; a symmetric target gives mirror-image curves;
- the placement from the edge fits the aperture or is refused, naming the
  angle;
- the wavefronts: normal to their rays, and accepted as SMS targets.
===============================================================================
"""

import math

import pytest

from ray_tracing_shapely.analysis.etendue import etendue_strings
from ray_tracing_shapely.optical_elements.prisms.sms_chain import SampledWavefront
from ray_tracing_shapely.optical_elements.prisms.xtheta import (XThetaDesign, XThetaError, centre_from_edge,
                                                                wavefront_of, wavefronts)

LAMBERT = lambda t: math.cos(math.radians(t))                       # noqa: E731 -- a constant lit area
BATWING = lambda t: 1.0 + 2.0 * math.sin(math.radians(t)) ** 2      # noqa: E731


def test_a_constant_lit_area_is_the_cpc():
    emitter, aperture = ((-0.5, -5.0), (0.5, -5.0)), ((-1.5, 0.0), (1.5, 0.0))
    U = etendue_strings(emitter, aperture).U
    theta_r = math.degrees(math.asin(U / (2 * 3.0)))                 # a CPC of aperture 3 for this étendue
    d = XThetaDesign.from_intensity(LAMBERT, theta_r, U, samples=401)
    lo, hi = d.aperture
    assert hi - lo == pytest.approx(3.0, rel=1e-5)                    # the optic's aperture, uniformly lit
    assert max(d.lit) - min(d.lit) < 1e-12
    c1, c2 = d.boundaries()
    assert c2[0] == pytest.approx((lo, theta_r)) and c2[1] == pytest.approx((hi, theta_r))   # the top
    assert all(x == pytest.approx(hi) for x, _ in c2[1:])                                    # the right side
    assert all(x == pytest.approx(lo) for x, _ in c1[:-1])                                   # the left side
    w1, w2 = wavefronts(d)
    pts, flat = w2.points, w2.normals[0]
    assert all(abs((p[0] - pts[0][0]) * flat[0] + (p[1] - pts[0][1]) * flat[1]) < 1e-9 for p in pts[:2])
    radii = [math.dist(p, (hi, 0.0)) for p in pts[1:]]
    assert max(radii) - min(radii) < 1e-12                           # then a circle about the right edge O2


@pytest.mark.parametrize("shape", [LAMBERT, BATWING, lambda t: math.exp(-(t / 15.0) ** 2)])
def test_the_region_carries_the_etendue_and_the_intensity_it_was_given(shape):
    d = XThetaDesign.from_intensity(shape, 30.0, 1.7, samples=601)
    assert d.region_etendue() == pytest.approx(1.7, rel=1e-12)
    ratio = [i / shape(t) for t, i in d.intensity()]
    assert max(ratio) - min(ratio) < 1e-12 * max(ratio)              # the intensity is the shape, scaled


def test_the_smallest_aperture_is_the_largest_lit_area_and_a_symmetric_target_mirrors():
    peak = XThetaDesign.from_intensity(LAMBERT, 25.0, 1.0)
    assert peak.aperture == pytest.approx((0.0, max(peak.lit)))
    i0 = peak.theta_deg.index(0.0)
    assert peak.right[i0] - peak.left[i0] == pytest.approx(peak.aperture[1])      # fully lit at theta = 0
    bat = XThetaDesign.from_intensity(BATWING, 25.0, 1.0)
    A = max(bat.lit)
    assert bat.aperture == pytest.approx((0.0, A)) and bat.lit[i0] < A               # a batwing: not lit fully at 0
    k = len(bat.theta_deg)
    for j in range(k):                                                               # mirror images about A/2
        assert bat.left[j] == pytest.approx(A - bat.right[k - 1 - j], abs=1e-12)


def test_the_placement_from_the_edge_fits_or_is_refused():
    d = XThetaDesign.from_intensity(BATWING, 25.0, 1.0, centre=centre_from_edge(1.5, 10.0), aperture=(-1.5, 1.5))
    k = len(d.theta_deg)
    for j, t in enumerate(d.theta_deg):
        if t >= 10.0:
            assert d.left[j] == pytest.approx(-1.5)
        assert d.left[j] == pytest.approx(-d.right[k - 1 - j], abs=1e-12)          # symmetric
    i0 = d.theta_deg.index(0.0)
    assert (d.left[i0] + d.right[i0]) / 2 == pytest.approx(0.0, abs=1e-12)          # the mid-curve ends at (0, 0)
    with pytest.raises(XThetaError, match="does not fit in the aperture"):
        XThetaDesign.from_intensity(BATWING, 25.0, 1.0, centre=centre_from_edge(0.6, 10.0), aperture=(-0.6, 0.6))
    with pytest.raises(XThetaError):
        XThetaDesign.from_intensity(lambda t: -1.0, 25.0, 1.0)
    with pytest.raises(XThetaError):
        XThetaDesign.from_intensity(LAMBERT, 95.0, 1.0)


@pytest.mark.validation
def test_the_wavefronts_are_normal_to_their_rays_and_are_sms_targets():
    d = XThetaDesign.from_intensity(BATWING, 25.0, 1.0, samples=801)
    w1, w2 = wavefronts(d, y0=0.5, distance=2.0)
    for w in (w1, w2):
        assert isinstance(w, SampledWavefront)
        for k in range(len(w.points) - 1):
            p, q, nk = w.points[k], w.points[k + 1], w.normals[k]
            step = math.dist(p, q)
            if step > 0:
                assert abs(((q[0] - p[0]) * nk[0] + (q[1] - p[1]) * nk[1]) / step) < 2e-3   # O(step)
    # a fine stretch is normal to its rays to the step's second order
    pts, nrm = wavefront_of([(x / 1000, 20.0 * (1 - x / 1000)) for x in range(1001)], n=1.0)
    worst = max(abs((pts[k + 1][0] - pts[k][0]) * nrm[k][0] + (pts[k + 1][1] - pts[k][1]) * nrm[k][1]) /
                math.dist(pts[k], pts[k + 1]) for k in range(1000))
    assert worst < 5e-4
