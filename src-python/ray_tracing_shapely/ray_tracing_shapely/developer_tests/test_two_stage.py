"""
Python-specific module: test two-stage concentrators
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
Two-stage concentrators (Chaves ch. 6), against the book and a trace
===============================================================================
- Example 6.1: the CEC secondary's crossing X, etendue U and receiver R at
  the rim the book's numbers come from (14.8596 deg); light within +-theta
  on the primary outside the secondary's shadow all reaches the receiver,
  little beyond theta;
- Example 6.2: the truncated trumpet's U_L, c_U, I_L and C (eq. 6.92);
- Example 6.3: the TERC's path length S and L_R at alpha_T = 20 deg
  (eqs. 6.109-6.112);
- Example 6.4: the tube TERC's S and arm tip; at the common numbers a
  tailored arm's few µm fold where it starts is left out;
- traced in 2D, the secondary's back opaque (a 2D mirror reflects on both
  sides), each delivers its formula's share;
- the refusals; moving the element moves its primary.
===============================================================================
"""

import dataclasses
import math

import pytest

from ray_tracing_shapely.analysis.common_setups import COMMON, delivered, trace_setup_2d, tube_arrivals_2d
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements.flowline import TERC, CECSecondary, TrumpetSecondary
from ray_tracing_shapely.optical_elements.flowline.two_stage import _samples

RIM_61 = 14.85963129061561  # the rim the book's printed numbers for Example 6.1 belong to (not 15)


def width(rim_deg):
    """The aperture for f = 1, the book's unit."""
    return 4.0 * math.tan(math.radians(rim_deg) / 2.0)


def traced(element, half_angle_deg=None, tilt_deg=None, n=4000):
    """The share of light on the primary's aperture that reaches the receiver, the rays outside the
    secondary's shadow traced (its back is opaque), the shadow's share lost."""
    scene = Scene()
    for m in element.mirrors:
        scene.add_object(m)
    w, rim = element.aperture_width, element.primary_edges[0][1]
    pts = [p for m in element.mirrors[1:] for p in _samples(m, 200)]
    top = max(y for _, y in pts)
    x0, x1 = min(x for x, _ in pts), max(x for x, _ in pts)
    c = COMMON["concentrator"]
    common = dict(n_rays=n, dim=2, lead_mm=top - rim + 0.1)
    if tilt_deg is None:
        rays = c.diffuse_rays(w, (0.0, rim), -90.0, half_angle_deg=half_angle_deg, seed=3, **common)
    else:
        rays = c.rays(w, (0.0, rim), -90.0, tilt_deg=tilt_deg, sun=False, seed=4, **common)
    p, d = rays.positions, rays.directions
    xt = p[:, 0] + (top - p[:, 1]) / d[:, 1] * d[:, 0]
    keep = (xt < x0) | (xt > x1)
    lit = dataclasses.replace(rays, positions=p[keep], directions=d[keep], flux=rays.flux[keep])
    if isinstance(element, TERC) and element.kind == "tube":
        share = tube_arrivals_2d(scene, lit, element.receiver[0], 2.0 * element.receiver[1]).fraction
    else:
        pp, dd, ff = trace_setup_2d(scene, lit)
        a, b = element.receiver
        share = delivered(pp, dd, ff, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), 90.0, math.dist(a, b), dim=2,
                          of_w=lit.power_w, rays=lit.n_rays).fraction
    return share  # of the power on the whole aperture, the shadow's rays not traced


@pytest.mark.validation
def test_example_6_1_cec_secondary_book_numbers():
    c = CECSecondary(Scene(), width(RIM_61), RIM_61, 1.0)
    assert c.focal_length == pytest.approx(1.0)
    assert c.crossing == pytest.approx((0.01836053, -0.00032048), abs=1e-7)  # the book's (x2, x1)
    assert c.etendue == pytest.approx(0.0188372, abs=1e-7)
    assert c.receiver_size == pytest.approx(0.0094186, abs=1e-7)
    assert c.secondary_aperture[1] == pytest.approx((0.01836053, -0.00032048), abs=1e-7)
    assert c.half_angle_for(c.aperture_width, RIM_61, c.receiver_size) == pytest.approx(1.0)
    assert c.concentration == pytest.approx(c.aperture_width / c.receiver_size)


@pytest.mark.validation
def test_example_6_2_trumpet_secondary_book_numbers():
    t = TrumpetSecondary(Scene(), width(19.5), 19.5, 1.0, cut_deg=62.0)
    assert t.etendue_lost == pytest.approx(0.00242781, abs=1e-7)
    assert t.captured == pytest.approx(0.904608, abs=1e-6)
    assert t.illuminated == pytest.approx(0.884875, abs=1e-6)
    assert t.system_concentration == pytest.approx(43.2348, abs=1e-3)


