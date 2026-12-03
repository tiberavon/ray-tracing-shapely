"""
Python-specific module: test misalignment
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
Where the light goes when something moves, and the sweep that shows both effects (C-FIELD-08)
===============================================================================
- irradiance_sensitivity against the analytic field moved by +-t and
  differenced, for a decenter, a tilt and a combined move; the power's and
  the centroid's rates too;
- the proposal's check 3: a Lambertian strip translated, its pattern's change
  analytic (times L*) against two traces differenced, bin by bin, within the
  noise;
- the proposal's application 1: an LED die under a CPC attached to an axis,
  the CPC's decenter swept. Matched to the receiver (no margin), the
  collected power is a V; 0.8 of its width (a margin), it is flat. The
  pattern's centroid moves in both;
- the sweep's chart carries its numbers; refusals.
===============================================================================
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis import measured_field as mf
from ray_tracing_shapely.analysis.etendue import Motion
from ray_tracing_shapely.analysis.misalignment import (draw_sweep_chart, irradiance_sensitivity,
                                                       irradiance_sensitivity_measured, tolerance_sweep)
from ray_tracing_shapely.analysis.vector_flux import LambertianSegments
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.optical_elements import symmetry as sym
from ray_tracing_shapely.optical_elements.flowline import CPC

STRIP = LambertianSegments([[[-0.5, 0.0], [0.5, 0.0]]])
RECEIVER = [[-1.5, 1.0], [1.5, 1.0]]


def _strip_scene(t, density=10.0):
    s = Scene()
    s.ray_density = density
    b = Beam(s, {"p1": {"x": 0.5 + t, "y": 0.0}, "p2": {"x": -0.5 + t, "y": 0.0}, "brightness": 1.0,
                 "lambert": True, "emisAngle": 180, "random": True})
    b.name = "AB"
    s.add_object(b)
    return s


@pytest.mark.parametrize("motion", [Motion("source", translate=(1.0, 0.0)), Motion("source", turn_deg=1.0),
                                    Motion("source", translate=(0.3, 0.4), turn_deg=-2.0, center=(0.2, 0.1))])
def test_the_first_order_change_equals_the_moved_field_differenced(motion):
    r = irradiance_sensitivity(STRIP, RECEIVER, motion, points=41)
    c = motion.center or (0.0, 0.0)

    def moved(t):
        segs = [[list(motion.at(tuple(p), c, t)) for p in seg] for seg in STRIP.segments]
        return irradiance_sensitivity(LambertianSegments(segs), RECEIVER, Motion("source"), points=41)
    t = 1e-4
    p, q = moved(t), moved(-t)
    assert np.allclose(r.dE, [(a - b) / (2 * t) for a, b in zip(p.E, q.E)], atol=1e-8)
    assert r.dpower == pytest.approx((p.power - q.power) / (2 * t), abs=1e-8)
    assert r.dcentroid == pytest.approx((p.centroid - q.centroid) / (2 * t), abs=1e-8)
    assert r.power == pytest.approx(irradiance_sensitivity(STRIP, RECEIVER, Motion("source")).power, rel=1e-3)


def test_a_translated_strip_analytic_against_two_traces():
    """The proposal's check 3: per bin, the analytic dE (times L*) within 3 sigma + 0.01 of the traces'."""
    m = irradiance_sensitivity_measured(_strip_scene, RECEIVER, 0.1, bins=10)
    _, emitted = mf._trace(_strip_scene(0.0), 1, 2_000_000)
    lstar = mf.lstar_of_beam(emitted["AB"], 1.0)
    a = irradiance_sensitivity(STRIP, RECEIVER, Motion("source", translate=(1.0, 0.0)), points=301)
    s, dE = np.array(a.s), np.array(a.dE) * lstar
    edges = np.linspace(0.0, 3.0, 11)
    analytic = [dE[(s >= edges[k]) & (s <= edges[k + 1])].mean() for k in range(10)]
    for x, y, sigma in zip(analytic, m["dE"], m["noise"]):
        assert abs(x - y) <= 3 * sigma + 0.01, (x, y, sigma)
    assert analytic[0] < 0 < analytic[-1]                       # the pattern moved right


def _cpc_scene(die):
    s = Scene()
    s.ray_density = 5.0
    c = CPC(s, 1.0, 20.0, name="cpc")
    s.add_object(c)
    for m in c.mirrors:
        s.add_object(m)
    b = Beam(s, {"p1": {"x": die / 2, "y": 1e-6}, "p2": {"x": -die / 2, "y": 1e-6}, "brightness": 1.0,
                 "lambert": True, "emisAngle": 179.9, "random": True})
    b.name = "die"
    s.add_object(b)
    sym.add_axis(s)
    sym.attach(s, "cpc")
    D, C = c.aperture
    return s, [[D[0] - 0.3, D[1] + 1e-3], [C[0] + 0.3, C[1] + 1e-3]]


def test_a_matched_led_under_a_cpc_loses_in_a_v_and_one_with_margin_does_not():
    """The proposal's application 1, traced: the margin predicts the shape of the loss."""
    values = [-0.06, 0.0, 0.03, 0.06]
    s, receiver = _cpc_scene(1.0)
    matched = tolerance_sweep(s, "cpc", values, receiver, seeds=(1, 2, 3, 4))
    assert sym.attachment_of(s.objs[0]).decenter == 0.0                          # put back
    p = {r.value: r.power for r in matched}
    sigma = max(r.power_noise for r in matched)
    loss_3, loss_6 = p[0.0] - p[0.03], p[0.0] - p[0.06]
    assert loss_3 > 5 * sigma and loss_6 == pytest.approx(2 * loss_3, abs=4 * sigma)   # linear: a V
    assert p[-0.06] == pytest.approx(p[0.06], abs=3 * sigma)                           # symmetric
    s, receiver = _cpc_scene(0.8)
    margin = tolerance_sweep(s, "cpc", values, receiver, seeds=(1, 2, 3, 4))
    sigma = max(r.power_noise for r in margin)
    assert max(r.power for r in margin) - min(r.power for r in margin) <= 3 * sigma     # flat
    for rows in (matched, margin):                                 # the pattern moves at first order
        c = {r.value: r.centroid for r in rows}
        assert abs(c[0.06] - c[0.0]) > 0.005
    chart = draw_sweep_chart(matched)
    assert chart.count('class="sweep-power-point"') == 4 and 'data-offset="0.06"' in chart


def test_refusals():
    with pytest.raises(ValueError, match="motion of the source"):
        irradiance_sensitivity(STRIP, RECEIVER, Motion("target", translate=(1, 0)))
    with pytest.raises(ValueError, match="positive length"):
        irradiance_sensitivity(STRIP, [[0, 1], [0, 1]], Motion("source"))
    s, receiver = _cpc_scene(1.0)
    with pytest.raises(ValueError, match="decenter, tilt_deg or along"):
        tolerance_sweep(s, "cpc", [0.0], receiver, offset="roll")
    sym.detach(s, "cpc")
    with pytest.raises(sym.SymmetryError, match="not attached"):
        tolerance_sweep(s, "cpc", [0.0], receiver)
    with pytest.raises(ValueError, match="no rows"):
        draw_sweep_chart([])
    assert math.isfinite(irradiance_sensitivity(STRIP, RECEIVER, Motion("source")).centroid)
