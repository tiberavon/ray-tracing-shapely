"""
Python-specific module: test etendue sensitivity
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
How the etendue moves with a misalignment, and the margin that buys tolerance (C-FIELD-06)
===============================================================================
- the proposal's example: a source of width 1 decentred by delta under an
  aperture of width 4 at distance 5 loses U at second order,
  U(delta) - U(0) = -0.0326 delta^2, the coefficient constant from 0.01 to 0.1;
- the closed form against finite differences of the strings, for a decenter
  of an off-centre layout (first order), a tilt of the source and a focus
  shift of the target;
- the margin: a CPC fed light that fills its acceptance exactly (margin 0)
  loses light linearly in a tilt, traced, as (sin th - sin(th - phi)) / 2 sin th;
  fed light 3 degrees narrower (margin > 0), it loses none for a tilt under 3.
===============================================================================
"""

import math

import pytest

from ray_tracing_shapely.analysis.etendue import (EtendueError, Motion, etendue_margin, etendue_of_beam,
                                                  etendue_sensitivity, etendue_strings)
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.other.detector import Detector
from ray_tracing_shapely.core.simulator import Simulator
from ray_tracing_shapely.optical_elements.flowline import CPC
from ray_tracing_shapely.optical_elements.sources.ray_set_source import RaySetSource

SOURCE = ((-0.5, 0.0), (0.5, 0.0))
APERTURE = ((-2.0, 5.0), (2.0, 5.0))


def _moved(seg, motion, t, centre):
    return tuple(motion.at(p, centre, t) for p in seg)


@pytest.mark.validation
def test_the_proposals_example_loses_at_second_order():
    s = etendue_sensitivity(SOURCE, APERTURE, Motion("source", translate=(1.0, 0.0)))
    assert s.dU == 0.0 and s.order == 2
    assert s.d2U / 2 == pytest.approx(-0.0326, abs=5e-5)
    for delta in (0.01, 0.03, 0.1):
        shifted = ((-0.5 + delta, 0.0), (0.5 + delta, 0.0))
        loss = etendue_strings(shifted, APERTURE).U - s.U
        assert loss / delta ** 2 == pytest.approx(s.d2U / 2, rel=5e-4)


@pytest.mark.parametrize("motion, seg", [
    (Motion("source", translate=(1.0, 0.0)), "off"),            # an off-centre layout: first order
    (Motion("source", turn_deg=1.0), "centred"),
    (Motion("source", turn_deg=1.0, center=(0.3, -0.2)), "off"),
    (Motion("target", translate=(0.0, 1.0)), "centred"),          # a focus shift
    (Motion("target", translate=(0.6, 0.8), turn_deg=-2.0), "off"),
])
def test_the_closed_form_equals_finite_differences_of_the_strings(motion, seg):
    source = SOURCE if seg == "centred" else ((-0.2, 0.1), (0.9, 0.3))
    s = etendue_sensitivity(source, APERTURE, motion)
    moving = source if motion.of == "source" else APERTURE
    c = motion.center or ((moving[0][0] + moving[1][0]) / 2, (moving[0][1] + moving[1][1]) / 2)

    def U(t):
        if motion.of == "source":
            return etendue_strings(_moved(source, motion, t, c), APERTURE).U
        return etendue_strings(source, _moved(APERTURE, motion, t, c)).U
    h = 1e-3
    assert s.U == pytest.approx(U(0.0), rel=1e-14)
    assert s.dU == pytest.approx((U(h) - U(-h)) / (2 * h), rel=1e-5, abs=1e-10)
    assert s.d2U == pytest.approx((U(h) - 2 * U(0.0) + U(-h)) / h ** 2, rel=1e-4, abs=1e-8)
    assert s.at(0.01) == pytest.approx(U(0.01), abs=1e-6)


def test_a_motion_is_checked():
    with pytest.raises(EtendueError, match="source' or 'target"):
        Motion("lens", translate=(1, 0))
    with pytest.raises(EtendueError):
        Motion("source", translate=(math.inf, 0))


def _tilted_share(theta_deg, fill_deg, phi_deg, n=2000):
    """The share of 2D Lambertian light filling +-fill_deg about the CPC's axis, tilted by phi_deg,
    that the CPC (half-angle theta_deg) delivers to its receiver: traced."""
    scene = Scene()
    cpc = CPC(scene, 1.0, theta_deg)
    for m in cpc.mirrors:
        scene.add_object(m)
    (D, C), (A, B) = cpc.aperture, cpc.receiver
    det = Detector(scene, {"p1": {"x": A[0], "y": A[1]}, "p2": {"x": B[0], "y": B[1]}})
    scene.add_object(det)
    s = math.sin(math.radians(fill_deg))
    rays = []
    for k in range(n):                                     # stratified: uniform in sin(alpha), across the aperture
        alpha = math.asin(-s + 2 * s * (k + 0.5) / n) + math.radians(phi_deg)
        x = D[0] + (C[0] - D[0]) * ((k * 0.618034) % 1.0)
        rays.append(((x, C[1] + 1e-6), (math.sin(alpha), -math.cos(alpha))))
    points, directions = zip(*rays)
    scene.add_object(RaySetSource.from_rays(scene, points, directions, [1.0] * n))
    Simulator(scene, max_rays=400000).run()
    return abs(det.power) / n


@pytest.mark.validation
def test_matched_to_its_acceptance_a_cpc_loses_linearly_with_margin_it_does_not():
    """C-FIELD-06's margin: zero margin, first-order loss; a margin, none for a small tilt."""
    th = 20.0
    aperture = 1.0 / math.sin(math.radians(th))
    matched = etendue_margin(etendue_of_beam(aperture, th), etendue_of_beam(aperture, th))
    assert matched["margin_2d"] == pytest.approx(0.0, abs=1e-12) and matched["tolerance_2d"] == "first order"
    narrow = etendue_margin(etendue_of_beam(aperture, th - 3.0), etendue_of_beam(aperture, th))
    assert narrow["margin_2d"] == pytest.approx(math.sin(math.radians(th)) / math.sin(math.radians(th - 3)) - 1)
    assert narrow["tolerance_2d"] == "second order"
    assert _tilted_share(th, th, 0.0) == pytest.approx(1.0, abs=1e-3)
    for phi in (0.5, 1.0, 2.0):
        predicted = (math.sin(math.radians(th)) - math.sin(math.radians(th - phi))) / (2 * math.sin(math.radians(th)))
        assert 1.0 - _tilted_share(th, th, phi) == pytest.approx(predicted, abs=2e-3)       # linear: phi cot(th) / 2
        assert _tilted_share(th, th - 3.0, phi) == pytest.approx(1.0, abs=1e-3)             # inside the margin: none