@pytest.mark.validation
def test_example_6_3_terc_flat_book_numbers():
    r = TERC(Scene(), width(36.6), 36.6, math.degrees(0.01), receiver="flat", truncation_deg=20.0)
    assert r.path_length == pytest.approx(1.30564, abs=1e-5)
    assert r.captured_share() == pytest.approx(0.843259, abs=1e-5)
    # L_R peaks near alpha_T = 28.5 deg at about 0.875 (the text's 0.75 is a misprint)
    best = max(TERC(Scene(), width(36.6), 36.6, math.degrees(0.01), truncation_deg=a).captured_share()
               for a in (20.0, 28.5, 35.0))
    assert best == pytest.approx(0.8749, abs=1e-3)


def test_example_6_4_terc_tube_book_numbers():
    q = TERC(Scene(), width(38.0), 38.0, 5.0, receiver="tube", truncation_deg=25.0)
    assert q.path_length == pytest.approx(1.264627, abs=1e-6)
    assert q.tip == pytest.approx((-0.18778, -0.24858), abs=1e-5)
    centre, radius = q.receiver
    assert radius == pytest.approx(q.aperture_width * math.sin(math.radians(5.0)) / (2.0 * math.pi))
    assert q.concentration == pytest.approx(q.aperture_width / (2.0 * math.pi * radius))


@pytest.mark.validation
@pytest.mark.parametrize("make, half_angle, formula", [
    (lambda: CECSecondary(Scene(), width(RIM_61), RIM_61, 1.0), 1.0, lambda e: 1.0 - e.shading),
    (lambda: TrumpetSecondary(Scene(), width(19.5), 19.5, 1.0), 1.0, lambda e: e.illuminated * e.captured),
    (lambda: TERC(Scene(), width(36.6), 36.6, math.degrees(0.01)), math.degrees(0.01),
     lambda e: e.captured_share()),
    (lambda: TERC(Scene(), width(38.0), 38.0, 5.0, receiver="tube"), 5.0, lambda e: e.captured_share()),
], ids=["6.1 CEC", "6.2 trumpet", "6.3 TERC flat", "6.4 TERC tube"])
def test_traced_in_2d_each_delivers_its_formula(make, half_angle, formula):
    element = make()
    assert traced(element, half_angle_deg=half_angle) == pytest.approx(formula(element), abs=0.015)


@pytest.mark.validation
def test_the_cec_secondary_cuts_off_at_theta():
    c = CECSecondary(Scene(), width(RIM_61), RIM_61, 1.0)
    assert traced(c, tilt_deg=0.95) == pytest.approx(1.0 - c.shading, abs=0.01)
    assert traced(c, tilt_deg=1.1) < 0.3


@pytest.mark.parametrize("receiver, size", [("flat", 3.0), ("tube", math.pi * 3.0)])
def test_a_tailored_arm_has_no_fold(receiver, size):
    """At the common numbers the tailored curve turns back by a few µm where it starts; those knots are left out,
    so the arm runs one way (each knot ahead of the last along its tangent) and the arm is still the design's."""
    r = TERC(Scene(), 60.0, 36.6 if receiver == "flat" else 38.0, TERC.half_angle_for(60.0, size), receiver=receiver)
    assert r.folded_knots > 0
    m = r.mirrors[1]
    pts = m._construction_args["points"]
    steps = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])]
    assert all(u[0] * v[0] + u[1] * v[1] > 0 for u, v in zip(steps, steps[1:]))
    book = TERC(Scene(), width(36.6), 36.6, math.degrees(0.01))
    assert book.folded_knots == 0


def test_moving_the_element_moves_its_primary():
    c = CECSecondary(Scene(), 2.0, 15.0, 1.0, name="C")
    before = c.primary.point_at(0.0)
    c.move(5.0, -2.0)
    assert c.primary.point_at(0.0) == pytest.approx((before[0] + 5.0, before[1] - 2.0))
    assert [m.name for m in c.mirrors] == ["C_primary", "C_left", "C_right"]


@pytest.mark.parametrize("make, match", [
    (lambda: CECSecondary(Scene(), 2.0, 95.0, 1.0), "rim_angle_deg"),
    (lambda: CECSecondary(Scene(), 2.0, 15.0, 0.0), "half_angle_deg"),
    (lambda: CECSecondary(Scene(), -1.0, 15.0, 1.0), "aperture_width"),
    (lambda: TrumpetSecondary(Scene(), 2.0, 19.5, 1.0, cut_deg=200.0), "cut_deg"),
    (lambda: TERC(Scene(), 2.0, 36.6, 1.0, receiver="disc"), "receiver"),
    (lambda: TERC(Scene(), 2.0, 36.6, 1.0, truncation_deg=40.0), "truncation_deg"),
])
def test_refusals(make, match):
    with pytest.raises(ValueError, match=match):
        make()
